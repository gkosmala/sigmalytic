from __future__ import annotations
import csv, io, json, math, statistics, time, urllib.parse, urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple

UA = "Mozilla/5.0 SigmalyticAIRadar/1.0"
ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "ai_radar_config.json").read_text(encoding="utf-8"))

@dataclass
class Series:
    symbol: str
    dates: List[str]
    closes: List[float]
    provider: str

class FeedError(RuntimeError):
    pass

def _get(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def fetch_yahoo(symbol: str, days: int = 220) -> Series:
    now = int(time.time())
    start = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    qsym = urllib.parse.quote(symbol)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{qsym}?period1={start}&period2={now+86400}&interval=1d&events=history&includeAdjustedClose=true"
    obj = json.loads(_get(url).decode("utf-8"))
    res = obj.get("chart", {}).get("result") or []
    if not res:
        raise FeedError(f"Yahoo returned no data for {symbol}")
    r = res[0]
    ts = r.get("timestamp") or []
    adj = (((r.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose")) or []
    closes = (((r.get("indicators") or {}).get("quote") or [{}])[0].get("close")) or []
    use = adj if len(adj) == len(ts) else closes
    out_d, out_c = [], []
    for t, c in zip(ts, use):
        if c is None: continue
        out_d.append(datetime.fromtimestamp(t, timezone.utc).date().isoformat())
        out_c.append(float(c))
    if len(out_c) < 45:
        raise FeedError(f"Yahoo history too short for {symbol}")
    return Series(symbol, out_d, out_c, "Yahoo Finance chart feed")

def _stooq_symbol(symbol: str) -> str:
    s = symbol.lower()
    if s.startswith("^"):
        return s
    return s + ".us"

def fetch_stooq(symbol: str, days: int = 260) -> Series:
    d2 = datetime.now().strftime("%Y%m%d")
    d1 = (datetime.now() - timedelta(days=days)).strftime("%Y%m%d")
    s = urllib.parse.quote(_stooq_symbol(symbol))
    url = f"https://stooq.com/q/d/l/?s={s}&d1={d1}&d2={d2}&i=d"
    text = _get(url).decode("utf-8", "replace")
    rows = list(csv.DictReader(io.StringIO(text)))
    out_d, out_c = [], []
    for row in rows:
        try:
            c = float(row.get("Close") or "")
            d = row.get("Date") or ""
        except Exception:
            continue
        if d:
            out_d.append(d); out_c.append(c)
    if len(out_c) < 45:
        raise FeedError(f"Stooq history too short for {symbol}")
    return Series(symbol, out_d, out_c, "Stooq daily market data")

def fetch_series(symbol: str) -> Series:
    errors = []
    for fn in (fetch_yahoo, fetch_stooq):
        try:
            return fn(symbol)
        except Exception as e:
            errors.append(f"{fn.__name__}: {e}")
    raise FeedError("; ".join(errors))

def pct(a: float, b: float) -> float:
    return (a / b) - 1.0 if b else 0.0

def clip(x: float, lo=0.0, hi=100.0) -> float:
    return max(lo, min(hi, x))

def ann_vol(closes: List[float], n=20) -> float:
    xs = closes[-(n+1):]
    rs = []
    for i in range(1, len(xs)):
        if xs[i-1] > 0 and xs[i] > 0:
            rs.append(math.log(xs[i] / xs[i-1]))
    if len(rs) < 5:
        return 0.0
    return statistics.pstdev(rs) * math.sqrt(252)

def ticker_stress(series: Series, bench: Series) -> Tuple[float, dict]:
    c = series.closes
    b = bench.closes
    if len(c) < 45 or len(b) < 45:
        raise FeedError("Insufficient history")
    r5 = pct(c[-1], c[-6])
    r20 = pct(c[-1], c[-21])
    dd20 = pct(c[-1], max(c[-21:]))
    vol20 = ann_vol(c, 20)
    br20 = pct(b[-1], b[-21])
    rel20 = r20 - br20

    # Private server-side reference model. Never exposed by the browser.
    s5 = clip((-r5) / 0.08 * 100)
    s20 = clip((-r20) / 0.15 * 100)
    sdd = clip((-dd20) / 0.15 * 100)
    svol = clip((vol20 - 0.20) / 0.50 * 100)
    srel = clip((-rel20) / 0.10 * 100)
    score = 0.20*s5 + 0.20*s20 + 0.25*sdd + 0.20*svol + 0.15*srel
    return clip(score), {
        "r5": round(r5*100, 2), "r20": round(r20*100, 2),
        "drawdown20": round(dd20*100, 2), "vol20": round(vol20*100, 2),
        "rel20": round(rel20*100, 2), "latest": c[-1], "date": series.dates[-1]
    }

def sector_score(scores: List[float]) -> float:
    vals = sorted(scores)
    if not vals: return 0.0
    med = statistics.median(vals)
    q75 = vals[min(len(vals)-1, math.ceil(.75*len(vals))-1)]
    return clip(0.75*med + 0.25*q75)

def regime(asi: float) -> str:
    if asi < 25: return "Calm"
    if asi < 45: return "Friction"
    if asi < 65: return "Stress"
    if asi < 80: return "Shock"
    return "Panic"

def build_snapshot() -> dict:
    bench_symbol = CONFIG.get("benchmark", "QQQ")
    bench = fetch_series(bench_symbol)
    cache: Dict[str, Series] = {bench_symbol: bench}
    sectors = []
    source_counts: Dict[str, int] = {}
    latest_dates = []

    for s in CONFIG["sectors"]:
        t_scores, details = [], []
        for symbol in s["tickers"]:
            try:
                series = cache.get(symbol) or fetch_series(symbol)
                cache[symbol] = series
                score, feat = ticker_stress(series, bench)
                t_scores.append(score)
                details.append({"symbol": symbol, "score": round(score,1), "date": feat["date"], "provider": series.provider})
                source_counts[series.provider] = source_counts.get(series.provider, 0) + 1
                latest_dates.append(feat["date"])
            except Exception as e:
                details.append({"symbol": symbol, "error": str(e)})
        if len(t_scores) < max(2, math.ceil(len(s["tickers"])*0.4)):
            raise FeedError(f"Not enough live constituents for {s['label']}")
        score = sector_score(t_scores)
        sectors.append({
            "key": s["key"], "label": s["label"], "short": s["short"],
            "weight": s["weight"], "score": round(score,1),
            "constituents_ok": len(t_scores), "constituents_total": len(s["tickers"]),
            "details": details
        })

    total_w = sum(s["weight"] for s in sectors)
    asi = sum(s["score"]*s["weight"] for s in sectors)/total_w
    breadth = sum(1 for s in sectors if s["score"] >= 60)
    by = {s["key"]: s["score"] for s in sectors}
    infra = statistics.mean(by[k] for k in ["COMPUTE","CLOUD","DATA","POWER"])
    enterprise = statistics.mean(by[k] for k in ["MODELS","SOFTWARE","ADOPTION"])
    risk = statistics.mean(by[k] for k in ["CYBER","CAPITAL"])
    ordered = sorted(sectors, key=lambda x:x["score"], reverse=True)
    median_score = statistics.median(s["score"] for s in sectors)
    lead = ordered[0]
    if lead["score"] >= 55 and lead["score"] - median_score >= 15:
        first_bird = f"{lead['label']} is the leading first-bird pressure channel ({lead['score']:.1f}) while broader AI-enterprise stress remains lower."
    else:
        first_bird = "No dominant first-bird divergence. Stress remains dispersed across the AI-enterprise complex."
    if breadth >= 6 and asi >= 60 and max(infra, enterprise, risk) >= 65:
        flock = "CONFIRMED — broad cross-sector AI-enterprise stress is active."
    elif breadth >= 5:
        flock = "Near confirmation — breadth is broadening, but independent sector groups have not fully converged."
    else:
        flock = "Not confirmed — sector-specific early warnings remain distinct from a broad AI-enterprise stress event."

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data_date": max(latest_dates) if latest_dates else None,
        "mode": "AUTOMATED_INDEPENDENT_MARKET_DATA",
        "aggregate_stress": round(asi,1),
        "regime": regime(asi),
        "breadth": breadth,
        "infrastructure_core": round(infra,1),
        "enterprise_core": round(enterprise,1),
        "risk_capital_core": round(risk,1),
        "first_bird": first_bird,
        "flock": flock,
        "sectors": sectors,
        "sources": source_counts,
        "benchmark": bench_symbol,
        "source_note": "Independent market data are collected automatically from the provider chain. Sigmalytic sector scores and interpretations are calculated server-side; calculation logic is not sent to the browser."
    }

if __name__ == "__main__":
    print(json.dumps(build_snapshot(), indent=2))
