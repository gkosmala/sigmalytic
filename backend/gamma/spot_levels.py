# Copyright (c) 2026 Sigmalytic Quant Corporation.
"""Call wall, put wall and gamma flip measured around the current price.

The chart used the chain-wide strongest strikes (GammaStrikeMatrixEngine.top_call_walls / top_put_walls), which can sit
far from the market: ADP at $315 had its put wall at $240, below anything on the chart, and the zero-gamma estimate
returned nothing when the feed carried no greeks. This module measures the three levels where the price is now:

  * contracts: strikes within +/-20% of the current price, expirations within 60 days (all expirations if none);
  * weight: open interest, or the day's volume when open interest is missing;
  * gamma: the feed's gamma when present, otherwise Black-Scholes gamma from the feed's implied volatility, otherwise
    from an implied volatility solved from the option's mid price (bid/ask) or last trade;
  * call wall: the strike at or above the current price with the most call gamma exposure (weight x gamma x 100 x S^2 x 1%);
  * put wall: the strike at or below the current price with the most put gamma exposure;
    (when no gamma can be found for any contract, the walls fall back to the largest weight);
  * gamma flip: the price, within +/-15% of the current price, where dealers' net gamma exposure
    (calls positive, puts negative, the usual convention) changes sign, nearest the current price.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional

RATE = 0.04
STRIKE_WINDOW = 0.20
FLIP_WINDOW = 0.15
FLIP_STEP = 0.0025
MAX_DTE = 60


def _f(v) -> Optional[float]:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_price(is_call: bool, s: float, k: float, t: float, vol: float, r: float = RATE) -> float:
    if t <= 0 or vol <= 0:
        return max(0.0, (s - k) if is_call else (k - s))
    sq = vol * math.sqrt(t)
    d1 = (math.log(s / k) + (r + 0.5 * vol * vol) * t) / sq
    d2 = d1 - sq
    if is_call:
        return s * _norm_cdf(d1) - k * math.exp(-r * t) * _norm_cdf(d2)
    return k * math.exp(-r * t) * _norm_cdf(-d2) - s * _norm_cdf(-d1)


def bs_gamma(s: float, k: float, t: float, vol: float, r: float = RATE) -> float:
    if t <= 0 or vol <= 0 or s <= 0 or k <= 0:
        return 0.0
    sq = vol * math.sqrt(t)
    d1 = (math.log(s / k) + (r + 0.5 * vol * vol) * t) / sq
    return _norm_pdf(d1) / (s * sq)


def implied_vol(is_call: bool, price: float, s: float, k: float, t: float, r: float = RATE) -> Optional[float]:
    """Bisection on Black-Scholes; None when the price is outside what any volatility can produce."""
    if price is None or price <= 0 or t <= 0:
        return None
    lo, hi = 0.01, 5.0
    if price < bs_price(is_call, s, k, t, lo, r) or price > bs_price(is_call, s, k, t, hi, r):
        return None
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if bs_price(is_call, s, k, t, mid, r) < price:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _contracts(options_data: Iterable[Dict[str, Any]], spot: float) -> List[Dict[str, Any]]:
    rows = []
    for o in options_data or []:
        k = _f(o.get("strike"))
        typ = str(o.get("option_type") or "").lower()
        if not k or k <= 0 or typ[:1] not in ("c", "p"):
            continue
        if abs(k / spot - 1) > STRIKE_WINDOW:
            continue
        dte = _f(o.get("dte"))
        dte = 0.0 if dte is None else max(dte, 0.0)
        oi = _f(o.get("open_interest")) or 0.0
        vol = _f(o.get("volume")) or 0.0
        weight = oi if oi > 0 else vol
        if weight <= 0:
            continue
        rows.append({"k": k, "call": typ.startswith("c"), "dte": dte, "t": max(dte, 0.5) / 365.0, "w": weight,
                     "oi": oi > 0, "gamma": _f(o.get("gamma")) or 0.0, "iv": _f(o.get("implied_volatility")),
                     "bid": _f(o.get("bid")), "ask": _f(o.get("ask")), "last": _f(o.get("last"))})
    near = [r for r in rows if r["dte"] <= MAX_DTE]
    return near or rows


def spot_levels(options_data: Iterable[Dict[str, Any]], spot: float) -> Dict[str, Any]:
    spot = _f(spot) or 0.0
    out: Dict[str, Any] = {"call_wall": None, "put_wall": None, "gamma_flip": None, "spot": spot, "notes": []}
    if spot <= 0:
        out["notes"].append("no current price")
        return out
    rows = _contracts(options_data, spot)
    out["contracts_used"] = len(rows)
    if not rows:
        out["notes"].append("no contracts with open interest or volume within 20% of the price")
        return out
    out["weight_basis"] = "open interest" if any(r["oi"] for r in rows) else "volume (open interest missing)"
    # implied volatility per contract: feed value, else solved from the option's price
    sources = {"feed gamma": 0, "feed IV": 0, "solved IV": 0, "none": 0}
    for r in rows:
        iv = r["iv"] if r["iv"] and r["iv"] > 0 else None
        if iv:
            sources["feed IV"] += 1
        else:
            px = None
            if r["bid"] and r["ask"] and r["ask"] >= r["bid"] > 0:
                px = 0.5 * (r["bid"] + r["ask"])
            elif r["last"] and r["last"] > 0:
                px = r["last"]
            iv = implied_vol(r["call"], px, spot, r["k"], r["t"]) if px else None
            if iv:
                sources["solved IV"] += 1
        r["iv_used"] = iv
        if r["gamma"] > 0:
            sources["feed gamma"] += 1
            r["g_now"] = r["gamma"]
        elif iv:
            r["g_now"] = bs_gamma(spot, r["k"], r["t"], iv)
        else:
            r["g_now"] = 0.0
            sources["none"] += 1
    out["gamma_sources"] = sources
    have_gamma = any(r["g_now"] > 0 for r in rows)
    out["wall_basis"] = "gamma exposure" if have_gamma else out["weight_basis"]

    def exposure(r, s, g):
        return r["w"] * g * 100.0 * s * s * 0.01

    by_strike_call: Dict[float, float] = {}
    by_strike_put: Dict[float, float] = {}
    for r in rows:
        val = exposure(r, spot, r["g_now"]) if have_gamma else r["w"]
        bucket = by_strike_call if r["call"] else by_strike_put
        bucket[r["k"]] = bucket.get(r["k"], 0.0) + val
    calls = {k: v for k, v in by_strike_call.items() if k >= spot and v > 0}
    puts = {k: v for k, v in by_strike_put.items() if k <= spot and v > 0}
    if calls:
        out["call_wall"] = max(calls, key=calls.get)
    else:
        out["notes"].append("no call positioning at or above the price")
    if puts:
        out["put_wall"] = max(puts, key=puts.get)
    else:
        out["notes"].append("no put positioning at or below the price")

    # gamma flip: net dealer gamma exposure across a price sweep, calls +, puts -
    usable = [r for r in rows if r["iv_used"]]
    if not usable:
        out["notes"].append("gamma flip needs implied volatilities, and none could be read or solved")
        return out
    n = int(round(FLIP_WINDOW / FLIP_STEP))
    grid = [spot * (1 + FLIP_STEP * i) for i in range(-n, n + 1)]

    def net(s):
        tot = 0.0
        for r in usable:
            g = exposure(r, s, bs_gamma(s, r["k"], r["t"], r["iv_used"]))
            tot += g if r["call"] else -g
        return tot
    vals = [net(s) for s in grid]
    crossings = []
    for i in range(1, len(grid)):
        a, b = vals[i - 1], vals[i]
        if a == 0:
            crossings.append(grid[i - 1])
        elif (a < 0 < b) or (a > 0 > b):
            crossings.append(grid[i - 1] + (grid[i] - grid[i - 1]) * (-a) / (b - a))
    if crossings:
        out["gamma_flip"] = round(min(crossings, key=lambda x: abs(x - spot)), 2)
    else:
        sign = "positive (dealers long gamma)" if vals[n] > 0 else "negative (dealers short gamma)"
        out["notes"].append(f"no gamma flip within 15% of the price; net gamma is {sign} throughout")
    out["net_gamma_at_spot"] = vals[n]
    return out
