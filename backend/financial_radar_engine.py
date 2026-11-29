import csv, io, json, math, os, statistics, threading, time, webbrowser, traceback
from datetime import datetime, timezone, timedelta
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, unquote
from urllib.request import Request, urlopen

PORT = 8795
ROOT = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(ROOT, 'financial_radar_history.json')
CACHE = {'payload': None, 'last_attempt': None, 'error': None}
LOCK = threading.Lock()

YAHOO = {
    'SPY':'SPY','XLF':'XLF','KRE':'KRE','JPM':'JPM','BAC':'BAC','C':'C','WFC':'WFC',
    'GS':'GS','MS':'MS','SCHW':'SCHW','IBKR':'IBKR','CME':'CME','ICE':'ICE','CBOE':'CBOE','NDAQ':'NDAQ',
    'VNQ':'VNQ','KBWY':'KBWY','UUP':'UUP','TLT':'TLT','JNK':'JNK','LQD':'LQD','VIX':'^VIX'
}
FRED = {
    'DGS2':'DGS2','DGS10':'DGS10','DGS30':'DGS30','FEDFUNDS':'FEDFUNDS','IORB':'IORB','SOFR':'SOFR',
    'WRESBAL':'WRESBAL','WALCL':'WALCL','RRPONTSYD':'RRPONTSYD','WTREGEN':'WTREGEN',
    'HY_OAS':'BAMLH0A0HYM2','IG_OAS':'BAMLC0A0CM'
}

CHANNELS = [
    ('BANKS','Large Banks',11),
    ('BROKERS','Brokerage & Dealer Firms',9),
    ('REGIONAL','Regional Banks',8),
    ('MARKET_INFRA','Exchanges & Market Infrastructure',5),
    ('FIN_REL','Financial Sector Relative Strength',6),
    ('RATES','Treasury Yield Pressure',7),
    ('CURVE','Yield-Curve Stress',5),
    ('FED','Federal Reserve Policy Pressure',6),
    ('RESERVES','Bank Reserve Liquidity',6),
    ('NET_LIQ','System Net Liquidity',7),
    ('REPO','Repo / Overnight Funding',6),
    ('HY','High-Yield Credit',6),
    ('IG','Investment-Grade Credit',4),
    ('USD','U.S. Dollar Funding Pressure',4),
    ('VOL','Equity Volatility',6),
    ('CRE','Commercial Real Estate',5),
    ('TREASURY_MKT','Treasury Market Stress',4),
    ('CONTAGION','Counterparty / Contagion Proxy',5),
]

def clamp(x, lo=0, hi=100):
    return max(lo, min(hi, float(x)))

def lerp_score(x, points):
    points = sorted(points)
    if x <= points[0][0]: return float(points[0][1])
    if x >= points[-1][0]: return float(points[-1][1])
    for (x0,y0),(x1,y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            if x1 == x0: return float(y1)
            t=(x-x0)/(x1-x0)
            return y0+t*(y1-y0)
    return 0.0

def fetch_text(url, timeout=12):
    req=Request(url, headers={'User-Agent':'Mozilla/5.0 SigmalyticResearch/1.0'})
    with urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8','replace')

def fetch_yahoo(symbol):
    s = symbol.replace('^','%5E')
    url=f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?range=6mo&interval=1d&includePrePost=false&events=div%2Csplits'
    obj=json.loads(fetch_text(url))
    res=obj['chart']['result'][0]
    ts=res.get('timestamp') or []
    q=res['indicators']['quote'][0]
    adj=(res['indicators'].get('adjclose') or [{}])[0].get('adjclose')
    close=adj or q.get('close') or []
    vals=[]
    for t,c in zip(ts,close):
        if c is None: continue
        vals.append((datetime.fromtimestamp(t,timezone.utc), float(c)))
    if len(vals)<5: raise ValueError(f'Insufficient Yahoo history for {symbol}')
    return vals

def fetch_fred(series):
    url=f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}'
    text=fetch_text(url)
    rows=[]
    rdr=csv.reader(io.StringIO(text))
    hdr=next(rdr,None)
    for row in rdr:
        if len(row)<2 or row[1] in ('','.'): continue
        try:
            dt=datetime.strptime(row[0],'%Y-%m-%d').replace(tzinfo=timezone.utc)
            rows.append((dt,float(row[1])))
        except: pass
    if len(rows)<2: raise ValueError(f'Insufficient FRED history for {series}')
    return rows

def latest(series): return series[-1][1]
def pct(a,b): return (a/b-1)*100 if b else 0

def stock_stress(series, benchmark=None):
    vals=[v for _,v in series]
    cur=vals[-1]
    d1=pct(cur, vals[-2]) if len(vals)>=2 else 0
    d5=pct(cur, vals[-6]) if len(vals)>=6 else d1
    d20=pct(cur, vals[-21]) if len(vals)>=21 else d5
    hi20=max(vals[-21:]) if len(vals)>=21 else max(vals)
    dd20=pct(cur, hi20)
    rel5=0
    if benchmark and len(benchmark)>=6: rel5=d5-pct(benchmark[-1][1], benchmark[-6][1])
    raw=(-d1*4)+(-d5*2)+(-d20*0.8)+(-dd20*1.2)+(-rel5*1.4)
    return clamp(20+raw*2.2), {'d1':d1,'d5':d5,'d20':d20,'dd20':dd20,'rel5':rel5}

def basket_score(data, keys, bench=None):
    scores=[]; details=[]
    for k in keys:
        if k in data:
            sc,dt=stock_stress(data[k], bench)
            scores.append(sc); details.append((k,sc,dt))
    if not scores: return 50,0,[]
    return statistics.mean(scores),len(scores),details

def change(series, n=1):
    vals=[v for _,v in series]
    if len(vals)<=n:return 0
    return vals[-1]-vals[-1-n]

def pct_change(series,n=1):
    vals=[v for _,v in series]
    if len(vals)<=n:return 0
    return pct(vals[-1], vals[-1-n])

def score_payload(y,f):
    spy=y.get('SPY')
    xlf=y.get('XLF')
    scores={}; meta={}

    scores['BANKS'], n, d = basket_score(y,['JPM','BAC','C','WFC'],spy); meta['BANKS']=f'{n}/4 institutions available'
    scores['BROKERS'], n, d = basket_score(y,['GS','MS','SCHW','IBKR'],spy); meta['BROKERS']=f'{n}/4 firms available'
    scores['REGIONAL'], n, d = basket_score(y,['KRE'],spy); meta['REGIONAL']='KRE regional-bank proxy' if n else 'Unavailable'
    scores['MARKET_INFRA'], n, d = basket_score(y,['CME','ICE','CBOE','NDAQ'],spy); meta['MARKET_INFRA']=f'{n}/4 market-infrastructure firms available'

    if xlf and spy:
        xlf5=pct_change(xlf,5); spy5=pct_change(spy,5); xlf20=pct_change(xlf,20); spy20=pct_change(spy,20)
        rel=(xlf5-spy5)*0.7+(xlf20-spy20)*0.3
        scores['FIN_REL']=clamp(28-rel*8)
        meta['FIN_REL']=f'XLF relative to SPY: {rel:+.2f}% composite'
    else: scores['FIN_REL']=50; meta['FIN_REL']='Relative-strength inputs unavailable'

    d2=latest(f['DGS2']); d10=latest(f['DGS10']); d30=latest(f['DGS30'])
    rchg=max(change(f['DGS10'],5),change(f['DGS30'],5))
    level=max(d10,d30)
    scores['RATES']=clamp(lerp_score(level,[(3,15),(4,35),(5,70),(6,95)]) + max(0,rchg)*45)
    meta['RATES']=f'10Y {d10:.2f}% • 30Y {d30:.2f}% • 5-session Δ {rchg:+.2f}pp'

    curve=d10-d2; curve5=curve-((f['DGS10'][-6][1]-f['DGS2'][-6][1]) if len(f['DGS10'])>=6 and len(f['DGS2'])>=6 else curve)
    inversion=lerp_score(-curve,[(-2,100),(-1,75),(0,35),(1,10)])
    snap=max(0,abs(curve5)-0.10)*120
    scores['CURVE']=clamp(inversion*0.75+snap)
    meta['CURVE']=f'10Y–2Y {curve:+.2f}pp • 5-session shift {curve5:+.2f}pp'

    ff=latest(f['FEDFUNDS']); iorb=latest(f['IORB']); sofr=latest(f['SOFR'])
    ffchg=change(f['FEDFUNDS'],3)
    scores['FED']=clamp(lerp_score(ff,[(0,5),(2,20),(4,50),(5.5,75),(7,95)]) + max(0,ffchg)*20)
    meta['FED']=f'Fed funds {ff:.2f}% • IORB {iorb:.2f}% • SOFR {sofr:.2f}%'

    reserves=latest(f['WRESBAL']); res4=pct_change(f['WRESBAL'],4)
    scores['RESERVES']=clamp(30 + max(0,-res4)*7)
    meta['RESERVES']=f'Bank reserves {reserves:,.0f} • recent change {res4:+.2f}%'

    walcl=latest(f['WALCL']); tga=latest(f['WTREGEN']); rrp=latest(f['RRPONTSYD'])
    net=walcl-tga-rrp
    # Compare approximate net liquidity with 4 observations earlier using aligned own series changes.
    nliq_change = pct_change(f['WALCL'],4) - pct_change(f['WTREGEN'],4)*0.35 - pct_change(f['RRPONTSYD'],4)*0.15
    scores['NET_LIQ']=clamp(30 + max(0,-nliq_change)*9)
    meta['NET_LIQ']=f'Fed assets – TGA – RRP proxy: {net:,.0f} • pressure Δ {nliq_change:+.2f}'

    repo_spread=sofr-iorb
    scores['REPO']=clamp(lerp_score(repo_spread,[(-0.10,10),(0,20),(0.05,35),(0.15,65),(0.30,90)]) + max(0,change(f['SOFR'],5))*20)
    meta['REPO']=f'SOFR–IORB spread {repo_spread:+.2f}pp'

    hy=latest(f['HY_OAS']); ig=latest(f['IG_OAS'])
    scores['HY']=clamp(lerp_score(hy,[(2,10),(3,25),(4,45),(5,65),(7,85),(10,100)]))
    scores['IG']=clamp(lerp_score(ig,[(0.5,10),(1,25),(1.5,45),(2.5,70),(4,95)]))
    meta['HY']=f'High-yield OAS {hy:.2f}%'; meta['IG']=f'Investment-grade OAS {ig:.2f}%'

    if 'UUP' in y:
        sc,dt=stock_stress([(a,1/b) for a,b in y['UUP']]) # rising dollar -> rising stress
        # custom: use UUP positive returns as stress, not inverse stock drawdown logic
        u1=pct_change(y['UUP'],1); u5=pct_change(y['UUP'],5); u20=pct_change(y['UUP'],20)
        scores['USD']=clamp(20 + max(0,u1)*8 + max(0,u5)*5 + max(0,u20)*2)
        meta['USD']=f'UUP dollar proxy: 1d {u1:+.2f}% • 5d {u5:+.2f}%'
    else: scores['USD']=40; meta['USD']='Dollar proxy unavailable'

    vix=latest(y['VIX']) if 'VIX' in y else 20
    scores['VOL']=clamp(lerp_score(vix,[(12,5),(15,15),(20,35),(25,55),(35,80),(50,100)]))
    meta['VOL']=f'VIX {vix:.2f}'

    scores['CRE'], n, d = basket_score(y,['VNQ','KBWY','KRE'],spy); meta['CRE']=f'{n}/3 CRE / bank proxies available'

    # Treasury market stress: sharp TLT decline + yield jump
    if 'TLT' in y:
        tlt5=pct_change(y['TLT'],5); tlt20=pct_change(y['TLT'],20)
        scores['TREASURY_MKT']=clamp(20 + max(0,-tlt5)*5 + max(0,-tlt20)*2.5 + max(0,rchg)*50)
        meta['TREASURY_MKT']=f'TLT 5d {tlt5:+.2f}% • 20d {tlt20:+.2f}%'
    else: scores['TREASURY_MKT']=scores['RATES']; meta['TREASURY_MKT']='Using rate-pressure proxy'

    # Counterparty/contagion proxy combines banks, brokers, credit and vol divergence.
    scores['CONTAGION']=clamp(scores['BANKS']*0.25+scores['BROKERS']*0.20+scores['HY']*0.20+scores['VOL']*0.20+scores['REPO']*0.15)
    meta['CONTAGION']='Composite market-based counterparty / contagion proxy'

    # weighted aggregate
    totalw=sum(w for _,_,w in CHANNELS)
    asi=sum(scores[k]*w for k,_,w in CHANNELS)/totalw
    stressed=[k for k,_,_ in CHANNELS if scores[k]>=60]
    severe=[k for k,_,_ in CHANNELS if scores[k]>=75]
    breadth=len(stressed)
    if asi < 30: regime='Calm'
    elif asi < 45: regime='Friction'
    elif asi < 60: regime='Stress Building'
    elif asi < 75: regime='Risk-Off'
    else: regime='Systemic Stress'

    ranked=sorted(((scores[k],k,n) for k,n,_ in CHANNELS), reverse=True)
    topv,topk,topn=ranked[0]
    second=ranked[1][0]
    if topv>=60 and topv-second>=8:
        bird=f'{topn} is the leading First-Bird pressure channel ({topv:.1f}) while broader financial-system stress remains lower.'
    elif topv>=55:
        bird=f'Pressure is elevated in {topn} ({topv:.1f}), but no dominant First-Bird divergence is established.'
    else:
        bird='No dominant First-Bird divergence. Financial-system stress remains dispersed.'

    flock = 'CONFIRMED — broad financial-system stress is converging across multiple independent channels.' if (breadth>=7 and len(severe)>=3 and asi>=60) else 'Not confirmed — isolated or developing warnings remain distinct from a broad financial-system stress event.'

    cores={
        'Banking Core': statistics.mean(scores[k] for k in ['BANKS','BROKERS','REGIONAL','FIN_REL']),
        'Liquidity / Funding Core': statistics.mean(scores[k] for k in ['RESERVES','NET_LIQ','REPO','USD']),
        'Rates / Policy Core': statistics.mean(scores[k] for k in ['RATES','CURVE','FED','TREASURY_MKT']),
        'Credit Core': statistics.mean(scores[k] for k in ['HY','IG','CRE']),
        'Market Risk Core': statistics.mean(scores[k] for k in ['VOL','MARKET_INFRA','CONTAGION']),
    }

    now=datetime.now(timezone.utc)
    mdate=max([s[-1][0] for s in y.values() if s] + [s[-1][0] for s in f.values() if s]).date().isoformat()
    return {
        'status':'LIVE','timestamp':now.isoformat(),'market_data_date':mdate,
        'aggregate_stress':round(asi,1),'regime':regime,'breadth':f'{breadth}/{len(CHANNELS)}',
        'first_bird':bird,'flock':flock,
        'cores':{k:round(v,1) for k,v in cores.items()},
        'channels':[{'key':k,'name':n,'weight':w,'score':round(scores[k],1),'detail':meta.get(k,'')} for k,n,w in CHANNELS],
        'providers':{'Yahoo Finance chart feed':len(y),'FRED CSV':len(f)},
        'benchmark':'SPY',
        'source_note':'Independent market and Federal Reserve-related observations are collected automatically. Sigmalytic diagnostic readings are calculated server-side. Prototype normalization rules are for research development and are not the production proprietary model.'
    }

def collect():
    with LOCK: CACHE['last_attempt']=datetime.now(timezone.utc).isoformat(); CACHE['error']=None
    y={}; f={}; errs=[]
    for k,s in YAHOO.items():
        try: y[k]=fetch_yahoo(s)
        except Exception as e: errs.append(f'Yahoo {k}: {e}')
    for k,s in FRED.items():
        try: f[k]=fetch_fred(s)
        except Exception as e: errs.append(f'FRED {k}: {e}')
    required_y=['SPY','XLF','KRE','JPM','BAC','C','WFC','GS','MS','VIX']
    required_f=['DGS2','DGS10','DGS30','FEDFUNDS','IORB','SOFR','WRESBAL','WALCL','RRPONTSYD','WTREGEN','HY_OAS','IG_OAS']
    missing=[x for x in required_y if x not in y]+[x for x in required_f if x not in f]
    if missing:
        raise RuntimeError('Missing required feeds: '+', '.join(missing)+' | '+('; '.join(errs[:8]) if errs else ''))
    payload=score_payload(y,f)
    payload['warnings']=errs
    with LOCK: CACHE['payload']=payload; CACHE['error']=None
    save_history(payload)
    return payload

def save_history(payload):
    try:
        hist=[]
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE,'r',encoding='utf-8') as fh: hist=json.load(fh)
        hist.append({k:payload[k] for k in ['timestamp','market_data_date','aggregate_stress','regime','breadth','cores','channels']})
        hist=hist[-5000:]
        with open(HISTORY_FILE,'w',encoding='utf-8') as fh: json.dump(hist,fh,indent=2)
    except: pass

def worker():
    while True:
        try: collect()
        except Exception as e:
            with LOCK: CACHE['error']=str(e)
        time.sleep(300)

class Handler(SimpleHTTPRequestHandler):
    def translate_path(self,path):
        path=urlparse(path).path
        if path=='/': path='/financial_radar_live.html'
        rel=os.path.normpath(unquote(path).lstrip('/'))
        return os.path.join(ROOT,rel)
    def end_headers(self):
        self.send_header('Cache-Control','no-store')
        super().end_headers()
    def do_GET(self):
        p=urlparse(self.path).path
        if p=='/health':
            self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(json.dumps({'status':'OK','port':PORT}).encode()); return
        if p=='/api/financial-radar/current':
            force='refresh=1' in self.path
            try:
                if force: payload=collect()
                else:
                    with LOCK: payload=CACHE['payload']; err=CACHE['error']; att=CACHE['last_attempt']
                    if payload is None and err is None: payload=collect()
                    elif payload is None: raise RuntimeError(err)
                out=payload.copy()
                with LOCK: out['last_attempt']=CACHE['last_attempt']; out['feed_error']=CACHE['error']
                self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(json.dumps(out).encode()); return
            except Exception as e:
                self.send_response(503); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(json.dumps({'status':'ERROR','error':str(e),'last_attempt':CACHE['last_attempt']}).encode()); return
        if p=='/api/financial-radar/history':
            try:
                hist=json.load(open(HISTORY_FILE,'r',encoding='utf-8')) if os.path.exists(HISTORY_FILE) else []
            except: hist=[]
            self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(json.dumps(hist).encode()); return
        return super().do_GET()

if __name__=='__main__':
    startup_error=os.path.join(ROOT,'STARTUP_ERROR.txt')
    try:
        if os.path.exists(startup_error):
            try: os.remove(startup_error)
            except: pass
        # Bind the local web server FIRST. This guarantees the browser is never
        # opened before the server is actually listening.
        httpd=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
        print('='*68)
        print('SIGMALYTIC FINANCIAL SYSTEM EARLY WARNING RADAR - V3')
        print('='*68)
        print(f'Server verified at http://127.0.0.1:{PORT}/')
        print('Opening browser...')
        print('Leave this window open while using the radar. Press Ctrl+C to stop.')
        # Start external-data collection only AFTER the web server is bound.
        threading.Thread(target=worker,daemon=True).start()
        threading.Timer(1.0, lambda: webbrowser.open(f'http://127.0.0.1:{PORT}/')).start()
        httpd.serve_forever()
    except Exception:
        msg=traceback.format_exc()
        try:
            with open(startup_error,'w',encoding='utf-8') as fh:
                fh.write(msg)
        except: pass
        print('\nSTARTUP FAILED\n')
        print(msg)
        print(f'Error details were also written to: {startup_error}')
        input('Press Enter to close...')
        raise
