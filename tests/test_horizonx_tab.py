"""HorizonX tab: sits right before Reports, served sandboxed with its own CSP, iframe not rebuilt on ticks."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "frontend"))


def _app():
    import app as dash_app
    return dash_app


def test_tab_sits_right_before_reports():
    keys = [k for k, _ in _app().ALL_TABS]
    assert keys.index("horizonx") == keys.index("reports") - 1


def test_page_is_sandboxed_with_its_own_policy_and_original_content():
    dash_app = _app()
    r = dash_app.server.test_client().get("/terminal/horizonx")
    assert r.status_code == 200
    csp = r.headers["Content-Security-Policy"]
    assert csp.startswith("sandbox allow-scripts") and "allow-same-origin" not in csp
    assert "connect-src https://api.rss2json.com https://api.allorigins.win https://eonet.gsfc.nasa.gov" in csp
    assert "X-Sigmalytic-CSP" not in r.headers
    original = open(os.path.join(ROOT, "frontend", "terminal", "horizonx_terrapulse_monitor_v9.html"), encoding="utf-8").read()
    served = r.get_data(as_text=True)
    assert served.replace(served[served.index("<script>(function(){try{window.localStorage"):served.index("})();</script>") + 14] + "\n", "", 1) == original


def test_other_pages_keep_the_platform_policy():
    r = _app().server.test_client().get("/terminal/es-spx-vx")
    assert r.headers["Content-Security-Policy"].startswith("default-src 'self'")


def test_iframe_is_sandboxed_without_same_origin():
    import horizonx_tab as t
    frame = t.build_tab().children[1]
    assert frame.src == "/terminal/horizonx" and "allow-same-origin" not in frame.sandbox


def test_render_main_does_not_rebuild_on_ticks():
    src = open(os.path.join(ROOT, "frontend", "app.py"), encoding="utf-8").read()
    i = src.index('    if tab == "horizonx":')
    assert "if not tab_switched:" in src[i:i + 300]
    assert "'tab-horizonx'" in src and 'Input("tab-horizonx","n_clicks")' in src
