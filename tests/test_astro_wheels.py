"""The Astro Hub timing tools must reproduce the tables published in Michael Chalek's TradersWorld article
(Oct-Dec 2026). Expected values below are copied from the article's figures."""
import math
from datetime import datetime, timedelta

import pytest

pytest.importorskip("jplephem")
pytest.importorskip("de421")

from backend import astro_de421 as de
from backend import astro_wheels as w


# Heliocentric Mercury table, anchor June 2, 2026 (Mountain time), 15-degree steps.
MERCURY_ROWS = {
    1: ("2026-06-06", "00:13:56", ""), 3: ("2026-06-14", "07:46:06", "high"), 6: ("2026-06-29", "18:10:03", "low"),
    9: ("2026-07-15", "11:11:50", "high"), 12: ("2026-07-27", "21:21:25", "low"), 18: ("2026-08-13", "12:42:28", "low"),
    24: ("2026-08-29", "11:14:09", "low"), 27: ("2026-09-10", "06:59:47", "high"), 33: ("2026-10-11", "10:25:50", "high"),
}


def test_mercury_anchor_longitude():
    lon, _ = de.helio("mercury", w.parse_local("2026-06-02 12:00", "Mountain"))
    assert abs(lon - 163.859781) < 1e-4


def test_mercury_cardinal_cross_matches_article_within_one_second():
    res = w.cardinal_cross("mercury", "2026-06-02 12:00", "2026-10-12", "Mountain", "high")
    assert res["ok"]
    by_seq = {r["seq"]: r for r in res["rows"]}
    for seq, (d, t, label) in MERCURY_ROWS.items():
        r = by_seq[seq]
        got = datetime.strptime(f"{r['date_local']} {r['time_local']}", "%Y-%m-%d %H:%M:%S")
        want = datetime.strptime(f"{d} {t}", "%Y-%m-%d %H:%M:%S")
        assert abs((got - want).total_seconds()) <= 1, (seq, got, want)
        assert r["label"] == label


# Lunar Time Cycle example CSV (Figure 3): seq, increment, cumulative, target sidereal longitude, local time, latitude.
LUNAR_ROWS = [
    (61, 73, 5125, 200.631875, "2026-05-01 18:20", -4.672454),
    (62, 79, 5204, 279.631875, "2026-05-08 09:06", -2.683206),
    (65, 97, 5473, 188.631875, "2026-05-28 00:31", -4.266951),
    (72, 79, 6046, 41.631875, "2026-07-11 02:12", 5.132952),
    (77, 79, 6467, 102.631875, "2026-08-11 13:52", 2.058795),
    (84, 89, 7060, 335.631875, "2026-09-26 04:08", 2.62448),
    (87, 79, 7309, 224.631875, "2026-10-14 12:30", -5.011134),
    (90, 97, 7578, 133.631875, "2026-11-03 15:28", -0.960022),
]


def test_lunar_time_cycle_rows_match_article_minute_and_latitude():
    f = lambda t: de.moon_sidereal(t)[0]
    for seq, inc, cum, target, local, lat in LUNAR_ROWS:
        want = w.parse_local(local, "Mountain")
        hit = de.solve_crossing(f, target, want - timedelta(days=2), timedelta(hours=3))
        assert -1 <= (hit - want).total_seconds() < 61, (seq, hit, want)
        assert abs(de.moon_sidereal(hit)[1] - lat) < 5e-5
        assert w.CLOCKS["lunar_time_cycle"]["steps"][(seq - 1) % 5] == inc


def test_lunar_time_cycle_sequence_and_csv_columns():
    res = w.lunar_time_cycle("2026-05-01 18:20", "2026-06-10", "Mountain")
    assert res["ok"]
    assert [r["increment_deg"] for r in res["csv_rows"][:6]] == [73, 79, 83, 89, 97, 73]
    assert res["csv"].splitlines()[0] == "seq,increment_deg,cumulative_deg,target_sidereal_lon_deg,datetime_local,moon_lat_deg"


def test_moon_45_degree_table_dates():
    res = w.cardinal_cross("moon", "2026-05-20", "2026-07-20", "Eastern", anchor_lon=116.6767)
    assert res["ok"]
    dates = [r["date_local"] for r in res["rows"]]
    for d in ("2026-05-22", "2026-05-25", "2026-05-29", "2026-06-02", "2026-06-06", "2026-06-09", "2026-06-12",
              "2026-06-15", "2026-06-18", "2026-06-22", "2026-06-25", "2026-06-29", "2026-07-03", "2026-07-06"):
        assert d in dates


def test_pi_over_4_examples():
    # 7,620 x 0.001 x cycle 4 x pi/4 = 23.94 calendar days (Days mode)
    r = w.project([{"date": "2026-06-02", "type": "HIGH", "price": 7620}], 0.001, 4, "days")["rows"]
    assert round([x for x in r if x["cycle"] == 4][0]["calendar_days"], 2) == 23.94
    # 7,620 x 0.01 x cycle 4 x pi/4 = 239.39 hours -> 9.97 days (Hours mode)
    r = w.project([{"date": "2026-06-02", "type": "HIGH", "price": 7620}], 0.01, 4, "hours")["rows"]
    c4 = [x for x in r if x["cycle"] == 4][0]
    assert round(c4["result"], 2) == 239.39 and round(c4["calendar_days"], 2) == 9.97
    # Projection table screenshot (SPX, multiplier 0.001, Days mode): pivot, price, cycle -> future date and time
    piv = [{"date": "2025-10-09", "type": "HIGH", "price": 6764.58}, {"date": "2025-10-10", "type": "LOW", "price": 6550.78},
           {"date": "2025-10-29", "type": "HIGH", "price": 6920.34}]
    got = {(r["pivot_date"], r["cycle"]): r["future_datetime"] for r in w.project(piv, 0.001, 8, "days")["rows"]}
    assert got[("2025-10-09", 1)] == "2025-10-14 07:30:33"
    assert got[("2025-10-10", 1)] == "2025-10-15 03:28:45"
    assert got[("2025-10-09", 2)] == "2025-10-19 15:01:07"
    assert got[("2025-10-10", 2)] == "2025-10-20 06:57:30"
    assert got[("2025-10-29", 1)] == "2025-11-03 10:26:43"
    assert got[("2025-10-10", 8)] == "2025-11-20 03:50:03"


def test_even_only_and_sorting_and_clusters():
    piv = [{"date": "2026-01-02", "type": "LOW", "price": 6000}, {"date": "2026-02-02", "type": "HIGH", "price": 6900}]
    res = w.project(piv, 0.01, 8, "days", even_only=True, sort_by="future", cluster_days=3)
    assert res["cycles"] == [2, 4, 6, 8]
    fut = [r["future_datetime"] for r in res["rows"]]
    assert fut == sorted(fut)
    assert all("cluster" in r for r in res["rows"])


def test_find_pivots_strength():
    bars = [{"t": f"2026-01-{i + 1:02d}", "h": h, "l": h - 1} for i, h in enumerate([1, 2, 5, 2, 1, 0.5, 1, 2])]
    piv = w.find_pivots(bars, 2)
    assert {"date": "2026-01-03", "type": "HIGH", "price": 5} in piv
    assert {"date": "2026-01-06", "type": "LOW", "price": -0.5} in piv


def test_clock_steps_polarity_and_master_cycles():
    res = w.clock_schedule("lone_aviator", "2026-06-02 12:00", "2026-07-15", "Mountain", "LOW", tolerance_deg=0.5)
    assert res["ok"]
    rows = res["rows"]
    assert [r["increment_deg"] for r in rows[:4]] == [12, 18, 12, 18]
    assert [r["polarity"] for r in rows[:3]] == ["LOW", "HIGH", "LOW"]
    assert all(r.get("inversion_zone", "") == "" for r in rows)  # no Lone Aviator zone established
    for key, total in (("saint_marie_2p", 6840), ("saint_marie_1p", 11250), ("mam_1p", 8280), ("lone_aviator", 15120)):
        c = w.CLOCKS[key]
        assert c["master_deg"] == total and total % sum(c["steps"]) == 0


def test_clock_two_planet_and_zone_distance():
    res = w.clock_schedule("saint_marie_2p", "2026-06-02 12:00", "2026-09-01", "Eastern")
    assert res["ok"] and res["rows"]
    r = res["rows"][0]
    assert r["increment_deg"] == 24 and "zone_distance_deg" in r and r["inversion_zone"] == ""
    # the solved time really is the target angle
    t = w.parse_local(r["datetime_local"], "Eastern")
    assert abs(((de.mercury_minus("venus", t) - r["target_lon_deg"] + 180) % 360) - 180) < 1e-3


def test_convergence_groups_distinct_clocks():
    a = {"name": "A", "rows": [{"datetime_local": "2026-06-10 10:00:00", "polarity": "HIGH", "seq": 1}]}
    b = {"name": "B", "rows": [{"datetime_local": "2026-06-10 20:00:00", "polarity": "LOW", "seq": 4}]}
    c = {"name": "C", "rows": [{"datetime_local": "2026-06-20 20:00:00", "polarity": "LOW", "seq": 2}]}
    res = w.convergence([a, b, c], 24)
    assert len(res["clusters"]) == 1 and res["clusters"][0]["clocks"] == 2


def test_out_of_range_rejected():
    assert not w.clock_schedule("mam_1p", "1850-01-01", "1851-01-01")["ok"]


def test_astro_tab_has_the_timing_card_and_callbacks(monkeypatch):
    import os
    import sys
    monkeypatch.setenv("SIGMALYTIC_ADMIN_EMAILS", "admin@example.com")
    monkeypatch.setenv("ASTRO_RESEARCH_EMAILS", "admin@example.com")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend"))
    import app as dash_app

    def ids(x, out):
        if getattr(x, "id", None):
            out.append(x.id)
        ch = getattr(x, "children", None)
        for c in (ch if isinstance(ch, list) else [ch]):
            if c is not None and not isinstance(c, (str, int, float)):
                ids(c, out)
        return out

    found = set(ids(dash_app.build_astro_tab({"email": "admin@example.com"}), []))
    assert {"aw-tool", "aw-anchor", "aw-end", "aw-tz", "aw-pol", "aw-clocks", "aw-tol", "aw-win", "aw-run", "aw-dl-btn",
            "aw-download", "aw-csv", "aw-result", "aw-p-mult", "aw-p-manual", "astro-run-btn"} <= found
    src = open(dash_app.__file__).read()
    assert '"wheels", session, payload' in src and "def handle_astro_wheels" in src
    assert "restricted" in dash_app.build_astro_tab({"email": "other@example.com"}).children


def test_endpoint_is_owner_gated_in_source():
    import os
    src = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "backend", "main.py")).read()
    i = src.index('@app.post("/api/admin/astro-research/wheels")')
    block = src[i:i + 900]
    assert "require_admin" in block and "is_owner(_admin)" in block and "astro_wheels.run" in block


def test_anchor_designation_flips_the_first_turn():
    a = w.clock_schedule("lone_aviator", "2026-06-02 12:00", "2026-06-20", "Mountain", "ANCHOR_HIGH")
    b = w.clock_schedule("lone_aviator", "2026-06-02 12:00", "2026-06-20", "Mountain", "LOW")
    assert [r["polarity"] for r in a["rows"]] == [r["polarity"] for r in b["rows"]]
    assert a["rows"][0]["polarity"] == "LOW" and "anchor is the HIGH" in a["polarity_note"]
    assert "first projected turn is the LOW" in b["polarity_note"]


def test_per_clock_anchor_lines_accept_anchor_designation():
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend"))
    import astro_wheels_ui as ui
    anchors, pols = ui.parse_anchor_lines("mam_1p = 2026-04-07 16:00, ANCHOR LOW\nlone_aviator = 2026-05-01, high")
    assert anchors == {"mam_1p": "2026-04-07 16:00", "lone_aviator": "2026-05-01"}
    assert pols == {"mam_1p": "ANCHOR_LOW", "lone_aviator": "HIGH"}


def test_entered_moon_anchor_row_has_zero_increment_and_spy_note_only_for_spy():
    res = w.cardinal_cross("moon", "2026-05-20", "2026-06-01", "Eastern", anchor_lon=116.6767)
    assert res["rows"][0]["increment_deg"] == 0 and res["rows"][1]["increment_deg"] == 45
    typed = w.run({"tool": "projector", "symbol": "", "manual_pivots": "2025-10-09, HIGH, 6764.58", "multiplier": 0.001})
    assert typed["ok"] and typed["data_note"] == ""


def test_spx_and_es_load_from_yahoo_and_find_pivots(monkeypatch):
    import requests
    from datetime import date as _d, datetime as _dt, timedelta as _td, timezone as _tz
    days = [_d(2025, 6, 2) + _td(days=i) for i in range(200)]
    days = [d for d in days if d.weekday() < 5]
    highs = [6000 + 300 * math.sin(i / 9) for i in range(len(days))]
    seen = []

    class R:
        ok = True
        def json(self):
            return {"chart": {"result": [{"timestamp": [int(_dt(d.year, d.month, d.day, 14, 30, tzinfo=_tz.utc).timestamp()) for d in days],
                                          "indicators": {"quote": [{"open": highs, "close": highs, "volume": [0] * len(days),
                                                                    "high": [h + 20 for h in highs], "low": [h - 20 for h in highs]}]}}]}}

    def fake_get(url, params=None, headers=None, timeout=None):
        seen.append(url)
        return R()
    monkeypatch.setattr(requests, "get", fake_get)
    res = w.run({"tool": "projector", "symbol": "SPX", "years": 1, "strength": 10, "multiplier": 0.001, "max_cycle": 2})
    assert res["ok"] and seen[-1].endswith("/chart/^GSPC")
    assert res["pivots"] and all(p["source"].startswith("S&P 500 cash index (Yahoo Finance ^GSPC)") for p in res["pivots"])
    assert {p["type"] for p in res["pivots"]} == {"HIGH", "LOW"} and res["data_note"] == ""
    assert all(5600 < p["price"] < 6400 for p in res["pivots"])
    w.fetch_bars("ES", 1)
    assert seen[-1].endswith("/chart/ES=F")
    monkeypatch.setattr(requests, "get", lambda *a, **k: type("X", (), {"ok": False, "status_code": 429})())
    bad = w.run({"tool": "projector", "symbol": "SPX", "multiplier": 0.001})
    assert not bad["ok"] and "Could not load SPX daily bars: Yahoo Finance HTTP 429" in bad["error"]
