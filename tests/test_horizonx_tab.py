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
    assert "connect-src https://sigmalytic-backend.onrender.com https://api.rss2json.com https://api.allorigins.win" in csp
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


def test_regional_feeds_listed_on_page_and_backend():
    import re
    sys.path.insert(0, ROOT)
    from backend import horizonx_feeds as hx
    html = open(os.path.join(ROOT, "frontend", "terminal", "horizonx_terrapulse_monitor_v9.html"), encoding="utf-8").read()
    page = dict(re.findall(r'\{ id:"(\w+)",[^}]*?url:"([^"]+)"', html))
    for fid, url in hx.FEED_URLS.items():
        assert page.get(fid) == url, fid
    regions = set(re.findall(r'region:"(\w+)"', html))
    assert regions == {"SEA", "LATAM", "AFRICA", "EUROPE", "RUSSIA"}
    for r in regions:
        assert f'value="REG:{r}"' in html
    assert "fetchBackendFeeds" in html and "/api/horizonx/feeds" in html


def test_feed_parser_reads_rss_rdf_atom_and_refuses_entities():
    sys.path.insert(0, ROOT)
    from backend.horizonx_feeds import parse_feed
    rss = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
      <item><title>Port &amp; strait <b>closed</b></title><link>https://a.example/1</link>
      <pubDate>Tue, 01 Dec 2026 15:33:22 +0300</pubDate><description><![CDATA[<p>Ships held</p>]]></description></item>
    </channel></rss>"""
    it = parse_feed(rss)[0]
    assert it["title"] == "Port & strait closed" and it["link"] == "https://a.example/1"
    assert it["pubDate"].startswith("2026-12-01T12:33:22") and it["description"] == "Ships held"
    rdf = b"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/"
      xmlns:dc="http://purl.org/dc/elements/1.1/"><item><title>DW story</title><link>https://dw.example/2</link>
      <dc:date>2026-12-02T08:00:00Z</dc:date></item></rdf:RDF>"""
    assert parse_feed(rdf)[0]["title"] == "DW story"
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:georss="http://www.georss.org/georss">
      <entry><title>M5.1 quake</title><link href="https://q.example/3"/><updated>2026-12-02T01:00:00Z</updated>
      <georss:point>12.5 -86.1</georss:point></entry></feed>"""
    e = parse_feed(atom)[0]
    assert e["link"] == "https://q.example/3" and e["lat"] == 12.5 and e["lon"] == -86.1
    bad = b"""<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title></item></channel></rss>"""
    import pytest
    with pytest.raises(ValueError):
        parse_feed(bad)
