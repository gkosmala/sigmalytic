# Copyright (c) 2026 Sigmalytic Quant Corporation.
"""Live inputs for the Macro Early Warning Radar, fetched on the backend.

The radar page first fetched Yahoo Finance and FRED from the browser through free public relays (allorigins,
corsproxy.io). Those relays now refuse requests (HTTP 401), so the backend fetches the same series directly:
Yahoo Finance's chart history (reachable from Render) and FRED through the official API with the backend's
FRED_API_KEY (FRED's CSV download does not answer Render). gold-api.com is fetched here too. The source order per
input is the one the page used. Results are cached for 2 minutes. The radar's scoring stays in the page, unchanged.
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

import requests

UA = {"User-Agent": "Mozilla/5.0 SigmalyticMacroRadar/1.0"}
CACHE_SECONDS = 120
_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "data": None}


def _yahoo(sym: str) -> Dict[str, Any]:
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", params={"interval": "1d", "range": "6mo"},
                     headers=UA, timeout=12)
    if not r.ok:
        raise ValueError(f"Yahoo HTTP {r.status_code}")
    res = ((r.json() or {}).get("chart") or {}).get("result") or []
    if not res or not res[0].get("timestamp"):
        raise ValueError("Yahoo: no data")
    q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
    ts = res[0]["timestamp"]
    closes, highs = q.get("close") or [None] * len(ts), q.get("high") or [None] * len(ts)
    rows = [{"t": t * 1000, "c": closes[i], "h": highs[i]} for i, t in enumerate(ts) if closes[i] is not None]
    if not rows:
        raise ValueError("Yahoo: no closes")
    meta = res[0].get("meta") or {}
    price = meta.get("regularMarketPrice")
    at = (meta.get("regularMarketTime") or 0) * 1000
    return {"price": float(price) if price is not None else rows[-1]["c"], "at": at or rows[-1]["t"], "rows": rows}


def _fred(series: str) -> List[Dict[str, Any]]:
    key = os.getenv("FRED_API_KEY", "")
    start = (date.today() - timedelta(days=400)).isoformat()
    if key:
        r = requests.get("https://api.stlouisfed.org/fred/series/observations",
                         params={"series_id": series, "api_key": key, "file_type": "json", "observation_start": start}, timeout=15)
        if not r.ok:
            raise ValueError(f"FRED API HTTP {r.status_code}")
        obs = (r.json() or {}).get("observations") or []
        rows = [{"d": o["date"], "v": float(o["value"])} for o in obs if o.get("value") not in (None, "", ".")]
    else:
        r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": series, "cosd": start}, headers=UA, timeout=15)
        if not r.ok:
            raise ValueError(f"FRED HTTP {r.status_code}")
        rows = []
        for line in r.text.strip().splitlines()[1:]:
            parts = line.split(",")
            if len(parts) > 1 and parts[1] not in ("", "."):
                try:
                    rows.append({"d": parts[0], "v": float(parts[1])})
                except ValueError:
                    pass
    if not rows:
        raise ValueError(f"FRED {series}: no observations")
    return rows


def _fred_since(series: str, start: date) -> List[Dict[str, Any]]:
    key = os.getenv("FRED_API_KEY", "")
    if not key:
        raise ValueError("FRED_API_KEY is not set")
    r = requests.get("https://api.stlouisfed.org/fred/series/observations",
                     params={"series_id": series, "api_key": key, "file_type": "json", "observation_start": start.isoformat()},
                     timeout=15)
    if not r.ok:
        raise ValueError(f"FRED API HTTP {r.status_code}")
    rows = [{"d": o["date"], "v": float(o["value"])} for o in ((r.json() or {}).get("observations") or [])
            if o.get("value") not in (None, "", ".")]
    if not rows:
        raise ValueError(f"FRED {series}: no observations")
    return rows


def _gold_api(metal: str) -> Dict[str, Any]:
    r = requests.get(f"https://api.gold-api.com/price/{metal}", headers=UA, timeout=10)
    if not r.ok:
        raise ValueError(f"gold-api HTTP {r.status_code}")
    j = r.json() or {}
    price = float(j["price"])
    at = j.get("updatedAt")
    try:
        ms = datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp() * 1000
    except Exception:
        ms = time.time() * 1000
    return {"price": price, "at": ms}


# ── Bloomberg Commodity Index (BCOM) estimated from an ETF that tracks it ──
# Free feeds do not carry BCOM itself (Yahoo has no index quote). BCI (abrdn Bloomberg All Commodity Strategy K-1 Free
# ETF, 0.26% fee) and DJP (iPath ETN, 0.70% fee) track the BCOM *Total Return* index, which is BCOM plus the interest on
# 3-month Treasury bills. The estimate takes the ETF's move since an anchor date, removes that T-bill interest (FRED
# DTB3), adds back the fund fee, and scales it to one known BCOM value:
#     BCOM_now = BCOM_anchor x (ETF_now / ETF_anchor) / T-bill growth(anchor -> now) x (1 + fee)^years
# The anchor can be replaced with a newer BCOM close through the BCOM_ANCHOR setting, written "YYYY-MM-DD,value".
DEFAULT_BCOM_ANCHOR = "2025-12-18,108.11"   # Bloomberg's published BCOM print, Dec 18 2025, 3:45 p.m. ET
BCOM_ETFS = (("BCI", 0.0026), ("DJP", 0.0070))


def bcom_anchor():
    raw = os.getenv("BCOM_ANCHOR", "") or DEFAULT_BCOM_ANCHOR
    try:
        d, v = [x.strip() for x in raw.split(",", 1)]
        return date.fromisoformat(d), float(v)
    except Exception:
        d, v = DEFAULT_BCOM_ANCHOR.split(",")
        return date.fromisoformat(d), float(v)


def _yahoo_closes_since(sym: str, start: date) -> Dict[str, Any]:
    p1 = int(datetime.combine(start - timedelta(days=7), datetime.min.time(), tzinfo=timezone.utc).timestamp())
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
                     params={"interval": "1d", "period1": p1, "period2": int(time.time()) + 86400}, headers=UA, timeout=12)
    if not r.ok:
        raise ValueError(f"Yahoo HTTP {r.status_code}")
    res = ((r.json() or {}).get("chart") or {}).get("result") or []
    if not res or not res[0].get("timestamp"):
        raise ValueError("Yahoo: no data")
    q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
    ts, closes = res[0]["timestamp"], q.get("close") or []
    from zoneinfo import ZoneInfo
    et = ZoneInfo("America/New_York")
    rows = [(datetime.fromtimestamp(t, timezone.utc).astimezone(et).date(), float(closes[i]))
            for i, t in enumerate(ts) if i < len(closes) and closes[i] is not None]
    meta = res[0].get("meta") or {}
    price = meta.get("regularMarketPrice")
    at = (meta.get("regularMarketTime") or 0) * 1000
    return {"rows": rows, "price": float(price) if price is not None else rows[-1][1], "at": at}


def tbill_growth(rates: List[Dict[str, Any]], start: date, end: date) -> float:
    """Growth of $1 earning the 3-month T-bill rate (FRED DTB3, percent, discount basis) from start to end, accrued
    per calendar day on an actual/360 basis; days without a published rate use the latest earlier rate."""
    by_day = {date.fromisoformat(r["d"]): r["v"] for r in rates}
    known = sorted(by_day)
    if not known:
        raise ValueError("no T-bill rates")
    g, rate = 1.0, None
    earlier = [d for d in known if d <= start]
    rate = by_day[earlier[-1]] if earlier else by_day[known[0]]
    d = start
    while d < end:
        if d in by_day:
            rate = by_day[d]
        g *= 1 + (rate / 100.0) / 360.0
        d += timedelta(days=1)
    return g


class _Memo:
    """One download per series per refresh, shared by every input that needs it."""

    def __init__(self):
        self._lock = threading.Lock()
        self._done: Dict[str, Any] = {}

    def get(self, key: str, fn: Callable[[], Any]):
        with self._lock:
            if key not in self._done:
                self._done[key] = threading.Event(), None, None
                owner = True
            else:
                owner = False
            ev = self._done[key][0]
        if owner:
            val, err = None, None
            try:
                val = fn()
            except Exception as e:
                err = e
            with self._lock:
                self._done[key] = (ev, val, err)
            ev.set()
        ev.wait(30)
        _, val, err = self._done[key]
        if err is not None:
            raise err
        return val


def _noon(d: str) -> float:
    return datetime.fromisoformat(d + "T12:00:00+00:00").timestamp() * 1000


def _build() -> Dict[str, Any]:
    m = _Memo()
    y = lambda s: m.get("y:" + s, lambda: _yahoo(s))
    f = lambda s: m.get("f:" + s, lambda: _fred(s))
    g = lambda s: m.get("g:" + s, lambda: _gold_api(s))

    def fred_point(series: str, label: str):
        rows = f(series)
        return {"value": rows[-1]["v"], "at": _noon(rows[-1]["d"]), "source": f"{label} (FRED {series}, daily)", "daily": True}

    def yahoo_point(sym: str, label: str, scale: Optional[Callable[[float], float]] = None):
        q = y(sym)
        v = q["price"]
        return {"value": scale(v) if scale else v, "at": q["at"], "source": label}

    def dxy_h10():
        ids = ["DEXUSEU", "DEXJPUS", "DEXUSUK", "DEXCAUS", "DEXSDUS", "DEXSZUS"]
        maps = [{r["d"]: r["v"] for r in f(i)} for i in ids]
        common = sorted(set(maps[0]).intersection(*maps[1:]))
        if not common:
            raise ValueError("no common date")
        d = common[-1]
        eur, jpy, gbp, cad, sek, chf = (mp[d] for mp in maps)
        v = 50.14348112 * eur ** -0.576 * jpy ** 0.136 * gbp ** -0.119 * cad ** 0.091 * sek ** 0.042 * chf ** 0.036
        return {"value": v, "at": _noon(d), "source": f"DXY formula (ICE weights) on Fed H.10 noon rates {d}", "daily": True}

    def curve_diff():
        a, b = f("DGS10"), {r["d"]: r["v"] for r in f("DGS2")}
        both = [r for r in a if r["d"] in b]
        if not both:
            raise ValueError("no common date")
        r = both[-1]
        return {"value": r["v"] - b[r["d"]], "at": _noon(r["d"]), "source": "DGS10 minus DGS2 (FRED, daily)", "daily": True}

    plans: Dict[str, List[Callable[[], Dict[str, Any]]]] = {
        "vix": [lambda: yahoo_point("^VIX", "Cboe VIX via Yahoo Finance"), lambda: fred_point("VIXCLS", "Cboe VIX close")],
        "hy": [lambda: fred_point("BAMLH0A0HYM2", "ICE BofA US High Yield OAS")],
        "dxy": [lambda: yahoo_point("DX-Y.NYB", "ICE U.S. Dollar Index via Yahoo Finance"), dxy_h10],
        "gold": [lambda: {"value": g("XAU")["price"], "at": g("XAU")["at"], "source": "Gold spot (gold-api.com)"},
                 lambda: yahoo_point("GC=F", "COMEX gold futures, front month, via Yahoo (not spot)")],
        "silver": [lambda: {"value": g("XAG")["price"], "at": g("XAG")["at"], "source": "Silver spot (gold-api.com)"},
                   lambda: yahoo_point("SI=F", "COMEX silver futures, front month, via Yahoo (not spot)")],
        "oil": [lambda: yahoo_point("CL=F", "NYMEX WTI futures, front month, via Yahoo"), lambda: fred_point("DCOILWTICO", "WTI spot")],
        "commodity": [lambda: bcom_from_etf(*BCOM_ETFS[0]), lambda: bcom_from_etf(*BCOM_ETFS[1])],
        "yield": [lambda: yahoo_point("^TNX", "Cboe 10-Year Yield (^TNX) via Yahoo", lambda v: v / 10 if v > 20 else v),
                  lambda: fred_point("DGS10", "10-Year Treasury yield")],
        "curve": [lambda: fred_point("T10Y2Y", "10Y minus 2Y Treasury spread"), curve_diff],
    }

    def bcom_from_etf(sym: str, fee: float):
        a_day, a_val = bcom_anchor()
        h = m.get("ys:" + sym, lambda: _yahoo_closes_since(sym, a_day))
        on_or_before = [(d, c) for d, c in h["rows"] if d <= a_day]
        if not on_or_before:
            raise ValueError(f"{sym}: no close on or before the anchor date")
        etf_anchor = on_or_before[-1][1]
        now_ms = h["at"] or time.time() * 1000
        now_day = datetime.fromtimestamp(now_ms / 1000, timezone.utc).date()
        rates = m.get("f:DTB3:" + a_day.isoformat(), lambda: _fred_since("DTB3", a_day - timedelta(days=10)))
        growth = tbill_growth(rates, a_day, now_day)
        years = (now_day - a_day).days / 365.25
        v = a_val * (h["price"] / etf_anchor) / growth * (1 + fee) ** years
        return {"value": v, "at": now_ms,
                "source": f"BCOM estimated from {sym} (Yahoo), T-bill income removed (FRED DTB3), anchored to BCOM "
                          f"{a_val:g} on {a_day.isoformat()}"}

    def run_plan(item):
        name, steps = item
        err = "no source"
        for step in steps:
            try:
                r = step()
                if r["value"] is None or r["value"] != r["value"]:
                    raise ValueError("bad value")
                return name, r
            except Exception as e:
                err = str(e)[:120]
        return name, {"error": err}

    def equity():
        try:
            q = y("^GSPC")
            rows = [dict(r) for r in q["rows"]]
            label = "S&P 500 (^GSPC) daily bars via Yahoo"
            last_day = datetime.fromtimestamp(rows[-1]["t"] / 1000, timezone.utc).date()
            now_day = datetime.fromtimestamp(q["at"] / 1000, timezone.utc).date()
            if last_day == now_day:
                rows[-1]["c"] = q["price"]
                rows[-1]["h"] = max(rows[-1]["h"] or 0, q["price"])
            else:
                rows.append({"t": q["at"], "c": q["price"], "h": q["price"]})
        except Exception:
            fr = f("SP500")
            rows = [{"t": _noon(r["d"]), "c": r["v"], "h": r["v"]} for r in fr]
            label = "S&P 500 daily closes (FRED SP500)"
        if len(rows) < 50:
            raise ValueError("not enough history")
        last = rows[-1]
        hi = max((r["h"] if r["h"] is not None else r["c"]) for r in rows[-20:])
        dd = (last["c"] / hi - 1) * 100
        s50 = sum(r["c"] for r in rows[-50:]) / 50
        trend = "rising" if last["c"] >= s50 and dd >= -3 else ("falling" if last["c"] < s50 else "sideways")
        return {"dd": dd, "trend": trend, "at": last["t"], "label": label, "close": last["c"], "sma50": s50}

    def prior():
        rows = f("T10Y2Y")
        if len(rows) < 22:
            raise ValueError("not enough history")
        r = rows[-22]
        return {"value": r["v"], "date": r["d"]}

    out: Dict[str, Any] = {"channels": {}}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(run_plan, item) for item in plans.items()]
        eq, pr = pool.submit(equity), pool.submit(prior)
        for fu in futs:
            name, r = fu.result()
            out["channels"][name] = r
        for key, fu in (("equity", eq), ("prior", pr)):
            try:
                out[key] = fu.result()
            except Exception as e:
                out[key] = {"error": str(e)[:120]}
    out["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return out


def inputs() -> Dict[str, Any]:
    with _lock:
        if _cache["data"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
        data = _build()
        _cache.update(at=time.time(), data=data)
        return data
