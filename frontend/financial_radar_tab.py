# Copyright (c) 2026 Sigmalytic Quant Corporation. All rights reserved.
"""Financial System Early Warning Radar tab.

The dashboard (frontend/terminal/financial_radar_live.html) is served by the frontend at /terminal/financial-radar
and shown in the tab inside an iframe. The backend collects live Yahoo Finance and FRED data and scores it
(backend/financial_radar_engine.py) every 5 minutes; the dashboard reloads the finished reading every 5 minutes."""
from __future__ import annotations

import json
from pathlib import Path

from dash import html
from flask import Response

DASHBOARD_FILE = Path(__file__).resolve().parent / "terminal" / "financial_radar_live.html"
DASHBOARD_URL = "/terminal/financial-radar"
TAB_KEY = "fin_radar"
TAB_LABEL = "Financial Radar"


def page_html(backend_http: str) -> str:
    api = backend_http.rstrip("/") + "/api/financial-radar"
    # json.dumps gives a safely quoted JS string; strip the quotes because the placeholder sits inside '...'.
    return DASHBOARD_FILE.read_text(encoding="utf-8").replace("__FIN_RADAR_API__", json.dumps(api)[1:-1].replace("'", "\\'"))


def register_route(server, backend_http: str) -> None:
    @server.route(DASHBOARD_URL)
    def serve_financial_radar_dashboard():
        try:
            body = page_html(backend_http)
        except OSError:
            return Response("The Financial Radar dashboard file is missing on the server.", status=404, mimetype="text/plain")
        resp = Response(body, mimetype="text/html")
        resp.headers["Cache-Control"] = "no-cache"
        return resp


def build_tab(white: str = "#f8fafc", muted: str = "#94a3b8", border: str = "rgba(255,255,255,.08)") -> html.Div:
    return html.Div([
        html.Div([
            html.Span("Financial System Early Warning Radar", style={"color": white, "fontWeight": "800", "fontSize": "14px"}),
            html.A("Open in a new window ↗", href=DASHBOARD_URL, target="_blank",
                   style={"color": "#38bdf8", "fontSize": "12px", "fontWeight": "700", "textDecoration": "none"}),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "padding": "4px 2px 10px"}),
        html.Iframe(src=DASHBOARD_URL, title="Financial System Early Warning Radar",
                    style={"width": "100%", "height": "max(1000px, calc(100vh - 170px))", "border": f"1px solid {border}",
                           "borderRadius": "12px", "background": "#06111b"}),
        html.Div("Readings are collected on the server every 5 minutes from live Yahoo Finance and FRED data; the page reloads them every 5 minutes.",
                 style={"color": muted, "fontSize": "11px", "marginTop": "6px"}),
    ], style={"width": "100%"})
