# Copyright (c) 2026 Sigmalytic Quant Corporation. All rights reserved.
"""Astro Hub: Gann Cycles Decoded timing tools (Michael Chalek, TradersWorld Oct-Dec 2026).
Layout for the owner-only Astro tab and renderers for /api/admin/astro-research/wheels."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

from dash import dcc, html
import plotly.graph_objects as go

WHITE, MUTED, BORDER = "#f8fafc", "#94a3b8", "rgba(255,255,255,.08)"
AMBER, GREEN, RED = "#f59e0b", "#34d399", "#ef4444"
_CELL = {"padding": "4px 8px", "borderBottom": f"1px solid {BORDER}", "fontSize": "11px", "whiteSpace": "nowrap"}
_HEAD = {**_CELL, "color": MUTED, "fontWeight": "800", "textAlign": "left"}
_DD = {"display": "inline-block", "verticalAlign": "middle", "marginRight": "8px", "color": "#0b0f14"}
MAX_SHOWN = 600

TOOLS = [
    {"label": "Six clocks (wheels within wheels)", "value": "clocks"},
    {"label": "Lunar Time Cycle (73/79/83/89/97) CSV", "value": "lunar"},
    {"label": "Cardinal Cross: heliocentric Mercury, 15° steps", "value": "cardinal_mercury"},
    {"label": "Cardinal Cross: sidereal Moon, 45° steps", "value": "cardinal_moon"},
    {"label": "Time Pivot π/4 Projector", "value": "projector"},
    {"label": "Master Time Factor: 22-day count", "value": "count22"},
]
CLOCK_OPTS = [
    {"label": "Saint Marie 2P (Mercury-Venus 24/36)", "value": "saint_marie_2p"},
    {"label": "Saint Marie 1P (Mercury 30/45)", "value": "saint_marie_1p"},
    {"label": "MAM 2P (Mercury-Mars 40/60)", "value": "mam_2p"},
    {"label": "MAM 1P (Mercury 54/36)", "value": "mam_1p"},
    {"label": "Lunar Time Cycle (Moon 73-97)", "value": "lunar_time_cycle"},
    {"label": "Lone Aviator (Mercury 12/18)", "value": "lone_aviator"},
]
POLARITY_OPTS = [
    {"label": "First turn is a HIGH", "value": "HIGH"},
    {"label": "First turn is a LOW", "value": "LOW"},
    {"label": "Anchor is a HIGH", "value": "ANCHOR_HIGH"},
    {"label": "Anchor is a LOW", "value": "ANCHOR_LOW"},
]
CLOCK_COLORS = {"Saint Marie 2P": "#22c55e", "Saint Marie 1P": "#3b82f6", "MAM 2P": "#a855f7", "MAM 1P": "#06b6d4",
                "Lunar Time Cycle": "#eab308", "Lone Aviator": "#f97316"}


def _table(head, rows):
    return html.Div(html.Table([html.Thead(html.Tr([html.Th(h, style=_HEAD) for h in head])),
                                html.Tbody([html.Tr([html.Td("" if c is None else str(c), style=_CELL) for c in r]) for r in rows])],
                               style={"borderCollapse": "collapse", "width": "100%"}),
                    style={"overflowX": "auto", "maxHeight": "520px", "overflowY": "auto", "margin": "6px 0"})


def _note(t, color=MUTED):
    return html.Div(t, style={"color": color, "fontSize": "11px", "lineHeight": "1.6", "marginBottom": "4px"})


def _h(t):
    return html.Div(t, style={"fontSize": "10px", "fontWeight": "800", "color": MUTED, "letterSpacing": ".12em",
                              "textTransform": "uppercase", "marginTop": "14px"})


def to_csv(rows):
    if not rows:
        return ""
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


# ── layout ──
def build_card(inp: dict, btn: dict, card) -> html.Div:
    lab = {"fontSize": "10px", "color": MUTED, "display": "block", "marginBottom": "2px"}

    def field(label, comp):
        return html.Div([html.Span(label, style=lab), comp], style={"display": "inline-block", "verticalAlign": "top",
                                                                   "marginRight": "6px", "marginBottom": "8px"})
    return card([
        html.Div("GANN CYCLES DECODED TIMING (CHALEK, TRADERSWORLD OCT-DEC 2026)",
                 style={"fontSize": "12px", "fontWeight": "800", "color": WHITE, "marginBottom": "6px"}),
        _note("Positions come from JPL DE421 and reproduce the article's published tables: heliocentric Mercury to within one "
              "second, the Lunar Time Cycle to the minute. Anchors, inversion tolerance and convergence window are your "
              "settings; the article does not publish them. Projected turns are research windows, not signals."),
        html.Div([
            field("Tool", dcc.Dropdown(id="aw-tool", options=TOOLS, value="clocks", clearable=False, style={**_DD, "width": "330px"})),
            field("Anchor (local)", dcc.Input(id="aw-anchor", type="text", value="2026-06-02 12:00", style={**inp, "width": "150px"})),
            field("End date", dcc.Input(id="aw-end", type="text", value="2027-06-01", style={**inp, "width": "110px"})),
            field("U.S. time zone", dcc.Dropdown(id="aw-tz", options=[{"label": z, "value": z} for z in ("Eastern", "Central", "Mountain", "Pacific")],
                                                 value="Eastern", clearable=False, style={**_DD, "width": "120px"})),
            field("Starting HIGH/LOW", dcc.Dropdown(id="aw-pol", options=POLARITY_OPTS, value="HIGH",
                                                    clearable=False, style={**_DD, "width": "190px"})),
        ]),
        html.Div([
            field("Clocks", dcc.Checklist(id="aw-clocks", options=CLOCK_OPTS, value=[o["value"] for o in CLOCK_OPTS], inline=True,
                                          style={"fontSize": "11px", "color": WHITE}, inputStyle={"marginRight": "3px", "marginLeft": "8px"})),
        ]),
        html.Div([
            field("Inversion tolerance, deg (yours)", dcc.Input(id="aw-tol", type="number", placeholder="blank = distances only",
                                                               min=0, step=0.05, style={**inp, "width": "170px"})),
            field("Convergence window, hours (yours)", dcc.Input(id="aw-win", type="number", placeholder="blank = off", min=0,
                                                                style={**inp, "width": "150px"})),
            field("Chart symbol", dcc.Input(id="aw-chart-sym", type="text", value="SPX", style={**inp, "width": "90px"})),
            field("Moon anchor longitude (optional)", dcc.Input(id="aw-anchor-lon", type="text", placeholder="e.g. 116.6767",
                                                               style={**inp, "width": "150px"})),
            field("Mercury 45° label", dcc.Dropdown(id="aw-first45", options=[{"label": x, "value": x} for x in ("high", "low")],
                                                       value="high", clearable=False, style={**_DD, "width": "90px"})),
        ]),
        html.Details([
            html.Summary("Per-clock anchors and polarities (optional)", style={"fontSize": "11px", "color": MUTED, "cursor": "pointer"}),
            _note("One line per clock: clock = YYYY-MM-DD HH:MM, then HIGH or LOW for the first turn, or ANCHOR HIGH / "
                  "ANCHOR LOW when the anchor itself is that turn. Clock names: saint_marie_2p, saint_marie_1p, mam_2p, "
                  "mam_1p, lunar_time_cycle, lone_aviator. Clocks not listed use the anchor and first turn above."),
            dcc.Textarea(id="aw-anchors", placeholder="saint_marie_2p = 2026-04-07 16:00, LOW",
                         style={**inp, "width": "520px", "height": "70px"}),
        ], style={"marginBottom": "8px"}),
        html.Details([
            html.Summary("π/4 Projector settings", style={"fontSize": "11px", "color": MUTED, "cursor": "pointer"}),
            html.Div([
                field("Symbol (stock, SPX, ES or BTC)", dcc.Input(id="aw-p-sym", type="text", value="SPX", style={**inp, "width": "90px"})),
                field("Years of bars", dcc.Input(id="aw-p-years", type="number", value=2, min=1, max=15, style={**inp, "width": "70px"})),
                field("Bar strength N", dcc.Input(id="aw-p-n", type="number", value=10, min=1, max=60, style={**inp, "width": "70px"})),
                field("Pivots since", dcc.Input(id="aw-p-since", type="text", placeholder="YYYY-MM-DD", style={**inp, "width": "110px"})),
                field("Multiplier", dcc.Dropdown(id="aw-p-mult", options=[{"label": str(m), "value": m} for m in (0.1, 0.01, 0.001, 0.0001)],
                                                 value=0.001, clearable=False, style={**_DD, "width": "100px"})),
                field("Cycles", dcc.Input(id="aw-p-cyc", type="number", value=8, min=1, max=64, style={**inp, "width": "70px"})),
                field("Mode", dcc.Dropdown(id="aw-p-mode", options=[{"label": "Days", "value": "days"}, {"label": "Hours", "value": "hours"}],
                                           value="days", clearable=False, style={**_DD, "width": "90px"})),
                field("Sort", dcc.Dropdown(id="aw-p-sort", options=[{"label": "Pivot date", "value": "pivot"}, {"label": "Future date", "value": "future"}],
                                           value="future", clearable=False, style={**_DD, "width": "120px"})),
                field("Cluster window, days (yours)", dcc.Input(id="aw-p-clu", type="number", placeholder="blank = off", min=0, step=0.25,
                                                               style={**inp, "width": "130px"})),
                field("Isolate pivot", dcc.Input(id="aw-p-only", type="text", placeholder="YYYY-MM-DD [HIGH|LOW]", style={**inp, "width": "170px"})),
                dcc.Checklist(id="aw-p-even", options=[{"label": " Even cycles only (90° cardinal cross)", "value": "y"}], value=[],
                              style={"fontSize": "11px", "color": WHITE, "display": "inline-block", "marginTop": "18px"}),
            ]),
            _note("Symbols: any Alpaca stock or ETF, BTC, SPX (S&P 500 cash index) or ES (E-mini continuous front month). SPX and ES "
                  "load from Yahoo Finance, the article's own data source. Typed pivots (one per line: YYYY-MM-DD, HIGH|LOW, price) "
                  "are added to the ones found in the bars; leave the symbol blank to use typed pivots only."),
            dcc.Textarea(id="aw-p-manual", placeholder="2026-06-02, HIGH, 7620", style={**inp, "width": "520px", "height": "60px"}),
        ], style={"marginBottom": "10px"}),
        html.Div([
            html.Button("Run", id="aw-run", n_clicks=0, style=btn),
            html.Button("Download CSV", id="aw-dl-btn", n_clicks=0, style=btn),
            dcc.Download(id="aw-download"), dcc.Store(id="aw-csv"),
        ], style={"marginBottom": "10px"}),
        dcc.Loading(html.Div(id="aw-result", style={"fontSize": "12px", "color": WHITE}), type="dot", color="#14b8a6"),
    ], sx={"marginBottom": "16px"})


def parse_anchor_lines(text: str):
    anchors, pols = {}, {}
    for line in str(text or "").splitlines():
        if "=" not in line:
            continue
        k, v = [x.strip() for x in line.split("=", 1)]
        parts = [x.strip() for x in v.split(",")]
        if parts and parts[0]:
            anchors[k] = parts[0]
        if len(parts) > 1:
            d = parts[1].upper().replace(" ", "_")
            if d in ("HIGH", "LOW", "ANCHOR_HIGH", "ANCHOR_LOW"):
                pols[k] = d
    return anchors, pols


def build_payload(tool, anchor, end, tz, pol, clocks, tol, win, chart_sym, anchor_lon, first45, anchors_text,
                  p_sym, p_years, p_n, p_since, p_mult, p_cyc, p_mode, p_sort, p_clu, p_only, p_even, p_manual):
    base = {"anchor": (anchor or "").strip(), "end": (end or "").strip(), "tz": tz or "Eastern"}
    if tool == "clocks":
        anchors, pols = parse_anchor_lines(anchors_text)
        return {"tool": "clocks", **base, "first_polarity": pol, "clocks": clocks or [], "tolerance": tol,
                "window_hours": win, "symbol": (chart_sym or "").strip(), "years": 2, "anchors": anchors, "polarities": pols}
    if tool == "lunar":
        return {"tool": "lunar", **base}
    if tool in ("cardinal_mercury", "cardinal_moon"):
        return {"tool": "cardinal", **base, "body": tool.split("_")[1], "first_label": first45,
                "anchor_lon": (anchor_lon or "").strip() or None}
    if tool == "count22":
        return {"tool": "count22", "anchor": base["anchor"][:10], "end": base["end"][:10]}
    return {"tool": "projector", "symbol": (p_sym or "").strip(), "years": p_years or 2, "strength": p_n or 10,
            "since": (p_since or "").strip(), "multiplier": p_mult, "max_cycle": p_cyc or 8, "mode": p_mode,
            "even_only": bool(p_even), "sort_by": p_sort, "cluster_days": p_clu, "only_pivot": (p_only or "").strip(),
            "manual_pivots": p_manual or ""}


# ── renderers: each returns (children, {"name", "csv"}) ──
def render(tool: str, p: dict):
    if not p.get("ok"):
        return f"Could not run: {p.get('error', 'unknown error')}", None
    if tool == "clocks":
        return render_clocks(p)
    if tool == "lunar":
        return render_lunar(p)
    if tool.startswith("cardinal"):
        return render_cardinal(p)
    if tool == "count22":
        return render_count22(p)
    return render_projector(p)


def _clock_cols(rows):
    keys = ["seq", "increment_deg", "cumulative_deg", "target_lon_deg", "datetime_local", "polarity"]
    extra = [k for k in ("master_cycle_pct", "mercury_helio_lat_deg", "nearest_zone", "zone_distance_deg", "moon_lat_deg",
                         "dist_0_aries_sidereal_deg", "dist_0_aries_tropical_deg", "inversion_zone") if rows and k in rows[0]]
    return keys + extra


def render_clocks(p: dict):
    kids, all_rows = [], []
    sched = p["schedules"]
    seen_notes = []
    for s in sched.values():
        if s.get("ok") and s["polarity_note"] not in seen_notes:
            seen_notes.append(s["polarity_note"])
    for n in seen_notes:
        kids.append(_note(n))
    kids.append(_note("Hierarchy (article, Neighborhood Street House Number): Saint Marie 2P → Saint Marie 1P → Lunar "
                      "Time Cycle → Lone Aviator. MAM is a second paired structure studied alongside it."))
    if p.get("bars"):
        kids.append(_chart(p))
    conv = p.get("convergence")
    if conv:
        kids.append(_h(f"Convergence: turns within {conv['window_hours']:g} hours (your window)"))
        kids.append(_note(conv["note"]))
        kids.append(_table(["Start", "End", "Span h", "Clocks", "Independent measures", "Turns"],
                           [[c["start"], c["end"], c["span_hours"], c["clocks"], c["independent_measures"], c["members"]]
                            for c in conv["clusters"][:200]]) if conv["clusters"] else _note("No clusters in this span."))
    for key, s in sched.items():
        if not s.get("ok"):
            kids.append(_note(f"{s.get('name', key)}: {s.get('error')}", AMBER))
            continue
        rows = s["rows"]
        cols = _clock_cols(rows)
        head = (f"{s['name']} · {'/'.join(str(x) for x in s['steps'])}° · anchor {s['anchor_local']} "
                f"({s['time_zone']}) at {s['anchor_lon_deg']:.6f}° · {len(rows)} turns")
        kids.append(html.Details([
            html.Summary(head, style={"fontSize": "11.5px", "fontWeight": "700", "color": CLOCK_COLORS.get(s["name"], WHITE),
                                      "cursor": "pointer", "marginTop": "8px"}),
            _note(f"{s['role']}. {s['master_note']}. {s['zone_note']}"),
            _note(s["frame_note"]),
            _table(cols, [[r.get(c, "") for c in cols] for r in rows[:MAX_SHOWN]]),
        ]))
        all_rows += [{"clock": s["name"], **r} for r in rows]
    if p.get("hierarchy"):
        kids.append(html.Details([
            html.Summary("Faster turns beside the slower wheel's latest turn", style={"fontSize": "11.5px", "fontWeight": "700",
                                                                                     "cursor": "pointer", "marginTop": "10px"}),
            _note("The article labels some faster-wheel turns as countertrend setups but gives no exact rule, so no label is "
                  "applied here. Each faster turn is shown next to the slower wheel's most recent turn for your judgment."),
            _table(["Faster wheel", "Turn", "Polarity", "Slower wheel", "Slower last turn", "Slower polarity"],
                   [[h["faster_wheel"], h["turn"], h["polarity"], h["slower_wheel"], h["slower_last_turn"], h["slower_last_polarity"]]
                    for h in p["hierarchy"][:MAX_SHOWN]]),
        ]))
    return html.Div(kids), {"name": "gann_cycles_six_clocks.csv", "csv": to_csv(all_rows)}


def _chart(p: dict):
    bars = p["bars"]
    x = [b["t"] for b in bars]
    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=x, open=[b["o"] for b in bars], high=[b["h"] for b in bars], low=[b["l"] for b in bars],
                                 close=[b["c"] for b in bars], name="Candles", increasing_line_color=GREEN,
                                 decreasing_line_color=RED))
    fig.add_trace(go.Ohlc(x=x, open=[b["o"] for b in bars], high=[b["h"] for b in bars], low=[b["l"] for b in bars],
                          close=[b["c"] for b in bars], name="OHLC", visible=False, increasing_line_color=GREEN,
                          decreasing_line_color=RED))
    lo = min(b["l"] for b in bars)
    hi = max(b["h"] for b in bars)
    first, last = x[0], x[-1]
    tr_names = []
    for s in p["schedules"].values():
        if not s.get("ok"):
            continue
        pts = [r for r in s["rows"] if first <= r["datetime_local"][:10]]
        if not pts:
            continue
        col = CLOCK_COLORS.get(s["name"], WHITE)
        y = [hi if r["polarity"] == "HIGH" else lo for r in pts]
        fig.add_trace(go.Scatter(x=[r["datetime_local"] for r in pts], y=y, mode="markers", name=s["name"],
                                 marker={"color": col, "size": 9, "symbol": ["triangle-down" if r["polarity"] == "HIGH" else "triangle-up" for r in pts]},
                                 customdata=[[r["seq"], r["polarity"], r["increment_deg"], r.get("inversion_zone", "")] for r in pts],
                                 hovertemplate=f"{s['name']} #%{{customdata[0]}} %{{customdata[1]}}<br>%{{x}}<br>+%{{customdata[2]}}° %{{customdata[3]}}<extra></extra>"))
        for r in pts:
            fig.add_vline(x=r["datetime_local"], line_width=1, line_dash="dot", line_color=col, opacity=0.35)
        tr_names.append(s["name"])
    n = len(fig.data)
    start = x[max(0, len(x) - 100)]
    end = (datetime.strptime(last, "%Y-%m-%d") + timedelta(days=10)).strftime("%Y-%m-%d")
    breaks = [] if p.get("symbol", "").startswith("BTC") else [dict(bounds=["sat", "mon"])]
    fig.update_layout(height=600, margin={"l": 50, "r": 20, "t": 40, "b": 40}, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,.2)", font={"color": WHITE}, hovermode="closest",
                      legend={"orientation": "h", "y": 1.08},
                      xaxis={"range": [start, end], "rangeslider": {"visible": True, "thickness": 0.06}, "gridcolor": BORDER,
                             "rangebreaks": breaks},
                      yaxis={"gridcolor": BORDER, "side": "right"},
                      updatemenus=[{"type": "buttons", "direction": "right", "x": 0, "y": 1.16, "showactive": True,
                                    "buttons": [{"label": "Candles", "method": "restyle", "args": [{"visible": [True, False] + [True] * (n - 2)}]},
                                                {"label": "OHLC", "method": "restyle", "args": [{"visible": [False, True] + [True] * (n - 2)}]}]}])
    return html.Div([
        _note(f"{p.get('symbol')} daily bars with projected turns (▼ HIGH, ▲ LOW). The window opens on the last 100 bars; "
              "drag the slider to scroll. Hover for dates; the camera icon saves the chart as a PNG. Weekend turns sit at the gap."),
        dcc.Graph(figure=fig, config={"displaylogo": False, "toImageButtonOptions": {"format": "png", "filename": "gann_cycles_chart"}}),
    ])


def render_lunar(p: dict):
    rows = p["csv_rows"]
    cols = ["seq", "increment_deg", "cumulative_deg", "target_sidereal_lon_deg", "datetime_local", "moon_lat_deg"]
    return html.Div([
        _note(f"Anchor {p['anchor_local']} ({p['time_zone']}), Moon at {p['anchor_lon_deg']:.6f}° sidereal. "
              "Columns and time format follow the article's CSV (local time, truncated to the minute)."),
        _note(p["frame_note"]),
        _table(cols, [[r[c] for c in cols] for r in rows[:MAX_SHOWN]]),
    ]), {"name": "lunar_time_cycle.csv", "csv": p["csv"]}


def render_cardinal(p: dict):
    rows = p["rows"]
    cols = list(rows[0].keys()) if rows else []
    src = "entered" if p["anchor_lon_source"] == "entered" else "computed at the anchor"
    return html.Div([
        _note(f"{p['body'].title()} ({p['frame']}), {p['step_deg']}° steps. Anchor {p['anchor_local']} ({p['time_zone']}); "
              f"anchor longitude {p['anchor_lon_deg']:.6f}° ({src})."),
        _note(p["label_note"]), _note(p["frame_note"]),
        _table(cols, [[r.get(c, "") for c in cols] for r in rows[:MAX_SHOWN]]),
    ]), {"name": f"cardinal_cross_{p['body']}.csv", "csv": to_csv(rows)}


def render_count22(p: dict):
    return html.Div([_note(p["note"]), _table(["Count", "Calendar days", "Date", "Weekday"],
                                              [[r["count"], r["calendar_days"], r["date"], r["weekday"]] for r in p["rows"]])]), \
        {"name": "master_time_factor_22.csv", "csv": to_csv(p["rows"])}


def render_projector(p: dict):
    rows = p["rows"]
    cols = ["pivot_date", "pivot_type", "pivot_price", "adjusted_price", "cycle", "degrees", "radians", "result", "unit",
            "calendar_days", "future_datetime"] + (["cluster", "cluster_pivots"] if p.get("cluster_days") else [])
    kids = [_note(f"{p['formula']} Multiplier {p['multiplier']}, {p['mode']} mode, cycles {', '.join(map(str, p['cycles']))}. "
                  f"Sorted by {'future date' if p['sort_by'] == 'future' else 'pivot date'}. {p['note']}")]
    if p.get("data_note"):
        kids.append(_note(p["data_note"], AMBER))
    kids.append(_note("Pivot rule: a high above the highs of N bars on each side (a low below the lows); equal extremes do not "
                      "qualify. Future time = pivot date at 00:00 + projected days."))
    kids.append(_h(f"Pivots ({len(p['pivots'])})"))
    kids.append(_table(["Date", "Type", "Price", "Adjusted", "Source"],
                       [[x["date"], x["type"], x["price"], x["adjusted_price"], x["source"]] for x in p["pivots"]]))
    kids.append(_h(f"Projections ({len(rows)}{', first ' + str(MAX_SHOWN) + ' shown; the CSV has all' if len(rows) > MAX_SHOWN else ''})"))
    kids.append(_table(cols, [[r.get(c, "") for c in cols] for r in rows[:MAX_SHOWN]]))
    return html.Div(kids), {"name": "pi_over_4_projections.csv", "csv": to_csv(rows)}
