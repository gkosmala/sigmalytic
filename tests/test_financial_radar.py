"""Financial System Early Warning Radar: original server code runs unchanged on the backend; the service caches,
marks stale readings, seeds history and throttles refresh; the tab sits right before AI Radar."""
import datetime as dt
import hashlib
import importlib
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "frontend"))

FRED_LEVEL = {"DGS2": 3.9, "DGS10": 4.4, "DGS30": 4.7, "FEDFUNDS": 3.9, "IORB": 3.9, "SOFR": 3.92, "WRESBAL": 3.2e6,
              "WALCL": 6.6e6, "RRPONTSYD": 150.0, "WTREGEN": 8.5e5, "BAMLH0A0HYM2": 3.1, "BAMLC0A0CM": 0.85}


def _fake_fetch(url, timeout=12):
    if "finance.yahoo.com" in url:
        sym = url.split("/chart/")[1].split("?")[0].replace("%5E", "^")
        n, now, seed = 125, int(time.time()), sum(map(ord, sym))
        closes = [100 * (1 + 0.01 * math.sin((i + seed) / 6.0)) for i in range(n)]
        if sym == "^VIX":
            closes = [17.0 + math.sin(i / 3) for i in range(n)]
        return json.dumps({"chart": {"result": [{"timestamp": [now - 86400 * (n - i) for i in range(n)],
                                                 "indicators": {"quote": [{"close": closes}], "adjclose": [{"adjclose": closes}]}}]}})
    sid = url.split("id=")[1]
    d0 = dt.date.today() - dt.timedelta(days=60)
    return "observation_date," + sid + "\n" + "\n".join(f"{d0 + dt.timedelta(days=i)},{FRED_LEVEL[sid] * (1 + 0.001 * i)}" for i in range(60))


def test_engine_is_the_original_server_file():
    eng_src = open(os.path.join(ROOT, "backend", "financial_radar_engine.py"), "rb").read()
    assert b"def score_payload(y,f):" in eng_src and b"PORT = 8795" in eng_src   # verbatim copy, unused HTTP parts kept


def test_original_scoring_on_simulated_feeds(monkeypatch, tmp_path):
    from backend import financial_radar_engine as eng
    monkeypatch.setattr(eng, "fetch_text", _fake_fetch)
    monkeypatch.setattr(eng, "HISTORY_FILE", str(tmp_path / "h.json"))
    p = eng.collect()
    assert p["status"] == "LIVE" and len(p["channels"]) == 18 and set(p["cores"]) >= {"Banking Core", "Credit Core"}
    assert p["regime"] in ("Calm", "Friction", "Stress Building", "Risk-Off", "Systemic Stress")


def test_service_cache_stale_seed_and_throttle(monkeypatch, tmp_path):
    monkeypatch.setenv("FIN_RADAR_DATA_DIR", str(tmp_path))
    from backend import financial_radar_engine as eng
    monkeypatch.setattr(eng, "fetch_text", _fake_fetch)
    from backend import financial_radar_service
    svc = importlib.reload(financial_radar_service)
    monkeypatch.setattr(svc, "_spawn", lambda target, name: None)
    svc.ensure_started()
    seed_n = len(json.load(open(svc.SEED)))
    assert len(svc.history()) == seed_n                      # history seeded from the standalone radar
    svc.collect_now()
    code, body = svc.current()
    assert code == 200 and body["status"] == "LIVE" and (tmp_path / "financial_radar_cache.json").exists()
    assert len(svc.history()) == seed_n + 1
    monkeypatch.setattr(eng, "fetch_text", lambda *a, **k: (_ for _ in ()).throw(OSError("blocked")))
    svc.collect_now()
    code, body = svc.current()
    assert code == 200 and body["status"] == "STALE" and "Missing required feeds" in body["feed_error"]
    started = []
    monkeypatch.setattr(svc, "_spawn", lambda target, name: started.append(1))
    svc._last_manual = 0
    svc.current(force=True); svc.current(force=True)
    assert len(started) == 1                                  # one manual refresh per minute


def test_backend_routes_and_tab_order():
    src = open(os.path.join(ROOT, "backend", "main.py"), encoding="utf-8").read()
    assert '@app.get("/api/financial-radar/current")' in src and '@app.get("/api/financial-radar/history")' in src
    assert 'request.url.path.startswith("/api/financial-radar/")' in src
    import app as dash_app
    keys = [k for k, _ in dash_app.ALL_TABS]
    assert keys.index("fin_radar") == keys.index("ai_radar") - 1
    body = dash_app.server.test_client().get("/terminal/financial-radar").get_data(as_text=True)
    assert "const FIN_RADAR_API='" + dash_app.BACKEND_HTTP.rstrip("/") + "/api/financial-radar';" in body
    assert "__FIN_RADAR_API__" not in body and "fetch('/api/financial-radar" not in body
    app_src = open(os.path.join(ROOT, "frontend", "app.py"), encoding="utf-8").read()
    i = app_src.index('    if tab == "fin_radar":')
    assert "if not tab_switched:" in app_src[i:i + 300] and 'Input("tab-fin_radar","n_clicks")' in app_src


def test_downloads_run_in_parallel_and_errors_match_the_original(monkeypatch, tmp_path):
    monkeypatch.setenv("FIN_RADAR_DATA_DIR", str(tmp_path))
    from backend import financial_radar_engine as eng

    def slow(url, timeout=12):
        time.sleep(0.25)
        return _fake_fetch(url, timeout)
    monkeypatch.setattr(eng, "fetch_text", slow)
    from backend import financial_radar_service
    svc = importlib.reload(financial_radar_service)
    t0 = time.time()
    p = svc._parallel_collect()
    assert p["status"] == "LIVE" and time.time() - t0 < 4          # 34 x 0.25 s would take 8.5 s one after another
    assert eng.fetch_yahoo.__name__ == "fetch_yahoo"               # original fetchers restored afterwards

    def broken(url, timeout=12):
        if "DGS30" in url:
            raise OSError("FRED timeout")
        return _fake_fetch(url, timeout)
    monkeypatch.setattr(eng, "fetch_text", broken)
    try:
        svc._parallel_collect()
        assert False, "should fail"
    except RuntimeError as e:
        assert str(e).startswith("Missing required feeds: DGS30") and "FRED DGS30: FRED timeout" in str(e)


def test_fred_uses_the_official_api_when_a_key_is_set(monkeypatch, tmp_path):
    monkeypatch.setenv("FIN_RADAR_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FRED_API_KEY", "test-key")
    from backend import financial_radar_service
    svc = importlib.reload(financial_radar_service)
    seen = {}

    class R:
        ok = True
        def json(self):
            return {"observations": [{"date": "2026-11-25", "value": "4.40"}, {"date": "2026-11-26", "value": "."},
                                     {"date": "2026-11-27", "value": "4.42"}]}

    def fake_get(url, params=None, timeout=None):
        seen.update(url=url, **params)
        return R()
    import requests
    monkeypatch.setattr(requests, "get", fake_get)
    rows = svc.fetch_fred_api("DGS10")
    assert seen["url"] == "https://api.stlouisfed.org/fred/series/observations" and seen["series_id"] == "DGS10"
    assert seen["api_key"] == "test-key" and seen["file_type"] == "json"
    assert [(d.date().isoformat(), v) for d, v in rows] == [("2026-11-25", 4.40), ("2026-11-27", 4.42)]
    monkeypatch.delenv("FRED_API_KEY")
    from backend import financial_radar_engine as eng
    monkeypatch.setattr(eng, "fetch_text", _fake_fetch)
    assert len(svc.fetch_fred_api("DGS10")) == 60                      # no key: the engine's original fetch_fred
