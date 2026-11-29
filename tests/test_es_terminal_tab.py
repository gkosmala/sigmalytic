"""ES/SPX/VX Confluence Terminal: tab placed before the Heat Map, page served unchanged, iframe not rebuilt on ticks."""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "frontend"))


def _app():
    import app as dash_app
    return dash_app


def test_tab_sits_right_before_heat_map():
    keys = [k for k, _ in _app().ALL_TABS]
    assert keys.index("es_terminal") == keys.index("heatmap") - 1


def test_nav_callback_lists_the_new_button():
    src = open(os.path.join(ROOT, "frontend", "app.py"), encoding="utf-8").read()
    assert "'tab-es_terminal'" in src and 'Input("tab-es_terminal","n_clicks")' in src


def test_terminal_page_is_served_unchanged():
    dash_app = _app()
    client = dash_app.server.test_client()
    r = client.get("/terminal/es-spx-vx")
    assert r.status_code == 200 and r.mimetype == "text/html"
    on_disk = open(os.path.join(ROOT, "frontend", "terminal", "es_spx_vx_terminal_v9.html"), "rb").read()
    assert hashlib.sha256(r.data).hexdigest() == hashlib.sha256(on_disk).hexdigest()
    assert b"Confluence Terminal v9" in r.data


def test_tab_content_is_an_iframe_of_the_terminal():
    import es_terminal_tab as t
    tab = t.build_tab()
    frame = tab.children[1]
    assert type(frame).__name__ == "Iframe" and frame.src == "/terminal/es-spx-vx"


def test_render_main_does_not_rebuild_the_terminal_on_ticks():
    src = open(os.path.join(ROOT, "frontend", "app.py"), encoding="utf-8").read()
    i = src.index('    if tab == "es_terminal":')
    assert "if not tab_switched:" in src[i:i + 400]


def test_backend_allows_browser_reads_of_spy_candles_only():
    src = open(os.path.join(ROOT, "backend", "main.py"), encoding="utf-8").read()
    assert '"/api/indices/spot", "/api/candles/SPY")' in src


def test_day_tabs_follow_the_current_week():
    html = open(os.path.join(ROOT, "frontend", "terminal", "es_spx_vx_terminal_v9.html"), encoding="utf-8").read()
    assert "Nov 22" not in html and "function buildWeek()" in html
    assert '"2026-11-26":"Thanksgiving Day"' in html and '"2026-12-24":"Christmas Eve"' in html
