"""Astro Hub timing tools from Michael Chalek, "Decoding the Gann Master Time Factor" (TradersWorld, Oct-Dec 2026).

Every number below is taken from the article. Where the article leaves a rule unstated, the tool does NOT fill the gap:
the value is either a user setting (labelled as such in the UI and in every result) or the raw measurement is shown so
the researcher can judge it. Gaps in the article that stay open here:
  * anchors for the six clocks (user input);
  * how near a projected turn must be to an inversion zone (optional user tolerance; distances are always shown);
  * the rule that labels a turn "countertrend" (the slower wheel's latest turn is shown next to each faster turn);
  * the Lunar Time Cycle's 34-lunar-cycle inversion structure (described in the article as still developing);
  * a Lone Aviator inversion zone (the article says none has been established);
  * the width of a convergence window (user input).

Astronomy comes from backend.astro_de421, whose conventions reproduce the article's published tables.
"""
from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from backend import astro_de421 as de

ARTICLE = "Michael Chalek, \"Decoding the Gann Master Time Factor\", TradersWorld Oct-Dec 2026"

US_ZONES = {
    "Eastern": "America/New_York",
    "Central": "America/Chicago",
    "Mountain": "America/Denver",
    "Pacific": "America/Los_Angeles",
}

# Mercury heliocentric-latitude inversion levels, degrees (article: Saint Marie +/-3 deg 22', +/-6 deg 42'; MAM 0 and approx. +/-7).
_SM_LEVELS = (3 + 22 / 60, 6 + 42 / 60)
_MAM_LEVELS = (0.0, 7.0)

CLOCKS: Dict[str, Dict[str, Any]] = {
    "saint_marie_2p": {
        "name": "Saint Marie 2P", "measure": "mercury-venus", "steps": (24, 36), "role": "Slower outer wheel",
        "master_deg": 6840, "master_note": "19 Mercury-Venus revolutions = 6,840 deg (article)",
        "zone": "saint_marie",
    },
    "saint_marie_1p": {
        "name": "Saint Marie 1P", "measure": "mercury", "steps": (30, 45), "role": "Faster inner wheel",
        "master_deg": 11250, "master_note": "31 Mercury revolutions + 90 deg Time Factor = 11,250 deg (article)",
        "zone": "saint_marie",
    },
    "mam_2p": {
        "name": "MAM 2P", "measure": "mercury-mars", "steps": (40, 60), "role": "Slower MAM wheel",
        "master_deg": 7200,
        "master_note": "20 Mercury-Mars revolutions (article); 7,200 deg is 20 x 360, the article states only the revolution count",
        "zone": "mam",
    },
    "mam_1p": {
        "name": "MAM 1P", "measure": "mercury", "steps": (54, 36), "role": "Faster MAM wheel",
        "master_deg": 8280, "master_note": "23 Mercury revolutions = 8,280 deg (article)",
        "zone": "mam",
    },
    "lunar_time_cycle": {
        "name": "Lunar Time Cycle", "measure": "moon", "steps": (73, 79, 83, 89, 97), "role": "Intermediate lunar wheel",
        "master_deg": None, "master_note": "No master cycle stated in the article",
        "zone": "lunar",
    },
    "lone_aviator": {
        "name": "Lone Aviator", "measure": "mercury", "steps": (12, 18), "role": "Fastest Mercury wheel",
        "master_deg": 15120, "master_note": "42 Mercury revolutions = 15,120 deg (article)",
        "zone": None,
    },
}

# Article: "Neighborhood Street House Number" working hierarchy, slow to fast.
HIERARCHY = ("saint_marie_2p", "saint_marie_1p", "lunar_time_cycle", "lone_aviator")

ZONE_NOTES = {
    "saint_marie": "Mercury heliocentric latitude near +/-3 deg 22' and +/-6 deg 42' permits (does not force) a polarity inversion.",
    "mam": "Mercury heliocentric latitude at 0 deg and approximately +/-7 deg permits (does not force) a polarity inversion.",
    "lunar": "The article names 0 deg Aries and a still-developing 34-lunar-cycle structure. The 34-cycle rule is not "
             "published, so only the distance to 0 deg is shown. The article does not say whether 0 deg Aries is "
             "sidereal or tropical, so both are shown.",
    None: "The article states that no Lone Aviator inversion zone has been established; the normal alternation is kept.",
}


# ── time helpers ──
def _zone(tz_label: str) -> ZoneInfo:
    return ZoneInfo(US_ZONES.get(tz_label, tz_label if "/" in str(tz_label) else "America/New_York"))


def parse_local(text: str, tz_label: str) -> datetime:
    """'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM[:SS]' in the chosen U.S. zone -> aware datetime."""
    s = str(text).strip().replace("T", " ")
    fmt = "%Y-%m-%d %H:%M:%S" if s.count(":") == 2 else ("%Y-%m-%d %H:%M" if ":" in s else "%Y-%m-%d")
    return datetime.strptime(s, fmt).replace(tzinfo=_zone(tz_label))


def _check_range(*dts: datetime) -> Optional[str]:
    lo, hi = de.coverage()
    for d in dts:
        if not (lo < d.astimezone(timezone.utc) < hi):
            return f"Date {d.date()} is outside the DE421 ephemeris range ({lo.date()} to {hi.date()})."
    return None


def _measure_fn(measure: str):
    if measure == "mercury":
        return lambda t: de.helio("mercury", t)[0]
    if measure == "mercury-venus":
        return lambda t: de.mercury_minus("venus", t)
    if measure == "mercury-mars":
        return lambda t: de.mercury_minus("mars", t)
    if measure == "moon":
        return lambda t: de.moon_sidereal(t)[0]
    raise ValueError(measure)


def _sdeg(x: float) -> str:
    sign = "-" if x < 0 else "+"
    a = abs(x)
    d = int(a)
    m = (a - d) * 60
    return f"{sign}{d}°{m:04.1f}'"


def _nearest_level(lat: float, levels) -> Dict[str, Any]:
    best = None
    for lv in levels:
        for signed in ({lv} if lv == 0 else {lv, -lv}):
            dist = abs(lat - signed)
            if best is None or dist < best[1]:
                best = (signed, dist)
    return {"level_deg": round(best[0], 6), "level": _sdeg(best[0]) if best[0] else "0°", "distance_deg": round(best[1], 4)}


# ── the six clocks ──
def clock_schedule(clock: str, anchor: str, end: str, tz_label: str = "Eastern", first_polarity: str = "HIGH",
                   tolerance_deg: Optional[float] = None, max_rows: int = 2000) -> Dict[str, Any]:
    spec = CLOCKS.get(clock)
    if not spec:
        return {"ok": False, "error": f"Unknown clock '{clock}'."}
    tz = _zone(tz_label)
    try:
        a = parse_local(anchor, tz_label)
        e = parse_local(end, tz_label)
    except ValueError:
        return {"ok": False, "error": "Dates must be YYYY-MM-DD or YYYY-MM-DD HH:MM."}
    if e <= a:
        return {"ok": False, "error": "The end date must be after the anchor."}
    err = _check_range(a, e)
    if err:
        return {"ok": False, "error": err}
    f = _measure_fn(spec["measure"])
    base = f(a)
    steps = spec["steps"]
    # "HIGH"/"LOW": the designation is the first projected turn. "ANCHOR_HIGH"/"ANCHOR_LOW": the anchor itself is that
    # turn, so the first projected turn is the opposite. The article's wording allows either reading.
    designation = str(first_polarity).upper().replace(" ", "_")
    if designation not in ("HIGH", "LOW", "ANCHOR_HIGH", "ANCHOR_LOW"):
        designation = "HIGH"
    if designation.startswith("ANCHOR_"):
        pol = "LOW" if designation == "ANCHOR_HIGH" else "HIGH"
    else:
        pol = designation
    rows: List[Dict[str, Any]] = []
    t, cum, k = a, 0, 0
    step_td = timedelta(hours=3 if spec["measure"] == "moon" else 6)
    while len(rows) < max_rows:
        inc = steps[k % len(steps)]
        cum += inc
        target = (base + cum) % 360.0
        hit = de.solve_crossing(f, target, t, step_td, limit=e + timedelta(days=1))
        if hit is None or hit > e:
            break
        k += 1
        t = hit
        row: Dict[str, Any] = {
            "seq": k, "increment_deg": inc, "cumulative_deg": cum, "target_lon_deg": round(target, 6),
            "datetime_local": hit.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S"), "polarity": pol,
        }
        if spec["master_deg"]:
            row["master_cycle_pct"] = round(100.0 * (cum % spec["master_deg"]) / spec["master_deg"], 2)
            row["master_cycle_complete"] = cum % spec["master_deg"] == 0
        if spec["measure"] == "moon":
            mlon_trop, mlat = de.moon_tropical(hit)
            row["moon_lat_deg"] = round(mlat, 6)
            d_sid = min(target % 360, 360 - target % 360)
            d_trop = min(mlon_trop % 360, 360 - mlon_trop % 360)
            row["dist_0_aries_sidereal_deg"] = round(d_sid, 4)
            row["dist_0_aries_tropical_deg"] = round(d_trop, 4)
            near = min(d_sid, d_trop)
            row["inversion_zone"] = ("0° Aries within tolerance" if tolerance_deg is not None and near <= tolerance_deg else "")
        else:
            mlat = de.helio("mercury", hit)[1]
            row["mercury_helio_lat_deg"] = round(mlat, 4)
            if spec["zone"]:
                nl = _nearest_level(mlat, _SM_LEVELS if spec["zone"] == "saint_marie" else _MAM_LEVELS)
                row["nearest_zone"] = nl["level"]
                row["zone_distance_deg"] = nl["distance_deg"]
                row["inversion_zone"] = ("permitted (within your tolerance)"
                                         if tolerance_deg is not None and nl["distance_deg"] <= tolerance_deg else "")
        rows.append(row)
        pol = "LOW" if pol == "HIGH" else "HIGH"
    return {
        "ok": True, "clock": clock, "name": spec["name"], "role": spec["role"], "steps": list(steps),
        "measure": spec["measure"], "anchor_local": a.strftime("%Y-%m-%d %H:%M:%S"), "time_zone": tz.key,
        "anchor_lon_deg": round(base, 6), "master_note": spec["master_note"], "zone_note": ZONE_NOTES[spec["zone"]],
        "tolerance_deg": tolerance_deg, "designation": designation,
        "first_polarity": rows[0]["polarity"] if rows else pol,
        "polarity_note": "The article: each schedule starts from a selected anchor and a starting HIGH or LOW designation, "
                         "then alternates. The wording allows the designation to mean the anchor or the first projected "
                         "turn; " + (f"here the anchor is the {designation[7:]}, so the first projected turn is the opposite."
                                     if designation.startswith("ANCHOR_") else
                                     f"here the first projected turn is the {designation}."),
        "frame_note": _frame_note(spec["measure"]), "rows": rows, "truncated": len(rows) >= max_rows,
    }


def _frame_note(measure: str) -> str:
    if measure == "moon":
        return ("Moon: DE421 geocentric, sidereal (mean ecliptic of date minus mean Lahiri ayanamsa). "
                "Reproduces the article's Lunar Time Cycle table to the minute.")
    return ("Heliocentric, DE421, light-time corrected, true ecliptic and equinox of date. "
            "Reproduces the article's Mercury table to within one second.")


# ── Lunar Time Cycle CSV (article's own columns) ──
def lunar_time_cycle(anchor: str, end: str, tz_label: str = "Eastern") -> Dict[str, Any]:
    res = clock_schedule("lunar_time_cycle", anchor, end, tz_label)
    if not res.get("ok"):
        return res
    out = []
    for r in res["rows"]:
        dt = datetime.strptime(r["datetime_local"], "%Y-%m-%d %H:%M:%S")
        out.append({
            "seq": r["seq"], "increment_deg": r["increment_deg"], "cumulative_deg": r["cumulative_deg"],
            "target_sidereal_lon_deg": f"{r['target_lon_deg']:.6f}",
            "datetime_local": f"{dt.month}/{dt.day}/{dt.year} {dt.hour}:{dt.minute:02d}",
            "moon_lat_deg": f"{r['moon_lat_deg']:.6f}",
        })
    res["csv_rows"] = out
    res["csv"] = to_csv(out)
    return res


# ── Cardinal Cross tables ──
def cardinal_cross(body: str, anchor: str, end: str, tz_label: str = "Mountain", first_45_label: str = "high",
                   anchor_lon: Optional[float] = None) -> Dict[str, Any]:
    """Mercury: heliocentric tropical, 15-deg steps, HIGH/LOW labels alternating on the 45-deg multiples (as in the
    article's table). Moon: sidereal, 45-deg steps labelled by harmonic (0..315), 90-deg points flagged."""
    try:
        a = parse_local(anchor, tz_label)
        e = parse_local(end, tz_label)
    except ValueError:
        return {"ok": False, "error": "Dates must be YYYY-MM-DD or YYYY-MM-DD HH:MM."}
    if e <= a:
        return {"ok": False, "error": "The end date must be after the anchor."}
    err = _check_range(a, e)
    if err:
        return {"ok": False, "error": err}
    tz = _zone(tz_label)
    body = body.lower()
    if body == "mercury":
        f, step, step_td, frame = (lambda t: de.helio("mercury", t)[0]), 15, timedelta(hours=6), "tropical"
    elif body == "moon":
        f, step, step_td, frame = (lambda t: de.moon_sidereal(t)[0]), 45, timedelta(hours=3), "sidereal"
    else:
        return {"ok": False, "error": "Body must be mercury or moon."}
    base = float(anchor_lon) % 360.0 if anchor_lon not in (None, "") else f(a)
    lab = str(first_45_label).lower()
    lab = lab if lab in ("high", "low") else "high"
    # An entered anchor longitude is itself the 0-deg row (as in the article's Moon table); a computed one is the anchor.
    rows, t, cum = [], a, (-step if anchor_lon not in (None, "") else 0)
    while len(rows) < 3000:
        cum += step
        target = (base + cum) % 360.0
        hit = de.solve_crossing(f, target, t, step_td, limit=e + timedelta(days=1))
        if hit is None or hit > e:
            break
        t = hit
        loc = hit.astimezone(tz)
        r = {"seq": len(rows) + 1, "increment_deg": step if cum > 0 else 0, "cumulative_deg": cum,
             f"target_{frame}_lon_deg": round(target, 6),
             "date_local": loc.strftime("%Y-%m-%d"), "time_local": loc.strftime("%H:%M:%S")}
        if body == "mercury":
            if cum % 45 == 0:
                n = cum // 45
                r["label"] = lab if n % 2 == 1 else ("low" if lab == "high" else "high")
                r["cardinal_90"] = cum % 90 == 0
            else:
                r["label"] = ""
                r["cardinal_90"] = False
        else:
            r["harmonic"] = f"{cum % 360}°"
            r["cardinal_90"] = cum % 90 == 0
            r["moon_lat_deg"] = round(de.moon_sidereal(hit)[1], 6)
        rows.append(r)
    return {"ok": True, "body": body, "frame": frame, "anchor_local": a.strftime("%Y-%m-%d %H:%M:%S"),
            "anchor_lon_deg": round(base, 6), "anchor_lon_source": "entered" if anchor_lon not in (None, "") else "computed",
            "time_zone": tz.key, "step_deg": step, "rows": rows, "frame_note": _frame_note("moon" if body == "moon" else "mercury"),
            "label_note": ("Labels follow the article's Mercury table: HIGH/LOW alternate on each 45-deg multiple, starting "
                           "with your choice for 45 deg." if body == "mercury" else
                           "The article gives 90-deg lunar points particular attention for comparison with Mercury's 90-deg dates.")}


# ── Master Time Factor 22-day count ──
def count_22(anchor_date: str, end_date: str) -> Dict[str, Any]:
    try:
        a = date.fromisoformat(anchor_date[:10])
        e = date.fromisoformat(end_date[:10])
    except ValueError:
        return {"ok": False, "error": "Dates must be YYYY-MM-DD."}
    rows, k = [], 1
    while a + timedelta(days=22 * k) <= e and k <= 500:
        d = a + timedelta(days=22 * k)
        rows.append({"count": k, "calendar_days": 22 * k, "date": d.isoformat(), "weekday": d.strftime("%a")})
        k += 1
    return {"ok": True, "anchor": a.isoformat(), "rows": rows,
            "note": "Article: 22 = Mercury's approx. 88-day orbit / 4. A count is a warning window, not a command to buy or sell."}


# ── pi/4 Time Pivot Projector ──
MULTIPLIERS = (0.1, 0.01, 0.001, 0.0001)


def find_pivots(bars: List[Dict[str, Any]], strength: int, since: Optional[str] = None) -> List[Dict[str, Any]]:
    """A pivot high is a bar whose high exceeds the highs of the `strength` bars on each side (low: mirror image).
    Comparisons are strict, so equal extremes inside the window disqualify both bars. The article does not specify
    tie handling."""
    n = max(1, int(strength))
    rows = [b for b in bars if b.get("h") is not None and b.get("l") is not None]
    out = []
    for i in range(n, len(rows) - n):
        d = str(rows[i]["t"])[:10]
        if since and d < since:
            continue
        hi, lo = float(rows[i]["h"]), float(rows[i]["l"])
        left = rows[i - n:i]
        right = rows[i + 1:i + n + 1]
        if all(hi > float(b["h"]) for b in left) and all(hi > float(b["h"]) for b in right):
            out.append({"date": d, "type": "HIGH", "price": hi})
        if all(lo < float(b["l"]) for b in left) and all(lo < float(b["l"]) for b in right):
            out.append({"date": d, "type": "LOW", "price": lo})
    return out


def project(pivots: List[Dict[str, Any]], multiplier: float, max_cycle: int, mode: str = "days",
            even_only: bool = False, sort_by: str = "pivot", only_pivot: Optional[str] = None,
            cluster_days: Optional[float] = None) -> Dict[str, Any]:
    """Projected time = adjusted price x cycle x pi/4 (adjusted price = pivot price x multiplier).
    Days mode reads the result as calendar days; Hours mode reads it as hours and divides by 24.
    Future datetime = pivot date at 00:00 + projected days (fractional days give a time of day)."""
    try:
        multiplier = float(multiplier)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Choose a multiplier."}
    if multiplier not in MULTIPLIERS:
        return {"ok": False, "error": "The multiplier must be 0.1, 0.01, 0.001 or 0.0001."}
    mode = "hours" if str(mode).lower().startswith("h") else "days"
    max_cycle = max(1, min(int(max_cycle or 8), 64))
    cycles = [c for c in range(1, max_cycle + 1) if (c % 2 == 0 or not even_only)]
    rows = []
    for p in pivots:
        if only_pivot and f"{p['date']} {p['type']}" != only_pivot and p["date"] != only_pivot:
            continue
        adj = float(p["price"]) * multiplier
        base = datetime.combine(date.fromisoformat(p["date"]), time(0, 0))
        for c in cycles:
            val = adj * c * math.pi / 4.0
            days = val / 24.0 if mode == "hours" else val
            fut = base + timedelta(seconds=math.floor(days * 86400.0))  # whole seconds, truncated as in the article's table
            rows.append({
                "pivot_date": p["date"], "pivot_type": p["type"], "pivot_price": round(float(p["price"]), 4),
                "adjusted_price": round(adj, 6), "cycle": c, "degrees": 45 * c, "radians": f"{c}π/4",
                "result": round(val, 6), "unit": mode, "calendar_days": round(days, 6),
                "future_datetime": fut.strftime("%Y-%m-%d %H:%M:%S"),
            })
    key = (lambda r: (r["future_datetime"], r["pivot_date"])) if sort_by == "future" else (lambda r: (r["pivot_date"], r["cycle"]))
    rows.sort(key=key)
    if cluster_days and float(cluster_days) > 0:
        _mark_clusters(rows, float(cluster_days))
    return {"ok": True, "rows": rows, "multiplier": multiplier, "mode": mode, "cycles": cycles,
            "sort_by": sort_by, "cluster_days": cluster_days,
            "formula": "Adjusted price x Cycle x pi/4; Days mode = calendar days; Hours mode = hours / 24.",
            "note": "Projected dates are research windows, not guaranteed reversal dates (article)."}


def _mark_clusters(rows: List[Dict[str, Any]], window_days: float) -> None:
    """Group projections whose future datetimes lie within `window_days` of the previous one (your window), counting
    distinct source pivots. The article recommends sorting by future date to expose clusters; it gives no window."""
    order = sorted(range(len(rows)), key=lambda i: rows[i]["future_datetime"])
    cid, prev, members = 0, None, []

    def close(ms):
        pivs = {(rows[i]["pivot_date"], rows[i]["pivot_type"]) for i in ms}
        for i in ms:
            rows[i]["cluster"] = cid if len(pivs) > 1 else ""
            rows[i]["cluster_pivots"] = len(pivs) if len(pivs) > 1 else ""

    for i in order:
        t = datetime.strptime(rows[i]["future_datetime"], "%Y-%m-%d %H:%M:%S")
        if prev is not None and (t - prev).total_seconds() / 86400.0 > window_days:
            close(members)
            cid += 1
            members = []
        members.append(i)
        prev = t
    if members:
        close(members)


# ── convergence across clocks ──
def convergence(schedules: List[Dict[str, Any]], window_hours: float) -> Dict[str, Any]:
    """Groups turns from different clocks that all fall within `window_hours` of the group's first turn. The window is your
    setting; the article stresses independent agreement but states no width."""
    ev = []
    for s in schedules:
        for r in s.get("rows", []):
            ev.append((datetime.strptime(r["datetime_local"], "%Y-%m-%d %H:%M:%S"), s["name"], r["polarity"], r["seq"],
                       s.get("measure", s["name"])))
    ev.sort()
    groups, cur = [], []
    for e in ev:
        if cur and (e[0] - cur[0][0]).total_seconds() / 3600.0 > window_hours:
            groups.append(cur)
            cur = []
        cur.append(e)
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        clocks = sorted({x[1] for x in g})
        if len(clocks) < 2:
            continue
        out.append({"start": g[0][0].strftime("%Y-%m-%d %H:%M"), "end": g[-1][0].strftime("%Y-%m-%d %H:%M"),
                    "span_hours": round((g[-1][0] - g[0][0]).total_seconds() / 3600.0, 1), "clocks": len(clocks),
                    "independent_measures": len({x[4] for x in g}),
                    "members": "; ".join(f"{x[1]} #{x[3]} {x[2]} {x[0].strftime('%m-%d %H:%M')}" for x in g)})
    out.sort(key=lambda r: (-r["independent_measures"], -r["clocks"], r["start"]))
    return {"ok": True, "window_hours": window_hours, "clusters": out,
            "note": "A cluster holds turns that all fall within your window of its first turn. 'Independent measures' counts "
                    "distinct measurements (Mercury, Mercury-Venus, Mercury-Mars, Moon): the article stresses that "
                    "agreement matters because the methods are independent, and the three Mercury-only clocks share "
                    "one measurement."}


def hierarchy_context(schedules: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """For each turn of a faster wheel in the article's hierarchy, show the most recent turn of the next slower wheel.
    No countertrend label is applied: the article gives no exact rule, so the comparison is left to the researcher."""
    out = []
    chain = [c for c in HIERARCHY if c in schedules and schedules[c].get("ok")]
    for slow, fast in zip(chain, chain[1:]):
        srows = schedules[slow]["rows"]
        for r in schedules[fast]["rows"]:
            prior = [s for s in srows if s["datetime_local"] <= r["datetime_local"]]
            last = prior[-1] if prior else None
            out.append({"faster_wheel": schedules[fast]["name"], "turn": r["datetime_local"][:16], "polarity": r["polarity"],
                        "slower_wheel": schedules[slow]["name"],
                        "slower_last_turn": last["datetime_local"][:16] if last else "",
                        "slower_last_polarity": last["polarity"] if last else ""})
    return out


# ── market data ──
# SPX and ES are not available from Alpaca, and the platform's Tastytrade feed is not entitled to SPX index data.
# They load from Yahoo Finance's daily chart history, the source the article's own projector uses.
YAHOO_SYMBOLS = {"SPX": "^GSPC", "^GSPC": "^GSPC", "$SPX": "^GSPC", "ES": "ES=F", "/ES": "ES=F", "ES=F": "ES=F"}
YAHOO_LABELS = {"^GSPC": "S&P 500 cash index (Yahoo Finance ^GSPC)", "ES=F": "E-mini S&P 500 continuous front month (Yahoo Finance ES=F)"}


def _yahoo_bars(ysym: str, start: datetime, end: datetime) -> List[Dict[str, Any]]:
    import requests
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}",
                     params={"period1": int(start.timestamp()), "period2": int(end.timestamp()) + 86400, "interval": "1d"},
                     headers={"User-Agent": "Mozilla/5.0 SigmalyticAstro/1.0"}, timeout=15)
    if not r.ok:
        raise ValueError(f"Yahoo Finance HTTP {r.status_code}")
    res = ((r.json() or {}).get("chart") or {}).get("result") or []
    if not res:
        raise ValueError("Yahoo Finance returned no data")
    ts = res[0].get("timestamp") or []
    q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
    col = lambda k: q.get(k) or [None] * len(ts)
    o, h, l, c, v = col("open"), col("high"), col("low"), col("close"), col("volume")
    et = ZoneInfo("America/New_York")
    out = []
    for i, t in enumerate(ts):
        if h[i] is None or l[i] is None:
            continue
        out.append({"t": datetime.fromtimestamp(t, timezone.utc).astimezone(et).date().isoformat(),
                    "o": o[i], "h": float(h[i]), "l": float(l[i]), "c": c[i], "v": v[i]})
    return out


def fetch_bars(symbol: str, years: int = 3) -> List[Dict[str, Any]]:
    sym = symbol.strip().upper()
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=int(365.25 * years) + 5)
    if sym in ("BTC", "BTC/USD", "BTCUSD"):
        return _crypto_bars("BTC/USD", start, end)
    if sym in YAHOO_SYMBOLS:
        return _yahoo_bars(YAHOO_SYMBOLS[sym], start, end)
    from backend import broker_market_data as bmd
    return bmd.fetch_daily_bars([sym], start, end).get(sym) or []


def _crypto_bars(pair: str, start: datetime, end: datetime) -> List[Dict[str, Any]]:
    import requests
    from backend import broker_market_data as bmd
    out, token = [], None
    for _ in range(20):
        params = {"symbols": pair, "timeframe": "1Day", "start": start.strftime("%Y-%m-%dT00:00:00Z"),
                  "end": end.strftime("%Y-%m-%dT23:59:59Z"), "limit": "10000", "sort": "asc"}
        if token:
            params["page_token"] = token
        try:
            r = requests.get(f"{bmd.BASE}/v1beta3/crypto/us/bars", headers=bmd._headers(), params=params, timeout=25)
            if r.status_code != 200:
                break
            body = r.json()
        except Exception:
            break
        out.extend((body.get("bars") or {}).get(pair) or [])
        token = body.get("next_page_token")
        if not token:
            break
    return out


def to_csv(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return ""
    cols = list(rows[0].keys())
    for r in rows[1:]:
        for k in r:
            if k not in cols:
                cols.append(k)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


# ── single entry point for the admin endpoint ──
MAX_SPAN_DAYS = 3 * 366


def _span_ok(anchor: str, end: str) -> Optional[str]:
    try:
        a = date.fromisoformat(str(anchor).strip()[:10])
        e = date.fromisoformat(str(end).strip()[:10])
    except ValueError:
        return "Dates must be YYYY-MM-DD or YYYY-MM-DD HH:MM."
    if (e - a).days > MAX_SPAN_DAYS:
        return "Keep the span to three years or less per run."
    return None


def _tol(v) -> Optional[float]:
    try:
        return None if v in (None, "") else max(0.0, float(v))
    except (TypeError, ValueError):
        return None


def parse_manual_pivots(text: str) -> List[Dict[str, Any]]:
    """Lines of 'YYYY-MM-DD, HIGH|LOW, price'."""
    out = []
    for line in str(text or "").splitlines():
        parts = [x.strip() for x in line.replace(";", ",").replace("\t", ",").split(",") if x.strip()]
        if len(parts) < 3:
            continue
        try:
            d = date.fromisoformat(parts[0]).isoformat()
            typ = parts[1].upper()
            price = float(parts[2].replace("$", "").replace(" ", "").replace("_", "")) if "," not in parts[2] else None
        except ValueError:
            continue
        if typ in ("H", "HIGH", "L", "LOW") and price:
            out.append({"date": d, "type": "HIGH" if typ.startswith("H") else "LOW", "price": price})
    return out


def run(p: Dict[str, Any]) -> Dict[str, Any]:
    tool = str(p.get("tool") or "")
    tz = str(p.get("tz") or "Eastern")
    if tool in ("clock", "clocks", "lunar", "cardinal"):
        err = _span_ok(p.get("anchor", ""), p.get("end", ""))
        if err:
            return {"ok": False, "error": err}
    if tool == "clock":
        return clock_schedule(str(p.get("clock")), p["anchor"], p["end"], tz, str(p.get("first_polarity") or "HIGH"),
                              _tol(p.get("tolerance")))
    if tool == "clocks":
        keys = [k for k in (p.get("clocks") or list(CLOCKS)) if k in CLOCKS]
        anchors = p.get("anchors") or {}
        pols = p.get("polarities") or {}
        sched = {}
        for k in keys:
            anc = str(anchors.get(k) or p["anchor"])
            err = _span_ok(anc, p["end"])
            sched[k] = {"ok": False, "error": err, "name": CLOCKS[k]["name"], "rows": []} if err else \
                clock_schedule(k, anc, p["end"], tz, str(pols.get(k) or p.get("first_polarity") or "HIGH"), _tol(p.get("tolerance")))
        good = [s for s in sched.values() if s.get("ok")]
        win = _tol(p.get("window_hours"))
        out = {"ok": bool(good), "schedules": sched, "hierarchy": hierarchy_context(sched),
               "convergence": convergence(good, win) if win else None}
        if not good:
            out["error"] = "; ".join(f"{s['name']}: {s.get('error')}" for s in sched.values())
        if p.get("symbol"):
            out["bars"] = [{"t": str(b["t"])[:10], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"]}
                           for b in fetch_bars(str(p["symbol"]), max(1, min(int(p.get("years") or 2), 10)))]
            out["symbol"] = str(p["symbol"]).upper()
        return out
    if tool == "lunar":
        return lunar_time_cycle(p["anchor"], p["end"], tz)
    if tool == "cardinal":
        return cardinal_cross(str(p.get("body") or "mercury"), p["anchor"], p["end"], tz,
                              str(p.get("first_label") or "high"), p.get("anchor_lon"))
    if tool == "count22":
        return count_22(str(p.get("anchor") or ""), str(p.get("end") or ""))
    if tool == "projector":
        manual = parse_manual_pivots(p.get("manual_pivots") or "")
        src_label = "typed"
        detected: List[Dict[str, Any]] = []
        sym = str(p.get("symbol") or "").strip().upper()
        if sym:
            try:
                bars = fetch_bars(sym, max(1, min(int(p.get("years") or 2), 15)))
            except Exception as exc:
                return {"ok": False, "error": f"Could not load {sym} daily bars: {str(exc)[:160]}"}
            if not bars:
                return {"ok": False, "error": f"No daily bars returned for {sym}."}
            src_label = (YAHOO_LABELS[YAHOO_SYMBOLS[sym]] + " daily bars") if sym in YAHOO_SYMBOLS else f"{sym} daily bars"
            detected = find_pivots(bars, int(p.get("strength") or 10), (str(p.get("since") or "") or None))
        pivots = sorted(detected + manual, key=lambda x: (x["date"], x["type"]))
        if not pivots:
            return {"ok": False, "error": "No pivots: enter a symbol or type pivots as YYYY-MM-DD, HIGH|LOW, price."}
        res = project(pivots, p.get("multiplier"), int(p.get("max_cycle") or 8), str(p.get("mode") or "days"),
                      bool(p.get("even_only")), str(p.get("sort_by") or "pivot"), (str(p.get("only_pivot") or "") or None),
                      _tol(p.get("cluster_days")))
        if res.get("ok"):
            res["pivots"] = [{**x, "adjusted_price": round(x["price"] * float(p.get("multiplier")), 6),
                              "source": "typed" if x in manual else src_label} for x in pivots]
            res["symbol"] = sym
            res["data_note"] = ("SPY is the ETF (about one tenth of SPX), so its multiplier scale differs from the article's SPX "
                                "examples. Enter SPX as the symbol to work in the article's scale.") if sym == "SPY" else ""
        return res
    return {"ok": False, "error": f"Unknown tool '{tool}'."}
