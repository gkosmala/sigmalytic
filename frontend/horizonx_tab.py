# Copyright (c) 2026 Sigmalytic Quant Corporation. All rights reserved.
"""Sigmalytic HorizonX (TerraPulse Engine) tab.

The monitor is a self-contained HTML program (frontend/terminal/horizonx_terrapulse_monitor_v9.html), served by the
frontend at /terminal/horizonx and shown in the tab inside an iframe.

Isolation: the monitor inserts headlines from public third-party RSS feeds into its page. So it is always served
with a CSP `sandbox` directive (no allow-same-origin): it runs with an opaque origin and cannot read the platform's
session, cookies or storage, even if a feed carried hostile markup, and even when opened in its own window.
Its network access is limited to the services it uses (the platform backend, which fetches the RSS feeds,
with rss2json and allorigins as fallback relays, NASA EONET and NASA FIRMS).
Because an opaque origin has no localStorage, a small in-memory stand-in is added in front of the page: the
watchlist, bounding boxes and FIRMS key work during a visit but reset when the page reloads."""
from __future__ import annotations

from pathlib import Path

from dash import html
from flask import Response

MONITOR_FILE = Path(__file__).resolve().parent / "terminal" / "horizonx_terrapulse_monitor_v9.html"
MONITOR_URL = "/terminal/horizonx"
TAB_KEY = "horizonx"
TAB_LABEL = "HorizonX"

CSP = (
    "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals; "
    "default-src 'none'; "
    "script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; "
    "img-src data:; "
    "connect-src https://sigmalytic-backend.onrender.com https://api.rss2json.com https://api.allorigins.win "
    "https://eonet.gsfc.nasa.gov https://firms.modaps.eosdis.nasa.gov; "
    "form-action 'none'; base-uri 'none'"
)

# In-memory localStorage for the sandboxed (opaque-origin) page, where the real one throws.
_STORAGE_SHIM = (
    "<script>(function(){try{window.localStorage.getItem('_');return;}catch(e){}"
    "var m={},s={getItem:function(k){return Object.prototype.hasOwnProperty.call(m,k)?m[k]:null;},"
    "setItem:function(k,v){m[k]=String(v);},removeItem:function(k){delete m[k];},clear:function(){m={};},"
    "key:function(i){var a=Object.keys(m);return i<a.length?a[i]:null;},get length(){return Object.keys(m).length;}};"
    "try{Object.defineProperty(window,'localStorage',{value:s,configurable:true});}catch(e2){}})();</script>"
)


def page_html() -> str:
    body = MONITOR_FILE.read_text(encoding="utf-8")
    i = body.find("<head>")
    return body if i < 0 else body[:i + 6] + "\n" + _STORAGE_SHIM + body[i + 6:]


def register_route(server) -> None:
    @server.route(MONITOR_URL)
    def serve_horizonx_monitor():
        try:
            body = page_html()
        except OSError:
            return Response("The HorizonX monitor file is missing on the server.", status=404, mimetype="text/plain")
        resp = Response(body, mimetype="text/html")
        resp.headers["Cache-Control"] = "no-cache"
        resp.headers["X-Sigmalytic-CSP"] = "horizonx"   # tells the app-wide CSP hook to keep this page's own policy
        resp.headers["Content-Security-Policy"] = CSP
        return resp


def build_tab(white: str = "#f8fafc", muted: str = "#94a3b8", border: str = "rgba(255,255,255,.08)") -> html.Div:
    return html.Div([
        html.Div([
            html.Span("Sigmalytic HorizonX™ — TerraPulse™ Engine",
                      style={"color": white, "fontWeight": "800", "fontSize": "14px"}),
            html.A("Open in a new window ↗", href=MONITOR_URL, target="_blank",
                   style={"color": "#38bdf8", "fontSize": "12px", "fontWeight": "700", "textDecoration": "none"}),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "padding": "4px 2px 10px"}),
        html.Iframe(src=MONITOR_URL, title="Sigmalytic HorizonX",
                    sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals",
                    style={"width": "100%", "height": "max(900px, calc(100vh - 170px))", "border": f"1px solid {border}",
                           "borderRadius": "12px", "background": "#080c14"}),
        html.Div("The watchlist, bounding boxes and FIRMS key last for this visit; they reset when the tab reloads.",
                 style={"color": muted, "fontSize": "11px", "marginTop": "6px"}),
    ], style={"width": "100%"})
