"""AI Enterprise Early Warning Radar: engine runs unchanged on the backend; service caches and throttles;
tab sits right before Macro Radar; the dashboard reads the platform API."""
import importlib
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "frontend"))


def _fake_yahoo(symbol, n=120):
    now = int(time.time())
    seed = sum(map(ord, symbol))
    closes = [100 * (1 + 0.002 * math.sin((i + seed) / 5.0) - 0.0008 * i * (seed % 3)) for i in range(n)]
    return json.dumps({"chart": {"result": [{"timestamp": [now - 86400 * (n - i) for i in range(n)],
                                             "indicators": {"quote": [{"close": closes}], "adjclose": [{"adjclose": closes}]}}]}}).encode()


def _patched_engine(monkeypatch, fail=()):
    from backend import ai_radar_engine as eng

    def fake_get(url, timeout=15):
        if "stooq" in url:
            raise OSError("stooq offline in test")
        sym = url.split("/chart/")[1].split("?")[0]
        if sym in fail:
            raise OSError("blocked")
        return _fake_yahoo(sym)
    monkeypatch.setattr(eng, "_get", fake_get)
    return eng


def test_engine_file_is_the_original_and_builds_a_snapshot(monkeypatch):
    src = open(os.path.join(ROOT, "backend", "ai_radar_engine.py"), encoding="utf-8").read()
    assert 'CONFIG = json.loads((ROOT / "ai_radar_config.json").read_text(encoding="utf-8"))' in src
    eng = _patched_engine(monkeypatch)
    snap = eng.build_snapshot()
    assert snap["mode"] == "AUTOMATED_INDEPENDENT_MARKET_DATA" and len(snap["sectors"]) == 9
    assert [s["key"] for s in snap["sectors"]] == [s["key"] for s in eng.CONFIG["sectors"]]
    assert snap["regime"] in ("Calm", "Friction", "Stress", "Shock", "Panic")


def test_service_caches_reports_stale_and_throttles(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_RADAR_DATA_DIR", str(tmp_path))
    _patched_engine(monkeypatch)
    from backend import ai_radar_service
    svc = importlib.reload(ai_radar_service)
    monkeypatch.setattr(svc, "ensure_started", lambda: None)
    svc.refresh_now()
    p = svc.current_payload()
    assert p["feed_status"] == "LIVE" and p["snapshot"]["aggregate_stress"] is not None and (tmp_path / "ai_radar_cache.json").exists()
    assert len(svc.history()) == 1
    # a failing refresh keeps the cached reading and says so
    eng = svc.engine
    monkeypatch.setattr(eng, "build_snapshot", lambda: (_ for _ in ()).throw(eng.FeedError("Not enough live constituents for X")))
    svc.refresh_now()
    p = svc.current_payload()
    assert p["feed_status"] == "STALE" and "Not enough live constituents" in p["feed_error"] and p["snapshot"]
    # manual refresh is limited to one per minute
    monkeypatch.setattr(svc, "_spawn", lambda target, name: None)
    assert svc.request_refresh()["message"] == "Refresh started"
    assert "less than 60 seconds" in svc.request_refresh()["message"]


def test_backend_endpoints_and_cors():
    src = open(os.path.join(ROOT, "backend", "main.py"), encoding="utf-8").read()
    for path in ("/api/ai-radar/current", "/api/ai-radar/refresh", "/api/ai-radar/history"):
        assert f'@app.get("{path}")' in src
    assert 'request.url.path.startswith("/api/ai-radar/")' in src


def test_tab_sits_right_before_macro_radar_and_page_uses_platform_api():
    import app as dash_app
    keys = [k for k, _ in dash_app.ALL_TABS]
    assert keys.index("ai_radar") == keys.index("macro_radar") - 1
    body = dash_app.server.test_client().get("/terminal/ai-radar").get_data(as_text=True)
    assert "const AI_RADAR_API='" + dash_app.BACKEND_HTTP.rstrip("/") + "/api/ai-radar';" in body
    assert "fetch('/api/current'" not in body and "__AI_RADAR_API__" not in body
    src = open(os.path.join(ROOT, "frontend", "app.py"), encoding="utf-8").read()
    i = src.index('    if tab == "ai_radar":')
    assert "if not tab_switched:" in src[i:i + 300] and 'Input("tab-ai_radar","n_clicks")' in src


def test_ai_radar_downloads_run_in_parallel(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_RADAR_DATA_DIR", str(tmp_path))
    eng = _patched_engine(monkeypatch)
    fast = eng._get

    def slow(url, timeout=15):
        time.sleep(0.15)
        return fast(url, timeout)
    monkeypatch.setattr(eng, "_get", slow)
    from backend import ai_radar_service
    svc = importlib.reload(ai_radar_service)
    t0 = time.time()
    snap = svc._parallel_build()
    assert len(snap["sectors"]) == 9 and time.time() - t0 < 3      # ~40 symbols x 0.15 s would take ~6 s serially
    assert eng.fetch_series.__name__ == "fetch_series"
