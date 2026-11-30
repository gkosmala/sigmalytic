"""Astro Research (admin only): symbol table, hourly astro view, pivots from Alpaca bars, event backtest, plan draft.

Research tool. Drafts only; nothing is traded or posted. Planetary positions come from backend/astro_ephemeris.py.
Every symbol-table field carries a source and status so nothing is shown as more certain than it is.
"""
from __future__ import annotations

import math
import time
import random
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import ephem

from backend import astro_ephemeris as ae
from backend import astro_gann_extra as gx

ET = ZoneInfo("America/New_York")
import os

OWNER_DEFAULT = "greg.kosmala@gmail.com"


def owner_emails() -> set:
    """Who may use Astro Research. Default is the owner only; ASTRO_RESEARCH_EMAILS (comma separated) overrides it."""
    raw = os.getenv("ASTRO_RESEARCH_EMAILS") or OWNER_DEFAULT
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def is_owner(email: str) -> bool:
    return bool(email) and email.strip().lower() in owner_emails()


NOTE_GEOCODER = "Census geocoder point for the street address"
NOTE_USER = "Supplied by the user; not independently verified"

# elev_status: every elevation is user-supplied and approximate (no elevation service is reachable from the server).
SYMBOLS: List[Dict[str, Any]] = [
    {"symbol": "MSFT", "name": "Microsoft", "ipo_date": "1986-03-13", "address": "Redmond, WA campus (user's reference location)",
     "lat": 47 + 38 / 60 + 37 / 3600, "lon": -(122 + 7 / 60 + 51 / 3600), "elev_m": 111, "coord_source": "User's reference chart",
     "status": "reference"},
    {"symbol": "AAPL", "name": "Apple", "ipo_date": "1980-12-12", "address": "10260 Bandley Dr, Cupertino, CA",
     "lat": 37.326639, "lon": -122.034273, "elev_m": 72, "coord_source": NOTE_GEOCODER, "status": "address-sourced"},
    {"symbol": "AMD", "name": "Advanced Micro Devices", "ipo_date": "1972-09-27", "address": "901 Thompson Pl, Sunnyvale, CA",
     "lat": 37.382430, "lon": -122.007425, "elev_m": 21, "coord_source": NOTE_GEOCODER + " (matched ZIP 94085)", "status": "address-user"},
    {"symbol": "NVDA", "name": "NVIDIA", "ipo_date": "1999-01-22", "address": "3535 Monroe St, Santa Clara, CA",
     "lat": 37.366947, "lon": -121.993888, "elev_m": 17, "coord_source": NOTE_GEOCODER, "status": "address-sourced"},
    {"symbol": "MU", "name": "Micron Technology", "ipo_date": "1984-06-01", "address": "2805 E Columbia Rd, Boise, ID",
     "lat": 43.5171, "lon": -116.1465, "elev_m": 852, "coord_source": NOTE_USER + "; ~1.7 km from the geocoder point (unreconciled)",
     "status": "unreconciled"},
    {"symbol": "AMZN", "name": "Amazon", "ipo_date": "1997-05-15", "address": "1516 Second Ave, Seattle, WA",
     "lat": 47.609508, "lon": -122.339012, "elev_m": 44, "coord_source": NOTE_GEOCODER, "status": "address-sourced"},
    {"symbol": "GOOGL", "name": "Alphabet (Google)", "ipo_date": "2004-08-19", "address": "1600 Amphitheatre Pkwy, Mountain View, CA",
     "lat": 37.423124, "lon": -122.083521, "elev_m": 11, "coord_source": NOTE_GEOCODER, "status": "address-sourced"},
    {"symbol": "META", "name": "Meta (Facebook)", "ipo_date": "2012-05-18", "address": "1601 Willow Rd, Menlo Park, CA",
     "lat": 37.4817, "lon": -122.1489, "elev_m": 4, "coord_source": NOTE_USER + "; geocoder found no match", "status": "address-user"},
    {"symbol": "ORCL", "name": "Oracle", "ipo_date": "1986-03-12", "address": "20 Davis Dr, Belmont, CA",
     "lat": 37.5109, "lon": -122.3066, "elev_m": 5, "coord_source": NOTE_USER + "; ~0.3 km from the geocoder point", "status": "address-user"},
    {"symbol": "IBM", "name": "IBM (as Computing-Tabulating-Recording Co.)", "ipo_date": "1915-11-11", "address": "50 Broad St, New York, NY",
     "lat": 40.705574, "lon": -74.011536, "elev_m": 8, "coord_source": NOTE_GEOCODER, "status": "address-user"},
    {"symbol": "TSLA", "name": "Tesla", "ipo_date": "2010-06-29", "address": "3500 Deer Creek Rd, Palo Alto, CA",
     "lat": 37.395269, "lon": -122.149717, "elev_m": 104, "coord_source": NOTE_GEOCODER + "; elevation disputed (96 vs 104 m)",
     "status": "address-sourced"},
    {"symbol": "CSCO", "name": "Cisco", "ipo_date": "1990-02-16", "address": "1525 O'Brien Dr, Menlo Park, CA",
     "lat": 37.476647, "lon": -122.141317, "elev_m": 3, "coord_source": NOTE_GEOCODER, "status": "address-user"},
    {"symbol": "DELL", "name": "Dell (as Dell Computer Corp.)", "ipo_date": "1988-06-22", "address": "9505 Arboretum Blvd, Austin, TX",
     "lat": 30.393840, "lon": -97.749626, "elev_m": 241, "coord_source": NOTE_GEOCODER, "status": "address-user"},
    {"symbol": 'AVGO', "name": 'Broadcom (as Avago Technologies)', "ipo_date": '2009-08-06', "address": '1320 Ridder Park Dr, San Jose, CA',
     "lat": 37.385070, "lon": -121.901317, "elev_m": 18,
     "coord_source": "Census geocoder point for 1320 Ridder Park Dr (supplied by the user from the geocoder page). User's minute value: 37°22'N 121°54'W.", "status": "address-user"},
    {"symbol": 'JPM', "name": 'JPMorgan Chase (as Chemical Bank, a predecessor)', "ipo_date": '1978-10-06', "address": '277 Park Ave, New York, NY',
     "lat": 40.755535, "lon": -73.975096, "elev_m": 16,
     "coord_source": "Census geocoder point (ZIP 10172; the ZIP supplied, 10017, did not match). The predecessor-bank date is the user's choice. User's minute value: 40°45'N 73°58'W.", "status": "address-user"},
    {"symbol": 'BRK.B', "name": 'Berkshire Hathaway (Class B launch)', "ipo_date": '1996-05-09', "address": '1440 Kiewit Plaza, Omaha, NE',
     "lat": 41.25, "lon": -95.95, "elev_m": 329, "coord_source": 'Supplied by the user at minute precision (about 1.5 km); not geocoded; geocoder found no match', "status": 'minute-only'},
    {"symbol": 'LLY', "name": 'Eli Lilly', "ipo_date": '1952-04-22', "address": '740 S Alabama St, Indianapolis, IN',
     "lat": 39.75944444444445, "lon": -86.15277777777779, "elev_m": 218,
     "coord_source": "Supplied by the user from another source as degrees, minutes and seconds (39°45'34\"N, 86°09'10\"W); the source is not named. User's earlier minute value: 39°45'N 86°09'W.", "status": "address-user"},
    {"symbol": 'XOM', "name": 'Exxon Mobil (merger date)', "ipo_date": '1999-11-30', "address": '5959 Las Colinas Blvd, Irving, TX',
     "lat": 32.88333333333333, "lon": -96.93333333333334, "elev_m": 149, "coord_source": 'Supplied by the user at minute precision (about 1.5 km); not geocoded; geocoder found no match. Merger date, not an IPO.', "status": 'minute-only'},
    {"symbol": 'WMT', "name": 'Walmart (as Wal-Mart Stores)', "ipo_date": '1970-10-01', "address": '702 SW 8th St, Bentonville, AR',
     "lat": 36.364326, "lon": -94.216644, "elev_m": 395,
     "coord_source": "Census geocoder point (matched ZIP 72712; the ZIP supplied was 72716). User's minute value: 36°21'N 94°12'W.", "status": "address-user"},
    {"symbol": 'ABBV', "name": 'AbbVie (Abbott spin-off)', "ipo_date": '2013-01-02', "address": '1 N Waukegan Rd, North Chicago, IL',
     "lat": 42.302166666666665, "lon": -87.89166666666667, "elev_m": 199,
     "coord_source": "Supplied by the user from another source as degrees and decimal minutes (42°18.13'N, 87°53.50'W); the source is not named and the point is about 5 km from the earlier minute value (42°19'N, 87°50'W), so it is unreconciled with the street address.", "status": "unreconciled"},
    {"symbol": 'COST', "name": 'Costco Wholesale', "ipo_date": '1985-12-05', "address": '10833 NE 8th St, Bellevue, WA',
     "lat": 47.617345, "lon": -122.195849, "elev_m": 43,
     "coord_source": "Census geocoder point; the 1985 address is the user's, unverified. User's minute value: 47°37'N 122°11'W.", "status": "address-user"},
    {"symbol": 'PLTR', "name": 'Palantir (direct listing)', "ipo_date": '2020-09-30', "address": '1200 17th St, Denver, CO',
     "lat": 39.749459, "lon": -104.995438, "elev_m": 1588,
     "coord_source": "Census geocoder point. User's minute value: 39°44'N 104°59'W.", "status": "address-user"},
    {"symbol": 'BAC', "name": 'Bank of America (as NCNB Corp, a predecessor)', "ipo_date": '1980-03-17', "address": '100 N Tryon St, Charlotte, NC',
     "lat": 35.227193, "lon": -80.842983, "elev_m": 229,
     "coord_source": "Census geocoder point; the predecessor date is the user's choice and the same date was earlier listed for JPM. User's minute value: 35°13'N 80°50'W.", "status": "address-user"},
    {"symbol": 'INTC', "name": 'Intel', "ipo_date": '1971-10-13', "address": '365 Middlefield Rd, Mountain View, CA',
     "lat": 37.38333333333333, "lon": -122.08333333333333, "elev_m": 32, "coord_source": 'Supplied by the user at minute precision (about 1.5 km); not geocoded; the geocoder matched 365 E Middlefield Rd about 2.5 km away, so the location is unreconciled', "status": 'unreconciled'},
    {"symbol": 'MDB', "name": 'MongoDB', "ipo_date": '2017-10-19', "address": '229 W 43rd St, New York, NY 10036 (the former New York Times building)',
     "lat": 40.75, "lon": -73.98333333333333, "elev_m": 16,
     "coord_source": "Supplied and confirmed by the user at minute precision (40°45'N 73°59'W, about 1.5 km); not geocoded.",
     "status": 'minute-only'},
    {"symbol": 'HPE', "name": 'Hewlett Packard Enterprise', "ipo_date": '2015-10-19', "address": '3000 Hanover St, Palo Alto, CA 94304',
     "lat": 37.4, "lon": -122.13333333333334, "elev_m": 85,
     "coord_source": "Supplied and confirmed by the user at minute precision (37°24'N 122°08'W, about 1.5 km); not geocoded.",
     "status": 'minute-only'},
    {"symbol": 'WDAY', "name": 'Workday', "ipo_date": '2012-10-12', "address": '6230 Stoneridge Mall Rd, Pleasanton, CA 94588',
     "lat": 37.68333333333333, "lon": -121.91666666666667, "elev_m": 104,
     "coord_source": "Supplied and confirmed by the user at minute precision (37°41'N 121°55'W, about 1.5 km); not geocoded.",
     "status": 'minute-only'},
    {"symbol": 'KEYS', "name": 'Keysight Technologies', "ipo_date": '2014-10-20', "address": '1400 Fountaingrove Pkwy, Santa Rosa, CA 95403',
     "lat": 38.46666666666667, "lon": -122.7, "elev_m": 150,
     "coord_source": "Supplied by the user at minute precision (38°28'N 122°42'W); the user said no verification is needed; not geocoded.",
     "status": 'minute-only'},
    {"symbol": 'GE', "name": 'General Electric (GE Aerospace)', "ipo_date": '1892-06-23', "address": '1 River Rd, Schenectady, NY 12345 (Schenectady Works, GE headquarters at its 1892 debut)',
     "lat": 42 + 48.7 / 60, "lon": -(73 + 55.6 / 60), "elev_m": 68,
     "coord_source": "Supplied by the user at minute precision (42°48.7'N 73°55.6'W); the user gave the elevation as 67 to 70 m and 68 m is the middle of that range; not geocoded.",
     "status": 'minute-only'},
    {"symbol": 'IWM', "name": 'iShares Russell 2000 ETF', "ipo_date": '2000-05-22',
     "address": 'NYSE Arca, Chicago, IL (the debut venue named in the natal sheet you supplied)',
     "lat": 41 + 52 / 60 + 5 / 3600, "lon": -(87 + 39 / 60 + 54 / 3600), "elev_m": 181,
     "coord_source": "Supplied by the user as degrees, minutes and seconds (41°52'05\"N 87°39'54\"W), elevation 181 m (594 ft), from the natal sheet; not geocoded.",
     "status": 'address-user'},
]
for _r in SYMBOLS:
    _r.update({"first_trade_et": "09:30", "elev_status": "user-supplied, approximate",
               "ipo_status": "user-confirmed",
               "time_note": "9:30 a.m. ET is the default you set. Listings before 1985 opened later on the NYSE (to my knowledge 10:00 a.m.); "
                            "the real first print is not known to this tool."})
for _r in SYMBOLS:
    if _r["symbol"] == "WDAY":
        _r.update({"first_trade_et": "10:17", "ipo_status": "user-confirmed",
                   "time_note": "10:17 a.m. ET first-trade time supplied and confirmed by the user (the NYSE opening bell was at 9:30 a.m.)."})
    if _r["symbol"] == "HPE":
        _r.update({"first_trade_et": "09:30", "ipo_status": "user-confirmed",
                   "time_note": "HPE listed by spin-off. 2015-10-19 is the when-issued debut date and 9:30 a.m. ET the time, both supplied and confirmed by the user."})
    if _r["symbol"] == "KEYS":
        _r.update({"first_trade_et": "09:30", "ipo_status": "user-confirmed",
                   "time_note": "KEYS listed by spin-off from Agilent. 2014-10-20 is the when-issued debut date supplied by the user (regular-way trading began 2014-11-03). 9:30 a.m. ET first-trade time supplied and confirmed by the user."})
    if _r["symbol"] == "GE":
        _r.update({"first_trade_et": "10:00", "ipo_status": "user-confirmed",
                   "time_note": "10:00 a.m. ET is the time the NYSE floor opened in 1892 and the time of the first block, 50 shares at $108.00; date and time supplied and confirmed by the user."})
    if _r["symbol"] == "IWM":
        _r.update({"first_trade_et": "09:30", "ipo_status": "user-confirmed",
                   "time_note": "First trade 2000-05-22 per the natal sheet you supplied, which gives no time; 9:30 a.m. ET is the default, not a known first print."})
    if _r["symbol"] == "MDB":
        _r.update({"first_trade_et": "10:53", "ipo_status": "user-confirmed",
                   "time_note": "10:53 a.m. ET first-trade time supplied and confirmed by the user (the Nasdaq opening bell was at 9:30 a.m.)."})
BY_SYMBOL = {r["symbol"]: r for r in SYMBOLS}

# The pivot table supplied for MSFT, kept only to cross-check the computed pivots.
PASTED_PIVOTS = {
    "MSFT": {"Absolute Cycle Low": (137.35, "2020-03"), "Intermediate High": (349.67, "2021-11"),
             "Major Higher Low": (213.43, "2022-11"), "Breakout Pivot": (467.56, "2024-07"),
             "Absolute Cycle High": (553.72, None)},
}


def ipo_moment_utc(row: Dict[str, Any]) -> datetime:
    y, m, d = (int(x) for x in row["ipo_date"].split("-"))
    hh, mm = (int(x) for x in row.get("first_trade_et", "09:30").split(":"))
    return datetime(y, m, d, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def open_utc(day: str) -> datetime:
    y, m, d = (int(x) for x in day[:10].split("-"))
    return datetime(y, m, d, 9, 30, tzinfo=ET).astimezone(timezone.utc)


def table() -> List[Dict[str, Any]]:
    out = []
    for r in SYMBOLS:
        t = ipo_moment_utc(r)
        out.append({**r, "ipo_utc": t.strftime("%Y-%m-%d %H:%M UTC")})
    return out


# ── fast single-body longitudes (event study and windows) ──
_CLS = dict(ae.PLANETS)


def _lon(name: str, dt: datetime) -> float:
    d = ae._edate(dt)
    b = _CLS[name]()
    b.compute(d, epoch=d)
    return ae._ecl_lon_lat(b, d)[0]


def _sep(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def ipo_chart(symbol: str) -> Dict[str, Dict[str, Any]]:
    r = BY_SYMBOL[symbol]
    return ae.positions(ipo_moment_utc(r), r["lat"], r["lon"], r["elev_m"])


# ── pivots ──
def compute_pivots(bars: List[Dict[str, Any]], since: str = "2020-01-01") -> Dict[str, Any]:
    """Pivots from split-adjusted daily bars, by these fixed rules (intraday highs and lows):
    Absolute Cycle Low = lowest low since `since`; Absolute Cycle High = highest high after that low;
    Intermediate High / Major Higher Low = peak and trough of the largest peak-to-trough drop between the cycle low and
    cycle high (trough must stay above the cycle low); Breakout Pivot = peak of the largest drop between that trough and
    the cycle high."""
    rows = [b for b in bars if str(b.get("t", ""))[:10] >= since and b.get("h") and b.get("l")]
    if len(rows) < 60:
        return {"error": "Not enough daily bars for pivots."}
    hi = [float(b["h"]) for b in rows]
    lo = [float(b["l"]) for b in rows]
    day = [str(b["t"])[:10] for b in rows]
    il = min(range(len(rows)), key=lambda i: lo[i])
    ih = max(range(il, len(rows)), key=lambda i: hi[i])

    def biggest_drop(a: int, b: int):
        best = None
        peak = a
        for i in range(a + 1, b + 1):
            dd = (lo[i] - hi[peak]) / hi[peak]
            if best is None or dd < best[0]:
                best = (dd, peak, i)
            if hi[i] > hi[peak]:
                peak = i
        return best

    out = {"Absolute Cycle Low": {"price": lo[il], "date": day[il]}, "Absolute Cycle High": {"price": hi[ih], "date": day[ih]}}
    d1 = biggest_drop(il, ih)
    if d1 and lo[d1[2]] > lo[il]:
        out["Intermediate High"] = {"price": hi[d1[1]], "date": day[d1[1]]}
        out["Major Higher Low"] = {"price": lo[d1[2]], "date": day[d1[2]]}
        d2 = biggest_drop(d1[2], ih)
        if d2:
            out["Breakout Pivot"] = {"price": hi[d2[1]], "date": day[d2[1]]}
    order = ["Absolute Cycle Low", "Intermediate High", "Major Higher Low", "Breakout Pivot", "Absolute Cycle High"]
    return {"since": since, "pivots": [{"name": k, **out[k]} for k in order if k in out]}


def check_pivots(symbol: str, computed: Dict[str, Any]) -> List[Dict[str, Any]]:
    ref = PASTED_PIVOTS.get(symbol)
    if not ref:
        return []
    got = {p["name"]: p for p in computed.get("pivots", [])}
    rows = []
    for name, (price, ym) in ref.items():
        g = got.get(name)
        if not g:
            rows.append({"name": name, "pasted": price, "computed": None, "diff_pct": None, "date_match": None})
            continue
        rows.append({"name": name, "pasted": price, "computed": round(g["price"], 2), "computed_date": g["date"],
                     "diff_pct": round((g["price"] / price - 1) * 100, 2),
                     "date_match": None if ym is None else g["date"][:7] == ym})
    return rows


def fetch_bars(symbol: str, years: int = 12, timeframe: str = "1Day") -> List[Dict[str, Any]]:
    from backend import broker_market_data as bmd
    end = datetime.now(timezone.utc)
    return bmd.fetch_daily_bars([symbol], end - timedelta(days=int(365.25 * years) + 5), end, timeframe).get(symbol) or []


# ── first-year bars for the natal base ──
# Alpaca's history starts in 2016, so for most listings the first year after the IPO is not in it. The natal base then
# reads the first year from Yahoo Finance's chart history, whose highs and lows are split-adjusted like Alpaca's bars.
# History never changes, so each symbol is fetched once per process (a failure is retried after an hour).
_LISTING_CACHE: Dict[str, Dict[str, Any]] = {}
_LISTING_RETRY_S = 3600


def _yahoo_symbol(symbol: str) -> str:
    return symbol.replace(".", "-")


def fetch_listing_year_bars(symbol: str, ipo_date: str) -> Dict[str, Any]:
    """Daily bars from just before the listing date to about 13 months after it, from Yahoo Finance.
    Returns {"bars": [...], "first": first bar date or None, "error": text or None}."""
    hit = _LISTING_CACHE.get(symbol)
    if hit and (hit["bars"] or time.time() - hit["at"] < _LISTING_RETRY_S):
        return hit
    out: Dict[str, Any] = {"bars": [], "first": None, "error": None, "at": time.time()}
    try:
        import requests
        d0 = datetime.combine(date.fromisoformat(ipo_date), datetime.min.time(), tzinfo=timezone.utc)
        p1 = int((d0 - timedelta(days=5)).timestamp())
        p2 = int((d0 + timedelta(days=400)).timestamp())
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{_yahoo_symbol(symbol)}",
                         params={"period1": p1, "period2": p2, "interval": "1d", "events": "split"},
                         headers={"User-Agent": "Mozilla/5.0 SigmalyticAstro/1.0"}, timeout=10)
        if not r.ok:
            raise ValueError(f"HTTP {r.status_code}")
        res = ((r.json() or {}).get("chart") or {}).get("result") or []
        if not res:
            raise ValueError("no data")
        ts = res[0].get("timestamp") or []
        q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
        bars = []
        for i, t in enumerate(ts):
            h, l = (q.get("high") or [None] * len(ts))[i], (q.get("low") or [None] * len(ts))[i]
            if h is None or l is None:
                continue
            day = datetime.fromtimestamp(t, timezone.utc).astimezone(ET).date().isoformat()
            bars.append({"t": day, "o": (q.get("open") or [None] * len(ts))[i], "h": float(h), "l": float(l),
                         "c": (q.get("close") or [None] * len(ts))[i], "v": (q.get("volume") or [None] * len(ts))[i]})
        out["bars"] = bars
        out["first"] = bars[0]["t"] if bars else None
        if not bars:
            out["error"] = "no bars in the listing year"
    except Exception as e:
        out["error"] = str(e)[:160]
    _LISTING_CACHE[symbol] = out
    return out


def natal_base_for(symbol: str, ipo_date: str, before: List[Dict[str, Any]], day: str) -> Dict[str, Any]:
    """Natal base from the Alpaca bars when they reach the listing date, otherwise from Yahoo's first-year bars."""
    alpaca_first = str(before[0]["t"])[:10] if before else None
    base = gx.natal_base(ipo_date, before)
    if base.get("history_starts_at_listing"):
        base.update(source="Alpaca", history_from=alpaca_first)
        return base
    ly = fetch_listing_year_bars(symbol, ipo_date)
    yb = [b for b in ly["bars"] if b["t"] < day]
    if yb:
        alt = gx.natal_base(ipo_date, yb)
        if alt.get("history_starts_at_listing"):
            alt.update(source="Yahoo Finance (split-adjusted)", history_from=ly["first"])
            return alt
    base.update(source=None, alpaca_from=alpaca_first, yahoo_from=ly.get("first"), yahoo_error=ly.get("error"))
    return base


def natal_base_unavailable_text(nbase: Dict[str, Any], ipo_date: str) -> str:
    y = (f"Yahoo Finance's history starts {nbase['yahoo_from']}" if nbase.get("yahoo_from")
         else f"Yahoo Finance could not be reached ({nbase.get('yahoo_error') or 'no data'})")
    a = f"Alpaca's starts {nbase['alpaca_from']}" if nbase.get("alpaca_from") else "Alpaca has no history"
    return (f"Not available: the first year after the listing on {ipo_date} is not in the price history "
            f"({a}; {y}), so the first-year windows cannot be read.")


# ── event study ──
HORIZONS = (1, 5, 10, 20)


def _event_days(bars: List[Dict[str, Any]], event: Dict[str, Any], symbol: str) -> List[int]:
    kind = event.get("kind")
    opens = [open_utc(str(b["t"])) for b in bars]
    idx: List[int] = []
    if kind == "moon_phase":
        want = event.get("phase", "new")
        ph = [ae.moon_phase(t) for t in opens]
        for i in range(1, len(ph)):
            if want == "new" and ph[i - 1] > 0.8 and ph[i] < 0.2:
                idx.append(i)
            if want == "full" and ph[i - 1] < 0.5 <= ph[i]:
                idx.append(i)
    elif kind == "station":
        body, to = event["body"], event.get("to", "retrograde")
        lon = [_lon(body, t) for t in opens]
        prev = [_lon(body, t - timedelta(hours=24)) for t in opens]
        rx = [((lon[i] - prev[i] + 180) % 360 - 180) < 0 for i in range(len(opens))]
        for i in range(1, len(rx)):
            if rx[i] != rx[i - 1] and rx[i] == (to == "retrograde"):
                idx.append(i)
    elif kind == "ipo_aspect":
        body, natal, asp = event["body"], event["natal"], event.get("aspect", "conjunction")
        orb = float(event.get("orb", 1.0))
        nat = ipo_chart(symbol)[natal]["lon"]
        ang = ae.ASPECTS[asp]
        inside = [abs(_sep(_lon(body, t), nat) - ang) <= orb for t in opens]
        for i in range(1, len(inside)):
            if inside[i] and not inside[i - 1]:
                idx.append(i)
    elif kind == "natal_matrix":
        ipo = BY_SYMBOL[symbol]["ipo_date"]
        key = "repeating" if event.get("mode") == "repeating" else "once"
        for i, b in enumerate(bars):
            if any(m[key] for m in gx.natal_matrix(ipo, str(b["t"])[:10])):
                idx.append(i)
    elif kind == "natal_cycle":
        # PDF p. 24: turning points every N days / weeks / months from the listing date; N = natal vibration, or the 49 Jubilee.
        ipo = BY_SYMBOL[symbol]["ipo_date"]
        n = gx.natal_vibration(ipo)["vibration"] if event.get("n", "natal") == "natal" else int(event["n"])
        unit = event.get("unit", "days")
        d0 = date.fromisoformat(ipo)
        days = [str(b["t"])[:10] for b in bars]
        seen = set()
        k = 1
        while True:
            dt = gx._add_months(d0, k * n) if unit == "months" else d0 + timedelta(days=k * n * (7 if unit == "weeks" else 1))
            if dt.isoformat() > days[-1]:
                break
            if dt.isoformat() >= days[0]:
                j = next((i for i, x in enumerate(days) if x >= dt.isoformat()), None)
                if j is not None and j not in seen:
                    seen.add(j)
                    idx.append(j)
            k += 1
    else:
        raise ValueError("Unknown event kind.")
    return idx


def backtest(bars: List[Dict[str, Any]], event: Dict[str, Any], symbol: str, draws: int = 2000, seed: int = 7) -> Dict[str, Any]:
    """Event study. Entry = open of the event day (9:30 a.m. ET, after the event is known); exit = close H-1 trading days
    later (H=1 is the same day). Compared with every trading day, and with a seeded random-day permutation test."""
    bars = [b for b in bars if b.get("o") and b.get("c")]
    if len(bars) < 250:
        return {"error": "Not enough daily bars for a backtest."}
    ev = _event_days(bars, event, symbol)
    o = [float(b["o"]) for b in bars]
    c = [float(b["c"]) for b in bars]
    out = []
    for H in HORIZONS:
        valid = [i for i in range(len(bars)) if i + H - 1 < len(bars)]
        ret = {i: (c[i + H - 1] / o[i] - 1) * 100 for i in valid}
        hits = [ret[i] for i in ev if i in ret]
        if not hits:
            out.append({"horizon": H, "n": 0})
            continue
        base = sum(ret.values()) / len(ret)
        mean = sum(hits) / len(hits)
        rng = random.Random(seed)
        pop = list(ret.values())
        extreme = sum(1 for _ in range(draws) if abs(sum(rng.sample(pop, len(hits))) / len(hits) - base) >= abs(mean - base))
        out.append({"horizon": H, "n": len(hits), "mean_pct": round(mean, 3), "hit_rate_pct": round(100 * sum(1 for x in hits if x > 0) / len(hits), 1),
                    "baseline_mean_pct": round(base, 3), "baseline_hit_rate_pct": round(100 * sum(1 for x in pop if x > 0) / len(pop), 1),
                    "p_value": round((extreme + 1) / (draws + 1), 3)})
    return {"event": event, "events_found": len(ev), "first_bar": str(bars[0]["t"])[:10], "last_bar": str(bars[-1]["t"])[:10],
            "results": out,
            "caveat": "Small samples and many possible events make chance results likely; a low p-value on one of many tests is not evidence."}


# ── windows and hourly view ──
def transit_windows(symbol: str, start: datetime, hours: int, orb: float = 1.0) -> List[Dict[str, Any]]:
    """Spans where a transiting planet is within `orb` degrees of an exact aspect to a planet in the IPO chart."""
    nat = ipo_chart(symbol)
    natal_names = [n for n, _ in ae.PLANETS]
    t0 = ae._utc(start).replace(minute=0, second=0, microsecond=0)
    state: Dict[Any, Dict[str, Any]] = {}
    done: List[Dict[str, Any]] = []
    for h in range(hours + 1):
        t = t0 + timedelta(hours=h)
        seen = set()
        for tb, _ in ae.PLANETS:
            lon = _lon(tb, t)
            for nb in natal_names:
                s = _sep(lon, nat[nb]["lon"])
                for asp, ang in ae.ASPECTS.items():
                    o = abs(s - ang)
                    if o <= orb:
                        k = (tb, asp, nb)
                        seen.add(k)
                        cur = state.setdefault(k, {"transit": tb, "aspect": asp, "natal": nb, "from": t, "tightest": o, "tightest_at": t})
                        cur["to"] = t
                        if o < cur["tightest"]:
                            cur["tightest"], cur["tightest_at"] = o, t
        for k in list(state):
            if k not in seen:
                done.append(state.pop(k))
    done.extend(state.values())
    f = lambda t: t.astimezone(ET).strftime("%a %b %d %I:%M %p ET").replace(" 0", " ")
    return [{"transit": w["transit"], "aspect": w["aspect"], "natal": w["natal"], "from": f(w["from"]), "to": f(w["to"]),
             "tightest_orb": round(w["tightest"], 2), "tightest_at": f(w["tightest_at"])}
            for w in sorted(done, key=lambda x: x["from"])]


def hourly_table(symbol: str, start: datetime, hours: int) -> List[Dict[str, Any]]:
    r = BY_SYMBOL[symbol]
    rows = ae.hourly(start, hours, r["lat"], r["lon"], r["elev_m"], bodies=[n for n, _ in ae.PLANETS])
    out = []
    for row in rows:
        t = datetime.fromisoformat(row["time"])
        out.append({"time_et": t.astimezone(ET).strftime("%a %b %d %I:%M %p"), "time_utc": t.strftime("%Y-%m-%d %H:%M"),
                    "moon_phase": row["moon_phase"],
                    "bodies": {k: v["position"] + (" R" if v["retrograde"] else "") for k, v in row["bodies"].items()}})
    return out


# ── Gann tools (from the attached material) ──
GANN_DAY_NUMBERS = (30, 45, 60, 90, 120, 135, 144, 180, 225, 360)
GANN_WEEK_NUMBERS = (13, 26, 39, 52)
OUTER = ("Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")
COE_BODIES = OUTER + ("Sun", "Mercury", "Venus")
LINE_BODIES = [n for n, _ in ae.PLANETS] + ["Moon's Node"]
FAMILY_LABEL = {"transit": "Planet line", "natal": "Natal planet line", "mean": "Mean of Five / Cycle of Eight",
                "sq9": "Square of 9", "pivot": "Pivot", "sq144": "Square of 144", "price_aspect": "Price-wheel aspect"}
SESSION_BLOCKS = [(9, 30), (10, 30), (11, 30), (12, 30), (13, 30), (14, 30), (15, 30)]
PHASE = {(9, 30): "Opening drive; false-move risk", (10, 30): "True direction usually shows", (11, 30): "True direction usually shows (to 12:00)",
         (12, 30): "Midday", (13, 30): "Secondary move; trap risk", (14, 30): "Between rule windows",
         (15, 30): "Expansion or unwind (from 3:00 p.m.)"}


def price_unit(price: float) -> float:
    """Price per degree for planetary lines (owner-supplied scaling table): up to $5 = 0.01 (price x 100), over $5 to $500 = 1,
    over $500 to $3,000 = 10 (price / 10), over $3,000 = 100 (price / 100). The table's tiers share their edge values; the
    lower tier owns $5, $500 and $3,000."""
    return 0.01 if price <= 5 else (1.0 if price <= 500 else (10.0 if price <= 3000 else 100.0))


def planet_lines(lons: Dict[str, float], ref: float, unit: float, band: float, family: str, tag: str = "") -> List[Dict[str, Any]]:
    """Planetary longitude to price: (longitude + 360 k) x unit, kept when within `band` (fraction) of the reference price."""
    out = []
    for name, lon in lons.items():
        k0 = round((ref / unit - lon) / 360.0)
        for k in (k0 - 1, k0, k0 + 1):
            price = (lon + 360.0 * k) * unit
            if price > 0 and abs(price / ref - 1) <= band:
                out.append({"price": price, "family": family, "label": f"{tag}{name} {lon:.2f} deg" + (f" (+{360 * k} deg)" if k else "")})
    return out


OCTAGON = tuple(range(0, 360, 45))


def octagon_levels(lons: Dict[str, float], ref: float, unit: float, band: float, source: str) -> List[Dict[str, Any]]:
    """Mean of Five and Cycle of Eight at every 45-degree octagon offset (and every 360-degree cycle) that lands within `band` of the price."""
    out = []
    for body in ("Mean of Five", "Cycle of Eight"):
        lon = lons[body]
        for off in OCTAGON:
            k0 = round((ref / unit - lon - off) / 360.0)
            for k in range(k0 - 1, k0 + 2):
                price = (lon + off + 360.0 * k) * unit
                if price > 0 and abs(price / ref - 1) <= band:
                    out.append({"price": price, "body": body, "source": source, "offset": off, "cycle": k,
                                "label": f"{source} {body} {lon:.2f} deg + {off} deg" + (f" (+{360 * k} deg)" if k else "")})
    return out


def mean_bands(levels: List[Dict[str, Any]], others: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Bands between a Mean of Five level and the nearest Cycle of Eight level from the same source (and the reverse).
    The band's width is the measure of how tight the zone is; no tolerance is applied. `others` are the levels from the
    other methods; those inside a band are listed with it."""
    seen = {}
    for src in sorted({x["source"] for x in levels}):
        m = [x for x in levels if x["source"] == src and x["body"] == "Mean of Five"]
        c = [x for x in levels if x["source"] == src and x["body"] == "Cycle of Eight"]
        pairs = [(a, min(c, key=lambda y: abs(y["price"] - a["price"]))) for a in m if c] + \
                [(min(m, key=lambda y: abs(y["price"] - b["price"])), b) for b in c if m]
        for a, b in pairs:
            lo, hi = sorted((a["price"], b["price"]))
            key = (src, a["offset"], a["cycle"], b["offset"], b["cycle"])
            if key in seen:
                continue
            inside = [f"{o['label']} ${o['price']:.2f}" for o in others if lo <= o["price"] <= hi]
            seen[key] = {"key": list(key), "source": src, "low": round(lo, 2), "high": round(hi, 2), "width_pct": round((hi / lo - 1) * 100, 2),
                         "mean_of_five": f"{a['label']} ${a['price']:.2f}", "cycle_of_eight": f"{b['label']} ${b['price']:.2f}",
                         "inside": inside}
    return sorted(seen.values(), key=lambda z: z["width_pct"])


def mean_lons(pos: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
    """Mean of Five (Jupiter..Pluto) and Cycle of Eight (adds Sun, Mercury, Venus): plain averages of the longitudes."""
    return {"Mean of Five": sum(pos[b]["lon"] for b in OUTER) / 5.0, "Cycle of Eight": sum(pos[b]["lon"] for b in COE_BODIES) / 8.0}


def sq9_levels(price: float, label: str, steps: int = 8) -> List[Dict[str, Any]]:
    """(sqrt(price) +/- n x 0.25)^2; each 0.25 of the root is 45 degrees, 2.0 is a full 360-degree turn."""
    root = math.sqrt(price)
    out = []
    for n in range(1, steps + 1):
        for sign, word in ((1, "up"), (-1, "down")):
            r = root + sign * 0.25 * n
            if r > 0:
                out.append({"price": r * r, "family": "sq9", "label": f"{label} {word} {45 * n} deg"})
    return out


def time_counts(pivot_date: str, day: str) -> Dict[str, Any]:
    d = (date.fromisoformat(day) - date.fromisoformat(pivot_date[:10])).days
    nd = min(GANN_DAY_NUMBERS, key=lambda g: abs(g - d))
    nw = min(GANN_WEEK_NUMBERS, key=lambda g: abs(g - d / 7.0))
    return {"days": d, "weeks": round(d / 7.0, 2), "nearest_day_number": nd, "day_diff": d - nd,
            "nearest_week_number": nw, "week_diff": round(d / 7.0 - nw, 2),
            "flag": abs(d - nd) <= 3 or abs(d / 7.0 - nw) <= 0.5}


def confluence(levels: List[Dict[str, Any]], tol_pct: float = 0.2) -> List[Dict[str, Any]]:
    """Group levels within tol_pct of each other; keep groups that mix at least two families."""
    pts = sorted(levels, key=lambda x: x["price"])
    groups: List[List[Dict[str, Any]]] = []
    for p in pts:
        if groups and p["price"] <= groups[-1][-1]["price"] * (1 + tol_pct / 100.0):
            groups[-1].append(p)
        else:
            groups.append([p])
    out = []
    for g in groups:
        fams = {x["family"] for x in g}
        if len(fams) >= 2:
            out.append({"price": round(sum(x["price"] for x in g) / len(g), 2), "low": round(g[0]["price"], 2), "high": round(g[-1]["price"], 2),
                        "score": len(fams) * 10 + len(g), "families": sorted(FAMILY_LABEL[f] for f in fams),
                        "members": [f"{x['label']} ${x['price']:.2f}" for x in g]})
    return out


def closest_cross_family_gap(levels: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The two nearest levels that come from different methods, so an empty confluence list can say how close it was."""
    pts = sorted(levels, key=lambda x: x["price"])
    best = None
    for i, x in enumerate(pts):
        for y in pts[i + 1:]:
            gap = (y["price"] / x["price"] - 1) * 100.0
            if best is not None and gap >= best["gap_pct"]:
                break
            if x["family"] != y["family"]:
                best = {"gap_pct": round(gap, 3), "a": f"{x['label']} ${x['price']:.2f}", "b": f"{y['label']} ${y['price']:.2f}"}
                break
    return best


def weekly_bars(bars: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    wk: Dict[Any, Dict[str, Any]] = {}
    for b in bars:
        d = date.fromisoformat(str(b["t"])[:10])
        key = d.isocalendar()[:2]
        w = wk.get(key)
        if not w:
            wk[key] = {"t": str(b["t"])[:10], "o": float(b["o"]), "h": float(b["h"]), "l": float(b["l"]), "c": float(b["c"])}
        else:
            w["h"], w["l"], w["c"] = max(w["h"], float(b["h"])), min(w["l"], float(b["l"])), float(b["c"])
    return list(wk.values())


def _signed(a: float, b: float, ang: float) -> float:
    return ((a - b - ang + 180) % 360) - 180


def exact_events(natal: Dict[str, Dict[str, Any]], t0: datetime, t1: datetime, step_min: int = 5) -> List[Dict[str, Any]]:
    """Exact planet-to-planet and transit-to-IPO-chart aspects between t0 and t1 (5-minute steps, linear interpolation)."""
    names = [n for n, _ in ae.PLANETS]
    n_steps = int((t1 - t0).total_seconds() // 60 // step_min)
    times = [t0 + timedelta(minutes=step_min * i) for i in range(n_steps + 1)]
    lons = [{n: _lon(n, t) for n in names} for t in times]
    ev: List[Dict[str, Any]] = []

    def scan(fa, fb, a, b, kind):
        for asp, ang in ae.ASPECTS.items():
            for sgn in ({1} if ang in (0, 180) else {1, -1}):
                d = [_signed(fa(i), fb(i), sgn * ang) for i in range(len(times))]
                for i in range(len(d) - 1):
                    if d[i] == d[i + 1] or d[i] * d[i + 1] > 0 or abs(d[i] - d[i + 1]) > 30:
                        continue
                    frac = d[i] / (d[i] - d[i + 1])
                    ev.append({"time": times[i] + timedelta(minutes=step_min * frac), "kind": kind, "a": a, "b": b, "aspect": asp})

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            scan(lambda k, a=a: lons[k][a], lambda k, b=b: lons[k][b], a, b, "planets")
        for b in names:
            nl = natal[b]["lon"]
            scan(lambda k, a=a: lons[k][a], lambda k, nl=nl: nl, a, b, "natal")
    return sorted(ev, key=lambda e: e["time"])


def day_events(day: str) -> List[Dict[str, Any]]:
    """Sign ingresses, stations and (via exact_events) the lunar phases for the whole ET calendar day."""
    y, m, d = (int(x) for x in day.split("-"))
    t0 = datetime(y, m, d, 0, 0, tzinfo=ET).astimezone(timezone.utc)
    out = []
    for name, _ in ae.PLANETS:
        lons = [_lon(name, t0 + timedelta(hours=h)) for h in range(0, 25)]
        for h in range(24):
            if int(lons[h] // 30) != int(lons[h + 1] // 30) and abs(lons[h] - lons[h + 1]) < 20:
                out.append(f"{name} enters {ae.SIGNS[int(lons[h + 1] // 30)]} around {(t0 + timedelta(hours=h)).astimezone(ET).strftime('%I:%M %p ET').lstrip('0')}")
        sp = [((lons[h + 1] - lons[h] + 180) % 360 - 180) for h in range(24)]
        for h in range(23):
            if name not in ("Sun", "Moon") and sp[h] * sp[h + 1] < 0:
                out.append(f"{name} stations {'retrograde' if sp[h + 1] < 0 else 'direct'} around {(t0 + timedelta(hours=h + 1)).astimezone(ET).strftime('%I:%M %p ET').lstrip('0')}")
    return out


def _fmt_et(t: datetime) -> str:
    return t.astimezone(ET).strftime("%I:%M %p ET").lstrip("0")


def fan_side_text(a: dict, gf: dict) -> str:
    """One starting point's rays that apply today (the 1x1 and the rays on the price's side of it)."""
    if a.get("side") is None:
        return ""
    mine = sorted([x for x in gf.get("lines", []) if x["chart"] == a["chart"] and x.get("anchor") == a["label"] + " " + a["date"] and x.get("shown")],
                  key=lambda y: y["price"])
    return f" | price is {a['price_vs']} its 1x1: " + "; ".join(f"{x['angle']} ${x['price']:.2f}" for x in mine)

def report(symbol: str, day: str, pivots_since: str = "2020-01-01", unit: Optional[float] = None, band: float = 0.12,
           bars: Optional[List[Dict[str, Any]]] = None, with_levels: bool = False) -> Dict[str, Any]:
    """Ephemeris report + pivots + Gann levels + hourly tactical plan for one symbol and one date (all admin research)."""
    if symbol not in BY_SYMBOL:
        raise ValueError("Symbol is not in the Astro Research table.")
    d0 = date.fromisoformat(day)
    row = BY_SYMBOL[symbol]
    lat, lon_, elev = row["lat"], row["lon"], row["elev_m"]
    bars = bars if bars is not None else fetch_bars(symbol)
    before = [b for b in bars if str(b["t"])[:10] < day]
    same = [b for b in bars if str(b["t"])[:10] == day]
    if len(before) < 120:
        raise ValueError("Not enough Alpaca daily history before that date.")
    ref = float(before[-1]["c"])
    unit = float(unit) if unit else price_unit(ref)
    notes: List[str] = []
    if d0.weekday() >= 5:
        notes.append("That date is a weekend; hours are shown for reference but the market is closed.")

    dp = compute_pivots(before, pivots_since)
    wp = compute_pivots(weekly_bars(before), pivots_since)
    check = check_pivots(symbol, dp)
    piv_rows = []
    for tag, pv in (("Daily", dp), ("Weekly", wp)):
        for p in pv.get("pivots", []):
            piv_rows.append({"frame": tag, **p, "counts": time_counts(p["date"], day)})
    uniq: List[Dict[str, Any]] = []
    for p in piv_rows:
        if not any(abs(p["price"] / q["price"] - 1) < 0.005 for q in uniq):
            uniq.append(p)

    natal = ipo_chart(symbol)
    open_t = open_utc(day)
    t_end = datetime(d0.year, d0.month, d0.day, 16, 0, tzinfo=ET).astimezone(timezone.utc)
    events = exact_events(natal, open_t, t_end)
    # keep the report readable: Moon aspects, hard aspects between planets, and hard aspects to the IPO chart
    keep = [e for e in events if e["kind"] == "natal" and e["aspect"] in ("conjunction", "square", "opposition")
            or e["kind"] == "planets" and ("Moon" in (e["a"], e["b"]) or e["aspect"] in ("conjunction", "square", "opposition"))]
    static = [dict(l) for p in uniq for l in sq9_levels(p["price"], f"{p['name']} ${p['price']:.2f}")]
    static += [{"price": p["price"], "family": "pivot", "label": p["name"]} for p in uniq]
    static = [l for l in static if abs(l["price"] / ref - 1) <= band]
    natal_lons = {n: natal[n]["lon"] for n in LINE_BODIES}
    nm = mean_lons(natal)
    static += planet_lines(natal_lons, ref, unit, band, "natal", "Natal ") + planet_lines(nm, ref, unit, band, "mean", "Natal ")

    anchors = gx.sq144_anchors(before, uniq)
    hi_a = next((a["price"] for a in anchors if a["label"].startswith("Highest")), None)
    lo_a = next((a["price"] for a in anchors if a["label"].startswith("Lowest")), None)
    sq = gx.sq144(anchors, day, ref, unit, band, high_price=hi_a, low_price=lo_a)
    static += [{"price": x["price"], "family": "sq144", "label": x["label"]} for x in sq["levels"]]
    fan = gx.gann_fan(before, day, unit, ref)
    from backend import astro_time_cycles as tc
    cycles = tc.time_cycles(fan, datetime.strptime(day, "%Y-%m-%d").date(), unit,
                            lambda an: gx.bars_elapsed(an, day, len(before)))
    nv = gx.natal_vibration(row["ipo_date"])
    num_levels = gx.numerology_levels(ref, unit, band, nv["vibration"])
    numerology = {"natal": nv, "day_vibration": gx.day_vibration(day), "levels": num_levels,
                  "cycles": gx.natal_cycle_dates(row["ipo_date"], nv["vibration"], day)}
    numerology["day_matches_natal"] = numerology["day_vibration"] == nv["vibration"]
    def exact_fn(body, target, hours=96):
        """Nearest time within +/-96 hours (2-hour steps) when `body` is at longitude `target` (degrees)."""
        if body not in _CLS:
            return None
        prev, best = None, None
        for h in range(-hours, hours + 1, 2):
            t = open_t + timedelta(hours=h)
            e = (_lon(body, t) - target + 180) % 360 - 180
            if prev is not None and prev[1] * e <= 0 and abs(prev[1]) < 90 and abs(e) < 90 and prev[1] != e:
                tc = prev[0] + (t - prev[0]) * (abs(prev[1]) / (abs(prev[1]) + abs(e)))
                if best is None or abs((tc - open_t).total_seconds()) < abs((best - open_t).total_seconds()):
                    best = tc
            prev = (t, e)
        return best.astimezone(ET) if best else None

    nb = gx.natal_breakout(row["ipo_date"], day, before, ref, band)
    nbase = natal_base_for(symbol, row["ipo_date"], before, day)
    nbase["levels"] = gx.natal_base_levels(nbase, ref, band)
    nbase["ipo_date"] = row["ipo_date"]
    static_nb = [{"price": x["price"], "family": "natal_breakout", "label": x["label"]} for x in nb["levels"]]
    cosmo = gx.cosmogram(ae.positions(open_t, lat, lon_, elev), natal, ae.ASPECTS, ref=ref, unit=unit, band=band,
                         exact_fn=None if with_levels else exact_fn, day=day)

    natal_oct = octagon_levels(nm, ref, unit, band, "Natal")
    blocks = []
    bands_all: List[Dict[str, Any]] = []
    zones_all: List[Dict[str, Any]] = []
    diag_gap: Optional[Dict[str, Any]] = None
    diag_levels = 0
    raw_levels: Dict[str, List[float]] = {}
    master_levels: List[List[Dict[str, Any]]] = []
    for hh, mm in SESSION_BLOCKS:
        t = datetime(d0.year, d0.month, d0.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)
        t_next = t + timedelta(minutes=60 if (hh, mm) != (15, 30) else 30)
        pos = ae.positions(t, lat, lon_, elev)
        dyn = planet_lines({n: pos[n]["lon"] for n in LINE_BODIES}, ref, unit, band, "transit", "Transit ")
        dyn += planet_lines(mean_lons(pos), ref, unit, band, "mean", "Transit ")
        zones = confluence(static + dyn)
        lv_all = static + dyn
        master_levels.append(lv_all)
        if with_levels and (hh, mm) == (9, 30):
            for x in lv_all:
                raw_levels.setdefault(x["family"], []).append(round(x["price"], 4))
        near_up = sorted([x for x in lv_all if x["price"] > ref], key=lambda x: x["price"])[:2]
        near_dn = sorted([x for x in lv_all if x["price"] <= ref], key=lambda x: -x["price"])[:2]
        others = [x for x in lv_all if x["family"] != "mean"]
        bands = mean_bands(natal_oct + octagon_levels(mean_lons(pos), ref, unit, band, "Transit"), others)
        bands.sort(key=lambda z: (0 if z["low"] <= ref <= z["high"] else 1, abs((z["low"] + z["high"]) / 2 - ref)))
        bands_all.extend(bands)
        gap = closest_cross_family_gap(lv_all)
        if gap and (diag_gap is None or gap["gap_pct"] < diag_gap["gap_pct"]):
            diag_gap = gap
        diag_levels = max(diag_levels, len(lv_all))
        above = sorted([z for z in zones if z["price"] > ref], key=lambda z: z["price"])[:2]
        below = sorted([z for z in zones if z["price"] <= ref], key=lambda z: -z["price"])[:2]
        zones_all.extend(zones)
        evs = [e for e in keep if t <= e["time"] < t_next]
        marks = []
        if t <= datetime(d0.year, d0.month, d0.day, 12, 0, tzinfo=ET).astimezone(timezone.utc) < t_next:
            marks.append("Wheel of 24: 12:00 ET = 180 degrees")
        if t <= datetime(d0.year, d0.month, d0.day, 15, 0, tzinfo=ET).astimezone(timezone.utc) < t_next:
            marks.append("Wheel of 24: 3:00 p.m. ET = 225 degrees")
        if (hh, mm) == (12, 30):
            marks.append("Octagon: 3 hours (45 degrees) after the open")
        if (hh, mm) == (15, 30):
            marks.append("Octagon: 6 hours (90 degrees) after the open")
        hard = [e for e in evs if e["aspect"] in ("conjunction", "square", "opposition")]
        label = lambda e: (f"{e['a']} {e['aspect']} {e['b']}" if e["kind"] == "planets" else f"{e['a']} {e['aspect']} IPO-chart {e['b']}") + f" at {_fmt_et(e['time'])}"
        blocks.append({"time_et": f"{t.astimezone(ET).strftime('%I:%M %p').lstrip('0')} - {_fmt_et(t_next)}", "time_utc": t.strftime("%H:%M"),
                       "phase": PHASE[(hh, mm)], "moon": pos["Moon"]["position"], "sun": pos["Sun"]["position"],
                       "events": [label(e) for e in evs], "marks": marks, "attention": "High" if hard or marks else "Normal",
                       "above": above, "below": below,
                       "mean_bands": bands[:3],
                       "near_above": [{"price": round(x["price"], 2), "label": x["label"]} for x in near_up],
                       "near_below": [{"price": round(x["price"], 2), "label": x["label"]} for x in near_dn]})
    pa = [{"price": x["price"], "family": "price_aspect", "label": x["label"]} for x in cosmo["price_wheel"]["levels"]] if cosmo.get("price_wheel") else []
    master_all: List[Dict[str, Any]] = []
    for lv in master_levels:
        master_all.extend(gx.master_confluence(lv + pa))
    master: List[Dict[str, Any]] = []
    for z in sorted({(z["price"], z["score"]): z for z in master_all}.values(), key=lambda z: (-z["score"], z["price"])):
        if not any(abs(z["price"] / k["price"] - 1) * 100 <= gx.MASTER_TOL_PCT for k in master):   # overlapping clusters: keep the best
            master.append(z)
    master = master[:12]
    top = sorted({(z["price"], z["score"]): z for z in zones_all}.values(), key=lambda z: -z["score"])[:12]
    for z in top:
        k = int(round(z["price"] / unit))
        z["numerology"] = [w for w in gx.numerology_levels(z["price"], unit, 0.0005, nv["vibration"]) if w["number"] == k]
        z["numerology"] = z["numerology"][0]["why"] if z["numerology"] else []
    top_bands = sorted({tuple(z["key"]): z for z in bands_all}.values(), key=lambda z: z["width_pct"])[:8]
    result = {"row": {**row, "ipo_utc": ipo_moment_utc(row).strftime("%Y-%m-%d %H:%M UTC")}, "day": day, "ref_price": round(ref, 2),
              "ref_date": str(before[-1]["t"])[:10], "unit": unit, "band_pct": band * 100, "notes": notes,
              "actual": ({"open": same[0]["o"], "high": same[0]["h"], "low": same[0]["l"], "close": same[0]["c"]} if same else None),
              "open_chart": {k: {"position": v["position"] + (" R" if v["retrograde"] else ""), "lon": round(v["lon"], 2)}
                             for k, v in ae.positions(open_t, lat, lon_, elev).items()},
              "ipo_chart": {k: v["position"] + (" R" if v["retrograde"] else "") for k, v in natal.items()},
              "moon_phase_open": round(ae.moon_phase(open_t), 3), "day_events": day_events(day),
              "exact_events": [{"time": _fmt_et(e["time"]), "text": (f"{e['a']} {e['aspect']} {e['b']}" if e["kind"] == "planets" else f"{e['a']} {e['aspect']} IPO-chart {e['b']}")}
                               for e in keep],
              "windows": transit_windows(symbol, open_t, 7),
              "pivots_daily": dp, "pivots_weekly": wp, "pivot_rows": piv_rows, "pivot_check": check,
              "natal_mean": {k: round(v, 2) for k, v in nm.items()}, "top_zones": top, "top_bands": top_bands, "blocks": blocks,
              "confluence_diag": {"tolerance_pct": 0.2, "levels_found": diag_levels, "closest_pair": diag_gap},
              "square_of_144": sq["boxes"], "numerology": numerology, "cosmogram": cosmo, "master_zones": master, "natal_breakout": nb, "natal_base": nbase, "gann_fan": fan, "time_cycles": cycles,
              "hourly": hourly_table(symbol, open_t, 7)}
    if with_levels:
        raw_levels["numerology"] = [round(x["price"], 4) for x in num_levels]
        raw_levels["price_aspect"] = [round(x["price"], 4) for x in cosmo["price_wheel"]["levels"]]
        raw_levels["natal_breakout"] = [round(x["price"], 4) for x in nb["levels"]]
        raw_levels["natal_base"] = [round(x["price"], 4) for x in nbase["levels"]]
        raw_levels["fan"] = [round(x["price"], 4) for x in fan["lines"]]
        result["raw_levels"] = raw_levels
    result["draft"] = report_text(result)
    return result


def no_confluence_note(r: Dict[str, Any]) -> str:
    """Why the confluence list is empty, in plain words."""
    d = r.get("confluence_diag") or {}
    cp = d.get("closest_pair")
    base = f"No confluence found: no two different methods landed within {d.get('tolerance_pct', 0.2)}% of each other ({d.get('levels_found', 0)} levels were in range)."
    if cp:
        base += f" The closest pair was {cp['gap_pct']}% apart ({cp['a']} and {cp['b']})."
    return base + " The nearest single-method levels are listed in the hourly plan; they are not confluence."


def gann_extra_text(r: Dict[str, Any]) -> List[str]:
    """Sections 3c to 3f: Square of 144, numerology, natal cycle dates and the cosmogram table."""
    L = ["3c. SQUARE OF 144 (PDF pp. 42-44; anchors per the owner's rule; no tolerance applied, distances are shown)"]
    for b in r.get("square_of_144", []):
        if b["kind"] == "center":
            L.append(f"   {b['label']} ${b['price']:.2f} (price-only box): " + ("; ".join(f"${x['price']:.2f}" for x in b["levels"]) or "no division within range"))
            continue
        tm = "; ".join(f"{t['unit']}: {t['elapsed']} elapsed, nearest mark {t['nearest_mark']} ({t['days_away']:+d} days)" for t in b["time_marks"])
        lv = ", ".join(f"${x['price']:.2f}" for x in b["levels"]) or "none in range"
        dg = ", ".join(f"${x['price']:.2f}" for x in b["diagonals"])
        L.append(f"   {b['label']}: {b['kind']} ${b['price']:.2f} on {b['date']}. Levels: {lv}" + (f". 1x1 diagonal: {dg}" if dg else ""))
        L.append(f"      Time: {tm}")
    L.append("   Note: the highest and lowest prices are from the Alpaca history fetched, which may not be the true all-time range.")
    L.append("")
    n = r.get("numerology") or {}
    nv = n.get("natal", {})
    L.append("3d. NUMEROLOGY (PDF pp. 22-24)")
    L.append(f"   Natal vibration of the first-trade date {nv.get('date')}: {nv.get('vibration')} (month {nv.get('parts', {}).get('month')}, day {nv.get('parts', {}).get('day')}, year {nv.get('parts', {}).get('year')}).")
    L.append(f"   Vibration of {r['day']} (all digits added and reduced): {n.get('day_vibration')}" + (" - matches the natal vibration" if n.get("day_matches_natal") else "") + ".")
    groups = {}
    for x in n.get("levels", []):
        for w in x["why"]:
            groups.setdefault(w if not w.startswith("digits") else "digits reduce to the natal vibration", []).append(x["price"])
    for k, v in groups.items():
        L.append(f"   {k}: " + ", ".join(f"${p:.2f}" for p in v[:24]) + (" ..." if len(v) > 24 else ""))
    L.append("   These levels are dense, so they are not scored in the confluence list; zones that land on one are marked in section 3.")
    L.append("")
    L.append("3e. NATAL CYCLE DATES (PDF p. 24: every N days, weeks or months from the listing date; N = natal vibration, and 49)")
    for c in n.get("cycles", []):
        nx = ", ".join(x["date"] for x in c["next"])
        L.append(f"   {c['cycle']}: " + ("TODAY is a cycle date. " if c["on_report_day"] else "") + f"previous {c['previous'] or 'none'}; next {nx}")
    L.append("")
    nb = r.get("natal_breakout") or {}
    L.append("3e2. NATAL BREAKOUT (owner-supplied method: date matrix from the listing date, then (sqrt(reference) +/- factor)^2 with factors 0.125 to 2.0)")
    hits = [m for m in nb.get("matrix", []) if m["once"] or m["repeating"]]
    L.append(f"   Days since listing: {nb['matrix'][0]['days_since_listing'] if nb.get('matrix') else '-'}. Cycles hit today: "
             + ("; ".join(f"{m['cycle']} ({'also the first time that count is reached' if m['once'] else 'repeating'})" for m in hits) or "none"))
    L.append("   Reading confirmed by the owner: the cycles repeat from the listing date (every 7 days, every 49 days, every 3 months...).")
    if nb.get("levels"):
        L.append("   Reference prices: " + "; ".join(f"{x['label']} ${x['price']:.2f} ({x['date']})" for x in nb["references"])
                 + ("" if nb.get("listing_bar_found") else "  [the listing-day bar is not in the Alpaca history fetched]"))
        L.append("   Breakout levels in range: " + ", ".join(f"${x['price']:.2f}" for x in nb["levels"]))
    else:
        L.append("   No natal window today, so no breakout levels are computed." if not hits else "   No breakout level falls within range.")
    L.append("")
    nbase = r.get("natal_base") or {}
    L.append("3e3. NATAL BASE (owner-supplied: highs and lows made inside the natal windows of the first year after listing, carried forward as support and resistance)")
    if not nbase.get("history_starts_at_listing"):
        L.append("   " + natal_base_unavailable_text(nbase, nbase.get("ipo_date", "?")))
    else:
        L.append(f"   First-year bars: {nbase.get('source')} (history from {nbase.get('history_from')}).")
        for w in nbase.get("windows", []):
            L.append(f"   {w['window']} ({w['from']}" + (f" to {w['to']}" if w['to'] != w['from'] else "") + f"): high ${w['high']:.2f} ({w['high_date']}), low ${w['low']:.2f} ({w['low_date']})")
        if nbase.get("missing"):
            L.append("   No bar found for: " + ", ".join(nbase["missing"]))
        L.append("   In range today: " + (", ".join(f"${x['price']:.2f}" for x in nbase.get("levels", [])) or "none"))
        L.append("   Window rule of mine: a window on a non-trading day uses the next trading bar. Not weighted in the master confluence.")
    L.append("")
    gf = r.get("gann_fan") or {}
    L.append("3e4. GANN FAN (W.D. Gann Master Stock Market Course, Chapter 4, pp. 117-140: rays 8x1, 4x1, 3x1, 2x1, 1x1, 1x2, 1x3, 1x4, 1x8; up from bottoms, down from tops)")
    L.append(f"   The 1x1 moves ${gf.get('unit', 0):g} (owner's price-per-degree table) per time unit: a market day on the daily chart, a week on the weekly, a month on the monthly.")
    for ch in ("daily", "weekly", "monthly"):
        for a in [x for x in gf.get("anchors", []) if x["chart"] == ch]:
            L.append(f"   {ch}: {a['label']} ${a['price']:.2f} on {a['date']}" + (f" (confirmed {a['confirmed']})" if a.get("confirmed") else "")
                     + fan_side_text(a, gf))
    L.append("   Rays shown per starting point (course pp.124-125): the 1x1 and the rays on the side of it the price is on; the other side comes into use when price crosses the 1x1.")
    L.append("   Bottom: daily = 3-bar rally with higher lows and higher highs (p.124); weekly and monthly = 3-bar decline then a 2-bar rally (p.125). Top: 3 bars with lower lows and lower highs (p.126).")
    L.append("")
    tcy = r.get("time_cycles") or {}
    L.append("3e5. TIME CYCLES (W.D. Gann Master Stock Market Course, pp.46-51, 119, 122, 279-282; counted from each fan starting point; calendar days, months, years as Gann states them)")
    for a in tcy.get("anchors", []):
        parts = [f"{a['chart']}: {a['label']} ${a['price']:.2f} on {a['date']} ({a['elapsed_days']} days ago)"]
        parts.append("in effect today: " + ("; ".join(f"{x['text']} ({x['from']}" + (f" to {x['to']}" if x['to'] != x['from'] else "") + f", {x['page']})" for x in a['now']) or "none"))
        if a.get("last"):
            parts.append(f"latest passed: {a['last']['text']} ({a['last']['from']}" + (f" to {a['last']['to']}" if a['last']['to'] != a['last']['from'] else "") + f", {a['last']['page']})")
        if a.get("next"):
            parts.append(f"next: {a['next']['text']} ({a['next']['from']}" + (f" to {a['next']['to']}" if a['next']['to'] != a['next']['from'] else "") + f", {a['next']['page']})")
        L.append("   " + " | ".join(parts))
    L.append("   Square of the range (p.122: a range of N table units squares with time after N bars; bars are days on the daily chart, weeks on the weekly, months on the monthly):")
    for q in tcy.get("square", []):
        L.append(f"   {q['chart']}: {q['from']} to {q['to']}: range ${q['range']:.2f} = {q['bars_to_square']} bars; {q['bars_elapsed']} elapsed since the start, {q['bars_remaining']:+g} remaining")
    L.append("   Square of the price (pp.122, 130-132: a top or bottom priced N table units squares with time N bars after its date):")
    for q in tcy.get("price_square", []):
        L.append(f"   {q['chart']}: {q['label']} {q['date']} ${q['price']:.2f} = {q['bars_to_square']} bars; {q['bars_elapsed']} elapsed, {q['bars_remaining']:+g} remaining")
    L.append("")
    L.append("3f. COSMOGRAM, RAW WHEEL (PDF pp. 2, 108): angles between the planets at the open and to the IPO chart, tightest first; the nearest aspect and its distance. This is the WHEN view")
    for p in (r.get("cosmogram") or {}).get("pairs", []):
        L.append(f"   {p['kind']}: {p['a']} - {p['b']} {p['angle']} deg, nearest {p['aspect']} (off by {p['orb']} deg)")
    pw = (r.get("cosmogram") or {}).get("price_wheel")
    if pw:
        L.append("")
        L.append(f"3g. COSMOGRAM, PRICE WHEEL (owner-supplied method): reference ${pw['price']:.2f} at ${pw['unit']:g} per degree = {pw['degree']} deg. This is the WHERE view")
        L.append("   Tolerances (owner-supplied): price within 3 degrees of the aspect; exact aspect within 1 trading day of the report date (weekends skipped, holidays not).")
        for p in pw["pairs"][:8]:
            tail = ""
            if "square_out" in p:
                tail = (f"; exact {p['exact_et'] or 'not within 4 days'}" + (f" ({p['trading_days']:+d} trading days)" if p["trading_days"] is not None else "")
                        + f" -> price {'PASS' if p['pass_price'] else 'fail'}, time {'PASS' if p['pass_time'] else 'fail'}"
                        + (", SQUARE-OUT" if p["square_out"] else ""))
            L.append(f"   {p['body']} {p['lon']} deg is {p['angle']} deg from the price degree, nearest {p['aspect']} (off by {p['orb']} deg){tail}")
        L.append("   Prices where a planet at the open would aspect the price degree (60, 90, 120, 180): "
                 + (", ".join(f"${x['price']:.2f}" for x in pw["levels"]) or "none in range"))
        L.append("   Not in the 0.2% list above; these levels are scored in the master confluence list below. The conjunction levels are the planet lines in section 3.")
    L.append("")
    L.append("3h. MASTER CONFLUENCE (owner-supplied: geometric methods weighted 60%, astrological 40%; a cluster counts only if a geometric and an astrological level are within 0.5% of each other)")
    L.append("   Geometric: pivots, Square of 9, Square of 144. Astrological: transit, natal and mean planet lines, and price-wheel aspect levels. Score = 100 x (0.6 x share of geometric methods + 0.4 x share of astrological methods).")
    for z in r.get("master_zones", []):
        L.append(f"   ${z['price']:.2f} (${z['low']:.2f}-${z['high']:.2f}, score {z['score']}; geometric: {', '.join(FAMILY_LABEL[f] for f in z['geometric'])}; astrological: {', '.join(FAMILY_LABEL[f] for f in z['astrological'])}): " + "; ".join(z["members"][:6]))
    if not r.get("master_zones"):
        L.append("   None: no geometric level had an astrological level within 0.5%.")
    L.append("")
    return L


def report_text(r: Dict[str, Any]) -> str:
    row = r["row"]
    L = [f"ASTRO RESEARCH REPORT: {row['symbol']} ({row['name']}) for {r['day']}",
         f"Location used: {row['address']} ({row['lat']:.4f}, {row['lon']:.4f}, {row['elev_m']} m)",
         f"IPO chart: {row['ipo_utc']}. Reference price: ${r['ref_price']:.2f} (close of {r['ref_date']}). Price per degree: ${r['unit']:g}.", ""]
    L.append("1. EPHEMERIS AT THE OPEN (9:30 a.m. ET)")
    L.append("   " + "; ".join(f"{k} {v['position']}" for k, v in r["open_chart"].items()))
    L.append(f"   Moon phase at the open: {r['moon_phase_open']} (0 new, 0.5 full)")
    if r["day_events"]:
        L += ["   Today: " + "; ".join(r["day_events"])]
    L.append("   Exact aspects during the session: " + ("; ".join(f"{e['text']} at {e['time']}" for e in r["exact_events"]) or "none"))
    L.append("")
    L.append("2. MAJOR MARKET STRUCTURE AND INTERMEDIATE PIVOTS (Alpaca split-adjusted bars before the report date)")
    for p in r["pivot_rows"]:
        c = p["counts"]
        L.append(f"   {p['frame']:<6} {p['name']:<20} ${p['price']:>9.2f}  {p['date']}  {c['days']} days / {c['weeks']} weeks ago"
                 + (f"  [near Gann count {c['nearest_day_number']}d / {c['nearest_week_number']}w]" if c["flag"] else ""))
    L.append("")
    L.append("3. GANN CONFLUENCE ZONES (price levels where two or more methods agree within 0.2%)")
    for z in r["top_zones"]:
        L.append(f"   ${z['price']:.2f} (score {z['score']}): " + "; ".join(z["members"][:6])
                 + (f" [numerology: {', '.join(z['numerology'])}]" if z.get("numerology") else ""))
    if not r["top_zones"]:
        L.append("   " + no_confluence_note(r))
    L.append("")
    L.append("3b. MEAN OF FIVE / CYCLE OF EIGHT OCTAGON BANDS (price between the two means at 45-degree octagon offsets; the band width is the tightness, no tolerance applied)")
    for z in r.get("top_bands", []):
        L.append(f"   ${z['low']:.2f} to ${z['high']:.2f} (width {z['width_pct']}%, {z['source'].lower()}): {z['mean_of_five']}; {z['cycle_of_eight']}"
                 + (f"; inside the band: " + "; ".join(z["inside"][:4]) if z["inside"] else ""))
    if not r.get("top_bands"):
        L.append("   No Mean of Five / Cycle of Eight octagon levels fall within range.")
    L.append("")
    L += gann_extra_text(r)
    L.append("4. HOURLY TACTICAL PLAN (levels are references, not forecasts)")
    for b in r["blocks"]:
        L.append(f"   {b['time_et']}  [{b['phase']}]  Attention: {b['attention']}  Moon {b['moon']}")
        for x in b["events"] + b["marks"]:
            L.append(f"      - {x}")
        up = ", ".join(f"${z['price']:.2f}" for z in b["above"]) or "none within range"
        dn = ", ".join(f"${z['price']:.2f}" for z in b["below"]) or "none within range"
        L.append(f"      Reversal-watch zones above ${r['ref_price']:.2f}: {up}   below: {dn}")
        if b.get("mean_bands"):
            L.append("      Mean/Cycle bands: " + "; ".join(
                f"${z['low']:.2f}-${z['high']:.2f} ({z['width_pct']}% wide, {z['source'].lower()})" + (" [holds the reference price]" if z["low"] <= r["ref_price"] <= z["high"] else "")
                for z in b["mean_bands"]))
        if not b["above"] and not b["below"]:
            nu = ", ".join(f"${x['price']:.2f} ({x['label']})" for x in b.get("near_above", [])) or "none in range"
            nd = ", ".join(f"${x['price']:.2f} ({x['label']})" for x in b.get("near_below", [])) or "none in range"
            L.append(f"      Nearest single-method levels (NOT confluence): above: {nu}   below: {nd}")
    L.append("")
    L.append("   Rules from the source material: a reversal needs location (a zone above), structure and volume to agree; a candle alone does not count. "
             "Mid-range prices and conflicting signals are a no-trade area. Do not chase a move that is already extended into a zone.")
    L.append("")
    L.append("Research draft only. Not a signal and not investment advice. The first-trade time and the symbol-table elevations are unverified; see the table notes.")
    return "\n".join(L)
