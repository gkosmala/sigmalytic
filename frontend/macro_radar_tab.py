# Copyright (c) 2026 Sigmalytic Quant Corporation. All rights reserved.
"""Macro Early Warning Radar tab.

The radar is a self-contained HTML program (frontend/terminal/macro_warning_radar.html) served by the frontend at
/terminal/macro-radar and shown in the tab inside an iframe. It pulls its inputs in the browser from public
inputs from the Sigmalytic backend (/api/macro-radar/inputs), which fetches Yahoo Finance, FRED and gold-api.com
server-side, and refreshes on a timer.

Isolation, as for HorizonX: the page is always served with a CSP `sandbox` directive (no allow-same-origin), so it
runs with an opaque origin and cannot read the platform's session, cookies or storage, and its network access is
limited to the services it uses. allow-downloads keeps its "Export Snapshot" button working."""
from __future__ import annotations

from pathlib import Path

from dash import html
from flask import Response

RADAR_FILE = Path(__file__).resolve().parent / "terminal" / "macro_warning_radar.html"
RADAR_URL = "/terminal/macro-radar"
TAB_KEY = "macro_radar"
TAB_LABEL = "Macro Radar"
SANDBOX = "allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals allow-downloads"

def csp(backend_http: str) -> str:
    origin = "/".join(backend_http.rstrip("/").split("/")[:3])
    return (
        f"sandbox {SANDBOX}; "
        "default-src 'none'; "
        "script-src 'unsafe-inline'; "
        "style-src 'unsafe-inline'; "
        "img-src data: blob:; "
        f"connect-src {origin}; "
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


def page_html(backend_http: str = "https://sigmalytic-backend.onrender.com") -> str:
    api = backend_http.rstrip("/") + "/api/macro-radar"
    body = RADAR_FILE.read_text(encoding="utf-8").replace("__MACRO_API__", api.replace("\\", "").replace("'", ""))
    i = body.find("<head>")
    return body if i < 0 else body[:i + 6] + _STORAGE_SHIM + body[i + 6:]


def register_route(server, backend_http: str = "https://sigmalytic-backend.onrender.com") -> None:
    @server.route(RADAR_URL)
    def serve_macro_radar():
        try:
            body = page_html(backend_http)
        except OSError:
            return Response("The Macro Radar file is missing on the server.", status=404, mimetype="text/plain")
        resp = Response(body, mimetype="text/html")
        resp.headers["Cache-Control"] = "no-cache"
        resp.headers["X-Sigmalytic-CSP"] = "macro_radar"   # tells the app-wide CSP hook to keep this page's own policy
        resp.headers["Content-Security-Policy"] = csp(backend_http)
        return resp


def build_tab(white: str = "#f8fafc", muted: str = "#94a3b8", border: str = "rgba(255,255,255,.08)") -> html.Div:
    return html.Div([
        html.Div([
            html.Span("Macro Early Warning Radar", style={"color": white, "fontWeight": "800", "fontSize": "14px"}),
            html.A("Open in a new window ↗", href=RADAR_URL, target="_blank",
                   style={"color": "#38bdf8", "fontSize": "12px", "fontWeight": "700", "textDecoration": "none"}),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "padding": "4px 2px 10px"}),
        html.Iframe(src=RADAR_URL, title="Macro Early Warning Radar", sandbox=SANDBOX,
                    style={"width": "100%", "height": "max(1000px, calc(100vh - 170px))", "border": f"1px solid {border}",
                           "borderRadius": "12px", "background": "#07131c"}),
        html.Div("Inputs refresh automatically from Yahoo Finance, FRED and gold-api.com (fetched by the platform); each input shows its source and time.",
                 style={"color": muted, "fontSize": "11px", "marginTop": "6px"}),
    ], style={"width": "100%"})
