"""Macro Radar tab: right after the Heat Map, served sandboxed with its own CSP, live layer present, no tick rebuilds."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "frontend"))


def _app():
    import app as dash_app
    return dash_app


def test_tab_follows_heat_map_and_the_other_radars():
    keys = [k for k, _ in _app().ALL_TABS]
    i = keys.index("heatmap")
    assert keys[i:i + 4] == ["heatmap", "fin_radar", "ai_radar", "macro_radar"]


def test_page_is_sandboxed_and_limited_to_its_sources():
    r = _app().server.test_client().get("/terminal/macro-radar")
    assert r.status_code == 200
    csp = r.headers["Content-Security-Policy"]
    assert csp.startswith("sandbox allow-scripts") and "allow-same-origin" not in csp and "allow-downloads" in csp
    assert "connect-src https://sigmalytic-backend.onrender.com;" in csp      # only the platform backend
    assert "X-Sigmalytic-CSP" not in r.headers
    body = r.get_data(as_text=True)
    assert "SIGMALYTIC QUANT CORPORATION — Macro Early Warning Radar" in body and "function refresh()" in body
    assert "const MACRO_API='https://sigmalytic-backend.onrender.com/api/macro-radar';" in body


def test_live_layer_sources_and_original_scoring_kept():
    html = open(os.path.join(ROOT, "frontend", "terminal", "macro_warning_radar.html"), encoding="utf-8").read()
    assert "fetch(MACRO_API+'/inputs'" in html and "allorigins" not in html and "corsproxy" not in html
    assert "const aggregate=scores.reduce((s,x,i)=>s+x*channels[i].weight/100,0)" in html   # original scoring untouched
    src = open(os.path.join(ROOT, "backend", "macro_radar_service.py"), encoding="utf-8").read()
    for marker in ("BAMLH0A0HYM2", "T10Y2Y", "DX-Y.NYB", "^VIX", "CL=F", "^TNX", "^GSPC", "BCI", "DJP", "DTB3", "gold-api.com/price/"):
        assert marker in src
    assert "50.14348112 * eur ** -0.576" in src                                          # ICE DXY formula fallback


def test_backend_inputs_follow_the_source_order(monkeypatch):
    import importlib
    import math
    import time as _t
    import requests
    sys.path.insert(0, ROOT)
    from backend import macro_radar_service
    svc = importlib.reload(macro_radar_service)
    monkeypatch.setenv("FRED_API_KEY", "k")
    now = int(_t.time())

    class R:
        def __init__(self, body, ok=True, status=200):
            self._b, self.ok, self.status_code = body, ok, status
        def json(self):
            return self._b

    def chart(price):
        n = 80
        return {"chart": {"result": [{"meta": {"regularMarketPrice": price, "regularMarketTime": now},
                                      "timestamp": [now - 86400 * (n - i) for i in range(n)],
                                      "indicators": {"quote": [{"close": [price] * n, "high": [price * 1.01] * n}]}}]}}

    def fake_get(url, params=None, headers=None, timeout=None):
        if "finance.yahoo.com" in url:
            sym = url.split("/chart/")[1]
            if sym == "DX-Y.NYB":
                return R({}, ok=False, status=429)                                    # forces the H.10 formula fallback
            return R(chart({"^VIX": 18.0, "GC=F": 4000, "SI=F": 50, "CL=F": 70.0, "BCI": 22.0, "DJP": 50.0, "^TNX": 4.5, "^GSPC": 6800.0}[sym]))
        if "gold-api.com" in url:
            return R({"price": 4100.5 if url.endswith("XAU") else 51.2, "updatedAt": "2026-11-30T12:00:00Z"})
        sid = params["series_id"]
        vals = {"DTB3": 4.0, "BAMLH0A0HYM2": 3.1, "T10Y2Y": 0.55, "DEXUSEU": 1.10, "DEXJPUS": 150, "DEXUSUK": 1.30, "DEXCAUS": 1.38,
                "DEXSDUS": 10.5, "DEXSZUS": 0.88}[sid]
        return R({"observations": [{"date": f"2026-10-{d:02d}", "value": str(vals)} for d in range(1, 31)]})
    monkeypatch.setattr(requests, "get", fake_get)
    data = svc.inputs()
    ch = data["channels"]
    assert ch["vix"]["value"] == 18.0 and "Yahoo" in ch["vix"]["source"]
    assert ch["hy"]["value"] == 3.1 and "FRED BAMLH0A0HYM2" in ch["hy"]["source"]
    assert math.isclose(ch["dxy"]["value"], 102.9, abs_tol=0.1) and "H.10" in ch["dxy"]["source"]
    assert ch["gold"]["value"] == 4100.5 and "gold-api" in ch["gold"]["source"]
    assert ch["yield"]["value"] == 4.5 and ch["curve"]["value"] == 0.55
    assert data["equity"]["trend"] in ("rising", "sideways", "falling") and data["prior"]["value"] == 0.55


def test_other_pages_keep_the_platform_policy():
    r = _app().server.test_client().get("/terminal/es-spx-vx")
    assert r.headers["Content-Security-Policy"].startswith("default-src 'self'")


def test_iframe_and_routing():
    import macro_radar_tab as t
    frame = t.build_tab().children[1]
    assert frame.src == "/terminal/macro-radar" and "allow-same-origin" not in frame.sandbox
    src = open(os.path.join(ROOT, "frontend", "app.py"), encoding="utf-8").read()
    i = src.index('    if tab == "macro_radar":')
    assert "if not tab_switched:" in src[i:i + 300]
    assert "'tab-macro_radar'" in src and 'Input("tab-macro_radar","n_clicks")' in src


def test_bcom_estimate_from_the_etf_recovers_the_index(monkeypatch):
    """Build a BCOM path, its total-return version (plus T-bill interest) and an ETF on it (minus a 0.26% fee);
    the estimate from the ETF must land back on BCOM."""
    import importlib
    import requests
    from datetime import date as _d, datetime as _dt, timedelta as _td, timezone as _tz
    sys.path.insert(0, ROOT)
    from backend import macro_radar_service
    svc = importlib.reload(macro_radar_service)
    monkeypatch.setenv("FRED_API_KEY", "k")
    monkeypatch.setenv("BCOM_ANCHOR", "2026-01-05,110")
    anchor = _d(2026, 1, 5)
    days = [anchor + _td(days=i) for i in range(0, 320)]
    rate = 4.0
    bcom = {d: 110 * (1 + 0.0007 * i) for i, d in enumerate(days)}           # the "true" index
    growth = {d: svc.tbill_growth([{"d": "2026-01-01", "v": rate}], anchor, d) for d in days}
    etf = {d: 20.0 * (bcom[d] / 110) * growth[d] * (1 - 0.0026) ** ((d - anchor).days / 365.25) for d in days}
    trading = [d for d in days if d.weekday() < 5]
    last = trading[-1]

    class R:
        def __init__(self, body, ok=True):
            self._b, self.ok, self.status_code = body, ok, 200
        def json(self):
            return self._b

    def fake_get(url, params=None, headers=None, timeout=None):
        if "/chart/BCI" in url:
            ts = [int(_dt(d.year, d.month, d.day, 21, 0, tzinfo=_tz.utc).timestamp()) for d in trading]
            return R({"chart": {"result": [{"meta": {"regularMarketPrice": etf[last], "regularMarketTime": ts[-1]},
                                            "timestamp": ts, "indicators": {"quote": [{"close": [etf[d] for d in trading]}]}}]}})
        if "series_id" in (params or {}) and params["series_id"] == "DTB3":
            return R({"observations": [{"date": "2026-01-01", "value": str(rate)}]})
        return R({}, ok=False)
    monkeypatch.setattr(requests, "get", fake_get)
    m = svc._Memo()
    # run only the commodity plan through the real code path
    data = svc._build()
    got = data["channels"]["commodity"]
    assert "BCOM estimated from BCI" in got["source"] and "anchored to BCOM 110 on 2026-01-05" in got["source"]
    assert abs(got["value"] / bcom[last] - 1) < 0.001                         # within 0.1% of the true index
