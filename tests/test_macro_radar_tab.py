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
    assert "connect-src https://api.allorigins.win https://corsproxy.io https://api.gold-api.com;" in csp
    assert "X-Sigmalytic-CSP" not in r.headers
    body = r.get_data(as_text=True)
    assert "SIGMALYTIC QUANT CORPORATION — Macro Early Warning Radar" in body and "function refresh()" in body


def test_live_layer_sources_and_original_scoring_kept():
    html = open(os.path.join(ROOT, "frontend", "terminal", "macro_warning_radar.html"), encoding="utf-8").read()
    for marker in ("BAMLH0A0HYM2", "T10Y2Y", "DX-Y.NYB", "^VIX", "CL=F", "^TNX", "^GSPC", "goldApi('XAU')", "goldApi('XAG')", "api.gold-api.com/price/"):
        assert marker in html
    assert "50.14348112*Math.pow(eur,-0.576)" in html   # ICE DXY formula fallback
    assert "const aggregate=scores.reduce((s,x,i)=>s+x*channels[i].weight/100,0)" in html   # original scoring untouched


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
