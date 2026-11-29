# Copyright (c) 2026 Sigmalytic Quant Corporation. All rights reserved.
"""ES / SPX / VX Confluence Terminal tab.

The terminal is a self-contained HTML program (frontend/terminal/es_spx_vx_terminal_v9.html), served unchanged by
the frontend at /terminal/es-spx-vx and shown in the tab inside an iframe. Its live quotes come straight from the
backend's read-only browser endpoints (/api/futures/intelligence, /api/indices/spot, /api/candles/SPY)."""
from __future__ import annotations

from pathlib import Path

from dash import html
from flask import Response

TERMINAL_FILE = Path(__file__).resolve().parent / "terminal" / "es_spx_vx_terminal_v9.html"
TERMINAL_URL = "/terminal/es-spx-vx"
TAB_KEY = "es_terminal"
TAB_LABEL = "ES/SPX/VX Terminal"


def register_route(server) -> None:
    @server.route(TERMINAL_URL)
    def serve_es_spx_vx_terminal():
        try:
            body = TERMINAL_FILE.read_text(encoding="utf-8")
        except OSError:
            return Response("The ES/SPX/VX terminal file is missing on the server.", status=404, mimetype="text/plain")
        resp = Response(body, mimetype="text/html")
        resp.headers["Cache-Control"] = "no-cache"
        return resp


def build_tab(white: str = "#f8fafc", muted: str = "#94a3b8", border: str = "rgba(255,255,255,.08)") -> html.Div:
    return html.Div([
        html.Div([
            html.Span("ES / SPX / VX Confluence Terminal", style={"color": white, "fontWeight": "800", "fontSize": "14px"}),
            html.A("Open in a new window ↗", href=TERMINAL_URL, target="_blank",
                   style={"color": "#38bdf8", "fontSize": "12px", "fontWeight": "700", "textDecoration": "none"}),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "padding": "4px 2px 10px"}),
        html.Iframe(src=TERMINAL_URL, title="ES / SPX / VX Confluence Terminal",
                    style={"width": "100%", "height": "max(900px, calc(100vh - 170px))", "border": f"1px solid {border}",
                           "borderRadius": "12px", "background": "#070b14"}),
        html.Div("Settings and the position ledger are saved in this browser only.",
                 style={"color": muted, "fontSize": "11px", "marginTop": "6px"}),
    ], style={"width": "100%"})
