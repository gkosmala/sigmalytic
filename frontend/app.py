# SIGMALYTIC_STEP100R_L3_FAST_FIRST_LOAD_TAB_STATE_SYNC
# SIGMALYTIC_STEP100R_K_CAMPAIGN_TAB_ACTIVE_ROUTER_WIRING
# SIGMALYTIC_STEP100R_I_LINE_BASED_TAB_FREEZE_REPAIR
# SIGMALYTIC_STEP100R_E_FORCE_VALID_FIRST_LOAD_RADAR_TAB
# SIGMALYTIC_STEP100R_C_FRONTEND_PERMANENT_NAG_REPAIR
# Sigmalytic v2.2 — integer x-axis for proper candle rendering
"""
Sigmalytic Quant Corporation — Decision Intelligence Platform
Institutional-Grade Frontend · Dash + Plotly
Includes: Behavioral Intelligence Layer v1.0
"""

# test build filter frontend
from __future__ import annotations
try:  # adds Sigmalytic's backend key to requests (see backend_auth.py)
    import frontend.backend_auth  # noqa: F401
except ImportError:
    import backend_auth  # noqa: F401
import collections
import hashlib
import json
import os
import re
import random
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import threading
from concurrent.futures import ThreadPoolExecutor

import dash
from flask import Response, request
from dash import dcc, html, Input, Output, State, no_update, callback_context, MATCH, ALL
import plotly.graph_objects as go
import requests as req

# All Command Center market times follow New York daylight-saving rules.
MARKET_ET = ZoneInfo("America/New_York")

# FIX (2026-07-25): When this file is loaded as `frontend.app` (as gunicorn
# does: `gunicorn "frontend.app:server"`), Python only adds the repo root to
# sys.path -- NOT frontend/ itself. The old `python frontend/app.py`
# invocation auto-added frontend/ as the running script's own directory,
# which is why the bare imports directly below (campaign_tab, portfolio_tab,
# trade_journal_tab, status_center) worked under that invocation style but
# silently failed under gunicorn's -- falling back to None and showing
# "module did not import" in the UI. This restores the same behavior
# explicitly, regardless of how the file is loaded. Must run before any of
# the bare imports below, which is why it's here rather than further down
# near the other sys.path.insert call.
import sys as _early_sys
_early_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from shared_cache import shared_cache
except Exception:
    shared_cache = None

# SIGMALYTIC_STEP100R_K_CAMPAIGN_TAB_IMPORT
try:
    from campaign_tab import build_campaign_tab as build_campaign_tab
except Exception:
    build_campaign_tab = None

try:
    from portfolio_tab import build_portfolio_tab as build_portfolio_tab
except Exception:
    build_portfolio_tab = None

try:
    from trade_journal_tab import build_trade_journal_tab as build_trade_journal_tab
except Exception:
    build_trade_journal_tab = None

try:
    from report_pack_ui import build_block as _report_pack_build, register as _report_pack_register
except Exception:
    _report_pack_build = _report_pack_register = None

try:
    from paper_trading_ui import build_block as _paper_build, register as _paper_register
except Exception:
    _paper_build = _paper_register = None

try:
    from content_hub_ui import render_checklist as _content_hub_checklist
except Exception:
    _content_hub_checklist = None

try:
    from content_hub_ui import render_package as _content_hub_render
    from astro_research_ui import render_table as _astro_table, render_report as _astro_run, render_backtest as _astro_bt, render_level_test as _astro_lt
except Exception:
    _content_hub_render = None
    _astro_table = _astro_run = _astro_bt = _astro_lt = None

try:
    import astro_wheels_ui as _aw_ui
except Exception:
    _aw_ui = None

try:
    import es_terminal_tab as _es_terminal
except Exception:
    _es_terminal = None

try:
    import horizonx_tab as _horizonx
except Exception:
    _horizonx = None

try:
    import macro_radar_tab as _macro_radar
except Exception:
    _macro_radar = None

try:
    import ai_radar_tab as _ai_radar
except Exception:
    _ai_radar = None

try:
    import financial_radar_tab as _fin_radar
except Exception:
    _fin_radar = None

try:
    from catalyst_engine_ui import render as _catalyst_render
except Exception:
    _catalyst_render = None

try:
    from broker_bi_tab import build_broker_bi_tab, register_broker_bi_callbacks
except Exception:
    build_broker_bi_tab = None
    register_broker_bi_callbacks = None

try:
    from imbalance_tab import build_imbalance_tab
except Exception:
    build_imbalance_tab = None

try:
    from weis_state_preview_view import render_weis_state_preview
    from radar_bars_check_view import render_radar_bars_check
except Exception:
    render_weis_state_preview = None
    render_radar_bars_check = None

try:
    from live_opportunity_center import (
        build_live_opportunity_center as build_status_center,
        register_live_opportunity_center_callbacks,
    )
except Exception:
    build_status_center = None
    register_live_opportunity_center_callbacks = None

import sys, pathlib

# ── Safe preflight palette definitions ────────────────────────────────────────
# These must exist before any global CSS f-strings are evaluated.
WHITE = "#FFFFFF"
TEXT = WHITE
MUTED = WHITE
TEXT_DIM = WHITE
SUBTLE = WHITE
GRAY = WHITE
GRAY_DIM = WHITE

NAVY = "#081827"
NAVY_MID = "#0B1F35"
NAVY_LIGHT = "#102A44"
BORDER = "rgba(148,163,184,.24)"
BORDER_T = "rgba(45,212,191,.55)"
TEAL = "#2DD4BF"
TEAL_DIM = "#34D399"
TEAL_GLOW = "rgba(45,212,191,.16)"
BLUE_DIM = "#93C5FD"
YELLOW_DIM = "#FDE68A"
RED_DIM = "#FB7185"
PURPLE = "#C4B5FD"
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from shared.engine import (
    sanitize_symbol, create_live_update, get_key_levels, touch_probability,
)

BACKEND_HTTP      = os.getenv("BACKEND_URL", "https://sigmalytic-backend.onrender.com")
FRONTEND_URL      = os.getenv("FRONTEND_URL", "https://sigmalytic-frontend.onrender.com")
SUPABASE_URL      = os.getenv("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
BACKEND_WS   = os.getenv("BACKEND_WS_URL", "ws://localhost:8000")


# FIX (2026-07-25): proactively keeps the shared cache warm for every
# endpoint used across tabs, instead of waiting for a user's click to
# trigger a refresh after the TTL expires. This is what actually makes
# tab-switching consistently fast rather than "fast most of the time,
# occasionally slow when the cache just expired." Registered once per
# worker process at import time; with Redis active, all worker processes
# coordinate so only one of them performs each scheduled refresh.
def _start_all_background_refreshers():
    if shared_cache is None:
        return

    def _make_fetcher(path, extra_headers=None, timeout=20):
        def _fetch():
            try:
                r = req.get(f"{BACKEND_HTTP}{path}", headers=extra_headers or {}, timeout=timeout)
                return r.json() if r.ok else {}
            except Exception:
                return {}
        return _fetch

    demo_auth_headers = {"Authorization": "Bearer demo"}

    # FIX (2026-07-27): real production logs showed 6-7 of these large,
    # campaign-heavy endpoints all firing within the same 20-40 second
    # window, every single cycle -- because every thread started at
    # roughly the same moment (worker boot) with similar intervals. That
    # repeated concurrent burst, not slow gradual growth, is what was
    # actually spiking memory and crashing the backend. Each endpoint now
    # gets a staggered initial delay (roughly 8s apart) so they land at
    # different points in time on every cycle, not just the first one.
    #
    # (path, ttl_seconds, refresh_interval_seconds, extra_headers, initial_delay_seconds)
    endpoints = [
        ("/api/campaigns/active", 120, 90, None, 0),
        # The completed universe scan is shared market data; keep it warm so
        # opening Live Opportunity Center does not wait for this endpoint.
        ("/api/weis-radar/results", 180, 120, None, 8),
        ("/api/radar/scores", 90, 65, None, 16),
        ("/api/radar/scores?limit=25", 90, 65, None, 24),
        ("/api/scoreboard", 120, 90, None, 32),
        ("/api/radar/divergence", 90, 65, None, 40),
        ("/api/radar/intelligence?limit=8", 90, 65, None, 64),
        ("/api/journal/trades", 90, 65, demo_auth_headers, 72),
        ("/api/journal/profile", 90, 65, demo_auth_headers, 80),
    ]

    for path, ttl_seconds, refresh_interval_seconds, headers, initial_delay in endpoints:
        shared_cache.start_background_refresh(
            key=path,
            fetch_fn=_make_fetcher(path, extra_headers=headers),
            ttl_seconds=ttl_seconds,
            refresh_interval_seconds=refresh_interval_seconds,
            initial_delay_seconds=initial_delay,
        )


_start_all_background_refreshers()


# SIGMALYTIC_RFA25H_COMMAND_CENTER_FRESHNESS_VISIBLE_START
def _rfa25h_color(name, fallback):
    return globals().get(name, fallback)


def _rfa25h_fetch_json(path, timeout=20):
    """Nonblocking read of the background-refreshed Radar cache."""
    if shared_cache is None:
        return {}
    try:
        data = shared_cache.peek_stale(path)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _rfa25h_safe_list(value):
    return value if isinstance(value, list) else []


def _rfa25h_max_ts(rows, key):
    values = []
    for row in _rfa25h_safe_list(rows):
        if not isinstance(row, dict):
            continue
        value = str(row.get(key) or "").strip()
        if value:
            values.append(value)
    return max(values) if values else "-"


def _rfa25h_fmt_ts(value):
    if not value:
        return "-"
    text = str(value).strip()
    if not text:
        return "-"
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        # The Radar engine emits UTC timestamps; its older fallback can
        # omit the offset while still representing UTC.
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(MARKET_ET).strftime("%Y-%m-%d %I:%M:%S %p %Z")
    except (ValueError, OverflowError):
        return text  # Non-time cache labels should stay readable.


def _rfa25h_chip(label, value, accent):
    navy_mid = _rfa25h_color("NAVY_MID", "#0f172a")
    border = _rfa25h_color("BORDER", "rgba(255,255,255,.08)")
    muted = _rfa25h_color("MUTED", "#64748b")

    return html.Div([
        html.Div(label, style={
            "fontSize": "8px",
            "fontWeight": "900",
            "color": muted,
            "textTransform": "uppercase",
            "letterSpacing": ".08em",
            "marginBottom": "3px",
        }),
        html.Div(_rfa25h_fmt_ts(value), style={
            "fontSize": "10px",
            "fontWeight": "900",
            "color": accent,
            "fontFamily": "DM Mono, monospace",
            "whiteSpace": "nowrap",
        }),
    ], style={
        "background": navy_mid,
        "border": f"1px solid {border}",
        "borderRadius": "9px",
        "padding": "7px 9px",
        "minWidth": "132px",
    })


def _rfa25h_freshness_status(radar_refresh_iso):
    """
    Return the age of the last Radar calculation, not quote freshness.
    Never raises; a missing or unparseable timestamp is always treated as
    NOT live, since this function must never claim freshness it cannot
    actually verify.
    """
    red = _rfa25h_color("RED_DIM", "#fb7185")
    yellow = _rfa25h_color("YELLOW_DIM", "#fde68a")
    teal = _rfa25h_color("TEAL_DIM", "#34d399")

    if not radar_refresh_iso or radar_refresh_iso == "-":
        return "NO DATA", red

    try:
        text = str(radar_refresh_iso).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        ts = datetime.fromisoformat(text)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
    except Exception:
        return "UNKNOWN", red

    age = datetime.now(timezone.utc) - ts
    if age < timedelta(0):
        return "UNKNOWN", yellow
    if age <= timedelta(minutes=15):
        return "RECENT SNAPSHOT", teal
    if age <= timedelta(hours=2):
        return "OLDER SNAPSHOT", yellow
    return "STALE SNAPSHOT", red


def _rfa25h_command_center_freshness_title():
    white = _rfa25h_color("WHITE", "#f1f5f9")
    muted = _rfa25h_color("MUTED", "#64748b")
    teal = _rfa25h_color("TEAL_DIM", "#34d399")
    blue = _rfa25h_color("BLUE_DIM", "#93c5fd")
    yellow = _rfa25h_color("YELLOW_DIM", "#fde68a")
    border = _rfa25h_color("BORDER", "rgba(255,255,255,.08)")

    # REMOVED (2026-09-13): the /api/campaigns/active fetch this used to
    # make (for "Campaign Refresh" and "Evidence Refresh" below) is now
    # pointless -- Campaign Intelligence's backend was archived earlier
    # this session, so that endpoint always returns an empty campaigns
    # list. Both chips would have shown a permanent, meaningless blank
    # timestamp, and worse: _rfa25h_freshness_status() defensively
    # returns ("NO DATA", red) for a missing timestamp, which drove the
    # panel's OVERALL title color/label too -- meaning this whole panel
    # would have shown a permanent red "NO DATA" title even while the
    # still-relevant Radar indicators below were perfectly healthy.
    # Rebased the title on radar_refresh instead, the one remaining
    # timestamp in this panel that's still genuinely meaningful.
    radar = _rfa25h_fetch_json("/api/radar/scores?limit=25")
    cache = radar.get("cache") if isinstance(radar.get("cache"), dict) else {}

    # The active Radar engine reports a Unix timestamp in last_scan;
    # the compatibility fallback reports an ISO generated_at.
    radar_refresh = radar.get("generated_at") or "-"
    refresh_kind = "Fallback Built"
    try:
        last_scan = radar.get("last_scan")
        if last_scan is not None:
            radar_refresh = datetime.fromtimestamp(float(last_scan), timezone.utc).isoformat()
            refresh_kind = "Radar Scan"
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    radar_served = radar.get("served_at")
    radar_cache = cache.get("mode")
    radar_chips = [_rfa25h_chip(refresh_kind, radar_refresh, blue)]
    # The active Radar engine does not return fallback cache/served fields.
    # Show those chips only when the response actually contains them.
    if radar_cache:
        radar_chips.append(_rfa25h_chip("Radar Cache", radar_cache, yellow))
    if radar_served:
        radar_chips.append(_rfa25h_chip("Radar Served", radar_served, muted))

    freshness_label, freshness_color = _rfa25h_freshness_status(radar_refresh)
    title_text = f"Radar Snapshot — {freshness_label}"

    return html.Div([
        html.Div(title_text, style={
            "fontSize": "14px",
            "fontWeight": "900",
            "color": freshness_color,
            "marginBottom": "8px",
        }),
        html.Div("Radar scan or fallback build time (not current quote or candle)", style={
            "fontSize": "9px",
            "fontWeight": "900",
            "color": muted,
            "textTransform": "uppercase",
            "letterSpacing": ".1em",
            "marginBottom": "7px",
        }),
        html.Div(radar_chips, style={
            "display": "flex",
            "gap": "8px",
            "flexWrap": "wrap",
            "alignItems": "center",
            "borderTop": f"1px solid {border}",
            "paddingTop": "8px",
        }),
    ])
# SIGMALYTIC_RFA25H_COMMAND_CENTER_FRESHNESS_VISIBLE_END



TIMEFRAMES   = ["1m", "5m", "15m", "1H", "2H", "4H", "1D", "1W"]
USER_ID      = "demo_user_001"

TF_VOLATILITY = {"1m": 0.25, "5m": 0.60, "15m": 1.10, "1H": 2.00, "2H": 2.83, "4H": 4.00, "1D": 4.50, "1W": 9.00}
TF_INTERVAL   = {"1m": 60,   "5m": 300,  "15m": 900,  "1H": 3600, "2H": 7200, "4H": 14400, "1D": 86400, "1W": 604800}
TF_TICKFMT    = {"1m": "%H:%M", "5m": "%H:%M", "15m": "%H:%M",
                 "1H": "%b %d %H:%M", "2H": "%b %d %H:%M", "4H": "%b %d %H:%M", "1D": "%b %d", "1W": "%b %d '%y"}

# ── Brand tokens ───────────────────────────────────────────────────────────────
WHITE = "#FFFFFF"
NAVY      = "#0d1b2e"; NAVY_CARD = "#111f35"; NAVY_MID = "#0f172a"
TEAL      = "#2d8f6f"; TEAL_DIM  = "#34d399"; TEAL_GLOW = "rgba(45,143,111,.18)"
RED_DIM   = "#f87171"; RED_GLOW  = "rgba(239,68,68,.15)"
YELLOW    = "#f59e0b"; YELLOW_DIM= "#fde68a"
BLUE_DIM  = "#93c5fd"; MUTED = WHITE; TEXT = WHITE
PURPLE    = "#a78bfa"; PURPLE_GLOW = "rgba(167,139,250,.15)"

GLOBAL_CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600;700;800;900&family=DM+Mono:wght@400;500&display=swap');
@keyframes sigmaAlertToast {{
    0%   {{ opacity: 0; transform: translateY(-12px); }}
    8%   {{ opacity: 1; transform: translateY(0); }}
    88%  {{ opacity: 1; transform: translateY(0); }}
    100% {{ opacity: 0; transform: translateY(-12px); }}
}}
*,*::before,*::after{{box-sizing:border-box;margin:0;padding:0;}}
body{{background:{NAVY};color:{WHITE};font-family:'DM Sans',ui-sans-serif,system-ui,sans-serif;font-size:14px;line-height:1.5;-webkit-font-smoothing:antialiased;}}
::-webkit-scrollbar{{width:8px;height:4px;}}
::-webkit-scrollbar-track{{background:{NAVY};}}
::-webkit-scrollbar-thumb{{background:{TEAL};border-radius:2px;}}
/* FIX (2026-08-26, fourth follow-up): switched from the app's TEAL
   scrollbar color (reported as reading like sea-foam, not a proper
   green) to #4ade80 -- the same solid green already used for "up"
   volume bars in this exact chart, so the slider color genuinely
   matches something already establishedly green in this component,
   not an unrelated app-wide accent. Width (8px) still matches the
   main scrollbar, per the original request. */
/* FIX (2026-08-26, fifth follow-up): switched from vertical to
   horizontal sliders per explicit redesign -- a horizontal rail's
   thickness is controlled by height, not width (the reverse of the
   vertical case this replaced). */
.weis-radar-vol-slider .rc-slider-rail{{height:8px;background:{NAVY};border-radius:2px;}}
.weis-radar-vol-slider .rc-slider-track{{height:8px;background:#4ade80;border-radius:2px;}}
.weis-radar-vol-slider .rc-slider-handle{{width:12px;height:12px;margin-top:-2px;background:#4ade80;border:2px solid #4ade80;}}
.weis-radar-vol-slider .rc-slider-handle:hover,.weis-radar-vol-slider .rc-slider-handle:focus{{border-color:#4ade80;box-shadow:none;}}
button{{font-family:inherit;cursor:pointer;border:none;outline:none;}}
input,textarea,select{{font-family:inherit;outline:none;}}
.Select-control,.Select-menu-outer,.Select--single>.Select-control .Select-value,
.Select-placeholder,.Select-value-label{{background:{NAVY_MID} !important;color:{WHITE} !important;}}
.Select-menu-outer{{border:1px solid {BORDER} !important;border-radius:10px !important;overflow:hidden;z-index:9999 !important;}}
.Select-option{{background:{NAVY_MID} !important;color:{TEXT} !important;padding:10px 14px !important;font-size:13px !important;}}
.Select-option:hover,.Select-option.is-focused{{background:{TEAL_GLOW} !important;color:{WHITE} !important;}}
.Select-option.is-selected{{background:rgba(45,143,111,.3) !important;color:{TEAL_DIM} !important;font-weight:700;}}
.Select-arrow{{border-color:{MUTED} transparent transparent !important;}}
.Select-control{{border:1px solid {BORDER} !important;border-radius:10px !important;min-height:40px !important;}}
.Select-control:hover{{border-color:{BORDER_T} !important;}}
.is-open .Select-control{{border-color:{BORDER_T} !important;border-radius:10px 10px 0 0 !important;}}
.sig-tooltip{{position:relative;display:inline-block;}}
.sig-tooltip .sig-tooltip-text{{
    visibility:hidden;opacity:0;position:absolute;z-index:1000;
    bottom:125%;left:50%;transform:translateX(-50%);
    background:{NAVY_MID};
    border:1px solid {BORDER_T};color:{WHITE};
    font-size:11px;font-weight:700;line-height:1.5;
    white-space:pre-line;text-align:left;
    padding:8px 10px;border-radius:8px;width:max-content;max-width:280px;
    box-shadow:0 6px 20px rgba(0,0,0,.4);
    transition:opacity .1s ease;pointer-events:none;
}}
.sig-tooltip:hover .sig-tooltip-text{{visibility:visible;opacity:1;}}
"""

# ── Helpers ────────────────────────────────────────────────────────────────────


# ── Historical Probability Display Helpers ───────────────────────────────────
def _fmt_pct(v, default="—"):
    try:
        if v is None or v == "":
            return default
        return f"{float(v):.1f}%"
    except Exception:
        return default

def _fmt_signed_pct(v, default="—"):
    try:
        if v is None or v == "":
            return default
        n = float(v)
        return f"{n:+.2f}%"
    except Exception:
        return default

def _fmt_num(v, default="—"):
    try:
        if v is None or v == "":
            return default
        n = float(v)
        if abs(n) >= 1000:
            return f"{n:,.0f}"
        return f"{n:.2f}"
    except Exception:
        return default

def _fmt_int(v, default="—"):
    try:
        if v is None or v == "":
            return default
        return f"{int(float(v)):,}"
    except Exception:
        return default

def _probability_grade_color(grade):
    g = str(grade or "").upper().strip()
    if g.startswith("A"):
        return TEAL
    if g.startswith("B"):
        return BLUE_DIM
    if g.startswith("C"):
        return YELLOW_DIM
    if g in {"D", "F", "AVOID"}:
        return RED_DIM
    return WHITE

def _historical_edge_payload(row):
    row = row or {}
    return {
        "grade": row.get("probability_grade") or row.get("historical_grade") or "Unrated",
        "success": row.get("historical_success") or row.get("historical_success_rate") or row.get("historical_tradeable_rate"),
        "expected_return": row.get("expected_return") or row.get("historical_expected_return"),
        "edge_ratio": row.get("edge_ratio") or row.get("historical_edge_ratio"),
        "matches": row.get("historical_matches"),
        "confidence": row.get("probability_confidence") or row.get("historical_confidence"),
        "score": row.get("expected_opportunity_score"),
        "edge_score": row.get("edge_score") or row.get("expected_opportunity_score"),
        "match_type": row.get("probability_match_type"),
        "setup": row.get("probability_setup_type") or row.get("setup_type"),
        "weekly": row.get("probability_weekly_regime") or row.get("weekly_regime"),
    }

def historical_edge_card(row):
    p = _historical_edge_payload(row)
    grade = p["grade"]
    grade_color = _probability_grade_color(grade)
    return html.Div([
        html.Div("Historical Edge", style={"fontSize":"13px","fontWeight":"800","color":WHITE,"letterSpacing":".4px","marginBottom":"8px"}),
        html.Div([
            html.Div([
                html.Div("Grade", style={"fontSize":"11px","color":WHITE}),
                html.Div(str(grade), style={"fontSize":"30px","fontWeight":"900","color":grade_color,"lineHeight":"1"}),
            ], style={"minWidth":"76px"}),
            html.Div([
                html.Div("Probability", style={"fontSize":"11px","color":WHITE}),
                html.Div(_fmt_pct(p["success"]), style={"fontSize":"22px","fontWeight":"900","color":WHITE}),
            ], style={"minWidth":"130px"}),
            html.Div([
                html.Div("Expected Return", style={"fontSize":"11px","color":WHITE}),
                html.Div(_fmt_signed_pct(p["expected_return"]), style={"fontSize":"22px","fontWeight":"900","color":WHITE}),
            ], style={"minWidth":"130px"}),
        ], style={"display":"flex","gap":"16px","flexWrap":"wrap","alignItems":"center"}),
        html.Div([
            html.Div([
                html.Div("Edge Ratio", style={"fontSize":"11px","color":WHITE}),
                html.Div(_fmt_num(p["edge_ratio"]), style={"fontSize":"16px","fontWeight":"800","color":WHITE}),
            ]),
            html.Div([
                html.Div("Matches", style={"fontSize":"11px","color":WHITE}),
                html.Div(_fmt_int(p["matches"]), style={"fontSize":"16px","fontWeight":"800","color":WHITE}),
            ]),
            html.Div([
                html.Div("Confidence", style={"fontSize":"11px","color":WHITE}),
                html.Div(str(p["confidence"] or "—"), style={"fontSize":"16px","fontWeight":"800","color":WHITE}),
            ]),
            html.Div([
                html.Div("Match", style={"fontSize":"11px","color":WHITE}),
                html.Div(str(p["match_type"] or "—").replace("_"," "), style={"fontSize":"13px","fontWeight":"700","color":WHITE}),
            ]),
        ], style={"display":"grid","gridTemplateColumns":"repeat(4,minmax(90px,1fr))","gap":"10px","marginTop":"12px"}),
        html.Div([
            html.Span(str(p["weekly"] or "Weekly: —"), style={"color":WHITE,"fontSize":"12px","fontWeight":"700"}),
            html.Span(" · ", style={"color":WHITE}),
            html.Span(str(p["setup"] or "Setup: —"), style={"color":WHITE,"fontSize":"12px","fontWeight":"700"}),
        ], style={"marginTop":"10px"}),
    ], style={
        "border":"1px solid rgba(45,212,191,.26)",
        "background":"rgba(8,24,39,.72)",
        "borderRadius":"16px",
        "padding":"14px",
        "boxShadow":"0 0 0 1px rgba(45,212,191,.08) inset",
        "color":WHITE,
    })

def probability_metric_pills(row):
    p = _historical_edge_payload(row)
    grade_color = _probability_grade_color(p["grade"])
    return html.Div([
        html.Div([html.Span("Grade ", style={"color":WHITE}), html.B(str(p["grade"]), style={"color":grade_color})], className="prob-pill"),
        html.Div([html.Span("Success ", style={"color":WHITE}), html.B(_fmt_pct(p["success"]), style={"color":WHITE})], className="prob-pill"),
        html.Div([html.Span("Exp Ret ", style={"color":WHITE}), html.B(_fmt_signed_pct(p["expected_return"]), style={"color":WHITE})], className="prob-pill"),
        html.Div([html.Span("Edge ", style={"color":WHITE}), html.B(_fmt_num(p["edge_ratio"]), style={"color":WHITE})], className="prob-pill"),
        html.Div([html.Span("Matches ", style={"color":WHITE}), html.B(_fmt_int(p["matches"]), style={"color":WHITE})], className="prob-pill"),
    ], style={"display":"flex","gap":"8px","flexWrap":"wrap","marginTop":"10px"})

def _current_user_id(session=None):
    """Real logged-in user id if available, else the shared demo id."""
    return (session or {}).get("user_id") or USER_ID


def _auth_headers(session=None):
    """Authorization header for the logged-in user, or empty for demo/no session."""
    token = (session or {}).get("access_token", "")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _track(event_type, symbol, price=None, timeframe=None, regime=None,
           decision_score=None, decision_status=None, metadata=None, session=None):
    """Fire-and-forget behavioral event to backend.

    SECURITY/CORRECTNESS FIX (2026-07-28): this used to always send the
    hardcoded USER_ID constant ("demo_user_001") no matter who was actually
    logged in -- meaning every real user's behavior events were being
    written into the shared demo account instead of their own. Now takes
    the caller's session and sends that user's real id and auth token
    (the backend verifies the token independently either way, but sending
    the right identity is what makes a logged-in user's own dashboard
    show their own data).
    """
    try:
        req.post(f"{BACKEND_HTTP}/api/behavior/event", json={
            "user_id": _current_user_id(session), "event_type": event_type, "symbol": symbol,
            "price": price, "timeframe": timeframe, "market_regime": regime,
            "decision_score": decision_score, "decision_status": decision_status,
            "metadata": metadata or {},
        }, headers=_auth_headers(session), timeout=2)
    except Exception:
        pass

def _get(path, headers=None, ttl_seconds=90, timeout=15, **params):
    def _do_fetch():
        try:
            r = req.get(f"{BACKEND_HTTP}{path}", params=params, headers=headers or {}, timeout=timeout)
            if r.ok:
                return r.json()
            print(f"[GET_FAIL] {path}: backend returned {r.status_code}: {r.text[:200]}", flush=True)
            return {}
        except Exception as _get_exc:
            # FIX (2026-08-13): same silent-failure pattern already
            # found and fixed once tonight in on_tick() -- this
            # shared function is used throughout the entire app, so
            # this could have been masking real failures anywhere,
            # not just the case (the Weis Analysis tab's PnF card
            # showing "Data not available (UNKNOWN)" with zero trace
            # in the logs) that surfaced it.
            print(f"[GET_FAIL] {path}: {type(_get_exc).__name__}: {_get_exc}", flush=True)
            return {}

    if shared_cache is None or params or headers:
        # Don't cache calls with extra query params or per-user auth headers --
        # the cache key is just the path string, so a parameterized/authenticated
        # call could silently return another call's (or another user's!)
        # cached result. Rare in this codebase, but safer to just fetch fresh.
        return _do_fetch()

    return shared_cache.get_or_fetch(path, _do_fetch, ttl_seconds=ttl_seconds)


# ============================================================
# D3F.1B LIVE DASH CONTROLLED PERSISTENCE PANEL
# Mode: read-only frontend display. GET only. No write. No D3D. No Stripe.
# ============================================================
def _d3f1b_bool_text(value):
    if value is True:
        return "True"
    if value is False:
        return "False"
    return "Unknown"


def _d3f1b_guardrail_clean(data):
    if not isinstance(data, dict):
        return False

    return (
        data.get("writes_to_supabase") is False
        and data.get("supabase_write_authorized") is False
        and data.get("persistence_write_authorized") is False
        and data.get("mutates_campaigns") is False
        and data.get("executes_d3d") is False
        and data.get("authorizes_d3d") is False
        and data.get("operator_control_confirmed") is False
        and data.get("composite_operator_control_confirmed") is False
        and data.get("not_a_trade_signal") is True
        and data.get("touches_stripe") is False
    )


def _d3f1b_row(label, value):
    # FIX (2026-08-09): overflowWrap:"anywhere" broke long identifier
    # strings at literally any character, splitting whole words like
    # "SWEEP" into "S" on one line and "WEEP" on the next. Underscores
    # in these values are the real, logical word boundaries -- insert
    # an actual break opportunity (a zero-width space) only there, so
    # wrapping only ever happens between words, never inside one.
    value_text = str(value).replace("_", "_\u200b")
    return html.Div(
        [
            html.Span(label, style={"color": "#94a3b8", "flexShrink": "0"}),
            html.Span(value_text, style={
                "fontWeight": "700", "textAlign": "right",
                "overflowWrap": "break-word", "wordBreak": "normal",
                "minWidth": "0",
            }),
        ],
        style={
            "display": "flex",
            "justifyContent": "space-between",
            "alignItems": "flex-start",
            "gap": "14px",
            "padding": "6px 0",
            "borderTop": "1px solid rgba(148,163,184,0.14)",
            "fontSize": "13px",
            "minWidth": "0",
        },
    )


def _build_d3f1b_controlled_persistence_lifecycle_panel(session=None):
    endpoint = "/api/alerts/read-only/controlled-persistence-final-lifecycle-regression-sweep"

    # FIX (2026-08-09): _get() silently swallows any non-OK HTTP status
    # (401/403/500/etc) into an empty {} -- confirmed directly as the
    # root cause of every field on this panel showing "Unknown" with
    # zero indication of why. Bypassed here with a direct request so
    # this panel (whose entire purpose is showing accurate diagnostic
    # status) can surface the real status code and response instead of
    # silently looking like empty/missing data.
    try:
        r = req.get(f"{BACKEND_HTTP}{endpoint}", headers=_auth_headers(session), timeout=15)
        if r.status_code == 401:
            data = {
                "ok": False, "d3e_phase": "D3E.9", "final_lifecycle_verified": False,
                "final_lifecycle_status": "D3F1B_NOT_SIGNED_IN",
                "error": "Not signed in, or session expired. Please sign in again.",
                "writes_to_supabase": False, "supabase_write_authorized": False,
                "persistence_write_authorized": False, "mutates_campaigns": False,
                "executes_d3d": False, "authorizes_d3d": False,
                "operator_control_confirmed": False, "composite_operator_control_confirmed": False,
                "not_a_trade_signal": True, "touches_stripe": False,
            }
        elif r.status_code == 403:
            data = {
                "ok": False, "d3e_phase": "D3E.9", "final_lifecycle_verified": False,
                "final_lifecycle_status": "D3F1B_ADMIN_ACCESS_ONLY",
                "error": "Admin access only.",
                "writes_to_supabase": False, "supabase_write_authorized": False,
                "persistence_write_authorized": False, "mutates_campaigns": False,
                "executes_d3d": False, "authorizes_d3d": False,
                "operator_control_confirmed": False, "composite_operator_control_confirmed": False,
                "not_a_trade_signal": True, "touches_stripe": False,
            }
        elif not r.ok:
            data = {
                "ok": False, "d3e_phase": "D3E.9", "final_lifecycle_verified": False,
                "final_lifecycle_status": "D3F1B_BACKEND_ERROR",
                "error": f"Backend returned {r.status_code}: {r.text[:200]}",
                "writes_to_supabase": False, "supabase_write_authorized": False,
                "persistence_write_authorized": False, "mutates_campaigns": False,
                "executes_d3d": False, "authorizes_d3d": False,
                "operator_control_confirmed": False, "composite_operator_control_confirmed": False,
                "not_a_trade_signal": True, "touches_stripe": False,
            }
        else:
            data = r.json()
    except Exception as exc:
        data = {
            "ok": False,
            "d3e_phase": "D3E.9",
            "final_lifecycle_verified": False,
            "final_lifecycle_status": "D3F1B_FRONTEND_FETCH_ERROR",
            "error": str(exc)[:240],
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "composite_operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "touches_stripe": False,
        }

    if not isinstance(data, dict):
        data = {"ok": False, "final_lifecycle_verified": False}

    complete = data.get("final_lifecycle_verified") is True
    guardrail_clean = _d3f1b_guardrail_clean(data)

    status_text = "COMPLETE" if complete else "ATTENTION"
    guardrail_text = "Clean" if guardrail_clean else "Needs review"

    lifecycle_rows = [
        ("Phase", data.get("d3e_phase", "D3E.9")),
        ("Final lifecycle verified", _d3f1b_bool_text(data.get("final_lifecycle_verified", data.get("lifecycle_verified")))),
        ("Lifecycle status", data.get("final_lifecycle_status", data.get("lifecycle_status", "Unknown"))),
        ("Inserted audit row id", data.get("inserted_row_id", "Unknown")),
        ("Audit symbol", data.get("lifecycle_symbol", "Unknown")),
        ("Audit version", data.get("lifecycle_audit_version", "Unknown")),
        ("Operator-control status", data.get("lifecycle_operator_control_evidence_audit_status", "Unknown")),
        ("D3D status", data.get("lifecycle_d3d_dry_run_gate_audit_status", "Unknown")),
    ]

    guardrail_rows = [
        ("Writes to Supabase", _d3f1b_bool_text(data.get("writes_to_supabase"))),
        ("Supabase write authorized", _d3f1b_bool_text(data.get("supabase_write_authorized"))),
        ("Persistence write authorized", _d3f1b_bool_text(data.get("persistence_write_authorized"))),
        ("Campaign mutation", _d3f1b_bool_text(data.get("mutates_campaigns"))),
        ("D3D executed", _d3f1b_bool_text(data.get("executes_d3d"))),
        ("D3D authorized", _d3f1b_bool_text(data.get("authorizes_d3d"))),
        ("Operator control confirmed", _d3f1b_bool_text(data.get("operator_control_confirmed"))),
        ("Composite operator control confirmed", _d3f1b_bool_text(data.get("composite_operator_control_confirmed"))),
        ("Trade signal created", "False" if data.get("not_a_trade_signal") is True else "Unknown"),
        ("Stripe touched", _d3f1b_bool_text(data.get("touches_stripe"))),
    ]

    return html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                "Controlled Persistence Lifecycle",
                                style={
                                    "fontSize": "12px",
                                    "letterSpacing": "0.08em",
                                    "color": "#94a3b8",
                                    "textTransform": "uppercase",
                                },
                            ),
                            html.H2(
                                "D3E.9 Final Lifecycle Regression Sweep",
                                style={"margin": "6px 0 4px", "fontSize": "22px"},
                            ),
                            html.Div(
                                "Read-only Status Center display. No write. No campaign mutation. No D3D. No operator-control confirmation. No Stripe.",
                                style={"color": "#cbd5e1", "fontSize": "14px"},
                            ),
                        ]
                    ),
                    html.Div(
                        status_text,
                        style={
                            "borderRadius": "999px",
                            "padding": "8px 12px",
                            "fontWeight": "800",
                            "background": "rgba(22,101,52,0.35)" if complete else "rgba(127,29,29,0.35)",
                            "border": "1px solid rgba(34,197,94,0.5)" if complete else "1px solid rgba(248,113,113,0.5)",
                        },
                    ),
                ],
                style={
                    "display": "flex",
                    "justifyContent": "space-between",
                    "gap": "16px",
                    "alignItems": "center",
                    "marginBottom": "16px",
                },
            ),
            html.Div(
                [
                    html.Div(
                        [html.H3("Lifecycle Proof", style={"margin": "0 0 10px", "fontSize": "16px"})]
                        + [_d3f1b_row(label, value) for label, value in lifecycle_rows],
                        style={
                            "border": "1px solid rgba(148,163,184,0.22)",
                            "borderRadius": "12px",
                            "padding": "14px",
                            "minWidth": "0",
                        },
                    ),
                    html.Div(
                        [html.H3("Doctrine Guardrails", style={"margin": "0 0 10px", "fontSize": "16px"})]
                        + [_d3f1b_row(label, value) for label, value in guardrail_rows]
                        + [
                            html.Div(
                                f"Guardrail status: {guardrail_text}",
                                style={
                                    "marginTop": "12px",
                                    "fontWeight": "800",
                                    "color": "#86efac" if guardrail_clean else "#fecaca",
                                },
                            )
                        ],
                        style={
                            "border": "1px solid rgba(148,163,184,0.22)",
                            "borderRadius": "12px",
                            "padding": "14px",
                            "minWidth": "0",
                        },
                    ),
                ],
                style={
                    "display": "grid",
                    "gridTemplateColumns": "repeat(auto-fit, minmax(260px, 1fr))",
                    "gap": "14px",
                },
            ),
        ],
        id="d3f1b-controlled-persistence-lifecycle-panel",
        **{
            "data-d3f1b-endpoint": endpoint,
            "data-d3e-phase": "D3E.9",
            "data-read-only": "true",
        },
        style={
            "border": "1px solid rgba(148,163,184,0.35)",
            "borderRadius": "16px",
            "padding": "18px",
            "margin": "18px 0",
            "background": "rgba(15,23,42,0.78)",
            "color": "#e5e7eb",
        },
    )
# Legacy campaign-summary / Weis-Gamma status display retired.

def _post(path, body, headers=None):
    try:
        r = req.post(f"{BACKEND_HTTP}{path}", json=body, headers=headers or {}, timeout=4)
        return r.json() if r.ok else {}
    except Exception:
        return {}

def fetch_real_candles(symbol: str, tf: str, limit: int = 200, chart_hours: str = "all") -> list[dict]:
    """
    Fetch real OHLCV bars from backend Alpaca candle endpoint.
    No synthetic candles are created here.
    """
    tf_map = {
        "1m": "1Min",
        "5m": "5Min",
        "15m": "15Min",
        "1H": "1Hour",
        "2H": "2Hour",
        "4H": "4Hour",
        "1D": "1Day",
        "1W": "1Week",
        "1M": "1Month",
    }
    clean = sanitize_symbol(symbol or "")
    if not clean:
        return []

    timeframe = tf_map.get(tf)
    if timeframe is None:
        custom = re.fullmatch(r"([1-9][0-9]?)(m|H)", tf or "")
        if not custom:
            return []
        amount = int(custom.group(1))
        if amount > (59 if custom.group(2) == "m" else 23):
            return []
        timeframe = f"{amount}{'Min' if custom.group(2) == 'm' else 'Hour'}"
    if tf in ("1D", "1W", "1M"):
        chart_hours = "all"  # Session switching applies to intraday bars.

    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/candles/{clean}",
            params={"timeframe": timeframe, "limit": limit, "session_hours": chart_hours},
            timeout=35 if chart_hours != "all" else 8,
        )
        if not r.ok:
            print(f"REAL_CANDLES_HTTP_ERROR {clean} {timeframe}: {r.status_code} {r.text[:200]}")
            return []

        data = r.json() if r.ok else {}
        if not isinstance(data, dict) or data.get("ok") is False:
            print(f"REAL_CANDLES_BACKEND_ERROR {clean} {timeframe}: {str(data)[:250]}", flush=True)
            return []
        bars = data.get("bars", []) if isinstance(data, dict) else []

        cleaned = []
        for b in bars:
            try:
                cleaned.append({
                    "o": float(b["o"]),
                    "h": float(b["h"]),
                    "l": float(b["l"]),
                    "c": float(b["c"]),
                    "v": int(b.get("v", 0) or 0),
                    "t": str(b.get("t", "")),
                })
            except Exception:
                continue

        return cleaned[-limit:]

    except Exception as e:
        print(f"REAL_CANDLES_FETCH_ERROR {clean} {timeframe}: {e}")
        return []


def _bucket_start(dt: datetime, tf: str, chart_hours: str = "all") -> datetime | None:
    """
    Return the beginning of the selected timeframe bucket.
    This is what prevents the chart from creating a new candle on every tick.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)

    interval = re.fullmatch(r"([1-9][0-9]?)(m|H)", tf or "")
    if interval and chart_hours in ("premarket", "regular", "extended"):
        local = dt.astimezone(MARKET_ET)
        opening, closing = {"premarket": (240, 570),
                            "regular": (570, 960),
                            "extended": (240, 1200)}[chart_hours]
        minute_of_day = local.hour * 60 + local.minute
        if local.weekday() >= 5 or not opening <= minute_of_day < closing:
            return None
        duration = int(interval.group(1)) * (60 if interval.group(2) == "H" else 1)
        offset = opening + (minute_of_day - opening) // duration * duration
        return (local.replace(hour=0, minute=0, second=0, microsecond=0)
                + timedelta(minutes=offset)).astimezone(timezone.utc)

    if interval:
        duration = int(interval.group(1)) * (60 if interval.group(2) == "H" else 1)
        minute_of_day = dt.hour * 60 + dt.minute
        offset = minute_of_day // duration * duration
        return dt.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=offset)

    if tf == "1m":
        return dt.replace(second=0, microsecond=0)

    if tf == "5m":
        minute = (dt.minute // 5) * 5
        return dt.replace(minute=minute, second=0, microsecond=0)

    if tf == "15m":
        minute = (dt.minute // 15) * 15
        return dt.replace(minute=minute, second=0, microsecond=0)

    if tf == "1H":
        return dt.replace(minute=0, second=0, microsecond=0)

    if tf in ("2H", "4H"):
        # Alpaca historical multi-hour bars use fixed UTC clock boundaries.
        hours = 2 if tf == "2H" else 4
        return dt.replace(hour=(dt.hour // hours) * hours,
                          minute=0, second=0, microsecond=0)

    if tf == "1D":
        return dt.replace(hour=0, minute=0, second=0, microsecond=0)

    if tf == "1W":
        # Monday 00:00 UTC week bucket.
        start = dt - timedelta(days=dt.weekday())
        return start.replace(hour=0, minute=0, second=0, microsecond=0)

    if tf == "1M":
        return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    minute = (dt.minute // 5) * 5
    return dt.replace(minute=minute, second=0, microsecond=0)


def update_current_candle(candles: list[dict], price: float, volume: int, tick_time: str, tf: str,
                          bar_timestamp: str = None, limit: int = 200,
                          chart_hours: str = "all") -> list[dict]:
    """
    Update only the active candle while inside the selected timeframe.
    A new candle is appended only when the timeframe bucket rolls over.
    The stream's volume is an absolute ONE-MINUTE bar volume, not an
    incremental trade size. Historical bars supply aggregate volume for
    longer timeframes; never add that minute volume on every price poll.
    """
    try:
        tick_dt = datetime.fromisoformat(str(tick_time).replace("Z", "+00:00"))
    except Exception:
        tick_dt = datetime.now(timezone.utc)

    current_bucket = _bucket_start(tick_dt, tf, chart_hours)
    if current_bucket is None:
        return candles or []
    current_t = current_bucket.isoformat()

    minute_volume = None
    if tf == "1m" and bar_timestamp is not None:
        try:
            bar_dt = datetime.fromisoformat(str(bar_timestamp).replace("Z", "+00:00"))
            if _bucket_start(bar_dt, tf) == current_bucket:
                minute_volume = max(0, int(volume or 0))
        except (TypeError, ValueError, OverflowError):
            pass

    if not candles:
        return [{
            "o": price,
            "h": price,
            "l": price,
            "c": price,
            "v": minute_volume if minute_volume is not None else 0,
            "t": current_t,
        }]

    new_candles = [dict(c) for c in candles[-max(1, int(limit)):]]
    last = new_candles[-1]

    try:
        last_dt = datetime.fromisoformat(str(last.get("t", "")).replace("Z", "+00:00"))
        last_bucket = _bucket_start(last_dt, tf, chart_hours)
    except Exception:
        last_bucket = current_bucket

    if last_bucket == current_bucket:
        # Same candle: keep open fixed; update H/L/C and volume.
        last["h"] = max(float(last.get("h", price)), price)
        last["l"] = min(float(last.get("l", price)), price)
        last["c"] = price
        if minute_volume is not None:
            last["v"] = max(int(last.get("v", 0) or 0), minute_volume)
        last["t"] = current_t
        new_candles[-1] = last
    else:
        # New timeframe bucket: close previous candle, append new candle.
        new_candles.append({
            "o": price,
            "h": price,
            "l": price,
            "c": price,
            "v": minute_volume if minute_volume is not None else 0,
            "t": current_t,
        })

    return new_candles[-max(1, int(limit)):]

def _regime_from_live(live: dict) -> str:
    score = live.get("decision", {}).get("score", 50)
    price = live.get("price", 100)
    kl    = get_key_levels(price, count_guide=live.get("count_guide"))
    if score >= 80 and price >= kl.expansion: return "expansion"
    if score >= 70:                            return "trend_continuation"
    if score >= 45:                            return "neutral"
    if price <= kl.fail:                       return "reversal"
    return "compression"

# ── UI primitives ──────────────────────────────────────────────────────────────

def badge(text, color="teal"):
    p = {"teal":(TEAL_DIM,TEAL_GLOW,BORDER_T),"blue":(BLUE_DIM,"rgba(59,130,246,.12)","rgba(96,165,250,.35)"),
         "yellow":(YELLOW_DIM,"rgba(245,158,11,.12)","rgba(245,158,11,.35)"),
         "red":(RED_DIM,RED_GLOW,"rgba(239,68,68,.35)"),"gray":(TEXT,"rgba(100,116,139,.12)","rgba(100,116,139,.25)"),
         "purple":(PURPLE,PURPLE_GLOW,"rgba(167,139,250,.35)")}
    fg,bg,bdr = p.get(color, p["teal"])
    return html.Span(text, style={"borderRadius":"999px","border":f"1px solid {bdr}",
        "padding":"4px 12px","fontSize":"11px","fontWeight":"800","letterSpacing":".06em",
        "color":fg,"background":bg,"whiteSpace":"nowrap","textTransform":"uppercase"})

def metric_tile(label, value, accent=WHITE, sub=None):
    return html.Div([
        html.Span(label, style={"display":"block","color":WHITE,"fontSize":"11px","fontWeight":"600",
                                "textTransform":"uppercase","letterSpacing":".12em","marginBottom":"6px"}),
        html.Strong(value, style={"display":"block","color":accent,"fontSize":"15px","fontWeight":"800"}),
        *([html.Span(sub, style={"fontSize":"10px","color":WHITE,"marginTop":"2px","display":"block"})] if sub else []),
    ], style={"background":"rgba(0,0,0,.25)","border":f"1px solid {BORDER}",
               "borderRadius":"12px","padding":"14px 16px","minHeight":"64px"})

def card(children, sx=None):
    s = {"background":NAVY_CARD,"border":f"1px solid {BORDER}","borderRadius":"20px",
         "padding":"20px","boxShadow":"0 8px 32px rgba(0,0,0,.32)"}
    if sx: s.update(sx)
    return html.Section(children, style=s)

def build_welcome_foreword():
    """Founder acknowledgments, kept readable on the Welcome page."""
    acknowledgments = [
        "To my wife, Jan — you lived through more late nights and early mornings than anyone "
        "should have to, and you never once let me feel like this dream was a burden instead "
        "of a shared one. This app exists because you made room for it, and for me, in your "
        "life. There's no version of Sigmalytic without you.",
        "To Edwin Winder — for the countless meetings, the sage advice, and the gentle, "
        "persistent pushes that kept me pointed at the target when it would have been easier "
        "to drift. Your steadiness shaped this project as much as any line of code.",
        "To Lee Cahn — for so generously sharing your knowledge of the markets and trading. "
        "Your experience has been worth more than I can put into words, and I'm not sure I'll "
        "ever be able to thank you enough.",
        "To Statish Gajaraju — for fitting me into your schedule and setting the table. "
        "I am indebted and forever grateful.",
        "To Tim Thompson — you saw the vision before it was fully formed, and your enthusiasm "
        "became Sigmalytic's rocket fuel at exactly the moments it was needed most.",
        "To Gary Kaltbaum — your radio show taught me to see charts through words, a skill "
        "that quietly runs through everything this app tries to do.",
        "To my father — for teaching me the fundamentals of entrepreneurship, long before "
        "I knew I'd need them.",
        "And to my family — for giving me the space to chase this, and for believing in a "
        "dream you couldn't yet see.",
    ]
    paragraph_style = {"color":WHITE,"fontSize":"13px","lineHeight":"1.7","margin":"0 0 12px"}
    return html.Section([
        html.H3("Foreword", style={"color":TEAL_DIM,"fontSize":"17px","margin":"0 0 10px"}),
        html.P("Some things get built alone, and some things only get built because of who "
               "stands beside you while you build them. Sigmalytic is the second kind, and "
               "I want to take a moment to acknowledge the people who made it possible.",
               style=paragraph_style),
        html.Details([
            html.Summary("Read the full foreword", style={"color":TEAL_DIM,"fontSize":"13px",
                                                     "fontWeight":"800","cursor":"pointer"}),
            html.Div([html.P(paragraph, style=paragraph_style) for paragraph in acknowledgments],
                     style={"marginTop":"16px"}),
        ]),
    ], style={"background":NAVY_MID,"border":f"1px solid {BORDER}","borderRadius":"12px",
              "padding":"18px 20px","marginTop":"24px"})

def build_welcome_copyright():
    return html.Footer([
        html.Strong("© 2026 Sigmalytic Quant Corporation. All rights reserved.",
                    style={"color":WHITE,"fontSize":"14px","fontWeight":"900"}),
        html.P(
            "Sigmalytic's original application design, software and source code, analyses, "
            "reports, text, charts, and graphics are protected by copyright. "
            "Copying, modifying, distributing, or reusing these materials requires prior written "
            "permission, except as permitted by law or an applicable license. Third-party market "
            "data and licensed materials remain the property of their respective rights holders.",
            style={"color":WHITE,"fontSize":"12px","lineHeight":"1.6","margin":"10px 0"}),
        html.Div([
            html.A("Terms of Service", href=f"{BACKEND_HTTP}/terms", target="_blank",
                   style={"color":TEAL_DIM,"fontSize":"12px","textDecoration":"underline"}),
            html.A("Privacy Policy", href=f"{BACKEND_HTTP}/privacy", target="_blank",
                   style={"color":TEAL_DIM,"fontSize":"12px","textDecoration":"underline"}),
        ], style={"display":"flex","flexWrap":"wrap","gap":"18px"}),
    ], style={"background":NAVY_MID,"border":f"1px solid {BORDER_T}",
              "borderRadius":"12px","padding":"16px 20px","marginTop":"24px"})

def note_box(text, variant=""):
    s = {"border":f"1px solid {BORDER}","background":"rgba(0,0,0,.2)","borderRadius":"12px",
         "padding":"12px 14px","color":WHITE,"fontSize":"12px","lineHeight":"1.6"}
    if variant=="yellow": s.update({"borderColor":"rgba(245,158,11,.25)","background":"rgba(245,158,11,.08)","color":"#fef3c7"})
    elif variant=="blue":  s.update({"borderColor":"rgba(59,130,246,.25)","background":"rgba(59,130,246,.08)","color":"#dbeafe"})
    elif variant=="teal":  s.update({"borderColor":BORDER_T,"background":TEAL_GLOW,"color":"#d1fae5"})
    elif variant=="red":   s.update({"borderColor":"rgba(239,68,68,.25)","background":RED_GLOW,"color":"#fecaca"})
    elif variant=="purple":s.update({"borderColor":"rgba(167,139,250,.25)","background":PURPLE_GLOW,"color":"#ede9fe"})
    return html.Div(text, style=s)

def slabel(text):
    return html.Div(text, style={"color":WHITE,"fontSize":"10px","fontWeight":"800",
                                  "textTransform":"uppercase","letterSpacing":".28em","marginBottom":"8px"})

def pbar(label, value, color=None):
    pct = max(0, min(100, value))
    c = color or (TEAL_DIM if pct>=70 else (YELLOW_DIM if pct>=45 else RED_DIM))
    return html.Div([
        html.Div([html.Span(label,style={"color":WHITE,"fontSize":"12px","fontWeight":"600"}),
                  html.Span(f"{pct}%",style={"color":c,"fontWeight":"800","fontSize":"13px"})],
                 style={"display":"flex","justifyContent":"space-between","marginBottom":"6px"}),
        html.Div(html.Div(style={"width":f"{pct}%","height":"100%","borderRadius":"999px",
                                  "background":f"linear-gradient(90deg,#ef4444,{YELLOW},{TEAL_DIM})","transition":"width .5s"}),
                 style={"height":"8px","background":"rgba(255,255,255,.08)","borderRadius":"999px","overflow":"hidden"}),
    ])

def brow(label, value, tone):
    color = TEAL_DIM if tone=="up" else (RED_DIM if tone=="down" else YELLOW_DIM)
    return html.Div([
        html.Div([html.Span(label,style={"fontSize":"13px","fontWeight":"600","color":WHITE}),
                  html.Span(f"{value}%",style={"fontWeight":"800","color":color,"fontSize":"13px"})],
                 style={"display":"flex","justifyContent":"space-between","marginBottom":"6px"}),
        html.Div(html.Div(style={"width":f"{value}%","height":"100%","borderRadius":"999px",
                                  "background":f"linear-gradient(90deg,#ef4444,{YELLOW},{TEAL_DIM})"}),
                 style={"height":"7px","background":"rgba(255,255,255,.08)","borderRadius":"999px","overflow":"hidden"}),
    ], style={"border":f"1px solid {BORDER}","background":"rgba(0,0,0,.2)","borderRadius":"12px",
               "padding":"12px 14px","marginBottom":"8px"})

def _render_probability_ladder_rows(real_gamma, price, kl, nodes, score):
    """
    Computes real, market-derived touch probabilities for the four
    Probability Ladder levels (Upside Expansion=kl.breakout,
    Liquidity Retest=kl.prior_high, Hold/Balance=kl.confirm,
    Failure Gate=kl.fail) using the actual options chain's implied
    volatility (shared.engine.touch_probability). Falls back to the
    prior heuristic (nodes[]["score"]/score/100-score) ONLY if the
    real inputs aren't available, and clearly labels that fallback
    as an estimate rather than presenting it as equally real.
    """
    tpi = (real_gamma or {}).get("touch_probability_inputs") or {}
    levels = [
        ("Upside Expansion", kl.breakout),
        ("Liquidity Retest", kl.prior_high),
        ("Hold / Balance", kl.confirm),
        ("Failure Gate", kl.fail),
    ]

    if tpi.get("available") and tpi.get("atm_implied_volatility") and tpi.get("days_to_expiration"):
        sigma = tpi["atm_implied_volatility"]
        dte = tpi["days_to_expiration"]
        rows = []
        for label, level in levels:
            p = touch_probability(price, level, sigma, dte)
            pct = round(p * 100) if p is not None else 0
            tone = "up" if level >= price else "down"
            if label == "Hold / Balance":
                tone = "neutral"
            rows.append(brow(label, pct, tone))
            rows.append(html.P(f"Level ${level:.2f}",
                       style={"fontSize":"9px","color":WHITE,"marginTop":"-3px","marginBottom":"6px"}))
        rows.append(html.P(f"Real probability · {dte}d to {tpi.get('expiration_date','')} · {sigma*100:.1f}% IV",
                            style={"fontSize":"8px","color":MUTED,"marginTop":"2px"}))
        return rows

    # Fallback: real options data wasn't available this tick -- old
    # heuristic, but clearly labeled as an estimate, not silently
    # presented as if it were the same real calculation.
    rows = [
        brow("Upside Expansion", nodes[0]["score"] if nodes else 63, "up"),
        html.P(f"Level ${nodes[0]['level']:.2f}" if nodes else "",
               style={"fontSize":"9px","color":WHITE,"marginTop":"-3px","marginBottom":"6px"}),
        brow("Liquidity Retest", nodes[1]["score"] if len(nodes)>1 else 60, "up"),
        html.P(f"Level ${nodes[1]['level']:.2f}" if len(nodes)>1 else "",
               style={"fontSize":"9px","color":WHITE,"marginTop":"-3px","marginBottom":"6px"}),
        brow("Hold / Balance", score, "neutral"),
        html.P(f"Level ${kl.confirm:.2f}",
               style={"fontSize":"9px","color":WHITE,"marginTop":"-3px","marginBottom":"6px"}),
        brow("Failure Gate", 100-score, "down"),
        html.P(f"Level ${kl.fail:.2f}",
               style={"fontSize":"9px","color":WHITE,"marginTop":"-3px"}),
        html.P("Estimated · real options data unavailable this tick",
               style={"fontSize":"8px","color":MUTED,"marginTop":"2px"}),
    ]
    return rows

def zcard(name, level, desc, color):
    return html.Div([
        html.P(name, style={"fontSize":"11px","color":WHITE,"margin":"0 0 6px","fontWeight":"600",
                             "textTransform":"uppercase","letterSpacing":".1em"}),
        html.Div(level, style={"fontSize":"26px","fontWeight":"900","color":color,"margin":"4px 0 8px"}),
        html.P(desc,  style={"fontSize":"11px","color":WHITE,"margin":"0"}),
    ], style={"border":f"1px solid {BORDER}","background":"rgba(0,0,0,.2)","borderRadius":"14px",
               "padding":"14px","textAlign":"center"})

def _tf_btn_style(tf, active_tf):
    active = tf == active_tf
    return {"background":TEAL_GLOW if active else "transparent","color":TEAL_DIM if active else WHITE,
            "border":f"1px solid {BORDER_T}" if active else "none","borderRadius":"10px",
            "padding":"8px 12px","fontSize":"12px","fontWeight":"800" if active else "700","cursor":"pointer","fontFamily":"inherit"}

def _input_style(width="100%"):
    return {"background":"rgba(0,0,0,.3)","color":WHITE,"border":f"1px solid {BORDER}",
            "borderRadius":"10px","padding":"9px 12px","width":width,"fontSize":"13px",
            "fontWeight":"600","fontFamily":"inherit"}

def _btn(label, id_, color=TEAL_DIM, bg=TEAL_GLOW, border=BORDER_T, extra=None):
    s = {"background":bg,"border":f"1px solid {border}","color":color,"borderRadius":"12px",
         "padding":"10px 18px","fontSize":"13px","fontWeight":"800","cursor":"pointer","fontFamily":"inherit"}
    if extra: s.update(extra)
    return html.Button(label, id=id_, n_clicks=0, style=s)

# ── Chart ──────────────────────────────────────────────────────────────────────

def _build_time_axis_ticks(candles, tf, target_tick_count=7):
    """
    ADDED (2026-08-25): real, human-readable time labels for the
    x-axis -- previously showticklabels=False entirely. The chart's
    x-axis deliberately uses plain integer indices (0,1,2...), not
    real datetime values, per this file's own earlier design note --
    a genuine, intentional choice to avoid gaps for closed-market
    periods (nights, weekends) that a true datetime axis would show as
    blank space. Real labels are layered on top of that integer axis
    via explicit tickvals/ticktext instead, computed here from each
    candle's own real timestamp ("t"), so the axis stays gap-free
    while still showing genuine times.

    Format adapts to the timeframe -- "H:MM" for intraday bars (1m/5m/
    15m/1H), "Mon D" for daily/weekly -- and tick spacing is computed
    generally (evenly spread to hit roughly target_tick_count labels)
    rather than a fixed interval hardcoded per timeframe, so this
    stays sensible regardless of how many candles are actually shown.
    """
    from datetime import datetime

    n = len(candles)
    if n == 0:
        return [], []

    is_intraday = tf in ("1m", "5m", "15m", "1H", "2H", "4H")
    month_abbr = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    try:
        from zoneinfo import ZoneInfo
    except ImportError:
        from backports.zoneinfo import ZoneInfo
    _ET = ZoneInfo("America/New_York")

    def _to_et(ts_str):
        try:
            return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(_ET)
        except Exception:
            return None

    et_dts = [_to_et(c.get("t", "")) for c in candles]

    # FIX (2026-08-25, second follow-up): explicit request -- the date
    # should sit BELOW the time (a real two-line tick label, via
    # Plotly's own "<br>" line break in ticktext) and should appear
    # exactly once per day, at that day's actual opening bar, not
    # repeated under every regularly-spaced time tick. Previous
    # version put date+time on one line, on every tick once a chart
    # spanned multiple days -- correct information, wrong presentation.
    #
    # Two separate tick sets get merged here: a regular, evenly-spaced
    # grid of TIME-only ticks (unchanged from before), plus the exact
    # index of each new calendar day's first bar (found directly from
    # the real ET-converted timestamps, not inferred from spacing) --
    # only those specific indices get the second date line.
    day_start_indices = set()
    if is_intraday:
        prev_date = None
        for i, dt in enumerate(et_dts):
            if dt is None:
                continue
            if prev_date is not None and dt.date() != prev_date:
                day_start_indices.add(i)
            prev_date = dt.date()

    def _fmt(i):
        dt = et_dts[i] if i < len(et_dts) else None
        if dt is None:
            return ""
        if is_intraday:
            time_part = f"{dt.hour}:{dt.minute:02d}"
            if i in day_start_indices or i == 0:
                return f"{time_part}<br>{month_abbr[dt.month]} {dt.day}"
            return time_part
        return f"{month_abbr[dt.month]} {dt.day}"

    step = max(1, n // target_tick_count)
    tickvals = sorted(set(range(0, n, step)) | day_start_indices)
    ticktext = [_fmt(i) for i in tickvals]
    return tickvals, ticktext


def _compute_cumulative_wave_volume_local(candles, trend_length=2):
    """
    ADDED (2026-08-25): same confirmed-reversal Weis Wave volume logic
    already built and validated twice this session (once in the
    standalone scan tool's JS, once in the real backend's
    WyckoffVerdictEngine.get_cumulative_wave_volume_series()) --
    re-implemented locally here rather than imported, since frontend
    and backend are separate deployed Render services and can't share
    Python modules across that boundary at runtime. Requires
    trend_length consecutive closes in the new direction before
    confirming a reversal, not a single-bar wiggle -- confirmed
    earlier this session this matters: without it, ordinary daily
    noise fragments what's really one continuous wave into many.
    """
    n = len(candles)
    cum_vol = [0.0] * n
    wave_dir = [0] * n
    current_dir = 0
    up_count = dn_count = 0
    running = 0.0
    for i in range(1, n):
        is_higher = candles[i]["c"] > candles[i - 1]["c"]
        is_lower = candles[i]["c"] < candles[i - 1]["c"]
        up_count = up_count + 1 if is_higher else 0
        dn_count = dn_count + 1 if is_lower else 0
        if up_count >= trend_length and current_dir != 1:
            current_dir = 1
            running = 0.0
        elif dn_count >= trend_length and current_dir != -1:
            current_dir = -1
            running = 0.0
        running += float(candles[i].get("v", 0))
        cum_vol[i] = running
        wave_dir[i] = current_dir
    return cum_vol, wave_dir


def build_chart(candles, price, nodes, tf="5m", call_wall=None, put_wall=None, gamma_pivot=None, count_guide=None):
    """Clean chart — integer index x-axis for proper candle rendering."""
    kl = get_key_levels(price, count_guide=count_guide)
    # FIX (2026-07-30): user-reported the candlesticks don't match the
    # live price shown elsewhere on the page. Root cause: fetch_real_candles
    # only returns bars the backend's Alpaca endpoint has already closed
    # (its own docstring says "No synthetic candles are created here") --
    # so the chart's rightmost candle can lag the live tick price by up
    # to a full bar duration (up to 5 minutes on the 5m timeframe) even
    # though the live price display updates every tick. Nothing anywhere
    # between the fetch and this render function ever reconciled the two.
    # Fixing this here, at render time only (not in fetch_real_candles,
    # which deliberately stays fetch-only per its own docstring) --
    # updating a copy of the last candle's close/high/low to reflect the
    # live price, so the chart visually tracks real-time price movement
    # between actual bar closes instead of only updating once per bar.
    if candles and price and price > 0:
        candles = candles[:-1] + [dict(candles[-1])]
        last = candles[-1]
        last["c"] = price
        last["h"] = max(last["h"], price)
        last["l"] = min(last["l"], price)
    # FIX (2026-07-30): user clarified that Call Wall / Put Wall / Gamma
    # Flip Point represent *current* options/gamma structure -- they
    # should always be visible and always move with real, live options
    # data, regardless of which historical timeframe the chart happens
    # to be showing. Earlier tonight this was set to hide on 1D/1W,
    # reasoning that short-term levels would visually cluster near the
    # top when stretched across months of daily candles -- but that
    # visual-clustering concern doesn't justify hiding genuinely current,
    # real data. Always showing them now.
    show_price_overlays = True
    xs = list(range(len(candles)))
    fig = go.Figure()

    if show_price_overlays:
        _flip = gamma_pivot if gamma_pivot is not None else kl.confirm
        _highs = [c["h"] for c in candles] if candles else [price]
        _lows  = [c["l"] for c in candles] if candles else [price]
        _y_top = max(max(_highs), _flip, price) * 1.02
        _y_bot = min(min(_lows),  _flip, price) * 0.98
        fig.add_hrect(y0=_flip, y1=_y_top, fillcolor=TEAL_DIM, opacity=0.06, layer="below", line_width=0)
        fig.add_hrect(y0=_y_bot, y1=_flip, fillcolor=RED_DIM,  opacity=0.06, layer="below", line_width=0)

    fig.add_trace(go.Candlestick(
        x=xs,
        open=[c["o"] for c in candles],
        high=[c["h"] for c in candles],
        low=[c["l"] for c in candles],
        close=[c["c"] for c in candles],
        name="Price",
        increasing=dict(line=dict(color=TEAL_DIM, width=2), fillcolor=TEAL_DIM),
        decreasing=dict(line=dict(color=RED_DIM,  width=2), fillcolor=RED_DIM),
        whiskerwidth=1.0,
        yaxis="y1",
    ))

    # ADDED (2026-08-25): time-based volume + stacked cumulative
    # (Weis Wave) volume beneath the price panel -- three panels
    # sharing one x-axis via domain-based y-axes (y1/y2/y3), the same
    # approach already used for the Weis Radar chart, rather than
    # make_subplots, to keep this a minimal, contained change to an
    # already-working, heavily-used chart.
    #
    # FIX (2026-08-25): swapped panel order per explicit request --
    # cumulative (wave) volume now sits in the middle (y2), standard
    # time-based volume at the bottom (y3). Only the axis assignment
    # changed here; the layout's own y2/y3 domain definitions below
    # didn't need to move.
    if candles:
        up_color, down_color = "rgba(74,222,128,0.6)", "rgba(248,113,113,0.6)"
        cum_vol, wave_dir = _compute_cumulative_wave_volume_local(candles)
        wave_colors = [up_color if d == 1 else down_color for d in wave_dir]
        fig.add_trace(go.Bar(
            x=xs, y=cum_vol, name="Cumulative (Wave) Volume",
            marker_color=wave_colors, yaxis="y2",
        ))

        time_vol_colors = [up_color if c["c"] >= c["o"] else down_color for c in candles]
        fig.add_trace(go.Bar(
            x=xs, y=[c.get("v", 0) for c in candles], name="Volume",
            marker_color=time_vol_colors, yaxis="y3",
        ))

    # Level lines — the 4 generic structural levels stay unlabeled (labels
    # live in the Price Ladder panel), but Call Wall / Put Wall / Gamma
    # Pivot are the exact same numbers shown in the Options Matrix widget
    # below, and were previously indistinguishable from the other 4 faint
    # lines -- same thin width, no text, easy to lose track of which line
    # was which. These three now get their own clear, bolder, labeled
    # lines so they're immediately identifiable on the chart itself.
    if show_price_overlays:
        for level,color,dash,width in [
            (kl.prior_high, TEAL_DIM,   "dot",     1.0),
            (kl.expansion,  TEAL_DIM,   "dashdot", 1.0),
            (kl.trigger,    YELLOW_DIM, "dash",    1.0),
            (kl.trap,       RED_DIM,    "dot",     1.0),
        ]:
            fig.add_hline(y=level, line_color=color, line_dash=dash,
                          line_width=width, opacity=0.6)

    # BUG FIX (2026-07-29): the label f-strings here were built as part of
    # the list literal itself, which Python evaluates fully *before* the
    # for-loop assigns `level` on each iteration -- so every label used
    # whatever `level` was left over from the previous loop above (kl.trap)
    # instead of each line's own value. All three labels were silently
    # showing the same wrong number. Fixed by building the label text
    # inside the loop body, after `level` is actually bound per-iteration.
    if show_price_overlays:
        for level,color,prefix in [
            (call_wall   if call_wall   is not None else kl.breakout, TEAL_DIM,   "CALL WALL"),
            (gamma_pivot if gamma_pivot is not None else kl.confirm,  YELLOW_DIM, "GAMMA FLIP POINT"),
            (put_wall    if put_wall    is not None else kl.fail,     RED_DIM,    "PUT WALL"),
        ]:
            label = f"{prefix}  ${level:.0f}"
            fig.add_hline(
                y=level, line_color=color, line_dash="solid", line_width=2.5, opacity=0.95,
                annotation_text=label,
                annotation_position="top left",
                annotation_font=dict(color=color, size=11, family="DM Mono, monospace"),
                annotation_bgcolor="rgba(8,24,39,.85)",
                annotation_bordercolor=color,
                annotation_borderwidth=1,
            )
    # Live price line
    fig.add_hline(y=price, line_color=BLUE_DIM, line_dash="solid", line_width=1.5, opacity=0.9)
    # ADDED (2026-08-25): real time-axis labels, computed above via
    # _build_time_axis_ticks() -- was showticklabels=False entirely.
    tickvals, ticktext = _build_time_axis_ticks(candles, tf)
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor=NAVY,
        font=dict(family="DM Sans", color=WHITE, size=12),
        xaxis=dict(
            showgrid=True, gridcolor="rgba(255,255,255,.06)", zeroline=False,
            rangeslider=dict(visible=False),
            showticklabels=True,
            tickvals=tickvals, ticktext=ticktext,
            tickfont=dict(color=MUTED, size=10, family="DM Mono, monospace"),
            title=None,
            color=WHITE,
            # ADDED (2026-08-25): explicit anchor -- with 3 stacked
            # y-axes sharing one xaxis, Plotly doesn't reliably default
            # to drawing tick labels below the bottom-most panel on
            # its own. Anchoring directly to y3 (the standard volume
            # panel, now the lowest one after the panel-order swap)
            # guarantees the labels render there specifically, not
            # left to implicit/default positioning.
            anchor="y3",
        ),
        yaxis=dict(
            showgrid=True, gridcolor="rgba(255,255,255,.06)", zeroline=False,
            color=WHITE, side="right", tickformat=".2f",
            tickfont=dict(color=WHITE, size=12, family="DM Mono, monospace"),
            # FIX (2026-08-09): without an explicit range, Plotly
            # auto-expands the y-axis to fit every add_hline() on the
            # figure -- including kl.breakout/kl.fail, which are now
            # real, PnF-derived Count Guide targets that can sit far
            # from the actual candles (e.g. 355/264 vs. candles
            # clustered around 300-310). That stretched the axis
            # dramatically, squeezing the candles and the Call
            # Wall/Put Wall lines into an unreadable sliver. Pinning
            # the range to the candles' own high/low (_y_top/_y_bot,
            # already computed above with a small buffer) keeps the
            # chart focused on actual price action; distant structural
            # lines simply extend beyond the visible range instead of
            # dictating it.
            range=[_y_bot, _y_top],
            # ADDED (2026-08-25): price panel now occupies the top
            # ~58% of the figure, leaving room below for the two new
            # volume panels -- domain-based stacking, same approach
            # already used for the Weis Radar chart.
            domain=[0.58, 1.0],
        ),
        # ADDED (2026-08-25): time-based volume (middle) and
        # cumulative Weis Wave volume (bottom), each its own panel
        # sharing the same x-axis as the price chart above.
        yaxis2=dict(
            showgrid=False, zeroline=False, color=WHITE, side="right",
            tickfont=dict(color=MUTED, size=9, family="DM Mono, monospace"),
            domain=[0.30, 0.54],
        ),
        yaxis3=dict(
            showgrid=False, zeroline=False, color=WHITE, side="right",
            tickfont=dict(color=MUTED, size=9, family="DM Mono, monospace"),
            domain=[0.0, 0.24],
        ),
        # Enough right margin for y-axis labels, bottom for x-axis labels
        # ADDED (2026-08-25): bumped from 24 to give the now-visible
        # real time-axis labels enough room, not just the axis line.
        margin=dict(l=0, r=60, t=8, b=32),
        # ADDED (2026-08-25): taller now to properly fit 3 stacked
        # panels instead of 1 -- was 480 for price alone.
        height=640,
        showlegend=False,
        hovermode="x unified",
        hoverlabel=dict(bgcolor=NAVY_CARD, font_color=WHITE, bordercolor=BORDER, font_size=12),
        dragmode="pan",
    )
    return fig

def _render_market_wire(items):
    """
    Top-of-page ticker: DJIA/S&P/Nasdaq/Russell 2000/Gold/Oil/Bitcoin,
    plus currencies and FRED-sourced items (10yr yield, VIX, Dollar
    Index -- see backend's own comment for why VIX was originally
    excluded and how FRED resolved that).
    """
    if not items:
        return html.Div()

    pills = []
    for item in items:
        price = item.get("price")
        change_pct = item.get("change_pct")
        label = item.get("label", item.get("symbol", "—"))
        symbol = item.get("symbol", "")

        if price is None:
            continue

        if item.get("asset_class") == "crypto":
            price_text = f"${price:,.0f}"
        elif item.get("asset_class") == "currency":
            # FIX (2026-08-21): currency rates aren't dollar amounts --
            # showing "EUR/USD" as "$1.17" is actively misleading. Real
            # currency quotes match the precision convention traders
            # actually use: 4 decimals for most pairs, but yen pairs
            # trade at a completely different scale (100+ per dollar)
            # and are conventionally quoted to 2-3 decimals instead.
            price_text = f"{price:,.2f}" if "JPY" in symbol else f"{price:,.4f}"
        elif item.get("asset_class") == "yield":
            # ADDED (2026-08-21): a yield/index level isn't a dollar
            # amount -- "$4.74" would be actively wrong. Matches the
            # plain-number convention from the user's own real
            # WSJ-style reference example. Precision by symbol (3
            # decimals for the 10yr yield matching FRED's own published
            # precision; 2 for VIX/Dollar Index matching how those are
            # conventionally quoted) rather than one fixed value for
            # all three, since the backend already rounds each to its
            # own correct precision -- forcing 3 decimals here would
            # have shown VIX as "14.180" instead of "14.18".
            decimals = 3 if symbol == "US10Y" else 2
            price_text = f"{price:,.{decimals}f}"
        else:
            price_text = f"${price:,.2f}"

        if change_pct is None:
            change_text, change_color = "—", MUTED
        elif item.get("asset_class") == "yield":
            decimals = 3 if symbol == "US10Y" else 2
            sign = "+" if change_pct > 0 else ""
            change_text, change_color = f"{sign}{change_pct:.{decimals}f}", (TEAL_DIM if change_pct >= 0 else RED_DIM)
        elif change_pct >= 0:
            change_text, change_color = f"+{change_pct:.2f}%", TEAL_DIM
        else:
            change_text, change_color = f"{change_pct:.2f}%", RED_DIM

        pill_children = [
            html.Span(label, style={"color": WHITE, "fontSize": "11px", "fontWeight": "700", "marginRight": "6px"}),
            html.Span(price_text, style={"color": WHITE, "fontSize": "11px", "fontWeight": "800", "marginRight": "6px"}),
            html.Span(change_text, style={"color": change_color, "fontSize": "11px", "fontWeight": "800"}),
        ]
        # ADDED (2026-08-21): a clear "Daily" badge on every FRED-sourced
        # item -- real, direct response to genuine confusion the first
        # time the 10yr yield shipped without this. These update once
        # per business day (the prior close), unlike everything else in
        # this ticker, which is live/near-real-time -- this should never
        # again look like stale/broken data to a subscriber who isn't
        # told the difference upfront.
        if item.get("update_frequency") == "daily":
            pill_children.append(html.Span("DAILY", style={
                "color": MUTED, "fontSize": "8px", "fontWeight": "700", "marginLeft": "6px",
                "padding": "2px 5px", "border": f"1px solid {BORDER}", "borderRadius": "4px",
                "letterSpacing": "0.5px",
            }))

        pills.append(html.Div(pill_children, style={"display": "flex", "alignItems": "center", "padding": "6px 12px",
                   "background": NAVY_MID, "border": f"1px solid {BORDER}", "borderRadius": "10px",
                   "whiteSpace": "nowrap"}))

    return html.Div(pills, style={
        "display": "flex", "gap": "8px", "overflowX": "auto",
        "justifyContent": "center", "flexWrap": "wrap",
    })


def _build_clock_inline():
    now = datetime.now(MARKET_ET)
    minutes = now.hour*60+now.minute; in_sess = 570<=minutes<=960
    phase = ("Outside RTH" if not in_sess else "Opening Drive" if minutes<630
             else "Midday Auction" if minutes<840 else "Closing Auction")
    pc = TEAL_DIM if in_sess else MUTED
    return [metric_tile("Clock",now.strftime("%I:%M:%S %p")+" ET"),
            html.Div(style={"height":"8px"}),
            metric_tile("Session Phase",phase,pc),
            html.Div(style={"height":"10px"}),
            note_box("Future: economic releases, auction windows, proprietary cycle layers.")]

# ── Trade Plan Panel ───────────────────────────────────────────────────────────
# The INPUT components (buttons, fields) live in the permanent layout via their IDs.
# This function only builds the card SHELL — the inputs are defined once in the layout.

# ── Behavioral Analysis Panel ────────────────────────────────────────────────
def _build_behavioral_analysis(live):
    """
    Plain reading of the Weis setup state (the Radar Status engine, same
    window) for the loaded symbol. Rule-based and deterministic (no LLM
    call), so it can run on every live-price tick.

    The older reading built from Bias / Status - Grade / Mode / Engine Score /
    Score Tier is gone: that score was not a Weis rule.
    Returns (symbol, price, bullets, verdict, gates); gates is None or
    (long_gates, short_gates).
    """
    symbol  = live.get("symbol", "—")
    price   = live.get("price", 0) or 0
    rel_vol = live.get("rel_volume")
    ws      = live.get("weis_state") if isinstance(live.get("weis_state"), dict) else None

    if not ws or not ws.get("state"):
        return symbol, price, [], "Weis setup state is loading.", None

    state  = ws["state"]
    d      = ws.get("direction")
    side   = {"long": "long (spring)", "short": "short (upthrust)"}.get(d)
    reason = ws.get("reason") or ""
    stop   = _fmt_level(ws.get("stop"))
    target = _fmt_level(ws.get("target")) if ws.get("target") else "none defined"

    bullets = [f"Weis setup state: {state.upper()}" + (f", {side}" if side and state != "No setup" else "") + "."]
    if reason:
        bullets.append(f"Why: {reason}.")
    if state in ("Armed", "Setting Up", "Watching") and ws.get("stop"):
        bullets.append(f"Stop: {stop} (the low of the break for a long, the high for a short). Target: {target}.")
    if rel_vol is None:
        bullets.append("Volume: data unavailable right now.")
    else:
        bullets.append(f"Volume: {rel_vol:.2f}x the average.")

    nxt_long = "A close back above the broken support line, then a bar with no follow-through to the downside"
    nxt_short = "A close back below the broken resistance line, then a bar with no follow-through to the upside"
    if state == "Armed":
        verdict = (f"{symbol} has an Armed {side} setup. The break closed back inside the line and the "
                   f"bars after it show no follow-through. Stop {stop}, target {target}.")
        gates = None
    elif state == "Setting Up":
        verdict = (f"{symbol} is Setting Up {side}: the bar that broke the line closed back inside it. "
                   f"It is not Armed until a later bar shows no follow-through.")
        gates = ([f"A bar after the close back inside with no follow-through (then Armed)"] if d == "long" else
                 ["Price trades below a support line and closes back above it"],
                 [f"A bar after the close back inside with no follow-through (then Armed)"] if d == "short" else
                 ["Price trades above a resistance line and closes back below it"])
    elif state == "Watching":
        verdict = (f"{symbol} is on Watching: price has broken a line and has not closed back inside it yet.")
        gates = ([nxt_long] if d == "long" else ["Price trades below a support line (a spring position)"],
                 [nxt_short] if d == "short" else ["Price trades above a resistance line (an upthrust position)"])
    elif state == "Avoid":
        verdict = (f"{symbol} is on Avoid: {reason or 'the setup failed or is against the longer-term trend'}. "
                   f"No trade here under the Weis rules.")
        gates = (["The longer-term trend turns up, or a new spring forms on a support line"],
                 ["The longer-term trend turns down, or a new upthrust forms on a resistance line"])
    else:
        verdict = f"{symbol} has no setup: no support or resistance line has been broken."
        gates = (["Price trades below a support line (a spring position)"],
                 ["Price trades above a resistance line (an upthrust position)"])
    return symbol, price, bullets, verdict, gates


def _render_behavioral_analysis_panel(live):
    if not live:
        return card([html.Div("Behavioral Analysis will appear once live data loads.",
                               style={"color": MUTED, "fontSize": "13px"})])

    symbol, price, bullets, verdict, gates = _build_behavioral_analysis(live)

    children = [
        html.Div([
            html.H2("Behavioral Analysis", style={"fontSize": "16px", "fontWeight": "800", "color": WHITE, "margin": "0"}),
            html.Span(f"{symbol} · ${price:.2f}", style={"fontSize": "12px", "color": WHITE}),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "marginBottom": "12px"}),
        html.P(verdict, style={"fontSize": "12px", "color": WHITE, "lineHeight": "1.6", "marginBottom": "12px"}),
        html.Ul([
            html.Li(b, style={"fontSize": "12px", "color": WHITE, "lineHeight": "1.6", "marginBottom": "6px"})
            for b in bullets
        ], style={"paddingLeft": "18px", "marginBottom": "12px"}),
    ]

    if gates:
        long_gates, short_gates = gates
        children.append(html.Div([
            slabel("Gates for Long"),
            html.Ul([html.Li(g, style={"fontSize": "11px", "color": TEAL_DIM, "lineHeight": "1.6"}) for g in long_gates],
                    style={"paddingLeft": "18px", "marginBottom": "10px"}),
            slabel("Gates for Short"),
            html.Ul([html.Li(g, style={"fontSize": "11px", "color": RED_DIM, "lineHeight": "1.6"}) for g in short_gates],
                    style={"paddingLeft": "18px"}),
        ]))

    # Real Historical Analog Engine -- matched against actual closed
    # campaigns from this app's own database, with honest confidence
    # labeling and graceful fallback to research benchmarks.
    an = live.get("campaign_analogs")
    if an and an.get("analog"):
        a = an["analog"]
        source_label = "Live analogs" if a.get("source") == "LIVE_ANALOGS" else "Research benchmark (insufficient live analogs)"
        children.append(html.Div([
            slabel("Historical Analogs"),
            html.P(f"{source_label} — {a.get('confidence_level', '—')} confidence"
                   f"{(' · n=' + str(a.get('analog_count'))) if a.get('analog_count') else ''}",
                   style={"fontSize": "11px", "color": WHITE, "lineHeight": "1.6", "marginTop": "6px"}),
            html.P(f"Success rate {a.get('success_rate', '—')}% · Avg MFE90 {a.get('avg_mfe90', '—')}% · "
                   f"Median {a.get('median_days', '—')} days",
                   style={"fontSize": "10px", "color": MUTED, "lineHeight": "1.6", "marginTop": "4px"}),
        ], style={"marginTop": "12px"}))

    return card(children, sx={"height": "640px", "overflowY": "auto", "boxSizing": "border-box"})


def _build_trade_plan_contents(live):
    """Only updates the header label — buttons/inputs are permanent in layout."""
    price  = live.get("price", 0)
    symbol = live.get("symbol", "")
    return html.Div([
        html.H2("Plan Trade", style={"fontSize":"16px","fontWeight":"800","color":WHITE,"margin":"0"}),
        html.Span(f"{symbol} · ${price:.2f}", style={"fontSize":"12px","color":WHITE}),
    ], style={"display":"flex","justifyContent":"space-between","alignItems":"center"})



# ── Active Trade Panel ─────────────────────────────────────────────────────────

def build_active_trade_panel(trade: dict, current_price: float):
    if not trade:
        return html.Div()
    direction  = trade.get("direction","long")
    entry      = trade.get("entry_price", current_price)
    stop       = trade.get("stop_price")
    target     = trade.get("target_price")
    size       = trade.get("size", 0)
    if direction == "long":
        unreal_pnl = (current_price - entry) * size
        unreal_pct = ((current_price - entry) / entry * 100) if entry else 0
    else:
        unreal_pnl = (entry - current_price) * size
        unreal_pct = ((entry - current_price) / entry * 100) if entry else 0

    pnl_color = TEAL_DIM if unreal_pnl >= 0 else RED_DIM
    entry_time = trade.get("entry_time", "")

    return card([
        html.Div([
            html.H2("Active Trade", style={"fontSize":"15px","fontWeight":"800","color":WHITE,"margin":"0"}),
            badge(direction.upper(), "teal" if direction=="long" else "red"),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"center","marginBottom":"14px"}),

        html.Div([
            metric_tile("Entry",   f"${entry:.2f}",        WHITE),
            metric_tile("Current", f"${current_price:.2f}", BLUE_DIM),
            metric_tile("Unreal P&L", f"${unreal_pnl:+.2f} ({unreal_pct:+.2f}%)", pnl_color),
        ], style={"display":"grid","gridTemplateColumns":"1fr 1fr 1fr","gap":"8px","marginBottom":"12px"}),

        html.Div([
            metric_tile("Stop",   f"${stop:.2f}"   if stop   else "—", RED_DIM),
            metric_tile("Target", f"${target:.2f}" if target else "—", TEAL_DIM),
            metric_tile("Size",   str(size),        TEXT),
        ], style={"display":"grid","gridTemplateColumns":"1fr 1fr 1fr","gap":"8px","marginBottom":"14px"}),

        # Exit review fields
        html.Div([
            slabel("Exit Review"),
            html.Div([
                dcc.Checklist(id="exit-flags", options=[
                    {"label": " No trade plan existed",        "value": "no_plan"},
                    {"label": " Stop was moved wider",         "value": "stop_moved_wider"},
                    {"label": " Target moved emotionally",     "value": "target_moved"},
                    {"label": " Exited before invalidation",   "value": "premature_exit"},
                    {"label": " Added size after adverse move","value": "added_size_adverse"},
                    {"label": " Changed TF to justify trade",  "value": "timeframe_changed"},
                ], value=[],
                style={"color":WHITE,"fontSize":"12px","lineHeight":"2"},
                inputStyle={"marginRight":"6px","accentColor":TEAL_DIM}),
            ], style={"marginBottom":"10px"}),
            dcc.Textarea(id="exit-notes", value="", placeholder="Exit notes…",
                style={**_input_style(),"height":"50px","resize":"vertical"}),
        ], style={"borderTop":f"1px solid {BORDER}","paddingTop":"12px","marginBottom":"12px"}),

        _btn("Exit Trade", "btn-exit-trade",
             color=RED_DIM, bg=RED_GLOW, border="rgba(239,68,68,.35)"),
        dcc.Loading(
            html.Div(id="exit-status", style={"marginTop":"8px","fontSize":"12px","color":TEAL_DIM}),
            type="dot", color=RED_DIM,
        ),

        dcc.Store(id="s-active-trade-id", data=trade.get("trade_id")),
    ])


# ── CSV Import Tab ─────────────────────────────────────────────────────────────

BROKER_INFO = {
    "alpaca":       {"name": "Alpaca",                  "icon": "", "priority": "HIGH",   "color": TEAL_DIM},
    "tdameritrade": {"name": "TD Ameritrade / Schwab",  "icon": "", "priority": "HIGH",   "color": TEAL_DIM},
    "ibkr":         {"name": "Interactive Brokers",     "icon": "", "priority": "HIGH",   "color": TEAL_DIM},
    "robinhood":    {"name": "Robinhood",               "icon": "", "priority": "HIGH",   "color": TEAL_DIM},
    "webull":       {"name": "Webull",                  "icon": "", "priority": "MEDIUM", "color": YELLOW_DIM},
    "generic":      {"name": "Generic CSV",             "icon": "", "priority": "ALWAYS", "color": BLUE_DIM},
}

EXPORT_INSTRUCTIONS = {
    "alpaca": [
        "Log in to Alpaca dashboard",
        "Go to Account → Activity",
        "Select date range → Export CSV",
        "Upload the downloaded file here",
    ],
    "tdameritrade": [
        "Log in to thinkorswim or TDA web",
        "Go to My Account → History & Statements",
        "Select Trade History → Export to CSV",
        "Upload the downloaded file here",
    ],
    "ibkr": [
        "Log in to Client Portal or TWS",
        "Go to Reports → Flex Query",
        "Create a Trade Confirmation Flex Query",
        "Export as CSV and upload here",
    ],
    "robinhood": [
        "Log in to Robinhood web (not mobile)",
        "Go to Account → Statements & History",
        "Download Account Statement CSV",
        "Upload the downloaded file here",
    ],
    "webull": [
        "Log in to Webull desktop app",
        "Go to Orders → Order History",
        "Click Export in top right",
        "Upload the downloaded CSV here",
    ],
    "generic": [
        "Export your trade history from any broker",
        "Ensure CSV has: Symbol, Side (buy/sell), Quantity, Price, Date",
        "Upload and map columns if needed",
    ],
}

def build_import_tab():
    # Fetch latest analysis if exists
    # FIX (2026-07-28): this previously called /api/import/analysis/{USER_ID},
    # which has no matching backend route (confirmed via full route audit) and
    # always silently returned {}. The working endpoint that actually returns
    # this data is /api/trades/history in import_history_restore_api.py.
    # Its payload nests the actual numbers (total_trades, win_rate, etc.)
    # under an "analysis" key rather than at the top level, so unwrap that
    # here -- the rest of this function reads analysis.get("total_trades"),
    # analysis.get("win_rate"), etc. directly.
    _history_payload = _get("/api/trades/history")
    analysis = (_history_payload or {}).get("analysis") or {}

    ROW = {"display":"flex","gap":"16px","marginBottom":"16px"}

    # ── Broker cards ──────────────────────────────────────────────────────────
    broker_cards = []
    for key, info in BROKER_INFO.items():
        priority_color = (TEAL_DIM if info["priority"]=="HIGH"
                         else YELLOW_DIM if info["priority"]=="MEDIUM"
                         else BLUE_DIM)
        broker_cards.append(html.Div([
            html.Div([
                html.Span(info["icon"], style={"fontSize":"24px"}),
                html.Div([
                    html.Div(info["name"],
                             style={"fontSize":"13px","fontWeight":"800","color":WHITE}),
                    html.Span(info["priority"],
                              style={"fontSize":"10px","fontWeight":"800","color":priority_color,
                                     "letterSpacing":".1em"}),
                ]),
            ], style={"display":"flex","alignItems":"center","gap":"10px","marginBottom":"10px"}),
            *[html.P(f"• {step}",
                     style={"fontSize":"11px","color":WHITE,"marginBottom":"4px","lineHeight":"1.5"})
              for step in EXPORT_INSTRUCTIONS[key]],
        ], style={"background":"rgba(0,0,0,.2)","border":f"1px solid {BORDER}",
                   "borderRadius":"14px","padding":"14px","flex":"1","minWidth":"200px"}))

    # ── Upload section ────────────────────────────────────────────────────────
    upload_section = card([
        html.H2("Upload Brokerage History",
                style={"fontSize":"16px","fontWeight":"800","color":WHITE,"marginBottom":"6px"}),
        html.P("Upload your brokerage trade export and we'll instantly build your behavioral profile.",
               style={"fontSize":"12px","color":WHITE,"marginBottom":"16px"}),

        # Broker cards
        html.Div(broker_cards,
                 style={"display":"flex","flexWrap":"wrap","gap":"12px","marginBottom":"20px"}),

        # Upload widget + reset button
        html.Div([
            html.Div([
                html.Div("Upload Brokerage Statement",
                         style={"fontSize":"13px","fontWeight":"800","color":WHITE}),
                html.Button("️ Clear All Trades", id="btn-reset-imports", n_clicks=0,
                    style={"background":"rgba(239,68,68,.1)","border":"1px solid rgba(239,68,68,.3)",
                           "borderRadius":"10px","color":"#f87171","cursor":"pointer",
                           "fontSize":"12px","fontWeight":"700","padding":"6px 14px",
                           "fontFamily":"DM Sans, sans-serif"}),
            ], style={"display":"flex","justifyContent":"space-between",
                       "alignItems":"center","marginBottom":"12px"}),
            html.Div(id="reset-status"),
        ]),
        html.Div([
            dcc.Upload(
                id="csv-upload",
                children=html.Div([
                    html.Div("", style={"fontSize":"32px","marginBottom":"8px"}),
                    html.Div("Drag & drop your CSV here, or click to browse",
                             style={"fontSize":"14px","fontWeight":"700","color":WHITE,"marginBottom":"4px"}),
                    html.Div("Supports: Alpaca · TD Ameritrade · Schwab · IBKR · Robinhood · Webull · Generic CSV",
                             style={"fontSize":"11px","color":WHITE}),
                ], style={"textAlign":"center","padding":"20px"}),
                style={
                    "border":f"2px dashed {BORDER_T}",
                    "borderRadius":"16px",
                    "background":TEAL_GLOW,
                    "cursor":"pointer",
                    "marginBottom":"14px",
                    "transition":"border-color .2s",
                },
                accept=".csv",
                multiple=False,
            ),
            dcc.Loading(
                html.Div(id="csv-upload-status",
                         style={"fontSize":"13px","color":TEAL_DIM,"minHeight":"20px"}),
                type="dot", color=TEAL,
            ),
        ]),
    ])

    # ── Analysis display ──────────────────────────────────────────────────────
    if not analysis:
        analysis_section = card([
            note_box("No import history yet. Upload your brokerage CSV above to generate your behavioral snapshot.", "blue")
        ])
    else:
        total   = analysis.get("total_trades", 0)
        wr      = analysis.get("win_rate", 0)
        pnl     = analysis.get("total_pnl", 0)
        avg_win = analysis.get("avg_win", 0)
        avg_loss= analysis.get("avg_loss", 0)
        rr      = analysis.get("rr_ratio", 0)
        edge    = analysis.get("edge_score", 0)
        hold    = analysis.get("avg_hold_time", "—")
        best_d  = analysis.get("best_day")
        worst_d = analysis.get("worst_day")
        best_s  = analysis.get("best_symbol")
        worst_s = analysis.get("worst_symbol")
        flags   = analysis.get("behavioral_flags", [])
        overtrade = analysis.get("overtrade_rate", 0)
        sym_perf  = analysis.get("symbol_performance", {})
        day_perf  = analysis.get("day_performance", {})

        wr_color  = TEAL_DIM if wr>=55 else (YELLOW_DIM if wr>=45 else RED_DIM)
        pnl_color = TEAL_DIM if pnl>=0 else RED_DIM
        edge_color= TEAL_DIM if edge>0 else RED_DIM
        rr_color  = TEAL_DIM if rr>=1.5 else (YELLOW_DIM if rr>=1.0 else RED_DIM)

        # Mathematical edge insight
        if edge > 0:
            edge_insight = f"Your system has a positive mathematical edge of ${edge:.2f} per trade."
        else:
            edge_insight = f"Your system has a negative edge of ${edge:.2f} per trade — the math works against you long-term."

        # Top symbols table
        top_syms = sorted(sym_perf.items(), key=lambda x: x[1]["total_pnl"], reverse=True)[:8]
        sym_rows = []
        for sym, sp in top_syms:
            c = TEAL_DIM if sp["total_pnl"]>=0 else RED_DIM
            sym_rows.append(html.Tr([
                html.Td(sym, style={"color":WHITE,"fontWeight":"700","padding":"8px 12px","fontSize":"12px"}),
                html.Td(str(sp["trades"]), style={"color":WHITE,"padding":"8px 12px","fontSize":"12px","textAlign":"center"}),
                html.Td(f"{sp['win_rate']:.0f}%", style={"color":TEAL_DIM if sp['win_rate']>=50 else RED_DIM,"fontWeight":"800","padding":"8px 12px","fontSize":"12px","textAlign":"center"}),
                html.Td(f"${sp['total_pnl']:+.2f}", style={"color":c,"fontWeight":"800","padding":"8px 12px","fontSize":"12px","textAlign":"right"}),
            ], style={"borderBottom":f"1px solid {BORDER}"}))

        analysis_section = html.Div([
            # Score cards
            card([
                html.H2("Historical Behavioral Snapshot",
                        style={"fontSize":"16px","fontWeight":"800","color":WHITE,"marginBottom":"16px"}),
                html.Div([
                    metric_tile("Total Trades",    str(total),          WHITE),
                    metric_tile("Win Rate",        f"{wr}%",            wr_color),
                    metric_tile("Total P&L",       f"${pnl:+,.2f}",     pnl_color),
                    metric_tile("Avg Win",         f"${avg_win:+.2f}",  TEAL_DIM),
                    metric_tile("Avg Loss",        f"${avg_loss:+.2f}", RED_DIM),
                    metric_tile("Risk/Reward",     f"{rr:.2f}x",        rr_color),
                    metric_tile("Avg Hold Time",   hold,                BLUE_DIM),
                    metric_tile("Overtrade Rate",  f"{overtrade:.0f}%", YELLOW_DIM if overtrade>20 else TEXT),
                ], style={"display":"grid","gridTemplateColumns":"repeat(8,1fr)","gap":"10px","marginBottom":"16px"}),

                # Mathematical edge
                html.Div([
                    html.Span("Mathematical Edge: ",
                              style={"fontWeight":"800","color":edge_color,"fontSize":"13px"}),
                    html.Span(edge_insight, style={"color":WHITE,"fontSize":"12px"}),
                ], style={"background":"rgba(0,0,0,.2)","borderRadius":"12px","padding":"12px 16px",
                           "border":f"1px solid {BORDER}","marginBottom":"12px"}),

                # Best/worst
                html.Div([
                    html.Div([
                        html.Span("Best Day: ",   style={"color":TEAL_DIM,"fontWeight":"700","fontSize":"12px"}),
                        html.Span(best_d or "—",      style={"color":WHITE,"fontSize":"12px"}),
                        html.Span("   Worst Day: ",style={"color":RED_DIM,"fontWeight":"700","fontSize":"12px","marginLeft":"16px"}),
                        html.Span(worst_d or "—",     style={"color":WHITE,"fontSize":"12px"}),
                    ]),
                    html.Div([
                        html.Span("Best Symbol: ",  style={"color":TEAL_DIM,"fontWeight":"700","fontSize":"12px"}),
                        html.Span(best_s or "—",        style={"color":WHITE,"fontSize":"12px"}),
                        html.Span("   Worst Symbol: ",style={"color":RED_DIM,"fontWeight":"700","fontSize":"12px","marginLeft":"16px"}),
                        html.Span(worst_s or "—",       style={"color":WHITE,"fontSize":"12px"}),
                    ], style={"marginTop":"6px"}),
                ], style={"background":"rgba(0,0,0,.2)","borderRadius":"12px","padding":"12px 16px",
                           "border":f"1px solid {BORDER}"}),
            ]),

            html.Div(style={"height":"16px"}),

            html.Div([
                # Behavioral flags
                card([
                    html.H2("Behavioral Flags",
                            style={"fontSize":"15px","fontWeight":"800","color":WHITE,"marginBottom":"12px"}),
                    *([html.Div([
                        html.Span("" if any(w in f for w in ["Strong","Above","positive","discipline"])
                                  else "",
                                  style={"fontSize":"14px"}),
                        html.Span(f, style={"fontSize":"12px","color":WHITE,"lineHeight":"1.6"}),
                    ], style={"padding":"8px 12px","borderRadius":"10px","marginBottom":"6px",
                               "background":"rgba(0,0,0,.2)","border":f"1px solid {BORDER}"})
                      for f in flags]
                     if flags else [note_box("No behavioral flags detected yet.", "blue")]),
                ], sx={"flex":"1"}),

                # Symbol performance table
                card([
                    html.H2("Symbol Performance",
                            style={"fontSize":"15px","fontWeight":"800","color":WHITE,"marginBottom":"12px"}),
                    html.Table([
                        html.Thead(html.Tr([
                            html.Th("Symbol",  style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".1em","padding":"6px 12px","textAlign":"left"}),
                            html.Th("Trades",  style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".1em","padding":"6px 12px","textAlign":"center"}),
                            html.Th("Win %",   style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".1em","padding":"6px 12px","textAlign":"center"}),
                            html.Th("Total P&L",style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".1em","padding":"6px 12px","textAlign":"right"}),
                        ])),
                        html.Tbody(sym_rows if sym_rows
                                   else [html.Tr([html.Td("No data",colSpan=4,
                                                           style={"color":WHITE,"padding":"16px","textAlign":"center"})])]),
                    ], style={"width":"100%","borderCollapse":"collapse"}),
                ], sx={"flex":"1"}),
            ], style={**ROW,"alignItems":"start"}),
        ])

    return html.Div([upload_section, html.Div(style={"height":"16px"}), analysis_section])


# ── Behavioral Dashboard Tab ───────────────────────────────────────────────────

def _behavior_empty_state():
    return card([
        html.H2("Behavioral Intelligence", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
        note_box("Behavioral tracking activates after your first trade upload. Go to Import History to upload a brokerage statement.", "blue"),
        html.Div(style={"height":"12px"}),
        note_box("Once trades are imported, your decision scores, regime memory, and behavioral patterns will appear here.", "yellow"),
    ])


def build_behavior_tab(session=None):
    # FIX (2026-07-28): was always fetching demo_user_001's dashboard
    # regardless of who was actually logged in.
    dash_data = _get(f"/api/behavior/dashboard/{_current_user_id(session)}", headers=_auth_headers(session))
    if not dash_data:
        return card([note_box("No behavioral data yet. Start tracking trades to build your profile.", "blue")])

    total    = dash_data.get("total_trades", 0)
    comp     = dash_data.get("avg_decision_score", 0)
    exec_    = dash_data.get("execution_score", 0)
    disc     = dash_data.get("discipline_score", 0)
    timing   = dash_data.get("timing_score", 0)
    risk     = dash_data.get("risk_score", 0)
    flag     = dash_data.get("common_behavior_flag", "neutral")
    best_r   = dash_data.get("best_regime")
    worst_r  = dash_data.get("worst_regime")
    regimes  = dash_data.get("regime_performance", [])
    cards_   = dash_data.get("recent_scorecards", [])
    warnings = dash_data.get("adaptive_warnings", [])

    def score_color(v): return TEAL_DIM if v>=70 else (YELLOW_DIM if v>=45 else RED_DIM)

    flag_color = {
        "plan_followed":"teal","disciplined_execution":"teal",
        "late_chase":"yellow","premature_exit":"yellow","panic_exit":"red",
        "plan_violated":"red","over_sized":"red","ignored_high_quality_signal":"yellow",
        "revenge_trade":"red","neutral":"gray","under_sized":"gray",
    }.get(flag, "gray")

    ROW = {"display":"flex","gap":"16px","marginBottom":"16px"}

    # Section 1 — Profile scores
    section1 = card([
        html.H2("Behavioral Profile", style={"fontSize":"16px","fontWeight":"800","color":WHITE,"marginBottom":"16px"}),
        html.Div([
            metric_tile("Total Trades",    str(total),          WHITE),
            metric_tile("Composite Score", f"{comp}%",          score_color(comp)),
            metric_tile("Execution",       f"{exec_}%",         score_color(exec_)),
            metric_tile("Discipline",      f"{disc}%",          score_color(disc)),
            metric_tile("Timing",          f"{timing}%",        score_color(timing)),
            metric_tile("Risk Mgmt",       f"{risk}%",          score_color(risk)),
        ], style={"display":"grid","gridTemplateColumns":"repeat(6,1fr)","gap":"10px","marginBottom":"16px"}),
        html.Div([
            pbar("Composite Decision Score", comp),
            html.Div(style={"height":"8px"}),
            pbar("Execution Quality",        exec_),
            html.Div(style={"height":"8px"}),
            pbar("Discipline",               disc),
            html.Div(style={"height":"8px"}),
            pbar("Timing Quality",           timing),
            html.Div(style={"height":"8px"}),
            pbar("Risk Management",          risk),
        ]),
    ])

    # Section 2 — Adaptive warnings
    def warn_box(w):
        variant = "teal" if w["type"]=="strength" else "yellow"
        icon    = "" if w["type"]=="strength" else ""
        return note_box(f"{icon}  {w['message']}", variant)

    section2 = card([
        html.H2("Adaptive Guidance", style={"fontSize":"15px","fontWeight":"800","color":WHITE,"marginBottom":"12px"}),
        *([warn_box(w) for w in warnings] if warnings
          else [note_box("No active warnings. Keep trading to build your profile.", "blue")]),
        html.Div(style={"height":"8px"}),
        html.Div([
            html.Span("Most Common Pattern: ", style={"fontSize":"12px","color":WHITE}),
            badge(flag.replace("_"," "), flag_color),
        ], style={"marginTop":"10px"}),
        html.Div([
            *([html.Div([html.Span("Best Regime: ", style={"fontSize":"12px","color":WHITE}),
                         badge(best_r.replace("_"," "), "teal")],
                        style={"marginTop":"8px"})] if best_r else []),
            *([html.Div([html.Span("Worst Regime: ", style={"fontSize":"12px","color":WHITE}),
                         badge(worst_r.replace("_"," "), "red")],
                        style={"marginTop":"8px"})] if worst_r else []),
        ]),
    ])

    # Section 3 — Regime table
    regime_rows_html = []
    for r in regimes:
        wr_color  = TEAL_DIM if r["win_rate"]>=60 else (YELLOW_DIM if r["win_rate"]>=40 else RED_DIM)
        dec_color = TEAL_DIM if r["avg_decision_score"]>=70 else (YELLOW_DIM if r["avg_decision_score"]>=45 else RED_DIM)
        regime_rows_html.append(html.Tr([
            html.Td(r["regime"].replace("_"," ").title(),
                    style={"color":WHITE,"fontWeight":"600","padding":"10px 12px","fontSize":"12px"}),
            html.Td(str(r["total_trades"]),
                    style={"color":WHITE,"padding":"10px 12px","fontSize":"12px","textAlign":"center"}),
            html.Td(f"{r['win_rate']:.0f}%",
                    style={"color":wr_color,"fontWeight":"800","padding":"10px 12px","fontSize":"12px","textAlign":"center"}),
            html.Td(f"{r['avg_decision_score']:.0f}",
                    style={"color":dec_color,"fontWeight":"800","padding":"10px 12px","fontSize":"12px","textAlign":"center"}),
            html.Td(r.get("common_behavior_flag","—").replace("_"," "),
                    style={"color":WHITE,"padding":"10px 12px","fontSize":"11px"}),
        ], style={"borderBottom":f"1px solid {BORDER}"}))

    section3 = card([
        html.H2("Regime Performance Memory", style={"fontSize":"15px","fontWeight":"800","color":WHITE,"marginBottom":"14px"}),
        html.Table([
            html.Thead(html.Tr([
                html.Th("Regime",           style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".12em","padding":"8px 12px","textAlign":"left"}),
                html.Th("Trades",           style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".12em","padding":"8px 12px","textAlign":"center"}),
                html.Th("Win Rate",         style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".12em","padding":"8px 12px","textAlign":"center"}),
                html.Th("Avg Score",        style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".12em","padding":"8px 12px","textAlign":"center"}),
                html.Th("Common Pattern",   style={"color":WHITE,"fontSize":"10px","fontWeight":"800","textTransform":"uppercase","letterSpacing":".12em","padding":"8px 12px","textAlign":"left"}),
            ])),
            html.Tbody(regime_rows_html if regime_rows_html
                       else [html.Tr([html.Td("No regime data yet.",
                                               colSpan=5,style={"color":WHITE,"padding":"20px","textAlign":"center"})])]),
        ], style={"width":"100%","borderCollapse":"collapse"}),
    ]) if True else html.Div()

    # Section 4 — Recent scorecards
    def scorecard_row(s):
        c = TEAL_DIM if s["composite_decision_score"]>=70 else (YELLOW_DIM if s["composite_decision_score"]>=45 else RED_DIM)
        pnl = s.get("pnl_percent")
        pnl_str = f"{pnl:+.2f}%" if pnl is not None else "—"
        pnl_c = TEAL_DIM if (pnl or 0)>0 else RED_DIM
        return html.Div([
            html.Div([
                html.Span(s.get("symbol","—"), style={"fontWeight":"800","color":WHITE,"fontSize":"13px"}),
                html.Span(s.get("direction","").upper() if s.get("direction") else "",
                          style={"fontSize":"10px","color":WHITE,"marginLeft":"8px"}),
                html.Span(s.get("primary_behavior_flag","").replace("_"," "),
                          style={"fontSize":"10px","color":WHITE,"marginLeft":"8px"}),
            ]),
            html.Div([
                html.Span(f"Score: {s['composite_decision_score']:.0f}",
                          style={"color":c,"fontWeight":"800","fontSize":"13px"}),
                html.Span(f"P&L: {pnl_str}",
                          style={"color":pnl_c,"fontWeight":"700","fontSize":"12px","marginLeft":"12px"}),
                html.Span(s.get("timestamp","")[:16] if s.get("timestamp") else "",
                          style={"color":WHITE,"fontSize":"11px","marginLeft":"12px"}),
            ]),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"center",
                   "padding":"10px 14px","borderBottom":f"1px solid {BORDER}",
                   "borderRadius":"10px","background":"rgba(0,0,0,.15)","marginBottom":"6px"})

    section4 = card([
        html.H2("Recent Decision Scorecards", style={"fontSize":"15px","fontWeight":"800","color":WHITE,"marginBottom":"12px"}),
        *([scorecard_row(s) for s in cards_] if cards_
          else [note_box("No scorecards yet. Complete a trade to generate your first scorecard.", "blue")]),
    ])

    return html.Div([section1, html.Div(style={"height":"16px"}),
                     html.Div([section2, section3], style={**ROW,"alignItems":"start"}),
                     html.Div(style={"height":"16px"}), section4])

# ── Command tab ────────────────────────────────────────────────────────────────

def build_login_page(error=""):
    return html.Div([
        html.Div([
            html.Div([
                html.Div("Σ", style={"fontSize":"48px","fontWeight":"900","color":TEAL_DIM,"lineHeight":"1"}),
                html.Div("SIGMALYTIC", style={"fontSize":"20px","fontWeight":"900","color":WHITE,"letterSpacing":".2em","marginTop":"4px"}),
                html.Div("QUANT CORPORATION", style={"fontSize":"10px","fontWeight":"700","color":WHITE,"letterSpacing":".3em","marginTop":"2px"}),
            ], style={"textAlign":"center","marginBottom":"40px"}),

            html.Div([
                # Login section
                html.Div(id="login-section", children=[
                    html.H2("Sign In", style={"fontSize":"20px","fontWeight":"800","color":WHITE,"marginBottom":"24px","textAlign":"center"}),
                    html.Div([
                        html.Label("Email", style={"fontSize":"11px","fontWeight":"700","color":WHITE,"textTransform":"uppercase","letterSpacing":".1em","marginBottom":"6px","display":"block"}),
                        dcc.Input(id="login-email", type="email", placeholder="you@example.com",
                                  style={"width":"100%","background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                                         "borderRadius":"8px","padding":"12px 16px","color":WHITE,"fontSize":"14px",
                                         "outline":"none","fontFamily":"DM Sans, sans-serif"}),
                    ], style={"marginBottom":"16px"}),
                    html.Div([
                        html.Label("Password", style={"fontSize":"11px","fontWeight":"700","color":WHITE,"textTransform":"uppercase","letterSpacing":".1em","marginBottom":"6px","display":"block"}),
                        dcc.Input(id="login-password", type="password", placeholder="••••••••",
                                  style={"width":"100%","background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                                         "borderRadius":"8px","padding":"12px 16px","color":WHITE,"fontSize":"14px",
                                         "outline":"none","fontFamily":"DM Sans, sans-serif"}),
                    ], style={"marginBottom":"24px"}),
                    dcc.Loading(html.Div(id="login-error", style={"color":RED_DIM,"fontSize":"12px","marginBottom":"16px","textAlign":"center"}), type="dot", color=TEAL),
                    html.Button("Sign In", id="login-btn", n_clicks=0,
                        style={"width":"100%","background":TEAL,"color":WHITE,"border":"none",
                               "borderRadius":"8px","padding":"14px","fontSize":"14px","fontWeight":"700",
                               "cursor":"pointer","marginBottom":"16px"}),
                    html.Div([
                        html.Div(style={"flex":"1","height":"1px","background":BORDER}),
                        html.Span("or", style={"color":WHITE,"fontSize":"12px","padding":"0 12px"}),
                        html.Div(style={"flex":"1","height":"1px","background":BORDER}),
                    ], style={"display":"flex","alignItems":"center","marginBottom":"16px"}),
                    html.Button("Try Demo — No Sign Up Required", id="demo-btn", n_clicks=0,
                        style={"width":"100%","background":"rgba(45,143,111,.15)","color":TEAL_DIM,
                               "border":f"1px solid {BORDER_T}","borderRadius":"8px","padding":"14px",
                               "fontSize":"13px","fontWeight":"700","cursor":"pointer","marginBottom":"24px"}),
                    html.Div([
                        html.Span("Don't have an account? ", style={"color":WHITE,"fontSize":"12px"}),
                        html.Button("Sign Up", id="goto-signup-btn", n_clicks=0,
                            style={"background":"none","border":"none","color":TEAL_DIM,"fontSize":"12px",
                                   "fontWeight":"700","cursor":"pointer","padding":"0"}),
                    ], style={"textAlign":"center", "marginBottom": "12px"}),
                    html.Div([
                        html.Button("Forgot your password?", id="goto-forgot-btn", n_clicks=0,
                            style={"background":"none","border":"none","color":MUTED,"fontSize":"12px",
                                   "fontWeight":"600","cursor":"pointer","padding":"0","textDecoration":"underline"}),
                    ], style={"textAlign":"center"}),
                ]),

                # Forgot-password section (hidden initially) -- request a reset email
                html.Div(id="forgot-section", style={"display":"none"}, children=[
                    html.H2("Reset Password", style={"fontSize":"20px","fontWeight":"800","color":WHITE,"marginBottom":"12px","textAlign":"center"}),
                    html.P("Enter your account email and we'll send you a link to set a new password.",
                           style={"fontSize":"12px","color":WHITE,"marginBottom":"20px","textAlign":"center"}),
                    html.Div([
                        html.Label("Email", style={"fontSize":"11px","fontWeight":"700","color":WHITE,"textTransform":"uppercase","letterSpacing":".1em","marginBottom":"6px","display":"block"}),
                        dcc.Input(id="forgot-email", type="email", placeholder="you@example.com",
                                  style={"width":"100%","background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                                         "borderRadius":"8px","padding":"12px 16px","color":WHITE,"fontSize":"14px",
                                         "outline":"none","fontFamily":"DM Sans, sans-serif"}),
                    ], style={"marginBottom":"20px"}),
                    dcc.Loading(html.Div(id="forgot-message", style={"color":TEAL_DIM,"fontSize":"12px","marginBottom":"16px","textAlign":"center"}), type="dot", color=TEAL),
                    html.Button("Send Reset Link", id="forgot-submit-btn", n_clicks=0,
                        style={"width":"100%","background":TEAL,"color":WHITE,"border":"none",
                               "borderRadius":"8px","padding":"14px","fontSize":"14px","fontWeight":"700",
                               "cursor":"pointer","marginBottom":"16px"}),
                    html.Div([
                        html.Button("Back to Sign In", id="goto-login-from-forgot-btn", n_clicks=0,
                            style={"background":"none","border":"none","color":TEAL_DIM,"fontSize":"12px",
                                   "fontWeight":"700","cursor":"pointer","padding":"0"}),
                    ], style={"textAlign":"center"}),
                ]),

                # Signup section (hidden initially)
                html.Div(id="signup-section", style={"display":"none"}, children=[
                    html.H2("Create Account", style={"fontSize":"20px","fontWeight":"800","color":WHITE,"marginBottom":"24px","textAlign":"center"}),
                    html.Div([
                        html.Label("Email", style={"fontSize":"11px","fontWeight":"700","color":WHITE,"textTransform":"uppercase","letterSpacing":".1em","marginBottom":"6px","display":"block"}),
                        dcc.Input(id="signup-email", type="email", placeholder="you@example.com",
                                  style={"width":"100%","background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                                         "borderRadius":"8px","padding":"12px 16px","color":WHITE,"fontSize":"14px",
                                         "outline":"none","fontFamily":"DM Sans, sans-serif"}),
                    ], style={"marginBottom":"16px"}),
                    html.Div([
                        html.Label("Password", style={"fontSize":"11px","fontWeight":"700","color":WHITE,"textTransform":"uppercase","letterSpacing":".1em","marginBottom":"6px","display":"block"}),
                        dcc.Input(id="signup-password", type="password", placeholder="Min 6 characters",
                                  style={"width":"100%","background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                                         "borderRadius":"8px","padding":"12px 16px","color":WHITE,"fontSize":"14px",
                                         "outline":"none","fontFamily":"DM Sans, sans-serif"}),
                    ], style={"marginBottom":"24px"}),
                    dcc.Loading(html.Div(id="signup-error", style={"color":RED_DIM,"fontSize":"12px","marginBottom":"16px","textAlign":"center"}), type="dot", color=TEAL),
                    html.Div([
                        dcc.Checklist(
                            id="signup-agree-terms",
                            options=[{"label": "", "value": "agreed"}],
                            value=[],
                            style={"display":"inline-block","marginRight":"8px","verticalAlign":"middle"},
                            inputStyle={"marginRight":"8px"},
                        ),
                        html.Span([
                            "I agree to the ",
                            html.A("Terms of Service", href=f"{BACKEND_HTTP}/terms", target="_blank",
                                   style={"color":TEAL_DIM,"textDecoration":"underline"}),
                            " and ",
                            html.A("Privacy Policy", href=f"{BACKEND_HTTP}/privacy", target="_blank",
                                   style={"color":TEAL_DIM,"textDecoration":"underline"}),
                        ], style={"fontSize":"12px","color":WHITE}),
                    ], style={"display":"flex","alignItems":"center","marginBottom":"20px"}),
                    html.Button("Create Account", id="signup-btn", n_clicks=0,
                        style={"width":"100%","background":TEAL,"color":WHITE,"border":"none",
                               "borderRadius":"8px","padding":"14px","fontSize":"14px","fontWeight":"700",
                               "cursor":"pointer","marginBottom":"24px"}),
                    html.Div([
                        html.Span("Already have an account? ", style={"color":WHITE,"fontSize":"12px"}),
                        html.Button("Sign In", id="goto-login-btn", n_clicks=0,
                            style={"background":"none","border":"none","color":TEAL_DIM,"fontSize":"12px",
                                   "fontWeight":"700","cursor":"pointer","padding":"0"}),
                    ], style={"textAlign":"center"}),
                ]),

                # Set-new-password section (hidden initially) -- shown when a
                # Supabase recovery token is detected in the URL fragment
                # (see the client-side script in index_string that extracts it).
                html.Div(id="set-password-section", style={"display":"none"}, children=[
                    html.H2("Set New Password", style={"fontSize":"20px","fontWeight":"800","color":WHITE,"marginBottom":"24px","textAlign":"center"}),
                    html.Div([
                        html.Label("New Password", style={"fontSize":"11px","fontWeight":"700","color":WHITE,"textTransform":"uppercase","letterSpacing":".1em","marginBottom":"6px","display":"block"}),
                        dcc.Input(id="set-password-new", type="password", placeholder="Min 6 characters",
                                  style={"width":"100%","background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                                         "borderRadius":"8px","padding":"12px 16px","color":WHITE,"fontSize":"14px",
                                         "outline":"none","fontFamily":"DM Sans, sans-serif"}),
                    ], style={"marginBottom":"24px"}),
                    dcc.Loading(html.Div(id="set-password-message", style={"color":RED_DIM,"fontSize":"12px","marginBottom":"16px","textAlign":"center"}), type="dot", color=TEAL),
                    html.Button("Set Password", id="set-password-btn", n_clicks=0,
                        style={"width":"100%","background":TEAL,"color":WHITE,"border":"none",
                               "borderRadius":"8px","padding":"14px","fontSize":"14px","fontWeight":"700",
                               "cursor":"pointer"}),
                ]),

            ], style={"background":NAVY_CARD,"border":f"1px solid {BORDER}","borderRadius":"20px",
                      "padding":"40px","width":"400px","boxShadow":"0 20px 60px rgba(0,0,0,.4)"}),

            html.Div([
                html.A("Terms of Service", href=f"{BACKEND_HTTP}/terms", target="_blank",
                       style={"color":MUTED,"fontSize":"11px","textDecoration":"underline","marginRight":"16px"}),
                html.A("Privacy Policy", href=f"{BACKEND_HTTP}/privacy", target="_blank",
                       style={"color":MUTED,"fontSize":"11px","textDecoration":"underline"}),
            ], style={"marginTop":"20px","textAlign":"center"}),

        ], style={"display":"flex","flexDirection":"column","alignItems":"center",
                  "justifyContent":"center","minHeight":"100vh","padding":"20px"}),
    ], style={"background":NAVY})

def _build_volume_expansion_note(price, rel_volume):
    """
    FIX (2026-08-04): this note used to be a static, always-identical
    disclaimer ("A-grade requires live-volume expansion.") that never
    reflected the actual current volume condition for the symbol being
    viewed. Now shows the real, live relative-volume reading (from the
    radar engine's own computed rel_volume, via the new
    /api/radar/symbol/{symbol} endpoint) and whether the expansion
    condition is genuinely met right now -- 1.5x average volume is a
    common, standard threshold for "unusual"/expanding volume.
    """
    EXPANSION_THRESHOLD = 1.5

    if rel_volume is None:
        return note_box(
            f"Ref: ${price:.2f}  ·  Volume data unavailable for this symbol right now.",
            "yellow",
        )

    is_expanding = rel_volume >= EXPANSION_THRESHOLD
    variant = "teal" if is_expanding else "yellow"
    status_text = "met" if is_expanding else "not met"
    return note_box(
        f"Ref: ${price:.2f}  ·  Live volume: {rel_volume:.2f}x average "
        f"({status_text} — Score Tier A requires ≥{EXPANSION_THRESHOLD:.1f}x).",
        variant,
    )


def _direction_weis_colors():
    return {"Armed": TEAL_DIM, "Setting Up": YELLOW_DIM, "Watching": BLUE_DIM, "Avoid": RED_DIM}


def _fmt_level(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "—"
    return f"${v:.2f}" if v > 0 else "—"


def build_direction_panel(decision, score, symbol=None, price=None, regime=None, rel_volume=None,
                          weis_state=None):
    """Direction Intelligence = the Weis setup state (No setup, Watching, Setting Up,
    Armed, Avoid; long = spring, short = upthrust), the same engine and window as the
    Radar Status. The older score-based Bias / Status - Grade / Mode / Engine Score /
    Score Tier tiles are gone: that score was not a Weis rule.
    `decision`, `score` and `rel_volume` are kept in the signature for callers only."""
    extra_tiles = []
    if symbol is not None:
        extra_tiles.append(metric_tile("Symbol", symbol, WHITE))
    if price is not None:
        extra_tiles.append(metric_tile("Live Price", f"${price:.2f}", WHITE))
    if regime is not None:
        extra_tiles.append(metric_tile("Regime", regime.replace("_", " ").title(), YELLOW_DIM))

    if not isinstance(weis_state, dict) or not weis_state.get("state"):
        headline, color, reason = "LOADING", MUTED, "Weis setup state is loading."
        direction_txt, stop_txt, target_txt, source_txt = "—", "—", "—", None
    else:
        st = weis_state["state"]
        d = weis_state.get("direction")
        color = _direction_weis_colors().get(st, MUTED)
        headline = st.upper() + (f" · {d.upper()}" if d and st != "No setup" else "")
        reason = weis_state.get("reason") or ""
        direction_txt = {"long": "Long (spring)", "short": "Short (upthrust)"}.get(d, "—")
        stop_txt = _fmt_level(weis_state.get("stop"))
        target_txt = _fmt_level(weis_state.get("target")) if weis_state.get("target") else "No target defined"
        n = weis_state.get("bar_count")
        source_txt = (f"Weis setup state on the last {n} completed daily bars"
                      f" ({weis_state.get('source')}). Same rules as the Radar Status." if n else None)

    return html.Div([
        slabel("Direction Intelligence"),
        html.Div(
            headline,
            style={"color": color, "fontSize": "28px", "fontWeight": "900", "lineHeight": "1",
                   "letterSpacing": "-.02em", "margin": "6px 0 10px"},
        ),
        html.Div(reason, style={"fontSize": "12px", "color": WHITE, "marginBottom": "10px",
                                "lineHeight": "1.5"}) if reason else None,
        html.Div([
            metric_tile("Direction", direction_txt, color),
            metric_tile("Stop", stop_txt, WHITE),
            metric_tile("Target", target_txt, WHITE),
            *extra_tiles,
        ], style={"display": "grid", "gridTemplateColumns": "1fr 1fr", "gap": "6px"}),
        html.Div(source_txt, style={"fontSize": "9px", "color": MUTED, "marginTop": "10px",
                                    "fontStyle": "italic"}) if source_txt else None,
    ])


# ── Weis Analysis Tab ────────────────────────────────────────────────────────
# Real, live version of the three-engine layout the user shared as a mockup.
# Extended with a fourth section (Spring/Upthrust/SOS/Cause-Effect from
# WyckoffVerdictEngine) per explicit instruction -- Weis's own book frames
# his volume-wave work as an adaptation OF Wyckoff, not a separate
# methodology, so the broader Wyckoff signals belong alongside it. All four
# stay genuinely separate, unblended readings -- no combined score.

def _weis_pace_color(condition):
    if condition == "ABSORPTION":
        return RED_DIM
    if condition == "EASE_OF_MOVEMENT":
        return TEAL_DIM
    return MUTED

def _weis_effort_color(effort):
    if effort == "BUILDING":
        return TEAL_DIM
    if effort == "EXHAUSTING":
        return RED_DIM
    return MUTED

def _weis_engine_card(title, subtitle, engine_status, current_wave, verdict_data, unit_label, extra_content=None):
    """
    Renders one Weis engine column. Shared by all three (time-bar,
    Renko, PnF) since they now expose an identical structure (Effort
    vs. Result, Structural Pace, Climax, Confirmed Setup Gate) --
    only the labels/unit ("bar"/"brick"/"box") and engine-specific
    extras (e.g. PnF's Count Guide) differ.
    """
    if engine_status != "OK":
        body = html.Div(
            f"Data not available ({engine_status}).",
            style={"fontSize":"12px","color":MUTED,"padding":"20px 0"})
        return html.Div([
            html.Div(title, style={"fontSize":"13px","fontWeight":"900","color":WHITE,"marginBottom":"2px"}),
            html.Div(subtitle, style={"fontSize":"10px","color":MUTED,"marginBottom":"10px"}),
            body,
        ], style={"border":f"1px solid {BORDER}","borderRadius":"14px","padding":"16px",
                   "background":"rgba(8,24,39,.60)","flex":"1","minWidth":"280px"})

    cw = current_wave or {}
    available = cw.get("available")
    direction = cw.get("direction", "—")
    effort = cw.get("effort_vs_result", "INSUFFICIENT_HISTORY")
    pace_condition = cw.get("market_condition", "INSUFFICIENT_HISTORY")
    pace_ratio = cw.get("relative_pace_ratio")
    climax = cw.get("climax") or {}
    climax_detected = climax.get("detected", False)

    long_score = verdict_data.get("weis_score", 0)
    long_verdict = verdict_data.get("verdict", "NO_WEIS_SIGNAL")
    short_score = verdict_data.get("weis_score_bearish", 0)
    short_verdict = verdict_data.get("verdict_bearish", "NO_WEIS_SIGNAL")
    gate_fired = long_score >= 90 or short_score >= 90
    gate_side = "LONG" if long_score >= 90 else ("SHORT" if short_score >= 90 else None)

    header_badge = html.Span(
        f"{direction}-WAVE" if available else "NO DATA",
        style={"fontSize":"10px","fontWeight":"900","padding":"3px 8px","borderRadius":"6px",
               "background": "rgba(52,211,153,.12)" if direction == "UP" else ("rgba(251,113,133,.12)" if direction == "DOWN" else "rgba(148,163,184,.12)"),
               "color": TEAL_DIM if direction == "UP" else (RED_DIM if direction == "DOWN" else MUTED),
               "border": f"1px solid {TEAL_DIM if direction=='UP' else (RED_DIM if direction=='DOWN' else BORDER)}"})

    effort_row = html.Div([
        html.Div([
            html.Span("EFFORT VS. RESULT", style={"fontSize":"10px","color":MUTED,"fontWeight":"800"}),
            html.Span(effort.replace("_"," ").title(), style={"fontSize":"11px","fontWeight":"900","color":_weis_effort_color(effort),
                                                                 "float":"right"}),
        ]),
        html.Div(cw.get("reading", "No data yet."), style={"fontSize":"11px","color":MUTED,"marginTop":"6px","lineHeight":"1.5"}),
    ], style={"background":"rgba(2,10,20,.5)","border":f"1px solid {BORDER}","borderRadius":"10px","padding":"10px","marginBottom":"10px"})

    pace_bar_pct = min(100, abs((pace_ratio or 1.0) - 1.0) * 60 + 15) if pace_ratio else 15
    pace_row = html.Div([
        html.Div([
            html.Span("STRUCTURAL PACE", style={"fontSize":"10px","color":MUTED,"fontWeight":"800"}),
            html.Span(pace_condition.replace("_"," ").title(), style={"fontSize":"11px","fontWeight":"900","color":_weis_pace_color(pace_condition),
                                                                        "float":"right"}),
        ]),
        html.Div([
            html.Span(f"Vol per {unit_label}:", style={"fontSize":"10px","color":MUTED}),
            html.Span(f"{cw.get('avg_volume_per_' + unit_label.lower(), 0):,.0f}", style={"fontSize":"10px","color":WHITE,"fontWeight":"800","float":"right"}),
        ], style={"marginTop":"6px","marginBottom":"4px"}),
        html.Div(html.Div(style={"width":f"{pace_bar_pct}%","height":"100%","borderRadius":"3px",
                                   "background": _weis_pace_color(pace_condition)}),
                 style={"width":"100%","height":"5px","background":"rgba(148,163,184,.15)","borderRadius":"3px","overflow":"hidden"}),
    ], style={"background":"rgba(2,10,20,.5)","border":f"1px solid {BORDER}","borderRadius":"10px","padding":"10px","marginBottom":"10px"})

    climax_row = html.Div([
        html.Span("CLIMAX DETECTION", style={"fontSize":"10px","color":MUTED,"fontWeight":"800"}),
        html.Span([
            html.Span("● ", style={"color": YELLOW_DIM if climax_detected else MUTED}),
            html.Span("Climax Spike" if climax_detected else "No Climax",
                      style={"color": YELLOW_DIM if climax_detected else MUTED, "fontWeight":"900" if climax_detected else "700"}),
        ], style={"fontSize":"11px","float":"right"}),
        html.Div(climax.get("reading", ""), style={"fontSize":"10px","color":MUTED,"marginTop":"6px","lineHeight":"1.4","clear":"both"}),
    ], style={"background":"rgba(2,10,20,.5)","border":f"1px solid {BORDER}","borderRadius":"10px","padding":"10px","marginBottom":"10px"})

    gate_row = html.Div([
        html.Div("STRICT SETUP GATE STATUS", style={"fontSize":"9px","color":MUTED,"fontWeight":"800","marginBottom":"6px"}),
        html.Div([
            html.Span(f"{gate_side} CONFIRMED" if gate_fired else "NO ACTIVE GATE",
                      style={"fontSize":"11px","fontWeight":"900",
                             "color": TEAL_DIM if gate_side=="LONG" else (RED_DIM if gate_side=="SHORT" else MUTED)}),
            html.Span("SOT → Exh → Conf", style={"fontSize":"9px","color":MUTED,"background":"rgba(148,163,184,.1)",
                                                    "padding":"2px 6px","borderRadius":"4px","float":"right"}),
        ]),
    ], style={"background":"rgba(2,10,20,.7)","border":f"1px solid {BORDER}","borderRadius":"10px","padding":"10px","marginTop":"auto"})

    return html.Div([
        html.Div([
            html.Div([
                html.Div(title, style={"fontSize":"13px","fontWeight":"900","color":WHITE}),
                html.Div(subtitle, style={"fontSize":"10px","color":MUTED,"marginTop":"1px"}),
            ]),
            header_badge,
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"flex-start","marginBottom":"12px"}),
        effort_row, pace_row, climax_row,
        extra_content if extra_content else None,
        gate_row,
    ], style={"border":f"1px solid {BORDER}","borderRadius":"14px","padding":"16px",
               "background":"rgba(8,24,39,.60)","flex":"1","minWidth":"280px",
               "display":"flex","flexDirection":"column"})


def _wyckoff_card(wyckoff_status, wyckoff_data):
    """
    The broader Wyckoff signals (Spring, Upthrust, Sign of Strength,
    cause/effect) -- structurally different from the three Weis wave
    engines, so its own layout rather than reusing _weis_engine_card.
    """
    if wyckoff_status != "OK" or not wyckoff_data:
        body = html.Div("Data not available.", style={"fontSize":"12px","color":MUTED,"padding":"20px 0"})
        return html.Div([
            html.Div("4. Wyckoff Structural Engine", style={"fontSize":"13px","fontWeight":"900","color":WHITE,"marginBottom":"2px"}),
            html.Div("Spring · Upthrust · SOS · SOW · AR · LPS/LPSY · ST", style={"fontSize":"10px","color":MUTED,"marginBottom":"10px"}),
            body,
        ], style={"border":f"1px solid {BORDER}","borderRadius":"14px","padding":"16px",
                   "background":"rgba(8,24,39,.60)","flex":"1","minWidth":"280px"})

    v = wyckoff_data.get("verdict", {}) if "verdict" in wyckoff_data else wyckoff_data
    spring = v.get("spring_score", 0)
    upthrust = v.get("upthrust_score", 0)
    sos = v.get("sign_of_strength_score", 0)
    sow = v.get("sign_of_weakness_score", 0)
    absorption = v.get("supply_absorption_score", 0)
    ar_score = v.get("automatic_rally_score", 0)
    ar_high = v.get("ar_high")
    ar_low = v.get("ar_low")
    lps = v.get("last_point_of_support_score", 0)
    lpsy = v.get("last_point_of_supply_score", 0)
    st = v.get("secondary_test_score", 0)
    resistance = v.get("resistance_level")
    support = v.get("support_level")
    cause_width = v.get("cause_width_pct")
    trend_context = v.get("trend_context", "unknown")
    verdict_label = v.get("verdict", "NO_ACCUMULATION")
    structure_source = v.get("structure_source", "swings")
    structure_note = {
        "selling_climax": "Range forming: selling climax low to automatic rally high",
        "buying_climax": "Range forming: automatic reaction low to buying climax high",
        "none": "No range yet: no confirmed swings and no climax",
    }.get(structure_source)

    def _metric_row(label, value, color=WHITE):
        return html.Div([
            html.Span(label, style={"fontSize":"10px","color":MUTED,"fontWeight":"800"}),
            html.Span(f"{value:.0f}" if isinstance(value,(int,float)) else str(value),
                      style={"fontSize":"11px","fontWeight":"900","color":color,"float":"right"}),
        ], style={"background":"rgba(2,10,20,.5)","border":f"1px solid {BORDER}","borderRadius":"10px",
                   "padding":"10px","marginBottom":"8px"})

    return html.Div([
        html.Div([
            html.Div([
                html.Div("4. Wyckoff Structural Engine", style={"fontSize":"13px","fontWeight":"900","color":WHITE}),
                html.Div("Spring · Upthrust · SOS · SOW · AR · LPS/LPSY · ST", style={"fontSize":"10px","color":MUTED,"marginTop":"1px"}),
            ]),
            html.Span(verdict_label.replace("_"," "), style={"fontSize":"10px","fontWeight":"900","padding":"3px 8px","borderRadius":"6px",
                       "background":"rgba(148,163,184,.12)","color":MUTED,"border":f"1px solid {BORDER}"}),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"flex-start","marginBottom":"12px"}),

        _metric_row("SPRING SCORE", spring, TEAL_DIM if spring >= 60 else MUTED),
        _metric_row("UPTHRUST SCORE", upthrust, RED_DIM if upthrust >= 60 else MUTED),
        _metric_row("SIGN OF STRENGTH (SOS)", sos, TEAL_DIM if sos >= 60 else MUTED),
        _metric_row("SIGN OF WEAKNESS (SOW)", sow, RED_DIM if sow >= 60 else MUTED),
        _metric_row("SUPPLY ABSORPTION", absorption, TEAL_DIM if absorption >= 60 else MUTED),
        _metric_row("LAST POINT OF SUPPORT (LPS)", lps, TEAL_DIM if lps >= 60 else MUTED),
        _metric_row("LAST POINT OF SUPPLY (LPSY)", lpsy, RED_DIM if lpsy >= 60 else MUTED),
        _metric_row("SECONDARY TEST (ST)", st, TEAL_DIM if st >= 60 else MUTED),
        _metric_row("AUTOMATIC RALLY (AR)", ar_score, TEAL_DIM if ar_score >= 60 else MUTED),

        html.Div([
            html.Div("AR RANGE (creek / ice)", style={"fontSize":"9px","color":MUTED,"fontWeight":"800","marginBottom":"6px"}),
            html.Div([
                html.Span(f"AR Low: ${ar_low:.2f}" if ar_low else "AR Low: —", style={"fontSize":"10px","color":MUTED}),
                html.Span(f"AR High: ${ar_high:.2f}" if ar_high else "AR High: —", style={"fontSize":"10px","color":MUTED,"float":"right"}),
            ]),
        ], style={"background":"rgba(2,10,20,.5)","border":f"1px solid {BORDER}","borderRadius":"10px","padding":"10px","marginBottom":"8px"}) if (ar_high or ar_low) else None,

        html.Div([
            html.Div("CAUSE / EFFECT", style={"fontSize":"9px","color":MUTED,"fontWeight":"800","marginBottom":"6px"}),
            html.Div([
                html.Span(f"Support: ${support:.2f}" if support else "Support: —", style={"fontSize":"10px","color":MUTED}),
                html.Span(f"Resistance: ${resistance:.2f}" if resistance else "Resistance: —", style={"fontSize":"10px","color":MUTED,"float":"right"}),
            ], style={"marginBottom":"4px"}),
            html.Div(f"Cause width: {cause_width*100:.1f}% of range · Trend context: {trend_context}" if cause_width else f"Trend context: {trend_context}",
                      style={"fontSize":"10px","color":MUTED}),
            html.Div(structure_note, style={"fontSize":"10px","color":WHITE,"fontWeight":"800","marginTop":"4px"}) if structure_note else None,
        ], style={"background":"rgba(2,10,20,.7)","border":f"1px solid {BORDER}","borderRadius":"10px","padding":"10px","marginTop":"auto"}),
    ], style={"border":f"1px solid {BORDER}","borderRadius":"14px","padding":"16px",
               "background":"rgba(8,24,39,.60)","flex":"1","minWidth":"280px",
               "display":"flex","flexDirection":"column"})


def _weis_cross_engine_synthesis(time_cw, renko_cw, pnf_cw, wyckoff_data):
    """
    Rule-based, generated directly from the real data's actual
    agreement/divergence -- never a pre-scripted note. No combined
    score; states plainly where the engines agree or diverge.
    """
    directions = {}
    for name, cw in [("Time-Bar", time_cw), ("Renko", renko_cw), ("PnF", pnf_cw)]:
        if cw and cw.get("available"):
            directions[name] = cw.get("direction")

    if not directions:
        return "Insufficient live data across the three Weis engines to synthesize a reading right now."

    unique_dirs = set(directions.values())
    lines = []

    if len(unique_dirs) == 1:
        d = next(iter(unique_dirs))
        lines.append(f"Full directional alignment: all {len(directions)} available Weis engines currently show an active {d} wave.")
    else:
        agree = [n for n, d in directions.items() if d == max(unique_dirs, key=lambda x: list(directions.values()).count(x))]
        lines.append(
            f"Directional divergence present: " +
            ", ".join(f"{n} shows {d}" for n, d in directions.items()) +
            ". This mismatch is itself informative -- each engine's own reversal threshold reacts to price movement differently, not an error."
        )

    exhausting = [n for n, cw in [("Time-Bar", time_cw), ("Renko", renko_cw), ("PnF", pnf_cw)]
                  if cw and cw.get("available") and cw.get("effort_vs_result") == "EXHAUSTING"]
    building = [n for n, cw in [("Time-Bar", time_cw), ("Renko", renko_cw), ("PnF", pnf_cw)]
                if cw and cw.get("available") and cw.get("effort_vs_result") == "BUILDING"]
    if exhausting and building:
        lines.append(f"Effort split: {', '.join(exhausting)} showing exhausting effort while {', '.join(building)} still building -- a genuine mixed signal, not smoothed into one number.")
    elif exhausting:
        lines.append(f"{', '.join(exhausting)} showing exhausting effort -- fading participation on the current move.")
    elif building:
        lines.append(f"{', '.join(building)} showing building effort -- fresh, genuine participation.")

    climaxes = [n for n, cw in [("Time-Bar", time_cw), ("Renko", renko_cw), ("PnF", pnf_cw)]
                if cw and cw.get("available") and (cw.get("climax") or {}).get("detected")]
    if climaxes:
        lines.append(f"Climax detected on: {', '.join(climaxes)} -- a sudden, concentrated volume spike within the current wave, a real warning sign of an immediate structural roadblock.")

    if wyckoff_data:
        v = wyckoff_data.get("verdict", wyckoff_data)
        spring = v.get("spring_score", 0)
        upthrust = v.get("upthrust_score", 0)
        if spring >= 60:
            lines.append(f"Wyckoff Spring score is elevated ({spring:.0f}) -- some real shakeout-and-reclaim structure present at support.")
        if upthrust >= 60:
            lines.append(f"Wyckoff Upthrust score is elevated ({upthrust:.0f}) -- some real false-breakout structure present at resistance.")

    return " ".join(lines)


def _fetch_weis_raw_data(symbol):
    """
    Pure fetch, no rendering -- the 4 real, independent backend calls
    that make up the Weis Analysis tab's data. Split out from
    build_weis_analysis_tab() (2026-08-13) so this can run inside a
    background thread while the request/response cycle itself never
    blocks on it -- see the "weis" branch of render_main() and
    _weis_poll() for how the two are connected via shared_cache.
    """
    endpoints = {
        "time": f"/api/research/weis-wave/{symbol}",
        "renko": f"/api/research/renko-weis/{symbol}",
        "pnf": f"/api/research/pnf-weis/{symbol}",
        "wyckoff": f"/api/radar/symbol/{symbol}/wyckoff-verdict",
    }
    # FIX (2026-08-13): user reported the PnF card specifically
    # showing "Data not available (UNKNOWN)" -- confirmed the raw
    # backend endpoint itself was genuinely healthy and fast when
    # fetched directly. All 4 of these fire simultaneously against a
    # 2-worker backend, so at least 2 must genuinely queue; PnF's own
    # extra Count Guide computation on top of everything the other
    # three already do likely makes it the one most often pushed past
    # the default 15s timeout under that contention. Widened
    # specifically here (not the shared _get() default, which many
    # other, more latency-sensitive callers use) since this whole
    # fetch already runs in a non-blocking background thread.
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {key: pool.submit(_get, path, ttl_seconds=1800, timeout=30) for key, path in endpoints.items()}
        return {key: fut.result() for key, fut in futures.items()}


def build_weis_analysis_tab(symbol, results):
    """
    Real, live version of the four-engine layout: the three Weis wave
    engines (time-bar, Renko, PnF) plus the broader Wyckoff structural
    engine, per explicit instruction that Weis's own book frames his
    work as an adaptation of Wyckoff, not a separate methodology.
    Zero blended scores -- every reading stays genuinely separate.

    Pure rendering only -- takes already-fetched `results` (from
    _fetch_weis_raw_data()) rather than fetching itself, so this
    function is fast and safe to call directly from the main
    request/response cycle.
    """
    time_resp = results["time"]
    renko_resp = results["renko"]
    pnf_resp = results["pnf"]
    wyckoff_resp = results["wyckoff"]

    time_status = time_resp.get("status", "UNKNOWN")
    renko_status = renko_resp.get("status", "UNKNOWN")
    pnf_status = pnf_resp.get("status", "UNKNOWN")
    wyckoff_status = "OK" if wyckoff_resp.get("ok") else "UNKNOWN"

    columns = html.Div([
        _weis_engine_card("1. Time-Bar Weis Engine", "Original Engine · Validated Close-to-Close",
                            time_status, time_resp.get("current_wave"), time_resp, "Bar"),
        _weis_engine_card("2. Renko-Weis Engine", "Brick-Based · Wave Momentum Decay",
                            renko_status, renko_resp.get("current_wave"), renko_resp, "Brick"),
        _weis_engine_card("3. PnF-Weis Engine", "Column-Based · Structural Boundaries",
                            pnf_status, pnf_resp.get("current_column"), pnf_resp, "Box",
                            extra_content=_pnf_count_guide_block(pnf_resp.get("count_guide"))),
        _wyckoff_card(wyckoff_status, wyckoff_resp),
    ], style={"display":"flex","gap":"16px","flexWrap":"wrap","marginBottom":"16px"})

    synthesis_text = _weis_cross_engine_synthesis(
        time_resp.get("current_wave"), renko_resp.get("current_wave"),
        pnf_resp.get("current_column"), wyckoff_resp if wyckoff_status == "OK" else None,
    )

    synthesis = html.Div([
        html.Div("Honest Cross-Engine Synthesis", style={"fontSize":"13px","fontWeight":"900","color":WHITE,"marginBottom":"10px"}),
        html.Div(synthesis_text, style={"fontSize":"12px","color":WHITE,"lineHeight":"1.6","background":"rgba(2,10,20,.5)",
                                          "border":f"1px solid {BORDER}","borderRadius":"10px","padding":"14px"}),
        html.Div([
            html.Span("• Zero blended scores or numeric averages", style={"fontSize":"10px","color":MUTED,"marginRight":"20px"}),
            html.Span("• Isolated data streams preserved side-by-side", style={"fontSize":"10px","color":MUTED,"marginRight":"20px"}),
            html.Span("• No behavior grades or external bias injection", style={"fontSize":"10px","color":MUTED}),
        ], style={"marginTop":"10px"}),
    ], style={"border":f"1px solid {BORDER}","borderRadius":"14px","padding":"16px","background":"rgba(8,24,39,.72)"})

    return html.Div([
        html.Div([
            html.Div(f"WEIS WAVE MODERN ADAPTATION — {symbol}", style={"fontSize":"15px","fontWeight":"900","color":WHITE}),
            html.Div("Wyckoff-derived multi-engine structural analysis panel", style={"fontSize":"11px","color":MUTED,"marginTop":"2px"}),
        ], style={"marginBottom":"16px"}),
        columns,
        synthesis,
    ])


def _pnf_count_guide_block(count_guide):
    if count_guide and not count_guide.get("available") and count_guide.get("reason") == "no_base":
        return html.Div([
            html.Div("PNF COUNT GUIDE PROJECTION", style={"fontSize":"9px","color":BLUE_DIM,"fontWeight":"800","marginBottom":"6px"}),
            html.Div("No base to count — price is trending", style={"fontSize":"11px","color":WHITE,"fontWeight":"800"}),
            html.Div(count_guide.get("reading", ""), style={"fontSize":"10px","color":MUTED,"marginTop":"4px","lineHeight":"1.5"}),
        ], style={"background":"rgba(8,24,39,.9)","border":f"1px solid rgba(147,197,253,.25)","borderRadius":"10px",
                   "padding":"10px","marginBottom":"10px"})
    if not count_guide or not count_guide.get("available"):
        return None
    return html.Div([
        html.Div("PNF COUNT GUIDE PROJECTION", style={"fontSize":"9px","color":BLUE_DIM,"fontWeight":"800","marginBottom":"6px"}),
        html.Div([
            html.Div([
                html.Div("MEASURED CAUSE", style={"fontSize":"9px","color":MUTED}),
                html.Div(f"{count_guide.get('horizontal_count','—')} boxes wide", style={"fontSize":"11px","color":WHITE,"fontWeight":"800"}),
            ], style={"flex":"1"}),
            html.Div([
                html.Div("EFFECT TARGET (UP)", style={"fontSize":"9px","color":MUTED}),
                html.Div(f"${count_guide.get('upside_conservative_target',0):.2f} – ${count_guide.get('upside_aggressive_target',0):.2f}",
                          style={"fontSize":"11px","color":TEAL_DIM,"fontWeight":"800"}),
            ], style={"flex":"1"}),
        ], style={"display":"flex","gap":"10px"}),
    ], style={"background":"rgba(8,24,39,.9)","border":f"1px solid rgba(147,197,253,.25)","borderRadius":"10px",
               "padding":"10px","marginBottom":"10px"})


# ADDED (later session): per-symbol cache for the Command Center chart's
# HTML string, keyed by symbol -> (fingerprint, html). See its use inside
# build_command_tab() for why this exists (avoids reloading the chart's
# iframe on every 10-second live tick when nothing meaningful changed).
_CC_CHART_HTML_CACHE = {}

# The chart document used to travel inside every update response as the
# iframe's srcDoc (~220 KB every ~10 s tick, even when nothing changed),
# and Render's router intermittently answered those large responses with
# a 502. It is now served from its own URL: the update only carries the
# short URL, which stays identical until the chart genuinely changes.
# Content-addressed (hash of the HTML), so the same chart = the same URL
# = the browser never reloads the iframe. Bounded; oldest dropped first.
_CC_CHART_BY_TOKEN = collections.OrderedDict()
_CC_CHART_BY_TOKEN_MAX = 40


def _cc_chart_url(chart_html):
    """Register `chart_html` and return the short URL that serves it."""
    token = hashlib.sha1(chart_html.encode("utf-8")).hexdigest()[:24]
    if token in _CC_CHART_BY_TOKEN:
        _CC_CHART_BY_TOKEN.move_to_end(token)
    else:
        _CC_CHART_BY_TOKEN[token] = chart_html
        while len(_CC_CHART_BY_TOKEN) > _CC_CHART_BY_TOKEN_MAX:
            _CC_CHART_BY_TOKEN.popitem(last=False)
    return f"/cc-chart/{token}"

# ADDED (later session): user reported Command Center "keeps blinking."
# Network tab evidence (screenshot) ruled out the chart iframe itself --
# no repeated plotly.min.js fetch -- and instead showed
# _dash-update-component requests taking up to 10+ seconds, repeating
# on the live-tick cycle. Root cause: build_command_tab() makes THREE
# blocking network calls on every single invocation (options gamma
# matrix -- a 3000-contract chain snapshot per the user's own confirmed
# diagnostic; renko-weis; pnf-weis), each potentially slow, entirely
# synchronously, every ~10 seconds -- Dash's default loading-state UI
# dimming the affected area while these resolve is almost certainly
# the actual "blink."
#
# A flat TTL-reuse cache was proposed and correctly rejected ("that
# won't work because it's not accurate") -- reusing a stale value for
# up to N seconds trades freshness for speed. This does something
# different: mirrors the EXISTING _trigger_weis_background_fetch
# pattern (used by the Weis Analysis tab for this exact class of
# problem) so the SLOW work happens on a background thread while the
# render path only ever does a non-blocking shared_cache.peek() --
# never waits on the network at all. TTL is set short (15s), close to
# today's de-facto ~10s update cadence, so perceived freshness is
# essentially unchanged; what changes is WHO waits for the fetch to
# complete -- a background thread, not the user-facing render.
_cc_bg_fetch_in_progress = set()
_cc_bg_fetch_lock = threading.Lock()
_cc_last_value = {}  # cache_key -> last value seen (last GOOD one when is_good is given)

def _cc_cached_background_fetch(cache_key, fetch_fn, ttl_seconds=15, placeholder=None, is_good=None):
    """`is_good(result)`: when given and a refresh comes back bad (a 502 while the backend
    restarts, a timeout), the last good value is kept instead of being overwritten by the
    error, so a panel does not flip to "data not available" on a transient failure. With no
    earlier good value the error is stored, so the reason still shows."""
    if not shared_cache:
        # No cache available at all (rare) -- fall back to the old
        # blocking call rather than showing empty data forever.
        return fetch_fn()

    cached = shared_cache.peek(cache_key, ttl_seconds=ttl_seconds)
    if cached is not None:
        return cached

    with _cc_bg_fetch_lock:
        already_running = cache_key in _cc_bg_fetch_in_progress
        if not already_running:
            _cc_bg_fetch_in_progress.add(cache_key)

    if not already_running:
        def _run():
            try:
                result = fetch_fn()
                if is_good is not None and not is_good(result):
                    if cache_key in _cc_last_value:
                        print(f"[CC_BG_FETCH_KEEP_LAST_GOOD] {cache_key}: {str(result)[:120]}", flush=True)
                        return
                with _cc_bg_fetch_lock:
                    if len(_cc_last_value) > 500:
                        _cc_last_value.clear()
                    _cc_last_value[cache_key] = result
                shared_cache.get_or_fetch(cache_key, lambda: result, ttl_seconds=ttl_seconds)
            except Exception as _exc:
                print(f"[CC_BG_FETCH_FAIL] {cache_key}: {type(_exc).__name__}: {_exc}", flush=True)
            finally:
                with _cc_bg_fetch_lock:
                    _cc_bg_fetch_in_progress.discard(cache_key)
        threading.Thread(target=_run, daemon=True, name=f"cc-fetch-{cache_key}").start()

    # FIX (2026-09-10): confirmed a real, reported bug -- user directly
    # observed Call Wall/Put Wall values swinging dramatically between
    # two snapshots 60 seconds apart (a real options-derived value,
    # then a synthetic price-clustered fallback value, then presumably
    # back again). Root cause: this comment's own stated intent --
    # "every subsequent tick reads the now-warm cache instantly" -- was
    # never actually true once ttl_seconds elapsed, since peek() goes
    # cold again on every single expiry, not just once. That silently
    # re-triggered this placeholder every ttl_seconds (15s here) until
    # the next background fetch completed, repeatedly and visibly
    # flipping real options data to a synthetic fallback and back.
    # Now checks for a stale-but-real cached value first -- serving
    # slightly-old real data while the background refresh above
    # completes is a far better fallback than a synthetic placeholder,
    # and only genuinely falls through to the placeholder on a true
    # cold start (this exact key has never been cached at all).
    stale = shared_cache.peek_stale(cache_key)
    if stale is None:
        # With Redis active a cached entry is deleted when its TTL ends, so
        # peek_stale() finds nothing and the panel would drop to the loading
        # placeholder every cycle. This process's own copy of the last value
        # is the fallback.
        stale = _cc_last_value.get(cache_key)
    if stale is not None:
        return stale

    return placeholder if placeholder is not None else {"status": "LOADING_IN_BACKGROUND"}


def _weis_engine_ok(r):
    """A usable Renko-Weis / PnF-Weis answer (data, or a real 'not enough history')."""
    return isinstance(r, dict) and r.get("status") in ("OK", "INSUFFICIENT_HISTORY")


def _cc_norm_bar_date(d):
    """One spelling for a bar's date. History from the backend says '...T15:45:00Z' while the
    locally updated live bar says '...T15:45:00+00:00' for the same instant; compared as text
    they differ, which rebuilt (reloaded) the chart 10 s after every timeframe switch."""
    if not isinstance(d, str):
        return d
    try:
        dt = datetime.fromisoformat(d.replace("Z", "+00:00"))
    except ValueError:
        return d
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _cc_chart_decision(cached_fp, fp, bars):
    """What the Command Center chart iframe should do this render. A rebuild changes the
    iframe's srcDoc and reloads the chart (the blink), so only a real change gets one.

      "reuse"    nothing changed, or this tick returned no bars: keep what is on screen
      "push"     exactly one new bar on the same series (a routine 5-minute rollover): keep
                 the page, hand the new bar to the open chart
      "rebuild"  first chart for this symbol, or symbol / timeframe / hours changed, or a
                 jump of more than one bar

    The bar count may stay the same on a rollover: the series is a fixed window, so the new
    bar pushes the oldest one off. (Before, only count + 1 counted as a rollover, so every
    5-minute bar reloaded the chart once the window was full.)"""
    if cached_fp is None:
        return "rebuild"
    if cached_fp == fp:
        return "reuse"
    if len(cached_fp) == 5 and len(fp) == 5 and cached_fp[:3] == fp[:3]:
        if not bars:
            return "reuse"
        if (len(bars) >= 2 and _cc_norm_bar_date(bars[-2]["date"]) == cached_fp[4]
                and cached_fp[3] in (len(bars) - 1, len(bars))):
            return "push"
    return "rebuild"


def build_command_tab(live, candles, symbol, tf, quote_data=None, chart_hours="all"):
    if tf in ("1D", "1W", "1M"):
        chart_hours = "all"
    price    = live["price"]; decision = live["decision"]
    nodes    = live["confluence"]; kl = get_key_levels(price, count_guide=live.get("count_guide"))
    seq      = live["sequence"]; score = decision["score"]
    try:
        ts = datetime.fromisoformat(live["timestamp"].replace("Z","+00:00"))
        ts = ts.astimezone(MARKET_ET); live_age = ts.strftime("%I:%M:%S %p")
    except: live_age = "—"
    sc   = TEAL_DIM if score>=70 else (YELLOW_DIM if score>=45 else RED_DIM)
    size = "FULL" if score>=80 else ("HALF" if score>=65 else ("PROBE" if score>=45 else "NONE"))
    top  = nodes[0] if nodes else {"public_label":"—","score":0}

    # FIX (2026-07-29): the Options Matrix widget below only ever showed
    # synthetic price-percentage numbers, even though real Alpaca options
    # data is already wired up and working elsewhere in the app (the
    # Campaign Intelligence gamma overlay). Now fetches the same real
    # gamma-exposure-based call/put walls for the currently loaded symbol,
    # falling back to the synthetic model only if no real options data is
    # available for this symbol right now (e.g. options aren't listed, or
    # the chain snapshot came back empty).
    real_gamma = _cc_cached_background_fetch(
        f"cc-gamma:{symbol}",
        lambda: _get(f"/api/options/gamma-matrix/{symbol}", spot_price=price),
        ttl_seconds=15,
        placeholder={"status": "LOADING_IN_BACKGROUND", "has_real_data": False,
                     "top_call_walls": [], "top_put_walls": []},
    )
    has_real_options = bool(real_gamma.get("has_real_data"))
    real_call_walls = real_gamma.get("top_call_walls") or []
    real_put_walls  = real_gamma.get("top_put_walls") or []

    # First wiring of the new, parallel "pure Weis" engine (non-
    # repainting Renko brick generation -> wave grouping -> scoring)
    # into a live tab. Own daily-bar fetch inside the endpoint, not
    # tied to this chart's own (5-minute default) candles timeframe.
    # FIX (2026-08-12): user reported "PnF-Weis data not available"
    # with no further detail, while a direct fetch of the same
    # endpoint worked fine -- confirmed the same root cause already
    # fixed once tonight for the D3E.9 Lifecycle panel: _get()
    # silently swallows any failure (timeout, non-200 status, genuine
    # exception) into {}, so a transient issue produced empty data
    # with zero diagnostic information. Direct requests.get() calls
    # here distinguish the actual reason instead.
    def _fetch_weis_engine(path: str) -> dict:
        try:
            r = req.get(f"{BACKEND_HTTP}{path}", timeout=20)
            if r.ok:
                return r.json()
            return {"status": "BACKEND_ERROR", "error": f"Backend returned {r.status_code}: {r.text[:200]}"}
        except Exception as exc:
            return {"status": "FRONTEND_FETCH_ERROR", "error": f"Fetch failed: {str(exc)[:200]}"}

    renko_weis = _cc_cached_background_fetch(
        f"cc-renko:{symbol}",
        lambda: _fetch_weis_engine(f"/api/research/renko-weis/{symbol}"),
        ttl_seconds=15,
        is_good=_weis_engine_ok,
    )
    renko_weis_status = renko_weis.get("status", "UNKNOWN")

    pnf_weis = _cc_cached_background_fetch(
        f"cc-pnf:{symbol}",
        lambda: _fetch_weis_engine(f"/api/research/pnf-weis/{symbol}"),
        ttl_seconds=15,
        is_good=_weis_engine_ok,
    )
    pnf_weis_status = pnf_weis.get("status", "UNKNOWN")

    _REGIME_LABELS = {
        "DEEP_POSITIVE": "Deep positive gamma — strong pinning",
        "POSITIVE":      "Positive gamma — pinning likely",
        "NEUTRAL":       "Neutral gamma regime",
        "NEGATIVE":      "Negative gamma — moves can accelerate",
        "DEEP_NEGATIVE": "Deep negative gamma — high volatility risk",
    }

    # Live feed only: nothing here is estimated. A value the feed does not
    # supply stays None and is shown as "—" (and is not drawn on the chart).
    call_wall_level = real_call_walls[0].get("strike") if (has_real_options and real_call_walls) else None
    put_wall_level = real_put_walls[0].get("strike") if (has_real_options and real_put_walls) else None
    gamma_pivot_level = real_gamma.get("zero_gamma_level") if has_real_options else None
    # Chart levels follow the current price: call wall at/above it, put wall
    # at/below it, gamma flip from a price sweep (backend/gamma/spot_levels.py).
    _spot_lv = real_gamma.get("spot_levels") if has_real_options else None
    if isinstance(_spot_lv, dict):
        call_wall_level = _spot_lv.get("call_wall")
        put_wall_level = _spot_lv.get("put_wall")
        gamma_pivot_level = _spot_lv.get("gamma_flip")
    cp = pp = None
    if call_wall_level is not None and put_wall_level is not None:
        _cs = max(0.0, float(real_call_walls[0].get("call_wall_strength") or 0))
        _ps = max(0.0, float(real_put_walls[0].get("put_wall_strength") or 0))
        if (_cs + _ps) > 0:
            cp = round(_cs / (_cs + _ps) * 100)
            pp = 100 - cp
    _regime = (real_gamma.get("net_gamma_regime") or "") if has_real_options else ""
    gamma_flip_subtitle = _REGIME_LABELS.get(_regime, _regime.replace("_", " ").title()) if _regime else "Not available"
    fb = _regime or "NO LIVE OPTIONS DATA"
    if has_real_options and (call_wall_level is not None or put_wall_level is not None):
        options_note = f"Live options data — Alpaca chain snapshot, {real_gamma.get('contract_count', 0)} contracts."
    elif has_real_options:
        options_note = "Live options chain received, but it has no active gamma walls near the current price. Nothing is estimated."
    else:
        _reason = real_gamma.get("error") or real_gamma.get("status") or "unknown_reason"
        options_note = f"No live options data available ({_reason}). Nothing is estimated."
    # Straight from the live chain, never estimated: net gamma exposure and the
    # at-the-money implied volatility of the nearest monthly expiration.
    _net_gex = real_gamma.get("net_gamma_exposure") if has_real_options else None
    _net_gex_text = "—"
    if isinstance(_net_gex, (int, float)):
        _a = abs(_net_gex)
        _net_gex_text = ("-" if _net_gex < 0 else "") + (
            f"{_a/1e9:.2f}B" if _a >= 1e9 else f"{_a/1e6:.2f}M" if _a >= 1e6 else f"{_a/1e3:.1f}K" if _a >= 1e3 else f"{_a:.0f}")
    _tpi = real_gamma.get("touch_probability_inputs") if has_real_options else None
    _tpi = _tpi if isinstance(_tpi, dict) else {}
    _atm_iv = _tpi.get("atm_implied_volatility") if _tpi.get("available") else None
    _atm_iv_text = f"{_atm_iv*100:.1f}%" if isinstance(_atm_iv, (int, float)) else "—"
    _atm_iv_sub = (f"Expires {_tpi.get('expiration_date')} ({_tpi.get('days_to_expiration')} days)"
                   if _atm_iv_text != "—" else "Not available")
    as_  = "Expansion Alert" if score>=80 else ("Trap-Door Alert" if price<kl.trap else "Monitoring")
    aa   = as_ != "Monitoring"
    # REPLACED (later session): build_chart() (Plotly go.Figure, ~200
    # lines above) is no longer used here -- per explicit request, this
    # chart is now a literal duplicate of the Weis Radar chart (same
    # embedded HTML/JS tool, same vibration wave / SOS-SOW / Shortening
    # of Thrust / Ease of Movement / Meaning of the Close / Absorption /
    # Line 1-2 / Secondary Channels / S-R levels / Effort-Result / zoom),
    # reusing _build_weis_radar_chart_html() directly rather than
    # duplicating its ~25KB embedded template a second time in this file.
    # Command Center has no Wyckoff scan ("hits") data source, so that
    # list is empty here -- everything else in the tool works identically
    # regardless. Call Wall/Put Wall/Gamma Flip reuse this function's OWN
    # already-computed values (real Alpaca options chain when available,
    # synthetic fallback otherwise, per the has_real_options branch
    # above) rather than a second, separate fetch.
    #
    # CAVEAT left deliberately visible in code, not just chat: every
    # threshold in the new heuristics (SOS/SOW, Shortening of Thrust,
    # Ease of Movement, Meaning of the Close, Absorption) was tested and
    # calibrated exclusively against DAILY bars. Command Center can show
    # 1m/5m/15m/1H/1D/1W -- on intraday timeframes those thresholds are
    # UNTESTED and may behave very differently than on daily data.
    _cc_bars = [
        {"date": c.get("t","") or f"bar-{i}", "open": c["o"], "high": c["h"],
         "low": c["l"], "close": c["c"], "volume": c.get("v", 0)}
        for i, c in enumerate(candles or [])
    ]
    # FIX (later session): user-reported the whole screen "keeps
    # blinking" on Command Center. Root cause: i-alpaca fires on_tick
    # every 10 seconds, which updates s-live/s-candles, which re-fires
    # render_main() for the whole tab -- rebuilding command_chart_html
    # from scratch every single time, even though on_tick's own
    # docstring says most ticks only update the CURRENT candle's live
    # price in place, not append a genuinely new bar. Reassigning an
    # iframe's srcDoc to a new string forces a full reload of its
    # content (re-fetch Plotly.js, re-run all JS), so this was
    # reloading the chart every 10 seconds regardless of whether
    # anything meaningful had actually changed.
    #
    # FIX, SECOND ROUND (later session): user reported the blink
    # persisted regardless of timeframe (daily or 1-minute) even after
    # the fingerprint above and the price-postMessage channel were
    # added. Root cause: call_wall_level/put_wall_level/gamma_pivot_level
    # are recomputed against the live, ticking price on every request
    # (get_key_levels(price,...) in the synthetic-fallback path, and the
    # real gamma engine also takes spot_price as an input) -- so these
    # "wall" levels can drift slightly on every single tick regardless
    # of which path is active, meaning the fingerprint below saw a
    # "different" wall value roughly every 10 seconds regardless of
    # whether a real bar had closed, on every timeframe equally.
    #
    # UPDATED (later session): user reported the blink persisted even
    # after wall-level exclusion; Network tab evidence (plotly.min.js
    # loading fresh from about:srcdoc) confirmed the iframe genuinely
    # reloads whenever a real new bar closes -- expected by the
    # fingerprint's own design, but on a 1m/5m chart that's still every
    # 60-300 seconds, easily read as "constant" blinking by someone
    # watching continuously. The one remaining routine (non-user-
    # initiated) event still forcing a reload was exactly this: a new
    # bar arriving.
    #
    # Fixed by detecting the SPECIFIC case of exactly one bar appended
    # on top of the same prior series (same symbol/tf, count exactly
    # +1, and the second-to-last bar's date matches what was last
    # cached as the final bar) -- a routine live-tick rollover, not a
    # symbol/timeframe/lookback change. In that one case, the cached
    # HTML keeps serving (no reload) and the new bar rides the same
    # postMessage channel as price/wall updates instead, appended to
    # RAW_BARS client-side. Anything else (symbol change, timeframe
    # change, a lookback change producing a differently-sized series,
    # or a multi-bar jump if a tick was somehow missed) still falls
    # through to a genuine rebuild -- the safe default.
    _cc_fingerprint = (symbol, tf, chart_hours, len(_cc_bars), _cc_norm_bar_date(_cc_bars[-1]["date"]) if _cc_bars else None)
    _cached_entry = _CC_CHART_HTML_CACHE.get(symbol)
    _cc_new_bar_to_push = None
    _cc_plan = _cc_chart_decision(_cached_entry[0] if _cached_entry else None, _cc_fingerprint, _cc_bars)
    if _cc_plan == "reuse":
        command_chart_html = _cached_entry[1]
    elif _cc_plan == "push":
        # Exactly one new bar -- reuse the cached HTML as-is (no reload) and hand the
        # new bar to the hidden div below so it gets pushed into the loaded chart.
        command_chart_html = _cached_entry[1]
        _cc_new_bar_to_push = _cc_bars[-1]
        _CC_CHART_HTML_CACHE[symbol] = (_cc_fingerprint, command_chart_html)
        print(f"[CC_CHART_NEWBAR] {symbol} {tf} one new bar pushed without reload new={_cc_fingerprint}", flush=True)
    else:
        # Diagnostic: a rebuild changes the iframe's srcDoc, which reloads the chart
        # (the blink). Say why, in one line, so a blink can be matched to its cause.
        _old_fp = _cached_entry[0] if _cached_entry else None
        print(f"[CC_CHART_REBUILD] {symbol} {tf} "
              f"{'cold cache (no earlier chart for this symbol in this process)' if _old_fp is None else 'fingerprint changed'}"
              f" old={_old_fp} new={_cc_fingerprint}", flush=True)
        _cc_chart_data = {
            "symbol": symbol, "timeframe": tf, "session_hours": chart_hours,
            "bars": _cc_bars, "hits": [],
            "call_wall": call_wall_level, "put_wall": put_wall_level, "gamma_flip": gamma_pivot_level,
        }
        command_chart_html = _build_weis_radar_chart_html(_cc_chart_data, ma_period=20)
        _CC_CHART_HTML_CACHE[symbol] = (_cc_fingerprint, command_chart_html)
    # ADDED (later session): current wall values (and, on a routine
    # single-bar rollover, the new bar itself -- see above) as plain
    # data attributes on a hidden div, part of this SAME returned tree
    # so it refreshes every render -- read directly by
    # push_live_price_to_command_chart below via getElementById, no new
    # Dash Store/Output needed (render_main()'s Output signature is
    # shared across many other tabs; avoided touching it here).
    cc_wall_values_div = html.Div(id="cc-wall-values", style={"display":"none"}, **{
        "data-call-wall": "" if call_wall_level is None else f"{call_wall_level}",
        "data-put-wall": "" if put_wall_level is None else f"{put_wall_level}",
        "data-gamma-flip": "" if gamma_pivot_level is None else f"{gamma_pivot_level}",
        "data-new-bar": "" if _cc_new_bar_to_push is None else json.dumps(_cc_new_bar_to_push),
        "data-bar-volume": "" if not _cc_bars else str(_cc_bars[-1]["volume"]),
        "data-bar-time": "" if not _cc_bars else _cc_bars[-1]["date"],
    })
    ROW  = {"display":"flex","gap":"16px","marginBottom":"16px"}
    regime = _regime_from_live(live)

    # ── Price Ladder row helper ───────────────────────────────────────────────
    def level_row(label, level, color, is_live=False, arrow=""):
        bg  = "rgba(45,143,111,.15)" if is_live else "transparent"
        bdr = f"1px solid {BORDER_T}" if is_live else f"1px solid {BORDER}"
        return html.Div([
            html.Div([
                html.Span(arrow+" " if arrow else "",
                          style={"color":color,"fontWeight":"900","fontSize":"11px","marginRight":"2px"}),
                html.Span(label,
                          style={"fontSize":"11px","fontWeight":"700","color":WHITE,
                                 "textTransform":"uppercase","letterSpacing":".08em"}),
            ], style={"flex":"1"}),
            html.Span(f"${level:.2f}",
                      style={"fontSize":"16px","fontWeight":"900","color":WHITE,
                             "fontFamily":"DM Mono, monospace"}),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"center",
                   "padding":"9px 12px","borderRadius":"10px","marginBottom":"5px",
                   "background":bg,"border":bdr})

    # ADDED (later session): horizontal counterpart to level_row, used
    # now that the Price Ladder sits in its own band below the chart
    # instead of a vertical sidebar beside it -- label stacked above
    # value in a compact box, rather than label-left/value-right in a
    # full-width row, since these now sit side by side instead of
    # stacked.
    def level_box(label, level, color, is_live=False, arrow=""):
        bg  = "rgba(45,143,111,.15)" if is_live else "transparent"
        bdr = f"1px solid {BORDER_T}" if is_live else f"1px solid {BORDER}"
        return html.Div([
            html.Div([
                html.Span(arrow+" " if arrow else "",
                          style={"color":color,"fontWeight":"900","fontSize":"10px","marginRight":"2px"}),
                html.Span(label,
                          style={"fontSize":"10px","fontWeight":"700","color":WHITE,
                                 "textTransform":"uppercase","letterSpacing":".06em"}),
            ], style={"marginBottom":"4px","whiteSpace":"nowrap"}),
            html.Span(f"${level:.2f}",
                      style={"fontSize":"15px","fontWeight":"900","color":WHITE,
                             "fontFamily":"DM Mono, monospace"}),
        ], style={"display":"flex","flexDirection":"column","alignItems":"flex-start",
                   "padding":"9px 14px","borderRadius":"10px",
                   "background":bg,"border":bdr,"minWidth":"96px"})

    def distance_box(label, value_text, color):
        return html.Div([
            html.Span(label, style={"fontSize":"10px","fontWeight":"700","color":WHITE,
                       "textTransform":"uppercase","letterSpacing":".06em","display":"block","marginBottom":"4px"}),
            html.Span(value_text, style={"fontSize":"15px","fontWeight":"900","color":color,
                       "fontFamily":"DM Mono, monospace"}),
        ], style={"display":"flex","flexDirection":"column","alignItems":"flex-start",
                   "padding":"9px 14px","borderRadius":"10px","background":"rgba(0,0,0,.2)",
                   "border":f"1px solid {BORDER}","minWidth":"96px"})

    # ── Price Ladder -- MOVED (later session) from a fixed-width left
    # sidebar into its own horizontal band below the chart, per explicit
    # request, so the chart itself can use the full width instead of
    # sharing it with a 230px column. flexWrap lets it reflow onto a
    # second line on narrower viewports rather than overflowing. ──────────
    price_ladder = card([
        slabel("Price Ladder"),
        html.Div([
            level_box("Breakout",  kl.breakout,   TEAL_DIM,  arrow="▲"),
            level_box("Liquidity", kl.prior_high, TEAL_DIM,  arrow="▲"),
            level_box("Expansion", kl.expansion,  TEAL_DIM,  arrow="▲"),
            level_box("Live Price",price,          BLUE_DIM,  is_live=True),
            level_box("Trigger",   kl.trigger,    YELLOW_DIM,arrow="▼"),
            level_box("Trap Door", kl.trap,       RED_DIM,   arrow="▼"),
            level_box("Fail Gate", kl.fail,       RED_DIM,   arrow="▼"),
            html.Div(style={"width":"1px","alignSelf":"stretch","background":BORDER,"margin":"0 4px"}),
            distance_box("↑ Breakout", f"+{((kl.breakout-price)/price*100):.2f}%", TEAL_DIM),
            distance_box("↓ Fail Gate", f"-{((price-kl.fail)/price*100):.2f}%", RED_DIM),
            distance_box("R/R Ratio",
                         f"{((kl.breakout-price)/(price-kl.fail)):.1f}x" if price>kl.fail else "—",
                         YELLOW_DIM),
        ], style={"display":"flex","flexWrap":"wrap","gap":"10px","alignItems":"stretch"}),
    ])

    # ── CENTER: Chart — fills the card tile completely ────────────────────────
    chart_panel = card([
        # Header row
        html.Div([
            html.Div([
                html.Span(f"{symbol}  ·  Smart Chart",
                          style={"fontSize":"13px","fontWeight":"800","color":WHITE}),
                html.Span(f"  {live_age}  ·  {tf}  ·  {regime.replace('_',' ').title()}",
                          style={"fontSize":"10px","color":WHITE}),
            ]),
            html.Span(f"${price:.2f}" if seq else "—", id="cc-chart-last-price",
                      style={"fontSize":"14px","fontWeight":"900","color":WHITE,
                             "fontFamily":"DM Mono, monospace"}),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"center",
                   "marginBottom":"6px"}),

        # Chart — fills remaining space
        # REPLACED (later session): dcc.Graph(figure=fig) -> html.Iframe
        # rendering the same embedded HTML/JS tool used by Weis Radar.
        # The iframe sizes itself to the remaining viewport height;
        # the study controls inside are collapsed until requested.
        #
        # id ADDED (later session): needed so the new
        # push_live_price_to_command_chart clientside_callback below can
        # find this specific iframe and postMessage a live price update
        # into it -- fixing the chart appearing to "blink" on every
        # 10-second tick without going back to a frozen, non-live chart.
        html.Div(
            html.Iframe(id="cc-weis-chart", src=_cc_chart_url(command_chart_html), allow="fullscreen",
                        style={"width":"100%","height":"max(260px, calc(100dvh - 355px))","border":"none"}),
            style={"margin":"0 -20px -8px -20px","overflow":"visible"},
        ),

        # Footer — aligned with Distance box at bottom of price ladder
        html.Div([
            html.Span(f"Vol {(candles[-1]['v'] if candles else live['volume']):,}" if seq else "Vol —",
                      style={"fontSize":"13px","color":WHITE,"fontWeight":"700",
                             "fontFamily":"DM Mono, monospace"}),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"center",
                   "padding":"8px 0 0 0","borderTop":f"1px solid {BORDER}","marginTop":"4px"}),

    ], sx={"flex":"1","minWidth":"0","padding":"16px 20px 12px 20px",
            "overflow":"hidden","display":"flex","flexDirection":"column"})

    # ── Row 1 -- chart now full-width; price_ladder moved to row1b below ──────
    row1 = html.Div([chart_panel],
                    style={"display":"flex","gap":"16px","marginBottom":"16px",
                           "alignItems":"stretch"})

    # ── Row 1b: Price Ladder, horizontal band underneath the chart ────────────
    row1b = html.Div([price_ladder], style={"marginBottom":"16px"})

    # ADDED (2026-09-14): live quote box (bid/ask/sizes/last/volume),
    # per explicit request for TradeStation-like display. This is a
    # Keep the last quote state across routine main-content redraws;
    # the dedicated 1s callback still updates only this small box.
    quote_box_row = html.Div(
        render_quote_box(quote_data),
        id="quote-box-display",
        style={"marginBottom": "12px"},
    )

    # ── Row 2: Decision Engine + Trade Card + Probability Ladder (ONE card) ──
    row2 = card([
        html.Div([

            # Column A — Direction & Confidence Panel
            html.Div([
                build_direction_panel(decision, score, symbol=symbol, price=price, regime=regime,
                                       rel_volume=live.get("rel_volume"),
                                       weis_state=live.get("weis_state")),
            ], style={"flex":"1.2","minWidth":"160px",
                       "borderRight":f"1px solid {BORDER}","paddingRight":"16px"}),

            # Column C — Probability Ladder
            # FIX (2026-08-12): the four percentages here were a
            # heuristic (fixed base score + ad-hoc bonuses) dressed up
            # as probabilities. Now computed as real, market-derived
            # touch probabilities from the actual options chain's
            # implied volatility (shared.engine.touch_probability),
            # using the nearest monthly expiration's ATM IV -- falls
            # back to the old heuristic, honestly labeled as such,
            # only if the real inputs genuinely aren't available.
            html.Div([
                slabel("Probability Ladder"),
                html.Div(style={"height":"6px"}),
                *_render_probability_ladder_rows(real_gamma, price, kl, nodes, score),
                # MOVED (2026-09-13): per explicit request, relocated here
                # from the Direction Intelligence panel (Column A) to sit
                # directly under this column's existing thermometer-style
                # rows, rather than a separate panel. Same pbar() gradient
                # style, same already-live data (behavioral_score/
                # options_bias) -- purely a placement change, no new logic.
                html.Div(style={"height":"10px"}),
                html.Div(
                    pbar("Behavioral Conviction", round(live.get("behavioral_score", {}).get("composite", 50)))
                ) if live.get("behavioral_score") else None,
                html.Div([
                    pbar(
                        "Dealer Hedging",
                        round(
                            50 + (live.get("options_bias", {}).get("confidence", 0) / 2) if live.get("options_bias", {}).get("net_bias") == "BULLISH" else
                            50 - (live.get("options_bias", {}).get("confidence", 0) / 2) if live.get("options_bias", {}).get("net_bias") == "BEARISH" else
                            50
                        ),
                        color=BLUE_DIM,
                    ),
                    html.Div([
                        html.Span("← Amplifying", style={"fontSize": "9px", "color": MUTED}),
                        html.Span("Dampening →", style={"fontSize": "9px", "color": MUTED}),
                    ], style={"display": "flex", "justifyContent": "space-between", "marginTop": "2px"}),
                ], style={"marginTop": "10px"}) if live.get("options_bias") else None,
            ], style={"flex":"1.5","minWidth":"180px","paddingLeft":"16px"}),

        ], style={"display":"flex","gap":"0","alignItems":"flex-start","flexWrap":"wrap"}),
    ], sx={"marginBottom":"16px"})

    # ── Row 3: Options Matrix ─────────────────────────────────────────────────
    row3 = card([
        html.Div([
            html.Div([
                html.H2("Dynamic Options Matrix + Flow Map",
                        style={"fontSize":"15px","fontWeight":"800","color":WHITE,"margin":"0 0 4px"}),
                html.P(
                    "Live gamma-exposure data from your Alpaca options chain." if has_real_options
                    else "Live options feed only. No data is estimated.",
                    style={"fontSize":"12px","color":WHITE})]),
            badge(fb,"blue"),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"flex-start",
                   "flexWrap":"wrap","gap":"10px","marginBottom":"14px"}),
        html.Div([
            zcard("Call Wall",   "—" if call_wall_level is None else f"${round(call_wall_level):.0f}",
                  "Not available" if cp is None else f"{cp}% call-side pressure", TEAL_DIM),
            zcard("Put Wall",    "—" if put_wall_level is None else f"${round(put_wall_level):.0f}",
                  "Not available" if pp is None else f"{pp}% put-side pressure", RED_DIM),
            zcard("Gamma Flip Point", "—" if gamma_pivot_level is None else f"${round(gamma_pivot_level):.0f}",
                  gamma_flip_subtitle, YELLOW_DIM),
            zcard("Net Gamma Exposure", _net_gex_text, "Sum across the live chain" if _net_gex_text != "—" else "Not available", BLUE_DIM),
            zcard("ATM Implied Vol", _atm_iv_text, _atm_iv_sub, TEAL_DIM),
        ], style={"display":"grid","gridTemplateColumns":"repeat(auto-fit,minmax(150px,1fr))","gap":"12px","marginBottom":"12px"}),
        note_box(options_note, "blue"),
    ], sx={"marginBottom":"16px"})

    # ── Row 4: Time Engine + Alerts + Footer ──────────────────────────────────
    # Clock with white text
    now = datetime.now(MARKET_ET)
    minutes = now.hour*60+now.minute; in_sess = 570<=minutes<=960
    phase = ("Outside RTH" if not in_sess else "Opening Drive" if minutes<630
             else "Midday Auction" if minutes<840 else "Closing Auction")
    phase_color = TEAL_DIM if in_sess else MUTED

    row4 = html.Div([
        card([
            html.H2("️ Time Engine",
                    style={"fontSize":"14px","fontWeight":"800","color":WHITE,"margin":"0 0 12px"}),
            html.Div(now.strftime("%I:%M:%S %p")+" ET",
                     style={"fontSize":"22px","fontWeight":"900","color":WHITE,
                            "fontFamily":"DM Mono, monospace","marginBottom":"8px"}),
            html.Div(phase,
                     style={"fontSize":"13px","fontWeight":"800","color":phase_color,"marginBottom":"8px"}),
            note_box("Future: economic releases, auction windows, proprietary cycle layers."),
        ], sx={"flex":"1"}),

        card([
            html.Div([
                html.H2("Visual + Audio Alerts",
                        style={"fontSize":"14px","fontWeight":"800","color":WHITE,"margin":"0"}),
                html.Button("ON", id="btn-alerts-toggle", n_clicks=0,
                    style={"background":TEAL_GLOW,"border":f"1px solid {BORDER_T}","color":TEAL_DIM,
                           "borderRadius":"20px","padding":"4px 12px","fontSize":"11px",
                           "fontWeight":"800","cursor":"pointer"}),
            ], style={"display":"flex","justifyContent":"space-between","alignItems":"center","marginBottom":"12px"}),
            html.Div(as_, style={
                "borderRadius":"12px","padding":"12px","textAlign":"center","fontWeight":"900",
                "fontSize":"12px","letterSpacing":".06em","textTransform":"uppercase",
                **({"border":f"1px solid {BORDER_T}","background":TEAL_GLOW,"color":TEAL_DIM} if aa
                   else {"border":"1px solid rgba(245,158,11,.25)","background":"rgba(245,158,11,.08)","color":YELLOW_DIM}),
            }),
            html.Div([
                html.Span(f"Score: {score}",
                          style={"fontSize":"11px","color":WHITE,"marginTop":"8px","display":"block","fontWeight":"700"}),
                html.Span(
                    "Trap Door" if score<35 else
                    ("Score Tier A — Audio Active" if score>=80 else
                     "Score Tier B — Audio Active" if score>=55 else "Monitoring"),
                    style={"fontSize":"11px","fontWeight":"700","marginTop":"3px","display":"block",
                           "color":RED_DIM if score<35 else (TEAL_DIM if score>=55 else MUTED)}),
            ]),
        ], sx={"flex":"1"}),

    ], style={**ROW,"alignItems":"start","marginBottom":"16px"})

    # First live display of the new, parallel "pure Weis" engine
    # (non-repainting Renko structure -> waves -> scoring), built and
    # verified earlier tonight. Genuinely separate from the existing
    # Weis-Gamma panel above (different engine, different methodology).
    if renko_weis_status == "OK":
        rw_score = renko_weis.get("weis_score", 0)
        rw_verdict = renko_weis.get("verdict", "NO_WEIS_SIGNAL")
        rw_score_b = renko_weis.get("weis_score_bearish", 0)
        rw_verdict_b = renko_weis.get("verdict_bearish", "NO_WEIS_SIGNAL")
        rw_waves = renko_weis.get("wave_count", 0)
        cw = renko_weis.get("current_wave") or {}

        if cw.get("available"):
            evr = cw.get("effort_vs_result", "INSUFFICIENT_HISTORY")
            evr_color = TEAL_DIM if evr == "BUILDING" else (RED_DIM if evr == "EXHAUSTING" else MUTED)
            evr_label = {"BUILDING": "Building", "EXHAUSTING": "Exhausting",
                         "UNCHANGED": "Unchanged", "INSUFFICIENT_HISTORY": "Not enough data yet"}.get(evr, evr)

            mc = cw.get("market_condition", "INSUFFICIENT_HISTORY")
            mc_color = RED_DIM if mc == "ABSORPTION" else (TEAL_DIM if mc == "EASE_OF_MOVEMENT" else MUTED)
            mc_label = {"ABSORPTION": "Absorption", "EASE_OF_MOVEMENT": "Ease of Movement",
                        "SYMMETRICAL": "Symmetrical", "INSUFFICIENT_HISTORY": "Not enough data yet"}.get(mc, mc)

            current_wave_block = html.Div([
                html.Div([
                    html.Span(f"Current swing: ", style={"fontSize":"12px","color":MUTED,"fontWeight":"700"}),
                    html.Span(cw.get("direction", "—"), style={
                        "fontSize":"12px","fontWeight":"900",
                        "color": TEAL_DIM if cw.get("direction") == "UP" else RED_DIM,
                    }),
                    html.Span(f"  ·  Effort vs. Result: ", style={"fontSize":"12px","color":MUTED,"fontWeight":"700"}),
                    html.Span(evr_label, style={"fontSize":"12px","fontWeight":"900","color":evr_color}),
                    html.Span(f"  ·  Structural Pace: ", style={"fontSize":"12px","color":MUTED,"fontWeight":"700"}),
                    html.Span(mc_label, style={"fontSize":"12px","fontWeight":"900","color":mc_color}),
                ], style={"marginBottom":"6px"}),
                html.Div(cw.get("reading", ""), style={"fontSize":"12px","color":WHITE,"lineHeight":"1.5","marginBottom":"4px"}),
                html.Div(cw.get("pace_reading", ""), style={"fontSize":"12px","color":WHITE,"lineHeight":"1.5","marginBottom":"4px" if (cw.get("climax") or {}).get("detected") else "10px"}),
                html.Div(f"⚡ {(cw.get('climax') or {}).get('reading', '')}", style={
                    "fontSize":"12px","color":YELLOW_DIM,"fontWeight":"800","lineHeight":"1.5","marginBottom":"10px",
                }) if (cw.get("climax") or {}).get("detected") else None,
            ])
        else:
            current_wave_block = html.Div(cw.get("reason", "No wave data available yet."),
                                            style={"fontSize":"12px","color":MUTED,"marginBottom":"10px"})

        rw_body = html.Div([
            current_wave_block,
            html.Div([
                html.Span("Confirmed setup (Long): ", style={"fontSize":"11px","color":MUTED,"fontWeight":"700"}),
                html.Span(f"{rw_score:.0f} — {rw_verdict.replace('_',' ').title()}",
                          style={"fontSize":"11px","color":TEAL_DIM if rw_score>=60 else MUTED,"fontWeight":"800"}),
            ], style={"marginBottom":"3px"}),
            html.Div([
                html.Span("Confirmed setup (Short): ", style={"fontSize":"11px","color":MUTED,"fontWeight":"700"}),
                html.Span(f"{rw_score_b:.0f} — {rw_verdict_b.replace('_',' ').title()}",
                          style={"fontSize":"11px","color":RED_DIM if rw_score_b>=60 else MUTED,"fontWeight":"800"}),
            ], style={"marginBottom":"3px"}),
            html.Div(f"{rw_waves} Renko waves detected (non-repainting, daily bars)",
                      style={"fontSize":"11px","color":MUTED}),
        ])
    elif renko_weis_status == "INSUFFICIENT_HISTORY":
        rw_body = html.Div(
            f"Not enough daily history yet ({renko_weis.get('bars_available', 0)} bars available, 20+ needed).",
            style={"fontSize":"12px","color":MUTED})
    elif renko_weis_status == "LOADING_IN_BACKGROUND":
        rw_body = html.Div("Loading Renko-Weis…", style={"fontSize":"12px","color":MUTED})
    else:
        rw_body = html.Div(
            renko_weis.get("error") or "Renko-Weis data not available for this symbol right now.",
            style={"fontSize":"12px","color":MUTED})

    row5 = html.Div([
        html.Div("Renko-Weis Wave (Non-Repainting)", style={
            "fontSize":"13px","fontWeight":"900","color":WHITE,"marginBottom":"8px",
        }),
        rw_body,
    ], style={
        "border": f"1px solid {BORDER}", "borderRadius": "14px", "padding": "14px",
        "marginBottom": "16px", "background": "rgba(8,24,39,.40)",
    })

    # PnF counterpart to row5 above, mirroring its structure exactly.
    if pnf_weis_status == "OK":
        pw_score = pnf_weis.get("weis_score", 0)
        pw_verdict = pnf_weis.get("verdict", "NO_WEIS_SIGNAL")
        pw_score_b = pnf_weis.get("weis_score_bearish", 0)
        pw_verdict_b = pnf_weis.get("verdict_bearish", "NO_WEIS_SIGNAL")
        pw_columns = pnf_weis.get("column_count", 0)
        cc = pnf_weis.get("current_column") or {}

        if cc.get("available"):
            evr2 = cc.get("effort_vs_result", "INSUFFICIENT_HISTORY")
            evr2_color = TEAL_DIM if evr2 == "BUILDING" else (RED_DIM if evr2 == "EXHAUSTING" else MUTED)
            evr2_label = {"BUILDING": "Building", "EXHAUSTING": "Exhausting",
                          "UNCHANGED": "Unchanged", "INSUFFICIENT_HISTORY": "Not enough data yet"}.get(evr2, evr2)

            mc2 = cc.get("market_condition", "INSUFFICIENT_HISTORY")
            mc2_color = RED_DIM if mc2 == "ABSORPTION" else (TEAL_DIM if mc2 == "EASE_OF_MOVEMENT" else MUTED)
            mc2_label = {"ABSORPTION": "Absorption", "EASE_OF_MOVEMENT": "Ease of Movement",
                         "SYMMETRICAL": "Symmetrical", "INSUFFICIENT_HISTORY": "Not enough data yet"}.get(mc2, mc2)

            current_column_block = html.Div([
                html.Div([
                    html.Span(f"Current column: ", style={"fontSize":"12px","color":MUTED,"fontWeight":"700"}),
                    html.Span(cc.get("direction", "—"), style={
                        "fontSize":"12px","fontWeight":"900",
                        "color": TEAL_DIM if cc.get("direction") == "UP" else RED_DIM,
                    }),
                    html.Span(f"  ·  Effort vs. Result: ", style={"fontSize":"12px","color":MUTED,"fontWeight":"700"}),
                    html.Span(evr2_label, style={"fontSize":"12px","fontWeight":"900","color":evr2_color}),
                    html.Span(f"  ·  Structural Pace: ", style={"fontSize":"12px","color":MUTED,"fontWeight":"700"}),
                    html.Span(mc2_label, style={"fontSize":"12px","fontWeight":"900","color":mc2_color}),
                ], style={"marginBottom":"6px"}),
                html.Div(cc.get("reading", ""), style={"fontSize":"12px","color":WHITE,"lineHeight":"1.5","marginBottom":"4px"}),
                html.Div(cc.get("pace_reading", ""), style={"fontSize":"12px","color":WHITE,"lineHeight":"1.5","marginBottom":"4px" if (cc.get("climax") or {}).get("detected") else "10px"}),
                html.Div(f"⚡ {(cc.get('climax') or {}).get('reading', '')}", style={
                    "fontSize":"12px","color":YELLOW_DIM,"fontWeight":"800","lineHeight":"1.5","marginBottom":"10px",
                }) if (cc.get("climax") or {}).get("detected") else None,
            ])
        else:
            current_column_block = html.Div(cc.get("reason", "No column data available yet."),
                                              style={"fontSize":"12px","color":MUTED,"marginBottom":"10px"})

        pw_body = html.Div([
            current_column_block,
            html.Div([
                html.Span("Confirmed setup (Long): ", style={"fontSize":"11px","color":MUTED,"fontWeight":"700"}),
                html.Span(f"{pw_score:.0f} — {pw_verdict.replace('_',' ').title()}",
                          style={"fontSize":"11px","color":TEAL_DIM if pw_score>=60 else MUTED,"fontWeight":"800"}),
            ], style={"marginBottom":"3px"}),
            html.Div([
                html.Span("Confirmed setup (Short): ", style={"fontSize":"11px","color":MUTED,"fontWeight":"700"}),
                html.Span(f"{pw_score_b:.0f} — {pw_verdict_b.replace('_',' ').title()}",
                          style={"fontSize":"11px","color":RED_DIM if pw_score_b>=60 else MUTED,"fontWeight":"800"}),
            ], style={"marginBottom":"3px"}),
            html.Div(f"{pw_columns} PnF columns detected (non-repainting, daily bars)",
                      style={"fontSize":"11px","color":MUTED}),
        ])
    elif pnf_weis_status == "INSUFFICIENT_HISTORY":
        pw_body = html.Div(
            f"Not enough daily history yet ({pnf_weis.get('bars_available', 0)} bars available, 20+ needed).",
            style={"fontSize":"12px","color":MUTED})
    elif pnf_weis_status == "LOADING_IN_BACKGROUND":
        pw_body = html.Div("Loading PnF-Weis…", style={"fontSize":"12px","color":MUTED})
    else:
        pw_body = html.Div(
            pnf_weis.get("error") or "PnF-Weis data not available for this symbol right now.",
            style={"fontSize":"12px","color":MUTED})

    row6 = html.Div([
        html.Div("PnF-Weis Column (Non-Repainting)", style={
            "fontSize":"13px","fontWeight":"900","color":WHITE,"marginBottom":"8px",
        }),
        pw_body,
    ], style={
        "border": f"1px solid {BORDER}", "borderRadius": "14px", "padding": "14px",
        "marginBottom": "16px", "background": "rgba(8,24,39,.40)",
    })

    return html.Div([cc_wall_values_div, _rfa25h_command_center_freshness_title(), quote_box_row, row1, row1b, row2, row3, row4, row5, row6],
                    style={"display":"flex","flexDirection":"column"})


_HEATMAP_CACHE_SECONDS = 30
_heatmap_figures = {}
_heatmap_fetching = set()
_heatmap_lock = threading.Lock()


def _heatmap_loading_figure():
    fig = go.Figure()
    fig.add_annotation(text="Loading current heat map data…", showarrow=False,
                       font=dict(color=WHITE, size=16))
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", height=600)
    return fig


def _heatmap_ready_or_loading(timeframe):
    """Return a recent figure immediately; load missing data off the tab request."""
    with _heatmap_lock:
        cached = _heatmap_figures.get(timeframe)
        if cached and time.monotonic() - cached[0] < _HEATMAP_CACHE_SECONDS:
            return cached[1], False
        if timeframe not in _heatmap_fetching:
            _heatmap_fetching.add(timeframe)

            def fetch():
                try:
                    figure = _build_heatmap_treemap(timeframe)
                    with _heatmap_lock:
                        _heatmap_figures[timeframe] = (time.monotonic(), figure)
                except Exception as exc:
                    print(f"[HEATMAP_FETCH_FAIL] {timeframe}: {exc}", flush=True)
                    figure = go.Figure()
                    figure.add_annotation(text="Heat map unavailable. Reopen this tab to retry.",
                                          showarrow=False, font=dict(color=WHITE, size=15))
                    with _heatmap_lock:
                        _heatmap_figures[timeframe] = (time.monotonic(), figure)
                finally:
                    with _heatmap_lock:
                        _heatmap_fetching.discard(timeframe)

            threading.Thread(target=fetch, daemon=True,
                             name=f"heatmap-{timeframe}").start()
    return _heatmap_loading_figure(), True


def _build_heatmap_treemap(timeframe: str = "daily"):
    """
    Builds the Plotly treemap figure for the Sector/Industry Heat Map --
    sector -> industry -> symbol hierarchy, sized by volume, colored by
    real % change at the requested time frame. Similar in concept to
    Barchart's Industry Heat Map (barchart.com/stocks/sectors/industry-heat-map),
    adapted with an hourly option given this app already tracks intraday
    data, on top of Barchart's own daily/weekly/monthly-style granularity.
    """
    try:
        r = req.get(f"{BACKEND_HTTP}/api/heatmap/data", params={"timeframe": timeframe}, timeout=90)
        if r.ok:
            payload = r.json()
            request_error = ""
        else:
            payload = {}
            request_error = f"HTTP {r.status_code}: {r.text[:200]}"
    except Exception as exc:
        payload = {}
        request_error = f"request failed: {exc}"

    symbols = payload.get("symbols") or []
    if not symbols:
        detail = request_error or payload.get("reason") or "no details available"
        fig = go.Figure()
        fig.add_annotation(
            text=f"Heat map data unavailable for this time frame.<br><span style='font-size:12px'>{detail}</span>",
            showarrow=False, font=dict(color=WHITE, size=16), align="center",
        )
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=600)
        return fig

    ids, labels, parents, values, colors, hovertext = [], [], [], [], [], []
    sectors_seen = set()
    industries_seen = set()

    for s in symbols:
        sector = s.get("sector") or "Unknown"
        industry = s.get("industry") or "Unknown"
        ticker = s.get("ticker")
        change = s.get("change_pct") or 0
        volume = max(s.get("volume") or 0, 1)

        sector_id = f"sector::{sector}"
        industry_id = f"industry::{sector}::{industry}"
        symbol_id = f"symbol::{sector}::{industry}::{ticker}"

        if sector_id not in sectors_seen:
            ids.append(sector_id); labels.append(sector); parents.append(""); values.append(0); colors.append(0)
            hovertext.append(sector)
            sectors_seen.add(sector_id)

        if industry_id not in industries_seen:
            ids.append(industry_id); labels.append(industry); parents.append(sector_id); values.append(0); colors.append(0)
            hovertext.append(f"{industry} ({sector})")
            industries_seen.add(industry_id)

        ids.append(symbol_id)
        labels.append(ticker)
        parents.append(industry_id)
        values.append(volume)
        colors.append(change)
        hovertext.append(f"{ticker} — {change:+.2f}%<br>{industry}")

    fig = go.Figure(go.Treemap(
        ids=ids,
        labels=labels,
        parents=parents,
        values=values,
        marker=dict(
            colors=colors,
            colorscale=[[0, RED_DIM], [0.5, "#1e2a3d"], [1, TEAL_DIM]],
            cmid=0,
            line=dict(width=1, color=NAVY),
        ),
        text=hovertext,
        hoverinfo="text",
        textfont=dict(color=WHITE, size=13),
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=4, r=4, t=4, b=4),
        height=650,
    )
    return fig


def build_heatmap_tab(timeframe: str = "daily"):
    """
    Sector/Industry Heat Map tab -- groups the tracked Russell 1000
    universe by real sector and industry classification (sourced
    directly from iShares' own official fund holdings export), colored
    by real price performance, with a selectable time frame. Similar in
    concept to Barchart's Industry Heat Map, adapted for this app's own
    universe and with an hourly option on top of the daily/weekly/
    monthly granularity Barchart itself offers.
    """
    timeframes = [("hourly", "Hourly"), ("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")]

    def _tf_button(key, label):
        active = key == timeframe
        return html.Button(
            label,
            id=f"heatmap-tf-{key}",
            n_clicks=0,
            style={
                "background": TEAL_GLOW if active else "transparent",
                "border": f"1px solid {TEAL if active else BORDER}",
                "borderRadius": "10px",
                "color": TEAL_DIM if active else "rgba(255,255,255,.7)",
                "cursor": "pointer",
                "fontSize": "13px",
                "fontWeight": "800",
                "padding": "8px 16px",
                "marginRight": "8px",
            },
        )

    figure, loading = _heatmap_ready_or_loading(timeframe)
    return card([
        html.Div([
            html.Div([
                html.H2("Sector / Industry Heat Map", style={"fontSize": "18px", "fontWeight": "900", "color": WHITE, "margin": "0 0 4px"}),
                html.P("Real Russell 1000 sector and industry groupings, colored by price performance. Box size reflects trading volume.",
                       style={"fontSize": "13px", "color": WHITE, "margin": "0"}),
            ]),
            html.Div([_tf_button(k, l) for k, l in timeframes], id="heatmap-tf-row"),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "marginBottom": "16px"}),
        dcc.Loading(
            dcc.Graph(id="heatmap-treemap", figure=figure,
                      config={"displayModeBar": False},
                      style={"height": "650px", "width": "100%"}),
            type="dot",
        ),
        dcc.Store(id="heatmap-selected-tf", data=timeframe),
        dcc.Interval(id="heatmap-poll", interval=1000, disabled=not loading),
    ])


def build_reports_tab(selected_date=None, session=None):
    """
    Reports tab -- lets subscribers browse and read the daily
    subscriber intelligence report (backend/reports_engine.py), one
    per calendar date, generated once daily by a Render cron job.

    selected_date: the date the user currently has selected, if any.
    This callback gets re-invoked on every ~20s live-price tick (needed
    for the Command Center tab), so without this, the date picker would
    silently reset to the most recent date on every rebuild, out from
    under a user actively reading an older report.
    """
    list_error = None
    list_warning = None
    try:
        r = req.get(f"{BACKEND_HTTP}/api/reports/list", timeout=15)
        payload = r.json() if r.ok else {}
        dates = (payload.get("dates") or []) if payload.get("ok") else []
        list_warning = payload.get("warning")
        if not r.ok or not payload.get("ok"):
            list_error = "Report storage is unavailable. Report history cannot be checked right now."
    except Exception:
        dates = []
        list_error = "Could not load the report list. Please try again shortly."

    _generate_control = html.Div([
        html.Label("Generate report for date:", style={"fontSize": "12px", "color": WHITE, "marginRight": "8px"}),
        dcc.Input(id="reports-generate-date", type="text", placeholder="YYYY-MM-DD",
                  style={"width": "130px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                         "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                         "marginRight": "8px"}),
        html.Button("Generate Report", id="reports-generate-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer"}),
        dcc.Loading(
            html.Div(id="reports-generate-message", style={"fontSize": "12px", "color": TEAL_DIM, "marginTop": "8px"}),
            type="dot", color=TEAL,
        ),
        # FIX (2026-08-20): the generation itself now runs in a backend
        # background thread (see generate_report_now()'s own fix note) --
        # these two components are what let the frontend poll for the
        # real result instead of holding one long HTTP request open and
        # freezing/timing out. Interval starts disabled; the button-click
        # callback enables it, the polling callback disables it again once
        # the job reaches "done" or "error". Store just remembers which
        # date is currently being polled, since Interval itself carries no
        # payload of its own.
        dcc.Interval(id="reports-generate-poll", interval=4000, disabled=True, n_intervals=0),
        dcc.Store(id="reports-generate-job-date", data=None),
    ], style={"marginTop": "16px", "padding": "16px", "border": f"1px solid {BORDER}", "borderRadius": "12px"}) if is_admin(session) else None

    if not dates:
        return card([
            html.H2("Reports", style={"fontSize": "18px", "fontWeight": "900", "color": WHITE, "marginBottom": "8px"}),
            html.P(list_error or "No stored reports were found. Check the report archive if older reports are missing.",
                   style={"fontSize": "13px", "color": "rgba(255,255,255,.6)"}),
            _generate_control,
            # FIX (2026-08-20): handle_generate_report()'s callback
            # declares Output("reports-date-picker","options"/"value"),
            # but this empty-state branch previously never rendered that
            # dropdown at all (it only existed in the non-empty branch
            # below) -- confirmed via a real Dash ReferenceError
            # ("A nonexistent object was used in an Output... id is
            # reports-date-picker") when a user with zero existing
            # reports clicked Generate Report. Dash can't resolve a
            # missing Output target, so the callback failed instantly,
            # client-side, before ever sending the request -- the
            # button appeared to "freeze" but was actually failing
            # silently in under a second, well before the real 180s
            # backend timeout ever had a chance to matter. This was a
            # genuine chicken-and-egg bug: generating your first report
            # was broken specifically because no report existed yet.
            # display:none since there's nothing meaningful to show
            # here -- this exists purely so the Output id resolves.
            dcc.Dropdown(id="reports-date-picker", options=[], value=None,
                         clearable=False, style={"display": "none"}),
            html.Iframe(id="reports-iframe", srcDoc="", style={"display": "none"}),
            html.A(id="reports-download-btn", href="", download="", style={"display": "none"}),
            html.Button(id="reports-print-btn", style={"display": "none"}, disabled=True),
            html.Div(id="reports-print-status", style={"display": "none"}),
        ])

    most_recent = selected_date if selected_date in dates else dates[0]
    try:
        r = req.get(f"{BACKEND_HTTP}/api/reports/{most_recent}", timeout=20)
        payload = r.json() if r.ok else {}
        html_doc = payload.get("html") if payload.get("ok") else None
    except Exception:
        html_doc = None

    return card([
        html.P(list_warning, style={"color": YELLOW_DIM, "fontSize": "12px"}) if list_warning else None,
        html.Div([
            html.Div([
                html.H2("Reports", style={"fontSize": "18px", "fontWeight": "900", "color": WHITE, "margin": "0 0 4px"}),
                html.P("Daily Renko-Weis review of the active stock universe.",
                       style={"fontSize": "13px", "color": WHITE, "margin": "0"}),
            ]),
            html.Div([
                dcc.Dropdown(
                    id="reports-date-picker",
                    options=[{"label": d, "value": d} for d in dates],
                    value=most_recent,
                    clearable=False,
                    style={"width": "220px", "color": "#111"},
                ),
                html.A(
                    "⬇ Download PDF",
                    id="reports-download-btn",
                    href=f"{BACKEND_HTTP}/api/reports/{most_recent}/pdf?download=true",
                    download=f"Sigmalytic_Daily_Report_{most_recent}.pdf",
                    style={"background": TEAL_GLOW, "border": f"1px solid {BORDER_T}", "borderRadius": "10px",
                           "color": TEAL_DIM, "cursor": "pointer", "fontSize": "13px", "fontWeight": "800",
                           "padding": "10px 18px", "textDecoration": "none", "whiteSpace": "nowrap",
                           "marginLeft": "10px"},
                ),
                html.Button("Print / Save PDF", id="reports-print-btn", n_clicks=0,
                    disabled=not bool(html_doc),
                    style={"background": TEAL_GLOW, "border": f"1px solid {BORDER_T}", "borderRadius": "10px",
                           "color": TEAL_DIM, "cursor": "pointer", "fontSize": "13px", "fontWeight": "800",
                           "padding": "10px 18px", "whiteSpace": "nowrap", "marginLeft": "10px"}),
                html.Button("🗑 Delete Report", id="reports-delete-btn", n_clicks=0,
                    style={"background": "transparent", "border": f"1px solid {RED_DIM}", "borderRadius": "10px",
                           "color": RED_DIM, "cursor": "pointer", "fontSize": "13px", "fontWeight": "800",
                           "padding": "10px 18px", "whiteSpace": "nowrap", "marginLeft": "10px"},
                ) if is_admin(session) else None,
                dcc.ConfirmDialog(
                    id="reports-delete-confirm",
                    message="",
                ) if is_admin(session) else None,
            ], style={"display": "flex", "alignItems": "center", "flexWrap": "wrap", "gap": "8px"}),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "flexWrap": "wrap", "gap": "12px", "marginBottom": "16px"}),
        html.Div(id="reports-delete-message", style={"fontSize": "12px", "color": WHITE, "marginBottom": "8px"}) if is_admin(session) else None,
        _generate_control,
        html.Div(id="reports-print-status", style={"fontSize": "12px", "color": YELLOW_DIM}),
        html.Iframe(
            id="reports-iframe",
            srcDoc=html_doc or "<p style='font-family:sans-serif;padding:20px;'>Report content unavailable.</p>",
            style={"width": "100%", "height": "85vh", "border": f"1px solid {BORDER}", "borderRadius": "14px"},
        ),
    ])


def build_guide_tab():
    """
    User Guide tab -- serves the PDF version of the Sigmalytic V2 User
    Guide directly from the frontend's assets folder (Dash serves
    everything under frontend/assets/ automatically at /assets/<file>).
    """
    guide_path = "/assets/Sigmalytic_V2_User_Guide.pdf"
    return card([
        html.Div([
            html.Div([
                html.H2("User Guide", style={"fontSize":"18px","fontWeight":"900","color":WHITE,"margin":"0 0 4px"}),
                html.P("The complete Sigmalytic V2 user guide -- every tab explained, a daily/weekly routine, worked examples, and a full glossary.",
                       style={"fontSize":"13px","color":"rgba(255,255,255,.6)","margin":"0"}),
            ]),
            html.Div([
                html.A(
                    "Open Full Guide ↗",
                    href=guide_path,
                    target="_blank",
                    style={"background":"transparent","border":f"1px solid {BORDER_T}","borderRadius":"10px",
                           "color":WHITE,"cursor":"pointer","fontSize":"13px","fontWeight":"800",
                           "padding":"10px 18px","textDecoration":"none","whiteSpace":"nowrap",
                           "marginRight":"10px"},
                ),
                html.A(
                    "⬇ Download PDF",
                    href=guide_path,
                    download="Sigmalytic_V2_User_Guide.pdf",
                    style={"background":TEAL_GLOW,"border":f"1px solid {BORDER_T}","borderRadius":"10px",
                           "color":TEAL_DIM,"cursor":"pointer","fontSize":"13px","fontWeight":"800",
                           "padding":"10px 18px","textDecoration":"none","whiteSpace":"nowrap"},
                ),
            ], style={"display":"flex","alignItems":"center"}),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"center","marginBottom":"16px"}),
        html.Div(
            "On mobile, tap \"Open Full Guide\" above for the best reading experience -- PDFs don't scroll properly inside this preview on phones. To return to the app afterward, look for a \"Done\" button in the top corner of the screen.",
            id="guide-mobile-note",
            style={"display":"none","fontSize":"13px","color":"rgba(255,255,255,.7)",
                   "padding":"14px","border":f"1px solid {BORDER_T}","borderRadius":"10px",
                   "marginBottom":"12px"},
        ),
        html.Iframe(
            id="guide-pdf-iframe",
            src=guide_path,
            style={"width":"100%","height":"85vh","border":f"1px solid {BORDER}","borderRadius":"14px"},
        ),
    ])


def _briefing_btn(label, id_, color="#fbbf24"):
    return html.Button(label, id=id_, n_clicks=0, style={
        "background": f"rgba({','.join(str(int(color.lstrip('#')[i:i+2],16)) for i in (0,2,4))},.12)",
        "border": f"1px solid rgba({','.join(str(int(color.lstrip('#')[i:i+2],16)) for i in (0,2,4))},.35)",
        "borderRadius": "10px", "color": color, "cursor": "pointer",
        "fontSize": "13px", "fontWeight": "800", "padding": "10px 18px",
        "fontFamily": "DM Sans, sans-serif", "marginRight": "8px",
    })


def build_briefing_tab():
    """
    Morning Report player -- a dedicated tab with real transport
    controls, built on top of the existing header button's own
    fetch-and-speak mechanism (btn-morning-report-play /
    s-morning-report-play-request / the speak clientside_callback),
    rather than replacing it -- that button still works exactly as
    before from any tab.

    Honest limitation, stated here and in the UI itself: the Web Speech
    API (window.speechSynthesis) has no concept of a seekable timeline
    the way a real audio file does -- it's live synthesis, not
    pre-rendered audio, so there's no native "jump to 1:30" the way a
    media player has. Pause/Resume/Stop are genuinely native
    (speechSynthesis.pause/resume/cancel). "Rewind"/"Fast-forward" are
    implemented as skip-to-previous/next-sentence instead, which is the
    closest real equivalent -- the currently-read sentence is
    highlighted below so it's clear where playback actually is.
    """
    return card([
        html.H2("☀️ Morning Report Player", style={"fontSize":"18px","fontWeight":"900","color":WHITE,"margin":"0 0 4px"}),
        html.P("Loads today's saved morning report and reads it aloud, with pause, stop, and skip-sentence "
               "controls. Speech synthesis has no seekable timeline the way a recorded audio file does, so "
               "\u201crewind\u201d and \u201cfast-forward\u201d skip to the previous/next sentence rather than "
               "jumping by time -- the sentence currently being read is highlighted below.",
               style={"fontSize":"12px","color":"rgba(255,255,255,.6)","margin":"0 0 18px","lineHeight":"1.6"}),

        html.Div([
            _briefing_btn("▶ Play", "btn-briefing-play"),
            _briefing_btn("⏮ Previous", "btn-briefing-prev", color="#60a5fa"),
            _briefing_btn("⏸ Pause / ▶ Resume", "btn-briefing-pauseresume", color="#60a5fa"),
            _briefing_btn("⏭ Next", "btn-briefing-next", color="#60a5fa"),
            _briefing_btn("⏹ Stop", "btn-briefing-stop", color="#f87171"),
        ], style={"marginBottom":"12px"}),

        html.Div(id="briefing-status", style={"fontSize":"12px","color":TEAL_DIM,"marginBottom":"14px"}),

        html.Div(
            id="briefing-text-display",
            style={"fontSize":"14px","lineHeight":"1.8","color":"rgba(255,255,255,.75)",
                   "padding":"16px","border":f"1px solid {BORDER}","borderRadius":"10px",
                   "maxHeight":"60vh","overflowY":"auto","whiteSpace":"pre-wrap"},
            children="Click Play to load today's morning report.",
        ),

        # Hidden sinks for the transport-control clientside callbacks below
        # (Dash requires every callback to have an Output; these do nothing
        # visible). Kept inside this SAME conditionally-rendered subtree as
        # the buttons that trigger them, deliberately -- see
        # request_morning_report_playback_from_briefing_tab's docstring for
        # why a component tied to tab-specific buttons is never referenced
        # from a callback that isn't itself scoped to this same subtree.
        html.Div(id="briefing-pauseresume-sink", style={"display":"none"}),
        html.Div(id="briefing-stop-sink", style={"display":"none"}),
        html.Div(id="briefing-prev-sink", style={"display":"none"}),
        html.Div(id="briefing-next-sink", style={"display":"none"}),
    ])


def build_stub_tab(title, description):
    """Placeholder for tabs under development."""
    return card([
        html.H2(title, style={"fontSize":"20px","fontWeight":"800","color":WHITE,"marginBottom":"12px"}),
        note_box(description, "blue"),
        html.Div(style={"height":"12px"}),
        note_box("This feature is under active development and will be available in an upcoming release.", "yellow"),
    ])


# ═══════════════════════════════════════════════════════════════════════════════
# REAL TAB FUNCTIONS — injected from source files
# ═══════════════════════════════════════════════════════════════════════════════



PATTERN_COLORS = {
    "SPRING": "#4ade80", "UPTHRUST": "#f87171",
    "BREAKOUT": "#60a5fa", "BREAKDOWN": "#fb923c",
    "CLIMAX_BUY": "#facc15", "CLIMAX_SELL": "#f97316",
    "SIGN_OF_STRENGTH": "#4ade80", "SIGN_OF_WEAKNESS": "#f87171",
    "NO_SUPPLY (absorption)": "#2dd4bf", "NO_DEMAND (distribution)": "#c084fc",
}

WEIS_RADAR_SIGNAL_OPTIONS = [
    {"label": "Spring (Bear Trap)", "value": "spring"},
    {"label": "Upthrust (Bull Trap)", "value": "upthrust"},
    {"label": "Buying Climax", "value": "climaxup"},
    {"label": "Selling Climax", "value": "climaxdown"},
    {"label": "3-Bar Reversal", "value": "3bar"},
    {"label": "Absorption / No Supply", "value": "absorption"},
    {"label": "Distribution / No Demand", "value": "distribution"},
    {"label": "Sign of Strength", "value": "sign_of_strength"},
    {"label": "Sign of Weakness", "value": "sign_of_weakness"},
    {"label": "Breakout", "value": "breakout"},
    {"label": "Breakdown", "value": "breakdown"},
]

WEIS_RADAR_LOOKBACK_LIMITS = {
    "1Min": 500, "5Min": 500, "15Min": 500, "30Min": 500,
    "1Hour": 5292, "2Hour": 3024, "4Hour": 1512,
    "1Day": 2520, "1Week": 1040,
}


def _weis_radar_lookback_options(timeframe):
    maximum = WEIS_RADAR_LOOKBACK_LIMITS.get(timeframe, 500)
    presets = [100, 150, 252, 500, 1000, 1040, 1512, 2520, 3024, 5292]
    values = [value for value in presets if value <= maximum]
    if maximum not in values:
        values.append(maximum)
    return [{"label": f"{value:,} bars", "value": value} for value in sorted(set(values))]


def _weis_radar_signal_key(hit):
    signal = str((hit or {}).get("type") or "").upper()
    if signal.startswith("3BAR_"):
        return "3bar"
    if signal == "CLIMAX_BUY":
        return "climaxup"
    if signal == "CLIMAX_SELL":
        return "climaxdown"
    if signal.startswith("NO_SUPPLY"):
        return "absorption"
    if signal.startswith("NO_DEMAND"):
        return "distribution"
    return {
        "SPRING": "spring", "UPTHRUST": "upthrust",
        "SIGN_OF_STRENGTH": "sign_of_strength",
        "SIGN_OF_WEAKNESS": "sign_of_weakness",
        "BREAKOUT": "breakout", "BREAKDOWN": "breakdown",
    }.get(signal, "")


def _format_weis_radar_hit(h):
    t = str(h.get("type") or "Signal")
    color = PATTERN_COLORS.get(t, MUTED)
    details = []
    if h.get("score") is not None:
        details.append(f"score {float(h['score']):.0f}")
    if h.get("level") is not None:
        details.append(f"level ${float(h['level']):,.2f}")
    if t in ("BREAKOUT", "BREAKDOWN") and h.get("pct_beyond") is not None:
        # Every listed crossing has held through the latest close (the detector
        # only lists symbols still beyond the level), so the useful split is
        # when it crossed: on the latest bar, or earlier and still holding.
        days_back = int(h.get("days_back") or 0)
        status_txt = "NEW TODAY" if days_back == 0 else f"HOLDING {days_back} bar{'s' if days_back != 1 else ''}"
        details.append(f"{h.get('pct_beyond')}% beyond")
        details.append(f"crossed {h.get('true_crossing_date') or h.get('date')}"
                       + (f" (day {h.get('trend_day')})" if h.get("trend_day") else f" ({days_back} bars ago)"))
        details.append(status_txt)
        # ADDED (2026-11-06): stair-step trend boxes, same rules as the
        # daily report (backend/trend_boxes.py).
        if h.get("trend"):
            details.append(h["trend"])
        if h.get("pivots"):
            details.append(h["pivots"])
    detail_text = f" ({', '.join(details)})" if details else ""
    return html.Span([
        html.Span(t.replace("_", " "), style={"color": color, "fontWeight": "800"}),
        detail_text,
    ])


_WEIS_STATE_PRIORITY = {"Armed": 0, "Setting Up": 1, "Watching": 2, "Avoid": 3}
_WEIS_STATE_COLORS = {"Armed": "#34d399", "Setting Up": "#fbbf24", "Watching": "#60a5fa", "Avoid": "#f87171"}


def _weis_state_map(payload):
    """{symbol: row} from the scan's Weis setup-state block. None when this scan has
    no setup states (a scan from before the upgrade, or a non-daily timeframe), so the
    older tables say so instead of claiming 'No setup'."""
    block = (payload or {}).get("weis_states") if isinstance(payload, dict) else None
    if not isinstance(block, dict) or not block.get("available"):
        return None
    return {r["symbol"]: r for r in (block.get("rows") or []) if r.get("symbol")}


def _weis_state_cell(row, states=None):
    """Coloured 'Armed long' style label. 'Pending next scan' when this scan has no
    setup states at all; 'No setup' only when states exist and this symbol has none."""
    if states is None and not row:
        return html.Td("Pending next scan", style={"color": MUTED})
    if not row:
        return html.Td("No setup", style={"color": MUTED})
    side = {"long": "long", "short": "short"}.get(row.get("direction"), "")
    return html.Td(f"{row.get('state')} {side}".strip(),
                   style={"color": _WEIS_STATE_COLORS.get(row.get("state"), WHITE), "fontWeight": "700"})


def _weis_state_rows(rows_in, sort_dir):
    """Table rows for the Weis setup states. sort_dir: None orders by state priority (Armed, Setting Up, Watching, Avoid);
    'asc' or 'desc' sorts by Bars ago, with rows that have no value always last."""
    def day(t):
        return str(t)[:10] if t else "-"

    def num(v):
        return f"${v:,.2f}" if isinstance(v, (int, float)) else "-"

    # Armed always on top and Avoid always last. Clicking Bars ago sorts only inside each state;
    # rows with no Bars ago value go last inside their state.
    rank = lambda r: _WEIS_STATE_PRIORITY.get(r.get("state"), len(_WEIS_STATE_PRIORITY))
    items = sorted(rows_in or [], key=rank)
    if sort_dir in ("asc", "desc"):
        def key(r):
            v = r.get("bars_since_break")
            has = isinstance(v, (int, float))
            return (rank(r), 0 if has else 1, (v if sort_dir == "asc" else -v) if has else 0)
        items = sorted(items, key=key)
    rows = []
    for r in items:
        frames = r.get("trends_by_frame") or {}
        trend = " / ".join(f"{k}:{v}" for k, v in frames.items()) if isinstance(frames, dict) and frames else (r.get("trend") or "-")
        line = f"{r.get('line_source') or '-'} x{r.get('line_touches')}" if r.get("line_touches") else (r.get("line_source") or "-")
        rows.append(html.Tr([
            html.Td(r.get("symbol"), style={"fontWeight": "700"}),
            html.Td(r.get("state"), style={"color": _WEIS_STATE_COLORS.get(r.get("state"), WHITE), "fontWeight": "700"}),
            html.Td(r.get("direction") or "-"),
            html.Td(line),
            html.Td(day(r.get("break_time"))),
            html.Td("-" if r.get("bars_since_break") is None else str(r.get("bars_since_break")), style={"textAlign": "center"}),
            html.Td(day(r.get("close_back_time"))),
            html.Td(num(r.get("stop"))),
            html.Td(num(r.get("target")) if r.get("target") is not None else "No target defined"),
            html.Td(trend),
            html.Td(_strip_book_pages(r.get("reason")) + (f" (flipped from {r['flipped_from']})" if r.get("flipped_from") else ""),
                    style={"color": MUTED}),
        # ADDED (2026-11-06): click a setup-state row to open the same chart as
        # a radar result row (show_weis_radar_chart), trend boxes included.
        ], id={"type": "weis-state-row", "symbol": r.get("symbol")}, n_clicks=0, title="Click to open the chart",
           style={"borderBottom": f"1px solid {BORDER}", "color": WHITE, "cursor": "pointer"}))
    return rows


def _render_weis_state_table(block):
    """The Weis setup states for the whole scanned universe (the same engine and
    window as the Radar Status), Armed first. This is the page's main table."""
    box = {"border": f"1px solid {BORDER_T}", "borderRadius": "12px", "padding": "14px",
           "marginBottom": "20px", "overflowX": "auto"}
    title = html.H3("Weis setup states", style={"color": WHITE, "fontSize": "17px", "marginBottom": "5px"})
    if not isinstance(block, dict):
        return html.Div([title, html.Div(
            "Setup states appear after the next scan.", style={"color": MUTED, "fontSize": "12px"})], style=box)
    if not block.get("available"):
        return html.Div([title, html.Div(
            f"The Weis setup state is a daily-bar rule, so it is not computed for the {block.get('timeframe')} "
            "scan timeframe. Set the scan timeframe to 1Day to see it.",
            style={"color": MUTED, "fontSize": "12px"})], style=box)
    counts = block.get("counts") or {}
    rows_in = block.get("rows") or []
    headers = ("Symbol", "State", "Side", "Line", "Break", "Bars ago", "Closed back", "Stop", "Target", "Trend", "Why")

    rows = _weis_state_rows(rows_in, None)
    summary = " · ".join(f"{k}: {counts.get(k, 0)}" for k in ("Armed", "Setting Up", "Watching", "Avoid"))
    return html.Div([
        title,
        html.Div(f"Weis-only states read on the last completed daily bar, over the last {block.get('bar_count')} "
                 f"completed bars (your radar bar count setting) — the same engine and window as the Radar Status. "
                 f"{block.get('scanned', 0)} symbols scanned. {summary}. Symbols with no setup are not listed. "
                 "Springs are long setups, upthrusts are short setups.",
                 style={"color": MUTED, "fontSize": "12px", "marginBottom": "8px"}),
        # The browser copy used for re-sorting carries no book page citations either.
        dcc.Store(id="s-weis-state-rows",
                  data=[{**r, "reason": _strip_book_pages(r.get("reason"))} for r in rows_in]),
        html.Table([html.Thead(html.Tr([
            html.Th(html.Button("Bars ago", id="weis-state-sort-bars", n_clicks=0,
                                title="Click to sort: ascending, then descending, and so on",
                                style={"background": "transparent", "border": "none", "color": MUTED, "fontWeight": "700",
                                       "fontSize": "12px", "cursor": "pointer", "padding": "0"}),
                    style={"padding": "8px", "textAlign": "center", "color": MUTED})
            if h == "Bars ago" else html.Th(h, style={"padding": "8px", "textAlign": "left", "color": MUTED})
            for h in headers])), html.Tbody(rows, id="weis-state-tbody")],
                   style={"width": "100%", "borderCollapse": "collapse", "fontSize": "12px"})
        if rows else html.Div("No symbol has a Weis setup in this scan.", style={"color": MUTED, "fontSize": "12px"}),
    ], style=box)


def _strip_book_pages(text):
    """Drop the Weis book page citations, e.g. ' (p.78, p.88)' or ' (p.74, pp.112-113)',
    from a reason shown on the Weis Radar page. The engine's own reason text is unchanged."""
    import re
    out = re.sub(r"\s*\((?:pp?\.[\d\-, ]+(?:,\s*)?)+\)", "", text or "")
    out = re.sub(r"\s*,\s*pp?\.\d[\d\-]*(?=\))", "", out)   # '(secondary test, p.78)' -> '(secondary test)'
    return out.strip()


_OLDER_ENGINE_NOTE = ("Older engine: the Spring/Upthrust events, entry, stop and target on this table are not "
                      "from the Weis setup state, so a symbol can read differently here and in Weis setup states above. ")


def _render_weis_radar_table(results, filter_type="all", sort_by="most_hits"):
    """
    ADDED (2026-08-25): extracted from build_weis_radar_tab() so the
    same rendering logic can be reused both on initial tab load and
    from the filter/sort callback, without a second API round-trip --
    the full, unfiltered results are kept client-side in
    s-weis-radar-raw-results and re-rendered locally on every
    filter/sort change.

    Filtering by a specific pattern type does two things: only
    symbols with at least one matching hit are shown, AND only that
    symbol's matching hits are displayed (not its unrelated hits) --
    "filter by breakdowns" should show breakdowns, not every pattern
    that symbol happens to also have.

    Sorting by date uses each hit's own days_back (0 = today) rather
    than parsing date strings -- SPRING/UPTHRUST/BUILDING hits have no
    "date" field at all (always today, by this scan's own design), so
    they naturally sort as "newest" using this same field, no special
    case needed.
    """
    if filter_type and filter_type != "all":
        filtered = []
        for r_ in results:
            matching_hits = [h for h in r_.get("hits", []) if _weis_radar_signal_key(h) == filter_type]
            if matching_hits:
                filtered.append({**r_, "hits": matching_hits})
    else:
        filtered = list(results)

    if sort_by == "newest":
        filtered.sort(key=lambda r_: min((h.get("days_back", 0) for h in r_.get("hits", [])), default=0))
    elif sort_by == "oldest":
        filtered.sort(key=lambda r_: max((h.get("days_back", 0) for h in r_.get("hits", [])), default=0), reverse=True)
    elif sort_by == "symbol_az":
        filtered.sort(key=lambda r_: r_.get("symbol", ""))
    else:  # "most_hits" -- matches the original default behavior
        filtered.sort(key=lambda r_: len(r_.get("hits", [])), reverse=True)

    rows = []
    for r_ in filtered:
        hit_spans = []
        for h in r_.get("hits", []):
            hit_spans.append(_format_weis_radar_hit(h))
            hit_spans.append(html.Br())
        symbol = r_.get("symbol")
        rows.append(html.Tr([
            html.Td(symbol, style={"padding": "8px", "fontWeight": "700", "color": WHITE}),
            html.Td(f"${r_.get('hits', [{}])[0].get('price', '—')}", style={"padding": "8px", "color": WHITE}),
            html.Td(hit_spans, style={"padding": "8px", "fontSize": "12px"}),
            html.Td((f"{r_['weis_state']} {r_.get('weis_direction') or ''}".strip()
                     if r_.get("weis_state")
                     else ("No setup" if "weis_state" in r_ else "Pending next scan")),
                    style={"padding": "8px", "fontWeight": "700", "fontSize": "12px",
                           "color": _WEIS_STATE_COLORS.get(r_.get("weis_state"), MUTED)}),
        ], id={"type": "weis-radar-row", "symbol": symbol}, n_clicks=0,
           style={"borderBottom": f"1px solid {BORDER}", "cursor": "pointer"}))

    if not rows:
        return html.Div("No symbols match this filter.", style={"color": MUTED, "padding": "12px"})

    return html.Table([
        html.Thead(html.Tr([
            html.Th("Symbol", style={"padding": "8px", "textAlign": "left", "color": MUTED}),
            html.Th("Price", style={"padding": "8px", "textAlign": "left", "color": MUTED}),
            html.Th("Patterns Found", style={"padding": "8px", "textAlign": "left", "color": MUTED}),
            html.Th("Weis setup state", style={"padding": "8px", "textAlign": "left", "color": MUTED}),
        ])),
        html.Tbody(rows),
    ], style={"width": "100%", "borderCollapse": "collapse"})


def _render_weis_imminent_setups(payload, states=None):
    if not isinstance(payload, dict):
        return html.Div()
    setups = payload.get("setups") or []
    headers = ("Symbol", "Side", "Prior wave", "Test wave", "Entry trigger", "Invalidation", "Target",
               "Armed (older rule)", "Weis setup state")
    rows = [html.Tr([
        html.Td(item["symbol"]), html.Td(item["side"]),
        html.Td(", ".join(label for condition, label in (
            (item.get("effort_without_reward_score", 0) > 0, "effort without result"),
            (item.get("exhaustion_score", 0) > 0, "exhaustion"),
            (item.get("preceding_climax"), "climax"),
        ) if condition)),
        html.Td(f"low volume ({item['wave_volume_ratio']:.2f}×)"),
        html.Td(f"${item['entry_trigger']:,.2f}"),
        html.Td(f"${item['invalidation']:,.2f}"),
        html.Td(f"${item['target']:,.2f}" if item.get("target") is not None else "No target defined"),
        html.Td("Yes" if item.get("armed") else "No"),
        _weis_state_cell((states or {}).get(item["symbol"]), states),
    ], style={"borderBottom": f"1px solid {BORDER}", "color": WHITE}) for item in setups]
    return html.Div([
        html.H3("Trades about to happen — sequential Weis setups",
                style={"color": WHITE, "fontSize": "17px", "marginBottom": "5px"}),
        html.Div(_OLDER_ENGINE_NOTE + f"{len(setups)} setups with a prior wave signal, a completed level rejection, "
                 "and a later low-volume test. Entry requires the next bar to reach its trigger. "
                 "A missing target is shown explicitly; no entry has been assumed.",
                 style={"color": MUTED, "fontSize": "12px", "marginBottom": "8px"}),
        html.Table([html.Thead(html.Tr([html.Th(label, style={"padding": "8px", "textAlign": "left", "color": MUTED})
                                      for label in headers])), html.Tbody(rows)],
                   style={"width": "100%", "borderCollapse": "collapse", "fontSize": "12px"})
        if rows else html.Div("No sequential Weis setup in this scan.",
                              style={"color": MUTED, "fontSize": "12px"}),
    ], style={"border": f"1px solid {BORDER_T}", "borderRadius": "12px", "padding": "14px",
              "marginBottom": "20px", "overflowX": "auto"})


def _render_weis_trade_finder(trade_finder, states=None):
    if not isinstance(trade_finder, dict):
        return html.Div()
    top = trade_finder.get("setups") or []
    summary = trade_finder.get("outcomes") or {}
    assumptions = trade_finder.get("assumptions") or {}
    headers = ("Symbol", "Side", "Entry trigger", "Invalidation", "Target", "Reward/Risk", "Test wave",
               "Weis setup state")
    rows = [html.Tr([
        html.Td(str(item.get("symbol") or "")),
        html.Td(str(item.get("side") or "")),
        html.Td(f"${item['entry_trigger']:,.2f}"),
        html.Td(f"${item['invalidation']:,.2f}"),
        html.Td(f"${item['target']:,.2f}"),
        html.Td(f"{item['reward_risk']:.2f}:1"),
        html.Td(f"{item['wave_volume_ratio']:.2f}× prior volume"),
        _weis_state_cell((states or {}).get(item.get("symbol")), states),
    ], style={"borderBottom": f"1px solid {BORDER}", "color": WHITE}) for item in top]
    return html.Div([
        html.H3("Armed trade setups", style={"color": WHITE, "fontSize": "17px", "marginBottom": "5px"}),
        html.Div(_OLDER_ENGINE_NOTE + "Mature range • shortening thrust or climax • low-volume support/resistance test. "
                 "Entry requires the next bar to reach its trigger; levels are research plans.",
                 style={"color": MUTED, "fontSize": "12px", "marginBottom": "8px"}),
        html.Div(f"{trade_finder.get('qualified_count', 0)} qualified in this scan; "
                 f"{summary.get('completed', 0)} completed tracked paths, "
                 f"{summary.get('target_first', 0)} target-first; "
                 f"average modeled net R: {summary.get('average_modeled_net_r') if summary.get('average_modeled_net_r') is not None else 'insufficient outcomes'}. "
                 f"Modeled cost: {assumptions.get('modeled_cost_bps_per_side', '—')} bps per side; "
                 f"time limit: {assumptions.get('max_bars', '—')} bars. "
                 "These counts are not a predicted success probability.",
                 style={"color": MUTED, "fontSize": "11px", "marginBottom": "8px"}),
        html.Table([html.Thead(html.Tr([html.Th(h, style={"padding": "8px", "textAlign": "left", "color": MUTED})
                                      for h in headers])), html.Tbody(rows)],
                   style={"width": "100%", "borderCollapse": "collapse", "fontSize": "12px"})
        if rows else html.Div("No setup met all structural and reward/risk checks on this scan.",
                              style={"color": MUTED, "fontSize": "12px"}),
    ], style={"border": f"1px solid {BORDER_T}", "borderRadius": "12px", "padding": "14px",
              "marginBottom": "20px", "overflowX": "auto"})


def _render_weis_quantum(quantum):
    if not isinstance(quantum, dict):
        return html.Div("IBM/quantum results pending for this scan.",
                        style={"color": MUTED, "fontSize": "12px", "marginBottom": "12px"})
    rows = quantum.get("results") or []
    return html.Div([
        html.H3("Weis setup circuit measurements", style={"color": WHITE, "fontSize": "17px"}),
        html.Div(f"{quantum.get('mode', '').upper()} • {quantum.get('backend') or 'local simulator'} "
                 f"• job {quantum.get('job_id') or 'local'} • Raw bitstring counts for each setup; "
                 "no reference pattern, ranking, or trade probability.",
                 style={"color": MUTED, "fontSize": "12px", "marginBottom": "8px"}),
        html.Table([html.Thead(html.Tr([html.Th(label, style={"textAlign": "left", "padding": "8px"})
                                      for label in ("Symbol", "Side", "Measured bitstrings", "Shots")])),
                    html.Tbody([html.Tr([html.Td(row.get("symbol")),
                                        html.Td(row.get("side")),
                                        html.Td(", ".join(f"{key}: {value}" for key, value in sorted((row.get("counts") or {}).items()))),
                                        html.Td(str(row.get("shots", "—")))])
                                for row in rows])],
                   style={"width": "100%", "fontSize": "12px", "color": WHITE}),
    ], style={"border": f"1px solid {BORDER_T}", "padding": "14px", "marginBottom": "20px"})


def _render_weis_quantum_handoff(handoff, states=None):
    if not isinstance(handoff, dict):
        return html.Div()
    candidates = handoff.get("validated_events") or handoff.get("candidates") or []
    return html.Div([
        html.H3("All validated Spring (Bear Trap) and Upthrust (Bull Trap) events", style={"color": WHITE, "fontSize": "17px"}),
        html.Div(_OLDER_ENGINE_NOTE + f"{handoff.get('candidate_count', 0)} validated events shown without a weighted rank. "
                 "Each breached a prior multi-touch level and closed back inside. "
                 "Prior-wave effort and later test-wave behavior are shown separately. "
                 "The next bar must reach its entry trigger; no fill or profit is assumed. "
                 "No top-ten cutoff is applied until selection is validated against outcomes.",
                 style={"color": MUTED, "fontSize": "12px", "marginBottom": "8px"}),
        html.Table([html.Thead(html.Tr([html.Th(label, style={"textAlign": "left", "padding": "8px"})
                                      for label in ("Symbol", "Side", "Armed (older rule)", "Weis setup state", "Entry trigger", "Invalidation", "Risk %", "Reward/Risk", "Wave volume", "Wave evidence", "Signal")])),
                    html.Tbody([html.Tr([html.Td(row.get("symbol")),
                                        html.Td(row.get("side")), html.Td("Yes" if row["raw"].get("armed") else "No"),
                                        _weis_state_cell((states or {}).get(row.get("symbol")), states),
                                        html.Td(f"${row['raw']['entry_trigger']:,.2f}"),
                                        html.Td(f"${row['raw']['invalidation']:,.2f}"),
                                        html.Td(f"{row['raw']['risk_pct']:.2f}%" if row['raw'].get('risk_pct') is not None else "—"),
                                        html.Td(f"{row['raw']['reward_risk']:.2f}:1" if row['raw'].get('reward_risk') is not None else "—"),
                                        html.Td(f"{row['raw']['wave_volume_ratio']:.2f}×" if row['raw'].get('wave_volume_ratio') is not None else "—"),
                                        html.Td("Prior: " + (", ".join(row['raw'].get('prior_wave_evidence') or []) or "none") +
                                                " | Test: " + (", ".join(row['raw'].get('test_wave_evidence') or []) or "none")),
                                        html.Td(", ".join(row.get("signals") or []) or "Wave evidence")])
                                for row in candidates])],
                   style={"width": "100%", "fontSize": "12px", "color": WHITE})
        if candidates else html.Div("No directional Weis candidate found in this scan.",
                                    style={"color": MUTED, "fontSize": "12px"}),
    ], style={"border": f"1px solid {BORDER_T}", "padding": "14px", "marginBottom": "20px"})


def build_weis_radar_tab(session=None, scan_note=None):
    """
    ADDED (2026-08-24): Weis Radar -- shows the results of the
    configurable Russell 1000 signal scan (see
    backend/weis_radar_scan.py, run once daily by the isolated worker
    process -- see that module's own docstring for the full
    architecture). This tab only ever reads the already-computed
    cached results; it never triggers the scan itself, same
    read/compute separation already used for the Reports tab.

    ADDED (2026-08-25): an admin-only "Run Scan Now" manual trigger,
    same reasoning as Reports' own manual generate button -- waiting
    up to 24 hours for the next scheduled scan isn't reasonable when
    verifying a fix.

    ADDED (2026-08-25): filter (by pattern type) and sort (by
    recency, symbol, or hit count) controls -- see
    _render_weis_radar_table() for the actual logic.
    """
    import requests as _rq

    try:
        r = _rq.get(f"{BACKEND_HTTP}/api/weis-radar/results", timeout=15)
        data = r.json() if r.ok else {}
    except Exception as e:
        data = {"ok": False, "error": str(e)}

    def _header_row():
        children = [html.H3("Weis Radar", style={"color": WHITE, "marginBottom": "4px", "display": "inline-block", "marginRight": "12px"})]
        if is_admin(session):
            children.append(html.Button("Run Scan Now", id="btn-run-weis-radar", n_clicks=0,
                style={"background": "rgba(96,165,250,.1)", "border": "1px solid rgba(96,165,250,.3)",
                       "borderRadius": "8px", "color": "#60a5fa", "cursor": "pointer",
                       "fontSize": "11px", "fontWeight": "700", "padding": "6px 12px",
                       "fontFamily": "DM Sans, sans-serif", "verticalAlign": "middle"}))
            children.append(html.Div(scan_note, id="weis-radar-run-message", style={"color": MUTED, "fontSize": "11px", "marginTop": "6px"}))
            children.append(dcc.Interval(id="i-weis-radar-poll", interval=4000, disabled=True))
        return html.Div(children)

    def _settings_panel():
        if not is_admin(session):
            return html.Div()
        try:
            config_response = _rq.get(f"{BACKEND_HTTP}/api/radar/config", timeout=10)
            config = config_response.json() if config_response.ok else {}
        except Exception:
            config = {}

        display_signals = config.get("display_signals") or [
            "spring", "upthrust", "climaxup", "climaxdown", "3bar"
        ]
        alert_signals = [
            signal for signal in (config.get("alert_signals") or [])
            if signal in display_signals
        ]
        channels = []
        if config.get("email_enabled"):
            channels.append("email")
        if config.get("sms_enabled"):
            channels.append("sms")

        lookback_limits = config.get("lookback_limits") or WEIS_RADAR_LOOKBACK_LIMITS
        selected_timeframe = config.get("timeframe") or "1Day"
        selected_lookback_max = int(lookback_limits.get(selected_timeframe, 500))

        control_style = {
            "background": "rgba(255,255,255,.035)", "border": f"1px solid {BORDER}",
            "borderRadius": "10px", "padding": "10px 12px",
        }
        label_style = {"color": WHITE, "fontSize": "11px", "fontWeight": "800", "marginBottom": "6px"}
        return html.Div([
            dcc.Store(id="s-weis-radar-lookback-limits", data=lookback_limits),
            html.Div("Permanent Scan Settings", style={"color": WHITE, "fontSize": "14px", "fontWeight": "900"}),
            html.Div(
                "Saved in the shared production configuration. Changes apply to the next scheduled or manual scan.",
                style={"color": MUTED, "fontSize": "11px", "marginBottom": "12px"},
            ),
            html.Div([
                html.Div([
                    html.Div("Signals to calculate and display", style=label_style),
                    dcc.Checklist(
                        id="weis-radar-config-display-signals",
                        options=WEIS_RADAR_SIGNAL_OPTIONS,
                        value=display_signals,
                        labelStyle={"display": "inline-block", "marginRight": "14px", "marginBottom": "7px"},
                        inputStyle={"marginRight": "5px"},
                        style={"color": WHITE, "fontSize": "11px"},
                    ),
                ], style={**control_style, "gridColumn": "1 / -1"}),
                html.Div([
                    html.Div("Timeframe", style=label_style),
                    dcc.Dropdown(
                        id="weis-radar-config-timeframe",
                        options=[{"label": label, "value": value} for label, value in [
                            ("1 Minute", "1Min"), ("5 Minutes", "5Min"), ("15 Minutes", "15Min"),
                            ("30 Minutes", "30Min"), ("1 Hour", "1Hour"), ("2 Hours", "2Hour"),
                            ("4 Hours", "4Hour"), ("1 Day", "1Day"), ("1 Week", "1Week"),
                        ]],
                        value=selected_timeframe, clearable=False,
                        style={"color": "#111"},
                    ),
                ], style=control_style),
                html.Div([
                    html.Div(
                        f"Lookback bars (10–{selected_lookback_max:,})",
                        id="weis-radar-config-lookback-label",
                        style=label_style,
                    ),
                    dcc.Input(
                        id="weis-radar-config-lookback", type="number", min=10,
                        max=selected_lookback_max, step=1,
                        value=int(config.get("lookback") or 252), debounce=True,
                        style={"width": "100%", "height": "38px", "borderRadius": "8px", "padding": "0 10px"},
                    ),
                    html.Div(
                        "1H, 2H, and 4H support about three trading years. Daily supports "
                        "about 10 years; weekly supports about 20 years.",
                        style={"color": MUTED, "fontSize": "9px", "marginTop": "5px"},
                    ),
                ], style=control_style),
                html.Div([
                    html.Div("Signals that trigger alerts", style=label_style),
                    dcc.Checklist(
                        id="weis-radar-config-alert-signals",
                        options=[option for option in WEIS_RADAR_SIGNAL_OPTIONS if option["value"] in display_signals],
                        value=alert_signals,
                        labelStyle={"display": "block", "marginBottom": "5px"},
                        inputStyle={"marginRight": "5px"},
                        style={"color": WHITE, "fontSize": "11px"},
                    ),
                ], style=control_style),
                html.Div([
                    html.Div("Operator alert channels", style=label_style),
                    dcc.Checklist(
                        id="weis-radar-config-channels",
                        options=[
                            {"label": "Email (ADMIN_ALERT_EMAIL)", "value": "email"},
                            {"label": "SMS (ALERT_PHONE)", "value": "sms"},
                        ],
                        value=channels,
                        labelStyle={"display": "block", "marginBottom": "7px"},
                        inputStyle={"marginRight": "5px"},
                        style={"color": WHITE, "fontSize": "11px"},
                    ),
                ], style=control_style),
            ], style={"display": "grid", "gridTemplateColumns": "repeat(2, minmax(0, 1fr))", "gap": "10px"}),
            html.Div([
                html.Button(
                    "Save Settings", id="btn-save-weis-radar-config", n_clicks=0,
                    style={"background": TEAL, "color": WHITE, "borderRadius": "8px", "fontWeight": "900",
                           "fontSize": "11px", "padding": "8px 14px", "marginTop": "12px"},
                ),
                html.Span(
                    f"Current source: {config.get('source', 'defaults')}",
                    style={"color": MUTED, "fontSize": "10px", "marginLeft": "10px"},
                ),
            ]),
            html.Div(id="weis-radar-config-message", style={"color": MUTED, "fontSize": "11px", "marginTop": "7px"}),
        ], style={"border": f"1px solid {BORDER_T}", "borderRadius": "14px", "padding": "14px",
                  "background": "rgba(45,212,191,.05)", "margin": "12px 0 16px"})

    if not data.get("ok"):
        return html.Div([
            _header_row(),
            _settings_panel(),
            html.Div(f"Could not load scan results: {data.get('error', 'unknown error')}",
                      style={"color": RED_DIM, "marginTop": "12px"}),
        ], style={"padding": "20px"})

    results = data.get("results") or []
    generated_at = data.get("generated_at")

    if not results:
        return html.Div([
            _header_row(),
            _settings_panel(),
            _render_weis_state_table(data.get("weis_states")),
            _render_weis_imminent_setups(data.get("trade_about_to_happen"), _weis_state_map(data)),
            _render_weis_trade_finder(data.get("trade_finder"), _weis_state_map(data)),
            _render_weis_quantum_handoff(data.get("quantum_handoff"), _weis_state_map(data)),
            html.Div(data.get("note") or "No patterns found in the most recent scan.",
                      style={"color": MUTED, "marginTop": "12px"}),
        ], style={"padding": "20px"})

    FILTER_OPTIONS = [{"label": "All Signals", "value": "all"}, *WEIS_RADAR_SIGNAL_OPTIONS]
    SORT_OPTIONS = [
        {"label": "Most Patterns", "value": "most_hits"},
        {"label": "Newest Alert First", "value": "newest"},
        {"label": "Oldest Alert First", "value": "oldest"},
        {"label": "Symbol (A-Z)", "value": "symbol_az"},
    ]

    return html.Div([
        _header_row(),
        _settings_panel(),
        html.Div(f"Configured Russell 1000 Weis/Wyckoff signal scan. "
                  f"{data.get('scanned', 0)} symbols scanned, {len(results)} with a hit."
                  + (f" Timeframe: {(data.get('config') or {}).get('timeframe')}."
                     if (data.get('config') or {}).get('timeframe') else "")
                  + (f" Last run: {generated_at}" if generated_at else "")
                  + " Click any row to see its chart.",
                  style={"color": MUTED, "fontSize": "12px", "marginBottom": "16px"}),
        # ADDED (2026-08-25): the full, unfiltered scan results, kept
        # client-side so filter/sort changes re-render locally instead
        # of hitting the backend again.
        dcc.Store(id="s-weis-radar-raw-results", data=results),
        _render_weis_state_table(data.get("weis_states")),
        _render_weis_imminent_setups(data.get("trade_about_to_happen"), _weis_state_map(data)),
        _render_weis_trade_finder(data.get("trade_finder"), _weis_state_map(data)),
        _render_weis_quantum_handoff(data.get("quantum_handoff"), _weis_state_map(data)),
        html.Div([
            html.Div([
                html.Span("Filter: ", style={"color": MUTED, "fontSize": "12px", "marginRight": "6px"}),
                dcc.Dropdown(id="weis-radar-filter-type", options=FILTER_OPTIONS, value="all", clearable=False,
                              style={"width": "220px", "display": "inline-block", "color": "#111"}),
            ], style={"display": "inline-block", "marginRight": "20px"}),
            html.Div([
                html.Span("Sort: ", style={"color": MUTED, "fontSize": "12px", "marginRight": "6px"}),
                dcc.Dropdown(id="weis-radar-sort-by", options=SORT_OPTIONS, value="most_hits", clearable=False,
                              style={"width": "220px", "display": "inline-block", "color": "#111"}),
            ], style={"display": "inline-block"}),
        ], style={"marginBottom": "16px"}),
        # ADDED (2026-08-25): a Store remembering which symbol is
        # currently charted, so control changes can redraw the SAME
        # symbol's chart without requiring another row click.
        #
        # REDESIGNED (2026-08-26): the old Standard/Cumulative toggle
        # is gone -- both volume views are now permanent, separate
        # panels inside the chart tool itself (see
        # _build_weis_radar_chart_html()). Replaced with
        # real timeframe, lookback, and volume-MA-period controls, all
        # wired through to the now-selectable backend endpoint.
        dcc.Store(id="s-weis-radar-current-symbol", data=None),
        html.Div([
            html.Div([
                html.Span("Timeframe: ", style={"color": MUTED, "fontSize": "12px", "marginRight": "6px"}),
                dcc.Dropdown(
                    id="weis-radar-chart-timeframe",
                    options=[{"label": lbl, "value": val} for lbl, val in [
                        ("1 Min", "1Min"), ("5 Min", "5Min"), ("15 Min", "15Min"),
                        ("30 Min", "30Min"), ("1 Hour", "1Hour"), ("2 Hours", "2Hour"),
                        ("4 Hours", "4Hour"), ("1 Day", "1Day"), ("1 Week", "1Week"),
                    ]],
                    value="1Day", clearable=False,
                    style={"width": "130px", "display": "inline-block", "color": "#111"},
                ),
            ], style={"display": "inline-block", "marginRight": "16px"}),
            html.Div([
                html.Span("Lookback: ", style={"color": MUTED, "fontSize": "12px", "marginRight": "6px"}),
                dcc.Dropdown(
                    id="weis-radar-chart-lookback",
                    options=_weis_radar_lookback_options("1Day"),
                    value=252, clearable=False,
                    style={"width": "110px", "display": "inline-block", "color": "#111"},
                ),
            ], style={"display": "inline-block", "marginRight": "16px"}),
            html.Div([
                html.Span("Volume MA: ", style={"color": MUTED, "fontSize": "12px", "marginRight": "6px"}),
                dcc.Dropdown(
                    id="weis-radar-chart-ma",
                    options=[{"label": "Off", "value": 0}] + [{"label": f"{n}-bar", "value": n} for n in [10, 20, 50]],
                    value=20, clearable=False,
                    style={"width": "100px", "display": "inline-block", "color": "#111"},
                ),
            ], style={"display": "inline-block"}),
            html.Button("✕ Close Chart", id="btn-close-weis-radar-chart", n_clicks=0,
                style={"background": "rgba(239,68,68,.1)", "border": "1px solid rgba(239,68,68,.3)",
                       "borderRadius": "8px", "color": "#f87171", "cursor": "pointer",
                       "fontSize": "11px", "fontWeight": "700", "padding": "4px 10px",
                       "float": "right"}),
        ], style={"display": "flex", "alignItems": "center", "marginBottom": "6px"}),
        # ADDED (2026-08-26): raw chart data (bars/hits) kept
        # client-side once fetched, so moving either volume slider
        # rebuilds the figure locally instead of hitting the backend
        # again -- the data itself doesn't change, only the y-axis
        # range displayed.
        dcc.Store(id="s-weis-radar-chart-rawdata", data=None),
        # the chart's title lives here, outside the Plotly figure,
        # specifically so the figure's own top margin is a small,
        # fixed, known value.
        html.Div(id="weis-radar-chart-title", style={"color": WHITE, "fontSize": "13px",
                  "fontWeight": "700", "marginBottom": "4px", "display": "none"}),
        # REPLACED (later session): this was a dcc.Graph rendering a
        # server-side Plotly go.Figure. Per explicit request, the chart
        # is now the standalone vibration-wave tool itself (already
        # validated against real AAPL data and confirmed working with
        # real Call/Put Wall/Gamma Flip values in production), embedded
        # as a complete, self-contained HTML document via srcDoc rather
        # than approximated through Dash/Plotly's Python layer. Every
        # annotation control (vibration slider, Line 1/2, Secondary
        # Channels, S/R, Effort/Result, wall toggles, volume-MA period,
        # zoom) now lives INSIDE this iframe's own HTML/JS and
        # recomputes entirely client-side -- see
        # _build_weis_radar_chart_html() for how the document is built
        # and why srcDoc (not a live cross-origin fetch) avoids needing
        # CORS on the backend.
        dcc.Loading(html.Iframe(
            id="weis-radar-chart", srcDoc="", allow="fullscreen",
            style={"display": "none", "width": "100%", "height": "max(260px, calc(100dvh - 355px))", "border": "none"},
        )),
        dcc.Store(id="s-weis-radar-chart-scrolled", data=None),

        html.Div(_render_weis_radar_table(results), id="weis-radar-table-container"),
    ], style={"padding": "20px"})




def build_billing_tab(session=None, perms=None):
    """Delegate to billing_ui module."""
    try:
        import sys, os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from billing_ui import build_billing_tab as _build
        return _build(session=session, perms=perms)
    except Exception as e:
        return card([
            html.H2("Billing & Plans", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
            note_box(f"Billing error: {str(e)[:120]}", "yellow"),
        ])


def register_billing_callbacks_from_module(app):
    try:
        import sys, os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from billing_ui import register_billing_callbacks
        # FIX: was calling itself (register_billing_callbacks_from_module),
        # an unconditional self-call that would raise RecursionError the
        # moment this function is actually invoked. Currently dead code
        # (never called anywhere in this file), but fixed so it isn't a
        # landmine if it gets wired up later.
        register_billing_callbacks(app)
    except Exception as e:
        print(f"Warning: billing callbacks: {e}")




def build_preferences_tab(user_id="", session=None):
    import requests as _preqs

    def _card(c):
        return html.Section(c, style={"background":NAVY_CARD,"border":f"1px solid {BORDER}",
            "borderRadius":"20px","padding":"20px","boxShadow":"0 8px 32px rgba(0,0,0,.32)","marginBottom":"16px"})

    def _label(t):
        return html.Div(t, style={"color":WHITE,"fontSize":"10px","fontWeight":"800",
            "textTransform":"uppercase","letterSpacing":".28em","marginBottom":"10px"})

    def _stitle(t):
        return html.Div(t, style={"color":TEAL_DIM,"fontSize":"11px","fontWeight":"800",
            "textTransform":"uppercase","letterSpacing":".15em","marginBottom":"16px",
            "paddingBottom":"10px","borderBottom":f"1px solid {BORDER}"})

    def _on():
        return {"background":TEAL_GLOW,"border":f"1px solid {BORDER_T}","borderRadius":"8px",
                "color":TEAL_DIM,"fontFamily":"DM Sans, sans-serif","fontSize":"12px",
                "fontWeight":"700","padding":"8px 16px","cursor":"pointer"}

    def _off():
        return {"background":"rgba(0,0,0,.2)","border":f"1px solid {BORDER}","borderRadius":"8px",
                "color":WHITE,"fontFamily":"DM Sans, sans-serif","fontSize":"12px",
                "fontWeight":"700","padding":"8px 16px","cursor":"pointer"}

    def _render_watchlist(wl):
        if not wl:
            return [html.Span("All symbols — no filter applied",
                              style={"color":WHITE,"fontSize":"12px","fontStyle":"italic"})]
        return [html.Span(s, style={"background":"rgba(0,0,0,.2)","border":f"1px solid {BORDER}",
                "borderRadius":"6px","color":WHITE,"fontSize":"12px","padding":"4px 10px",
                "marginRight":"6px","marginBottom":"6px","display":"inline-block"}) for s in wl]

    def _save(uid, email, payload):
        try:
            url = f"{BACKEND_HTTP}/api/preferences/{uid}"
            r = _preqs.patch(url, json=payload, timeout=8)
            if r.status_code == 404:
                r = _preqs.post(url, json={**payload, "user_id": uid, "email": email}, timeout=8)
            if r.ok:
                return ("Saved", "teal")
            # FIX (2026-10-02): this used to always say just "Error" on any
            # non-2xx response, which hid the real cause (e.g. a missing
            # column after a migration hadn't been run yet) and made a
            # genuine save failure look identical to "nothing happened."
            try:
                detail = r.json().get("detail")
            except Exception:
                detail = None
            return (f"Error: {detail}"[:120] if detail else f"Error ({r.status_code})", "red")
        except Exception as e:
            return (f"{str(e)[:60]}", "red")


    """
    Fetches saved preferences from backend and renders with correct state.
    All buttons save instantly on click.
    """
    # Load saved preferences
    prefs = {
        "delivery_mode":     "realtime",
        "min_score":         60,
        "alert_types":       {"wyckoff":False,"gann":False,"ab_score":False,"elliott":False,"fibonacci":False},
        "watchlist":         [],
        "market_hours_only": True,
        "hurst_profile":     "MEDIUM",
        "weis_threshold":    0.5,
        "daily_report_email": False,
        "portfolio_value":   0.0,
    }

    report_pref_available = False
    report_pref_error = "Sign in to enable email." if not _auth_headers(session) else ""
    if user_id and user_id != "demo_user_001" and _auth_headers(session):
        try:
            r = _preqs.get(f"{BACKEND_HTTP}/api/preferences/{user_id}",
                           headers=_auth_headers(session), timeout=10)
            if r.ok:
                p = r.json()
                if not isinstance(p, dict):
                    raise ValueError("Invalid preferences response")
                prefs["delivery_mode"]     = p.get("delivery_mode", prefs["delivery_mode"])
                prefs["min_score"]         = p.get("min_score", prefs["min_score"])
                prefs["alert_types"]       = p.get("alert_types", prefs["alert_types"])
                prefs["watchlist"]         = p.get("watchlist", prefs["watchlist"])
                prefs["market_hours_only"] = p.get("market_hours_only", prefs["market_hours_only"])
                prefs["hurst_profile"]     = p.get("hurst_profile", prefs["hurst_profile"])
                prefs["weis_threshold"]    = p.get("weis_threshold", prefs["weis_threshold"])
                prefs["portfolio_value"]   = p.get("portfolio_value", prefs["portfolio_value"]) or 0.0
                prefs["daily_report_email"] = (p.get("alert_types") or {}).get("daily_report_email") is True if isinstance(p.get("alert_types"), dict) else False
                report_pref_available = True
            elif r.status_code == 401:
                report_pref_error = "Sign-in could not be verified. Sign out and sign in again."
            elif r.status_code == 403:
                report_pref_error = "This account cannot access its preferences. Please contact support."
            elif r.status_code == 503:
                report_pref_error = "Preferences service is unavailable. Please contact support if this continues."
            else:
                report_pref_error = f"Preferences could not load (error {r.status_code}). Please retry."
        except _preqs.RequestException:
            report_pref_error = "Preferences could not load. Check your connection and try again."
        except (ValueError, TypeError, AttributeError):
            report_pref_error = "Preferences returned an invalid response. Please contact support."

    mode     = prefs["delivery_mode"]
    types    = prefs["alert_types"]
    hours    = prefs["market_hours_only"]
    score    = prefs["min_score"]
    watchlist= prefs["watchlist"]
    hurst    = prefs["hurst_profile"]
    weis     = prefs["weis_threshold"]
    pv       = prefs["portfolio_value"]

    if isinstance(types, list):
        all_keys = ["wyckoff","gann","ab_score","elliott","fibonacci"]
        types = {k: (k in types) for k in all_keys}

    return html.Div([
        # Hidden stores for current state (set on load, updated on each save)
        dcc.Store(id="prefs-uid",        data=user_id),
        dcc.Store(id="prefs-email",      data=(session or {}).get("email","")),
        # FIX (2026-10-02): every Preferences save was failing with "Not
        # authorized to access this user's preferences" (a 403 from
        # _require_self in backend/preferences_router.py) because _save()
        # sent the PATCH/POST with no Authorization header at all. The
        # backend's get_user_id_from_request() treats a request with no
        # Bearer token as the shared demo user, which never matches the
        # real logged-in user_id in the URL -- so _require_self always
        # rejected it. The read path (the GET right above, loading this
        # tab's current values) already sent _auth_headers(session) and
        # worked fine; the write path never did. Stashing the access
        # token in its own store so the save callbacks below can build
        # the same header.
        dcc.Store(id="prefs-token",      data=(session or {}).get("access_token","")),
        dcc.Store(id="prefs-mode-cur",   data=mode),
        dcc.Store(id="prefs-types-cur",  data=types),
        dcc.Store(id="prefs-hours-cur",  data=hours),
        dcc.Store(id="prefs-score-cur",  data=score),
        dcc.Store(id="prefs-wl-cur",     data=watchlist),
        dcc.Store(id="prefs-hurst-cur",  data=hurst),
        dcc.Store(id="prefs-weis-cur",   data=weis),
        dcc.Store(id="prefs-pv-cur",     data=pv),
        dcc.Store(id="prefs-report-email-cur", data=prefs["daily_report_email"] if report_pref_available else None),

        html.Div([
            html.H2("Alert Preferences", style={"color":WHITE,"fontSize":"22px","fontWeight":"800","marginBottom":"4px"}),
            html.P("Changes save instantly.", style={"color":WHITE,"fontSize":"13px"}),
        ], style={"marginBottom":"24px"}),

        # Status message
        dcc.Loading(
            html.Div(id="prefs-status", style={"textAlign":"center","fontSize":"13px",
                     "minHeight":"24px","marginBottom":"8px","color":TEAL_DIM}),
            type="dot", color=TEAL,
        ),

        # Delivery Mode
        _card([_stitle("Delivery Mode"), _label("How often do you want alerts?"),
            html.Div([
                html.Button("Real-time",     id="pref-btn-realtime", n_clicks=0,
                            style=_on() if mode=="realtime" else _off()),
                html.Button("Hourly Digest", id="pref-btn-hourly",   n_clicks=0,
                            style=_on() if mode=="hourly"   else _off()),
                html.Button("Daily Summary", id="pref-btn-daily",    n_clicks=0,
                            style=_on() if mode=="daily"    else _off()),
            ], style={"display":"flex","flexWrap":"wrap","gap":"8px"})]),

        # Portfolio Value — drives the Portfolio tab's "Alloc." column, so a
        # position's allocation is shown as a % of your WHOLE account
        # rather than a % of capital you currently have deployed.
        _card([_stitle("Portfolio Value"),
            _label("Your total account value, used to calculate position sizing"),
            html.Div([
                dcc.Input(id="prefs-pv-input", type="number", min=0, step=100,
                    placeholder="e.g. 100000", value=(pv if pv else None),
                    style={"background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                           "borderRadius":"8px","color":WHITE,"fontFamily":"DM Mono, monospace",
                           "fontSize":"13px","padding":"10px 14px","width":"160px",
                           "marginRight":"10px"}),
                html.Button("Save", id="prefs-pv-save", n_clicks=0, style={
                    "background":TEAL_GLOW,"border":f"1px solid {BORDER_T}","borderRadius":"8px",
                    "color":TEAL_DIM,"fontFamily":"DM Sans, sans-serif","fontSize":"12px",
                    "fontWeight":"700","padding":"10px 18px","cursor":"pointer"}),
                html.Div(id="prefs-pv-status", style={"fontSize":"12px","marginLeft":"12px","color":TEAL_DIM}),
            ], style={"display":"flex","alignItems":"center","marginBottom":"8px"}),
            html.Div(
                "Example: a $100,000 portfolio with a 6% max position size caps you at "
                "$6,000 for any one trade — the Portfolio tab's Alloc. column shows each "
                "position's % of this total so you can see that at a glance." if not pv else
                f"Currently set to ${pv:,.0f}. The Portfolio tab's Alloc. column shows each "
                "open position as a % of this value.",
                style={"color":WHITE,"fontSize":"11px","marginTop":"2px"}),
        ]),

        # Report email is separate from the alert digest frequency above.
        _card([_stitle("Daily Intelligence Report"),
            html.Div("Email me the nightly report when it is saved?",
                     style={"color": WHITE, "fontSize": "13px", "marginBottom": "10px"}),
            html.Div([
                html.Button("Yes", id="pref-btn-report-email-yes", n_clicks=0,
                            disabled=not report_pref_available,
                            style=_on() if report_pref_available and prefs["daily_report_email"] else _off()),
                html.Button("No", id="pref-btn-report-email-no", n_clicks=0,
                            disabled=not report_pref_available,
                            style=_on() if report_pref_available and not prefs["daily_report_email"] else _off()),
            ], style={"display": "flex", "gap": "8px"}),
            html.Div(id="prefs-report-email-status", style={"color": TEAL_DIM,
                        "fontSize": "12px", "marginTop": "8px"},
                        children="" if report_pref_available else report_pref_error),
        ]),

        # Minimum Score
        _card([_stitle("Minimum Confluence Score"), _label("Only alert when score is at least:"),
            dcc.Slider(id="prefs-score-slider", min=0, max=100, step=5, value=score,
                marks={0:"0",25:"25",50:"50",75:"75",100:"100"},
                tooltip={"placement":"bottom","always_visible":True}),
            html.Div(style={"height":"8px"}),
            html.Div("Higher score = fewer, higher-quality alerts",
                     style={"color":WHITE,"fontSize":"11px"}),
            html.Button("Save Score", id="prefs-score-save", n_clicks=0, style={
                "marginTop":"12px","background":TEAL_GLOW,"border":f"1px solid {BORDER_T}",
                "borderRadius":"8px","color":TEAL_DIM,"fontFamily":"DM Sans, sans-serif",
                "fontSize":"12px","fontWeight":"700","padding":"8px 16px","cursor":"pointer"})]),

        # Alert Types
        _card([_stitle("Alert Types"), _label("Click to toggle — saves instantly:"),
            html.Div([
                html.Button("Structure Alerts", id="pref-btn-wyckoff",   n_clicks=0,
                            style=_on() if types.get("wyckoff")   else _off()),
                html.Button("Vector Alerts",    id="pref-btn-gann",      n_clicks=0,
                            style=_on() if types.get("gann")      else _off()),
                html.Button("Weis Setup Alerts", id="pref-btn-ab_score",  n_clicks=0,
                            style=_on() if types.get("ab_score")  else _off()),
                html.Button("Cycle Alerts",     id="pref-btn-elliott",   n_clicks=0,
                            style=_on() if types.get("elliott")   else _off()),
                html.Button("Level Alerts",     id="pref-btn-fibonacci", n_clicks=0,
                            style=_on() if types.get("fibonacci") else _off()),
            ], style={"display":"flex","flexWrap":"wrap","gap":"8px"})]),

        # Watchlist
        _card([_stitle("Watchlist"), _label("Only alert on these symbols (leave empty for all)"),
            html.Div([
                dcc.Input(id="prefs-sym-input", type="text", placeholder="e.g. AAPL", maxLength=5,
                    style={"background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                           "borderRadius":"8px","color":WHITE,"fontFamily":"DM Mono, monospace",
                           "fontSize":"13px","padding":"10px 14px","width":"160px",
                           "marginRight":"10px","textTransform":"uppercase"}),
                html.Button("Add Symbol", id="prefs-sym-add", n_clicks=0,
                    style={"background":TEAL_GLOW,"border":f"1px solid {BORDER_T}",
                           "borderRadius":"8px","color":TEAL_DIM,"fontFamily":"DM Sans, sans-serif",
                           "fontSize":"12px","fontWeight":"700","padding":"10px 18px","cursor":"pointer"}),
            ], style={"display":"flex","alignItems":"center","marginBottom":"12px"}),
            html.Div(id="prefs-wl-display", children=_render_watchlist(watchlist))]),

        # Market Hours
        _card([_stitle("Market Hours"),
            html.Div([
                html.Div([
                    html.Div("Market hours only", style={"color":WHITE,"fontSize":"13px","fontWeight":"600"}),
                    html.Div("Suppress alerts outside 9:30–4:00 PM ET",
                             style={"color":WHITE,"fontSize":"11px","marginTop":"2px"}),
                ], style={"flex":"1"}),
                html.Button("ON" if hours else "OFF", id="pref-btn-hours", n_clicks=0,
                            style=_on() if hours else _off()),
            ], style={"display":"flex","alignItems":"center","gap":"16px"})]),

        # Hurst Cycle Profile
        _card([_stitle("Hurst Cycle Profile"),
            _label("Lookback horizon for cycle timing analysis"),
            html.Div([
                html.Button("Short (90d)",   id="pref-btn-hurst-short",  n_clicks=0,
                            style=_on() if hurst=="SHORT"  else _off()),
                html.Button("Medium (1yr)",  id="pref-btn-hurst-medium", n_clicks=0,
                            style=_on() if hurst=="MEDIUM" else _off()),
                html.Button("Long (3yr)",    id="pref-btn-hurst-long",   n_clicks=0,
                            style=_on() if hurst=="LONG"   else _off()),
            ], style={"display":"flex","flexWrap":"wrap","gap":"8px"})]),

        # Weis Wave Sensitivity
        _card([_stitle("〰️ Weis Wave Sensitivity"),
            _label("Reversal threshold — lower = more sensitive"),
            dcc.Slider(id="prefs-weis-slider", min=0.1, max=3.0, step=0.1, value=weis,
                marks={0.1:"0.1%", 0.5:"0.5%", 1.0:"1.0%", 2.0:"2.0%", 3.0:"3.0%"},
                tooltip={"placement":"bottom","always_visible":True}),
            html.Div(style={"height":"8px"}),
            html.Button("Save Sensitivity", id="prefs-weis-save", n_clicks=0, style={
                "marginTop":"12px","background":TEAL_GLOW,"border":f"1px solid {BORDER_T}",
                "borderRadius":"8px","color":TEAL_DIM,"fontFamily":"DM Sans, sans-serif",
                "fontSize":"12px","fontWeight":"700","padding":"8px 16px","cursor":"pointer"})]),

    ], style={"maxWidth":"600px","margin":"0 auto","padding":"24px 16px"})


def register_preferences_callbacks(app):

    # FIX (2026-10-02): THE ACTUAL ROOT CAUSE of every "Preferences button
    # doesn't work" report today. This function was never called in
    # production until this same debugging session added the call (see the
    # register_preferences_callbacks(app) invocation near the Dash app's
    # construction) -- so this NameError was dead code and never once
    # executed, let alone caught, before now. _msg_style(...) is called 17
    # times throughout this function's callbacks but was never defined
    # anywhere in this file: every single one of them (Delivery Mode, Save
    # Score, Alert Types, Watchlist, Market Hours, Hurst Profile, Save
    # Sensitivity, Portfolio Value) raised NameError on every click,
    # exactly as soon as PR #10 activated this function -- which fails
    # completely silently in production (debug=False means no visible
    # error overlay), and happens before _save()'s requests.patch() call,
    # which is why zero network requests to the backend ever appeared in
    # the logs. Confirmed via a client-side-only diagnostic callback that
    # the click itself reached the browser correctly every time; this
    # NameError is what ate every response after that point. Daily Report
    # Email was the one preferences control that worked throughout this
    # whole investigation because it's defined as its own standalone
    # @app.callback elsewhere in this file and never calls _msg_style.
    def _msg_style(color="teal"):
        return {
            "textAlign": "center", "fontSize": "13px", "minHeight": "20px",
            "marginBottom": "24px",
            "color": {"teal": TEAL_DIM, "red": RED_DIM, "yellow": YELLOW_DIM}.get(color, WHITE),
        }

    # FIX (2026-10-02): same bug, second landmine. _on(), _off(),
    # _render_watchlist() and _save() are all referenced throughout this
    # function's callbacks (save_mode, save_types, save_watchlist,
    # save_hours, save_hurst, save_score, save_portfolio_value, etc.) but
    # were only ever defined as nested closures inside the *sibling*
    # function build_preferences_tab() above -- not visible here. Every
    # callback that reached one of these calls raised NameError (silently,
    # since debug=False in production), which is why no Preferences button
    # ever produced a status message or a network request to the backend.
    # Re-defined locally so every callback body in this function actually
    # has access to them. Kept in sync by hand with the copies in
    # build_preferences_tab() -- if one changes, update both.
    import requests as _preqs

    def _on():
        return {"background":TEAL_GLOW,"border":f"1px solid {BORDER_T}","borderRadius":"8px",
                "color":TEAL_DIM,"fontFamily":"DM Sans, sans-serif","fontSize":"12px",
                "fontWeight":"700","padding":"8px 16px","cursor":"pointer"}

    def _off():
        return {"background":"rgba(0,0,0,.2)","border":f"1px solid {BORDER}","borderRadius":"8px",
                "color":WHITE,"fontFamily":"DM Sans, sans-serif","fontSize":"12px",
                "fontWeight":"700","padding":"8px 16px","cursor":"pointer"}

    def _render_watchlist(wl):
        if not wl:
            return [html.Span("All symbols — no filter applied",
                              style={"color":WHITE,"fontSize":"12px","fontStyle":"italic"})]
        return [html.Span(s, style={"background":"rgba(0,0,0,.2)","border":f"1px solid {BORDER}",
                "borderRadius":"6px","color":WHITE,"fontSize":"12px","padding":"4px 10px",
                "marginRight":"6px","marginBottom":"6px","display":"inline-block"}) for s in wl]

    def _save(uid, email, token, payload):
        # FIX (2026-10-02): THE THIRD bug in this chain. Once the NameErrors
        # above were fixed, saves reached the backend but every single one
        # came back "Not authorized to access this user's preferences" (a
        # 403 from _require_self in backend/preferences_router.py). Cause:
        # this call sent no Authorization header at all, so the backend's
        # get_user_id_from_request() treated it as the anonymous demo user,
        # which never matches the real logged-in user_id in the URL -- an
        # automatic 403 on every save, for every user, every time. The
        # sibling GET request that loads this tab's current values (above,
        # in build_preferences_tab) already sent headers=_auth_headers(session)
        # and worked; this write path never did. Fixed by passing the
        # access token through from the new prefs-token store and sending
        # the same Bearer header here.
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            url = f"{BACKEND_HTTP}/api/preferences/{uid}"
            r = _preqs.patch(url, json=payload, headers=headers, timeout=8)
            if r.status_code == 404:
                r = _preqs.post(url, json={**payload, "user_id": uid, "email": email},
                                 headers=headers, timeout=8)
            if r.ok:
                return ("Saved", "teal")
            try:
                detail = r.json().get("detail")
            except Exception:
                detail = None
            return (f"Error: {detail}"[:120] if detail else f"Error ({r.status_code})", "red")
        except Exception as e:
            return (f"{str(e)[:60]}", "red")

    # ── Delivery mode — instant save ───────────────────────────────────────────
    @app.callback(
        Output("prefs-status","children"),
        Output("prefs-status","style"),
        Output("pref-btn-realtime","style"),
        Output("pref-btn-hourly","style"),
        Output("pref-btn-daily","style"),
        Output("prefs-mode-cur","data"),
        Input("pref-btn-realtime","n_clicks"),
        Input("pref-btn-hourly","n_clicks"),
        Input("pref-btn-daily","n_clicks"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        State("prefs-mode-cur","data"),
        prevent_initial_call=True,
    )
    def save_mode(r, h, d, uid, email, token, cur):
        ctx = callback_context
        if not ctx.triggered: return (no_update,)*6
        t = ctx.triggered[0]["prop_id"].split(".")[0]
        mode_map = {"pref-btn-realtime":"realtime","pref-btn-hourly":"hourly","pref-btn-daily":"daily"}
        mode = mode_map.get(t, cur)
        if not uid: return "Not logged in",_msg_style("yellow"),*[_on() if x==mode else _off() for x in ["realtime","hourly","daily"]],mode
        msg, color = _save(uid, email, token, {"delivery_mode": mode})
        return msg,_msg_style(color),*[_on() if x==mode else _off() for x in ["realtime","hourly","daily"]],mode

    # ── Alert types — instant save ─────────────────────────────────────────────
    @app.callback(
        Output("prefs-status","children", allow_duplicate=True),
        Output("prefs-status","style", allow_duplicate=True),
        Output("pref-btn-wyckoff","style"),
        Output("pref-btn-gann","style"),
        Output("pref-btn-ab_score","style"),
        Output("pref-btn-elliott","style"),
        Output("pref-btn-fibonacci","style"),
        Output("prefs-types-cur","data"),
        Input("pref-btn-wyckoff","n_clicks"),
        Input("pref-btn-gann","n_clicks"),
        Input("pref-btn-ab_score","n_clicks"),
        Input("pref-btn-elliott","n_clicks"),
        Input("pref-btn-fibonacci","n_clicks"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        State("prefs-types-cur","data"),
        prevent_initial_call=True,
    )
    def save_types(nw,ng,na,ne,nf, uid, email, token, types):
        ctx = callback_context
        if not ctx.triggered: return (no_update,)*8
        t = ctx.triggered[0]["prop_id"].split(".")[0]
        types = dict(types or {})
        km = {"pref-btn-wyckoff":"wyckoff","pref-btn-gann":"gann","pref-btn-ab_score":"ab_score",
              "pref-btn-elliott":"elliott","pref-btn-fibonacci":"fibonacci"}
        if t in km: types[km[t]] = not types.get(km[t], False)
        styles = [_on() if types.get(k) else _off() for k in ["wyckoff","gann","ab_score","elliott","fibonacci"]]
        if not uid: return "Not logged in",_msg_style("yellow"),*styles,types
        msg, color = _save(uid, email, token, {"alert_types": types})
        return msg,_msg_style(color),*styles,types

    # ── Market hours — instant save ────────────────────────────────────────────
    @app.callback(
        Output("prefs-status","children", allow_duplicate=True),
        Output("prefs-status","style", allow_duplicate=True),
        Output("pref-btn-hours","children"),
        Output("pref-btn-hours","style"),
        Output("prefs-hours-cur","data"),
        Input("pref-btn-hours","n_clicks"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        State("prefs-hours-cur","data"),
        prevent_initial_call=True,
    )
    def save_hours(n, uid, email, token, cur):
        new = not cur
        label = "ON" if new else "OFF"
        style = _on() if new else _off()
        if not uid: return "Not logged in",_msg_style("yellow"),label,style,new
        msg, color = _save(uid, email, token, {"market_hours_only": new})
        return msg,_msg_style(color),label,style,new

    # ── Min score — save on button click ───────────────────────────────────────
    @app.callback(
        Output("prefs-status","children", allow_duplicate=True),
        Output("prefs-status","style", allow_duplicate=True),
        Output("prefs-score-cur","data"),
        Input("prefs-score-save","n_clicks"),
        State("prefs-score-slider","value"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        prevent_initial_call=True,
    )
    def save_score(n, val, uid, email, token):
        if not uid: return "Not logged in",_msg_style("yellow"),val
        msg, color = _save(uid, email, token, {"min_score": val})
        return msg,_msg_style(color),val

    # ── Portfolio value — save on button click ─────────────────────────────────
    # NOTE (2026-10-02): this card sits well below the top-of-page
    # "prefs-status" banner, so a user saving this field and not
    # scrolling back up would see no visible response at all -- reported
    # as "the button doesn't acknowledge anything." Added a second,
    # inline status message right next to the Save button itself so
    # success/failure is visible without scrolling, in addition to (not
    # instead of) the shared banner everything else already uses.
    _PV_INLINE_COLORS = {"teal": TEAL_DIM, "red": RED_DIM, "yellow": YELLOW_DIM}

    @app.callback(
        Output("prefs-status","children", allow_duplicate=True),
        Output("prefs-status","style", allow_duplicate=True),
        Output("prefs-pv-cur","data"),
        Output("prefs-pv-status","children"),
        Output("prefs-pv-status","style"),
        Input("prefs-pv-save","n_clicks"),
        State("prefs-pv-input","value"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        prevent_initial_call=True,
    )
    def save_portfolio_value(n, val, uid, email, token):
        inline_base = {"fontSize":"12px","marginLeft":"12px"}
        if not uid:
            style = {**inline_base, "color": _PV_INLINE_COLORS["yellow"]}
            return "Not logged in",_msg_style("yellow"),val,"Not logged in",style
        try:
            val = float(val) if val not in (None, "") else 0.0
        except (TypeError, ValueError):
            style = {**inline_base, "color": _PV_INLINE_COLORS["red"]}
            return "Enter a number",_msg_style("red"),no_update,"Enter a valid number",style
        if val < 0:
            style = {**inline_base, "color": _PV_INLINE_COLORS["red"]}
            return ("Portfolio value cannot be negative",_msg_style("red"),no_update,
                     "Cannot be negative",style)
        msg, color = _save(uid, email, token, {"portfolio_value": val})
        style = {**inline_base, "color": _PV_INLINE_COLORS.get(color, WHITE)}
        inline_msg = f"Saved ${val:,.0f}" if color == "teal" else msg
        return msg,_msg_style(color),val,inline_msg,style

    # ── Hurst profile — instant save ───────────────────────────────────────────
    @app.callback(
        Output("prefs-status","children", allow_duplicate=True),
        Output("prefs-status","style", allow_duplicate=True),
        Output("pref-btn-hurst-short","style"),
        Output("pref-btn-hurst-medium","style"),
        Output("pref-btn-hurst-long","style"),
        Output("prefs-hurst-cur","data"),
        Input("pref-btn-hurst-short","n_clicks"),
        Input("pref-btn-hurst-medium","n_clicks"),
        Input("pref-btn-hurst-long","n_clicks"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        State("prefs-hurst-cur","data"),
        prevent_initial_call=True,
    )
    def save_hurst(s, m, l, uid, email, token, cur):
        ctx = callback_context
        if not ctx.triggered: return (no_update,)*6
        t = ctx.triggered[0]["prop_id"].split(".")[0]
        hmap = {"pref-btn-hurst-short":"SHORT","pref-btn-hurst-medium":"MEDIUM","pref-btn-hurst-long":"LONG"}
        hurst = hmap.get(t, cur)
        styles = [_on() if h==hurst else _off() for h in ["SHORT","MEDIUM","LONG"]]
        if not uid: return "Not logged in",_msg_style("yellow"),*styles,hurst
        msg, color = _save(uid, email, token, {"hurst_profile": hurst})
        return msg,_msg_style(color),*styles,hurst

    # ── Weis threshold — save on button click ──────────────────────────────────
    @app.callback(
        Output("prefs-status","children", allow_duplicate=True),
        Output("prefs-status","style", allow_duplicate=True),
        Output("prefs-weis-cur","data"),
        Input("prefs-weis-save","n_clicks"),
        State("prefs-weis-slider","value"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        prevent_initial_call=True,
    )
    def save_weis(n, val, uid, email, token):
        if not uid: return "Not logged in",_msg_style("yellow"),val
        msg, color = _save(uid, email, token, {"weis_threshold": val})
        return msg,_msg_style(color),val

    # ── Watchlist — add symbol and save ───────────────────────────────────────
    @app.callback(
        Output("prefs-status","children", allow_duplicate=True),
        Output("prefs-status","style", allow_duplicate=True),
        Output("prefs-wl-cur","data"),
        Output("prefs-wl-display","children"),
        Output("prefs-sym-input","value"),
        Input("prefs-sym-add","n_clicks"),
        State("prefs-sym-input","value"),
        State("prefs-wl-cur","data"),
        State("prefs-uid","data"),
        State("prefs-email","data"),
        State("prefs-token","data"),
        prevent_initial_call=True,
    )
    def add_symbol(n, sym, wl, uid, email, token):
        if not sym: return no_update,no_update,wl,_render_watchlist(wl),""
        s = sym.strip().upper()
        wl = list(wl or [])
        if s and s not in wl: wl.append(s)
        if not uid: return "Not logged in",_msg_style("yellow"),wl,_render_watchlist(wl),""
        msg, color = _save(uid, email, token, {"watchlist": wl})
        return msg,_msg_style(color),wl,_render_watchlist(wl),""

# ── Admin helpers ──────────────────────────────────────────────────────────────

# FIX: GOLD, ADMIN_EMAIL, _tile, _severity_color, and _score_bar were referenced
# below but never defined anywhere in this file -- clicking the Admin tab raised
# a NameError immediately. These are safe, minimal definitions that reuse
# existing patterns already in this file rather than introducing new ones.

GOLD = "#F5C842"

# ADMIN_EMAIL must come from an env var. If unset, default to a value that can
# never match a real session email (NOT an empty string) -- otherwise a
# session with no email set would incorrectly be treated as admin.
ADMIN_EMAIL = os.getenv("SIGMALYTIC_ADMIN_EMAIL") or "no-admin-configured@invalid"

# SECURITY FIX (2026-08-03): user wants staff (not just a single owner) to
# have admin access. The single ADMIN_EMAIL check above can't support that
# at all -- extended to also support a comma-separated list, matching the
# backend's require_admin dependency (backend/main.py) exactly, so both
# sides agree on who counts as admin/staff.
def _get_admin_emails() -> set:
    raw = os.getenv("SIGMALYTIC_ADMIN_EMAILS") or os.getenv("SIGMALYTIC_ADMIN_EMAIL") or ""
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def _admin_tile(label, value, color=None, sub=None):
    color = color or WHITE
    return html.Div([
        html.Div(label, style={"fontSize":"10px","color":WHITE,"fontWeight":"700",
                               "textTransform":"uppercase","letterSpacing":".12em","marginBottom":"6px"}),
        html.Div(value, style={"fontSize":"22px","fontWeight":"900","color":color,"lineHeight":"1"}),
        html.Div(sub,   style={"fontSize":"10px","color":WHITE,"marginTop":"4px"}) if sub else html.Div(),
    ], style={"background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
               "borderRadius":"12px","padding":"14px 16px"})


# Alias: build_admin_tab below calls this as `_tile(...)`.
_tile = _admin_tile


def _severity_color(severity):
    s = str(severity or "").upper().strip()
    if s in {"CRITICAL", "HIGH", "ERROR"}:
        return RED_DIM
    if s in {"MEDIUM", "WARNING", "WARN"}:
        return YELLOW_DIM
    if s in {"LOW", "INFO"}:
        return TEAL_DIM
    return WHITE


def _score_bar(score, width="80px"):
    try:
        pct = max(0, min(100, float(score)))
    except Exception:
        pct = 0
    color = TEAL_DIM if pct >= 70 else (YELLOW_DIM if pct >= 45 else RED_DIM)
    return html.Div(
        html.Div(style={
            "width": f"{pct}%", "height": "100%", "borderRadius": "999px",
            "background": color,
        }),
        style={
            "width": width, "height": "6px", "background": "rgba(255,255,255,.08)",
            "borderRadius": "999px", "overflow": "hidden", "marginTop": "4px",
        },
    )


# Alias: build_admin_tab below calls this as `_grade_color(...)`.
# _probability_grade_color already implements the same A/B/C/D-F mapping.
_grade_color = _probability_grade_color


def _admin_card(children, sx=None):
    s = {"background": NAVY_CARD, "border": f"1px solid {BORDER}",
         "borderRadius": "16px", "padding": "20px",
         "boxShadow": "0 8px 32px rgba(0,0,0,.32)"}
    if sx: s.update(sx)
    return html.Div(children, style=s)


def is_admin(session: dict) -> bool:
    email = (session or {}).get("email", "").strip().lower()
    return bool(email) and email in _get_admin_emails()


def build_cache_diagnostics_panel():
    """
    Shows real, measured data about the background cache-refresh system:
    which backend is active (redis vs memory), and per-key last-refresh
    timestamp/duration/success. Built so future slow-spike reports can be
    diagnosed with actual evidence instead of guessing from browser
    Network-tab timings alone.
    """
    if shared_cache is None:
        return _admin_card([
            html.Div("Cache Diagnostics", style={"color":WHITE,"fontSize":"16px","fontWeight":"900","marginBottom":"8px"}),
            html.Div("shared_cache module did not import -- caching is fully disabled.", style={"color":RED_DIM,"fontSize":"12px"}),
        ])

    try:
        diag = shared_cache.get_diagnostics()
    except Exception as e:
        return _admin_card([
            html.Div("Cache Diagnostics", style={"color":WHITE,"fontSize":"16px","fontWeight":"900","marginBottom":"8px"}),
            html.Div(f"Error reading diagnostics: {e}", style={"color":RED_DIM,"fontSize":"12px"}),
        ])

    backend = diag.get("backend", "unknown")
    backend_color = TEAL_DIM if backend == "redis" else YELLOW_DIM

    rows = []
    for key, meta in sorted(diag.get("keys", {}).items()):
        success = meta.get("last_refresh_success")
        refreshed_at = meta.get("last_refreshed_at") or "never yet"
        duration = meta.get("last_refresh_duration_ms")
        error = meta.get("last_refresh_error")

        status_color = TEAL_DIM if success else (RED_DIM if success is False else YELLOW_DIM)
        status_text = "OK" if success else ("FAILED" if success is False else "PENDING")

        rows.append(html.Div([
            html.Span(key, style={"color":WHITE,"fontSize":"11px","flex":"2","fontFamily":"DM Mono, monospace"}),
            html.Span(status_text, style={"color":status_color,"fontSize":"11px","fontWeight":"800","flex":"0.6"}),
            html.Span(refreshed_at, style={"color":TEXT,"fontSize":"11px","flex":"1.2"}),
            html.Span(f"{duration}ms" if duration is not None else "-", style={"color":TEXT,"fontSize":"11px","flex":"0.6"}),
            html.Span(error or "", style={"color":RED_DIM,"fontSize":"10px","flex":"1.5"}),
        ], style={"display":"flex","gap":"8px","padding":"6px 0","borderBottom":f"1px solid {BORDER}"}))

    return _admin_card([
        html.Div([
            html.Span("Cache Diagnostics", style={"color":WHITE,"fontSize":"16px","fontWeight":"900"}),
            html.Span(f"  backend: {backend}", style={"color":backend_color,"fontSize":"12px","fontWeight":"800","marginLeft":"10px"}),
        ], style={"marginBottom":"12px"}),
        html.Div([
            html.Span("Key", style={"color":MUTED,"fontSize":"10px","fontWeight":"800","flex":"2","textTransform":"uppercase"}),
            html.Span("Status", style={"color":MUTED,"fontSize":"10px","fontWeight":"800","flex":"0.6","textTransform":"uppercase"}),
            html.Span("Last Refreshed", style={"color":MUTED,"fontSize":"10px","fontWeight":"800","flex":"1.2","textTransform":"uppercase"}),
            html.Span("Duration", style={"color":MUTED,"fontSize":"10px","fontWeight":"800","flex":"0.6","textTransform":"uppercase"}),
            html.Span("Error", style={"color":MUTED,"fontSize":"10px","fontWeight":"800","flex":"1.5","textTransform":"uppercase"}),
        ], style={"display":"flex","gap":"8px","paddingBottom":"6px","borderBottom":f"2px solid {BORDER}"}),
        html.Div(rows if rows else [html.Div("No background-refreshed keys registered yet.", style={"color":MUTED,"fontSize":"12px","padding":"12px 0"})]),
    ])


def is_astro_owner(session: dict) -> bool:
    """Astro Research is for the owner only (ASTRO_RESEARCH_EMAILS overrides the default)."""
    raw = os.getenv("ASTRO_RESEARCH_EMAILS") or "greg.kosmala@gmail.com"
    email = (session or {}).get("email", "").strip().lower()
    return bool(email) and is_admin(session) and email in {e.strip().lower() for e in raw.split(",") if e.strip()}


def _safe_astro_tab(session: dict):
    """Never let Astro Research break the Admin page."""
    try:
        return build_astro_tab(session)
    except Exception as exc:
        return html.Div(f"Astro Research could not load: {exc}", style={"color": WHITE, "fontSize": "12px"})


def build_astro_tab(session: dict) -> html.Div:
    """Astro Research (admin only): its own entry, separate from the Admin page."""
    if not is_astro_owner(session):
        return html.Div("Astro Research is restricted to its owner.", style={"color": WHITE, "fontSize": "13px", "padding": "16px"})
    # ── Astro Research -- admin-only research tool (drafts only; nothing trades or posts). ──
    _astro_in = {"background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}", "borderRadius": "8px",
                 "padding": "8px 12px", "color": WHITE, "fontSize": "13px", "marginRight": "8px"}
    _astro_btn = {"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px", "padding": "10px 16px",
                  "fontSize": "13px", "fontWeight": "700", "cursor": "pointer", "marginRight": "8px"}
    _astro_main = _admin_card([
        html.Div("ASTRO RESEARCH", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE, "marginBottom": "6px"}),
        html.Div("Enter a date and a symbol. The tool takes that symbol's headquarters-at-IPO latitude, longitude and elevation, builds "
                 "an ephemeris report, adds the daily and weekly pivots from Alpaca bars, and turns them into Gann price and time levels and an "
                 "hourly tactical plan. Research drafts only. The second box is the date the pivot cycle starts.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"}),
        html.Div([
            dcc.Dropdown(id="astro-symbol", options=[{"label": x, "value": x} for x in ['MSFT', 'AAPL', 'AMD', 'NVDA', 'MU', 'AMZN', 'GOOGL', 'META', 'ORCL', 'IBM', 'TSLA', 'CSCO', 'DELL', 'AVGO', 'JPM', 'BRK.B', 'LLY', 'XOM', 'WMT', 'ABBV', 'COST', 'PLTR', 'BAC', 'INTC', 'MDB', 'HPE', 'WDAY', 'KEYS', 'GE', 'IWM']], value="MSFT", clearable=False,
                         style={"width": "130px", "display": "inline-block", "verticalAlign": "middle", "marginRight": "8px",
                                "color": "#0b0f14"}),
            dcc.Input(id="astro-start", type="text", placeholder="Date, e.g. 2026-10-14", debounce=False,
                      style={**_astro_in, "width": "170px"}),
            dcc.Input(id="astro-since", type="text", value="2020-01-01", debounce=False, placeholder="Pivot start",
                      style={**_astro_in, "width": "130px"}),
            html.Button("Generate report", id="astro-run-btn", n_clicks=0, style=_astro_btn),
            html.Button("Download .txt", id="astro-dl-btn", n_clicks=0, style=_astro_btn),
            dcc.Download(id="astro-download"), dcc.Store(id="astro-draft"),
            html.Button("Show symbol table", id="astro-table-btn", n_clicks=0, style=_astro_btn),
        ], style={"marginBottom": "10px"}),
        html.Div([
            dcc.Dropdown(id="astro-event", options=[{"label": "New moon", "value": "{\"kind\": \"moon_phase\", \"phase\": \"new\"}"}, {"label": "Full moon", "value": "{\"kind\": \"moon_phase\", \"phase\": \"full\"}"}, {"label": "Mercury turns retrograde", "value": "{\"kind\": \"station\", \"body\": \"Mercury\", \"to\": \"retrograde\"}"}, {"label": "Mercury turns direct", "value": "{\"kind\": \"station\", \"body\": \"Mercury\", \"to\": \"direct\"}"}, {"label": "Venus turns retrograde", "value": "{\"kind\": \"station\", \"body\": \"Venus\", \"to\": \"retrograde\"}"}, {"label": "Mars turns retrograde", "value": "{\"kind\": \"station\", \"body\": \"Mars\", \"to\": \"retrograde\"}"}, {"label": "Mars conjunct IPO Sun", "value": "{\"kind\": \"ipo_aspect\", \"body\": \"Mars\", \"natal\": \"Sun\", \"aspect\": \"conjunction\", \"orb\": 1.0}"}, {"label": "Jupiter conjunct IPO Sun", "value": "{\"kind\": \"ipo_aspect\", \"body\": \"Jupiter\", \"natal\": \"Sun\", \"aspect\": \"conjunction\", \"orb\": 1.0}"}, {"label": "Saturn conjunct IPO Sun", "value": "{\"kind\": \"ipo_aspect\", \"body\": \"Saturn\", \"natal\": \"Sun\", \"aspect\": \"conjunction\", \"orb\": 1.0}"}, {"label": "Saturn square IPO Sun", "value": "{\"kind\": \"ipo_aspect\", \"body\": \"Saturn\", \"natal\": \"Sun\", \"aspect\": \"square\", \"orb\": 1.0}"}, {"label": "Natal cycle: every N days from the listing date (N = natal vibration)", "value": "{\"kind\": \"natal_cycle\", \"unit\": \"days\", \"n\": \"natal\"}"}, {"label": "Natal cycle: every N weeks", "value": "{\"kind\": \"natal_cycle\", \"unit\": \"weeks\", \"n\": \"natal\"}"}, {"label": "Natal cycle: every N months", "value": "{\"kind\": \"natal_cycle\", \"unit\": \"months\", \"n\": \"natal\"}"}, {"label": "Natal date matrix (owner text): day counts once from the listing date", "value": "{\"kind\": \"natal_matrix\", \"mode\": \"once\"}"}, {"label": "Natal date matrix (owner text): day counts repeating", "value": "{\"kind\": \"natal_matrix\", \"mode\": \"repeating\"}"}, {"label": "Jubilee: every 49 days", "value": "{\"kind\": \"natal_cycle\", \"unit\": \"days\", \"n\": 49}"}, {"label": "Jubilee: every 49 weeks", "value": "{\"kind\": \"natal_cycle\", \"unit\": \"weeks\", \"n\": 49}"}, {"label": "Sun conjunct IPO Sun (solar return)", "value": "{\"kind\": \"ipo_aspect\", \"body\": \"Sun\", \"natal\": \"Sun\", \"aspect\": \"conjunction\", \"orb\": 1.0}"}], value='{"kind": "moon_phase", "phase": "new"}', clearable=False,
                         style={"width": "300px", "display": "inline-block", "verticalAlign": "middle", "marginRight": "8px",
                                "color": "#0b0f14"}),
            dcc.Input(id="astro-years", type="number", value=8, min=2, max=15, style={**_astro_in, "width": "80px"}),
            html.Button("Backtest event", id="astro-bt-btn", n_clicks=0, style=_astro_btn),
            html.Button("Level test", id="astro-lt-btn", n_clicks=0, style=_astro_btn),
            html.Button("Level test: bands only", id="astro-ltb-btn", n_clicks=0, style=_astro_btn),
            html.Button("Level test: split by source", id="astro-ltg-btn", n_clicks=0, style=_astro_btn),
            html.Button("Level test: each source alone", id="astro-ltf-btn", n_clicks=0, style=_astro_btn),
            html.Button("Gann Fan rules", id="astro-fan-btn", n_clicks=0, style=_astro_btn),
            dcc.Dropdown(id="astro-fan-chart", options=[{"label": "Daily (5 years)", "value": "daily"}, {"label": "Weekly (all history)", "value": "weekly"},
                                                        {"label": "Monthly (all history)", "value": "monthly"}, {"label": "4-hour (3 years)", "value": "4h"},
                                                        {"label": "2-hour (3 years)", "value": "2h"}], value="daily", clearable=False,
                         style={"width": "190px", "display": "inline-block", "verticalAlign": "middle", "marginRight": "8px", "color": "#0b0f14"}),
            html.Button("Show fan chart", id="astro-fanchart-btn", n_clicks=0, style=_astro_btn),
            html.Button("Pivot scan: Russell 1000", id="astro-pivot-btn", n_clicks=0, style=_astro_btn),
        ], style={"marginBottom": "14px"}),
        dcc.Loading(html.Div(id="astro-table-result", style={"fontSize": "12px", "color": WHITE}), type="dot", color=TEAL),
        dcc.Loading(html.Div(id="astro-bt-result", style={"fontSize": "12px", "color": WHITE}), type="dot", color=TEAL),
        dcc.Loading(html.Div(id="astro-run-result", style={"fontSize": "12px", "color": WHITE}), type="dot", color=TEAL),
    ], sx={"marginBottom": "16px"})
    if _aw_ui is None:
        return html.Div([_astro_main, html.Div("Gann Cycles timing module did not import. Check frontend/astro_wheels_ui.py.",
                                               style={"color": WHITE, "fontSize": "12px"})])
    return html.Div([_astro_main, _aw_ui.build_card(_astro_in, _astro_btn, _admin_card)])



def _voice_ms(name, default):
    try:
        return max(0, int(os.getenv(name, default)))
    except (TypeError, ValueError):
        return int(default)


def _quantum_voice_panel():
    """Sigmalytic Quantum (prototype): talk to the assistant and hear answers and the morning report.
    The conversation runs as a state machine in assets/quantum_voice.js (Ready, Listening, Processing, Speaking,
    Text only, Reconnecting, Microphone unavailable, Stopped); hands-free never depends on audio succeeding.
    Speech-to-text and the voice run on the backend (backend/voice.py). The voice is labelled as AI-generated, as
    OpenAI's usage policies require. Timings come from the frontend service's environment (data-* attributes)."""
    gold_btn = {"background": "rgba(201,162,39,.15)", "color": "#E5C66B", "border": "1px solid rgba(201,162,39,.6)",
                "borderRadius": "8px", "padding": "10px 18px", "fontSize": "13px", "fontWeight": "700",
                "cursor": "pointer", "marginRight": "8px", "marginTop": "6px"}
    plain_btn = {"background": "transparent", "color": WHITE, "border": f"1px solid {BORDER}", "borderRadius": "8px",
                 "padding": "10px 16px", "fontSize": "13px", "cursor": "pointer", "marginRight": "8px",
                 "marginTop": "6px"}
    cfg = {"data-resume-ms": _voice_ms("VOICE_RESUME_DELAY_MS", "900"),
           "data-silence-ms": _voice_ms("VOICE_SILENCE_MS", "1500"),
           "data-no-speech-ms": _voice_ms("VOICE_NO_SPEECH_MS", "10000"),
           "data-processing-timeout-ms": _voice_ms("VOICE_PROCESSING_TIMEOUT_MS", "215000"),
           "data-max-errors": _voice_ms("VOICE_MAX_CONSECUTIVE_ERRORS", "3")}
    return html.Div([
        html.Div([
            html.Span("SIGMALYTIC QUANTUM\u2122", style={
                "fontSize": "12px", "fontWeight": "800", "letterSpacing": "0.06em", "color": "#E5C66B",
                "marginRight": "12px"}),
            html.Span("\u25CF Ready", id="assistant-voice-state", style={
                "fontSize": "11.5px", "fontWeight": "700", "padding": "3px 10px", "borderRadius": "999px",
                "background": "rgba(148,163,184,.18)", "color": WHITE}),
        ], style={"display": "flex", "alignItems": "center", "marginBottom": "6px"}),
        html.Div("Push to talk: tap Talk, ask your question out loud, then tap again to send. Hands-free: switch it "
                 "on and just speak; Sigmalytic Quantum sends when you pause and listens again after each answer, "
                 "whether or not the answer could be spoken. Stop always turns the microphone off. Answers get the "
                 "same checks as typed questions; a short version is read aloud and the full answer appears above. "
                 "Prototype, admin only.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "6px", "lineHeight": "1.6"}),
        html.Div([
            html.Button("\U0001F399 Talk", id="assistant-mic-btn", n_clicks=0, style=gold_btn),
            html.Button("\u25A0 Stop", id="assistant-voice-stop", n_clicks=0, style=plain_btn),
            html.Button("\U0001F50A Speak last answer", id="assistant-speak-last-btn", n_clicks=0, style=plain_btn),
            html.Button("\u2600\ufe0f Morning report", id="assistant-voice-report-btn", n_clicks=0,
                        style=plain_btn),
            html.Button("\U0001F3A4 Reconnect microphone", id="assistant-mic-reconnect", n_clicks=0,
                        style={**gold_btn, "display": "none"}),
        ]),
        html.Div([
            dcc.Checklist(id="assistant-voice-on", value=["y"],
                          options=[{"label": " Read answers aloud", "value": "y"}],
                          style={"fontSize": "12px", "color": WHITE, "marginRight": "18px"}),
            dcc.Checklist(id="assistant-voice-handsfree", value=[],
                          options=[{"label": " Hands-free conversation", "value": "y"}],
                          style={"fontSize": "12px", "color": WHITE}),
        ], style={"display": "flex", "flexWrap": "wrap", "marginTop": "8px"}),
        dcc.Store(id="assistant-voice-recording"),
        dcc.Store(id="assistant-voice-result"),
        dcc.Store(id="assistant-voice-result-ack"),
        html.Div(id="assistant-voice-status", style={"fontSize": "12px", "color": YELLOW_DIM, "marginTop": "6px",
                                                     "minHeight": "16px"}),
        html.Div(html.Div(id="assistant-voice-level-bar", style={
            "width": "0%", "height": "100%", "background": "#E5C66B", "borderRadius": "3px",
            "transition": "width 90ms linear"}),
            title="Microphone level (hands-free)",
            style={"height": "5px", "background": "rgba(148,163,184,.18)", "borderRadius": "3px", "marginTop": "6px",
                   "maxWidth": "260px"}),
        html.Audio(id="assistant-voice-audio", controls=True, style={"width": "100%", "marginTop": "6px"}),
        html.Div("Sigmalytic Quantum\u2122 \u00b7 AI-generated voice", style={
            "fontSize": "10.5px", "color": MUTED, "marginTop": "2px"}),
    ], id="sigmalytic-quantum-panel", **cfg,
       style={"marginTop": "16px", "paddingTop": "12px", "borderTop": "1px solid rgba(201,162,39,.35)"})


# FIX (2026-11-24): the admin tab used to build and send every one of its ~20 tools at
# once (about 260 KB, plus the paper-trading tables), and the browser had to carry that
# whole page through every one-second price tick -- slow, then frozen. Now the tab opens
# as a list of folded sections; each section is built and sent only when its header is
# clicked (see _admin_lazy_load). Nothing in a folded section is fetched or polled.
ADMIN_SECTIONS = [
    ("monitor",            "Performance monitor (header, snapshot writer, anomaly flags)"),
    ("assistant",          "AI Sigmalytic Assistant"),
    ("platform_review",    "Platform review"),
    ("content_hub",        "Content Hub"),
    ("report_hub",         "Daily report → Content Hub"),
    ("report_pack",        "Top companies Report Pack"),
    ("paper",              "Paper trading (admin test account)"),
    ("catalyst",           "Multi-catalyst alignment engine"),
    ("ma_study",           "Moving average study"),
    ("astro",              "Astro research"),
    ("weis_state",         "Weis setup state preview"),
    ("radar_bars",         "Radar bars check"),
    ("radar_bar_count",    "Radar bar count"),
    ("setup",              "Setup & deployment"),
    ("journal_correction", "Journal entry correction"),
    ("subscriber_alerts",  "Send subscriber alerts"),
]


def _admin_lazy_section(key: str, title: str) -> html.Details:
    """One folded admin section. Its body is filled by _admin_lazy_load on first open."""
    return html.Details([
        html.Summary(title, id={"type": "admin-lazy-sum", "key": key},
                     style={"color": WHITE, "fontSize": "14px", "fontWeight": "900", "cursor": "pointer",
                            "padding": "2px 0"}),
        dcc.Loading(html.Div(id={"type": "admin-lazy-body", "key": key}, style={"marginTop": "12px"}),
                    type="dot", color=TEAL_DIM),
    ], open=False, style={"border": f"1px solid {BORDER}", "borderRadius": "14px", "padding": "12px 16px",
                          "background": "rgba(8,24,39,.72)"})


def build_admin_tab(session: dict, backend_url: str, section=None) -> html.Div:
    """
    Admin monitoring page. With section=None this returns only the folded section list
    (no backend calls). With a section key it builds and returns just that section.
    Returns a 403 message if not admin.
    """
    if not is_admin(session):
        return html.Div([
            html.Div("", style={"fontSize":"48px","marginBottom":"16px"}),
            html.Div("Admin Access Only", style={"fontSize":"18px","fontWeight":"800","color":WHITE}),
            html.Div("This page is only accessible to the system administrator.",
                     style={"fontSize":"13px","color":WHITE,"marginTop":"8px"}),
        ], style={"textAlign":"center","padding":"80px 20px"})

    if section is None:
        return html.Div([_admin_lazy_section(k, t) for k, t in ADMIN_SECTIONS],
                        style={"display": "flex", "flexDirection": "column", "gap": "10px"})

    # ── Fetch report from backend ─────────────────────────────────────────
    try:
        token = session.get("access_token","")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        # FIX: was `_req.get(...)` -- _req is not defined at module scope in
        # this function (it only exists as a local import inside two other,
        # unrelated functions). This module already imports requests as `req`
        # at the top of the file; use that instead.
        def _do_fetch_admin_report():
            r = req.get(f"{backend_url}/api/admin/report", headers=headers, timeout=15)
            return r.json() if r.ok else {}

        data = (
            shared_cache.get_or_fetch("/api/admin/report", _do_fetch_admin_report, ttl_seconds=90)
            if shared_cache is not None
            else _do_fetch_admin_report()
        )
    except Exception as e:
        data = {}

    # ── Setup & Deployment (merged in from the removed Setup tab) ──────────
    # Defined here, before the early-return check below, and unconditionally
    # appended in both the early-return and full-assembly paths further down
    # -- this is static config info that shouldn't depend on whether the
    # admin report data itself loads successfully.
    setup_deployment_block = _admin_card([
        html.Div("SETUP & DEPLOYMENT", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "12px"}),
        html.Pre(
            f"Frontend  : Dash (Python)  →  Render\n"
            f"Backend   : FastAPI        →  Render\n"
            f"Data      : Alpaca IEX (free) / SIP (paid)\n"
            f"WebSocket : {BACKEND_WS}/ws/{{symbol}}\n"
            f"REST      : {BACKEND_HTTP}/api/stock/{{symbol}}\n"
            f"Behavior  : {BACKEND_HTTP}/api/behavior/*\n\n"
            f"Env vars:\n"
            f"  ALPACA_API_KEY     — Alpaca key ID\n"
            f"  ALPACA_API_SECRET  — Alpaca secret\n"
            f"  BACKEND_URL        — HTTP base URL\n"
            f"  BACKEND_WS_URL     — WebSocket base URL\n"
            f"  BEHAVIOR_DB        — SQLite path (default: behavior.db)",
            style={"margin": "0", "borderRadius": "14px", "border": f"1px solid {BORDER}",
                   "background": "rgba(0,0,0,.35)", "padding": "16px", "color": TEAL_DIM,
                   "fontSize": "12px", "fontFamily": "DM Mono, monospace", "lineHeight": "1.7"}),
    ], sx={"marginBottom": "16px"})

    report_pack_block = _report_pack_build(_admin_card) if _report_pack_build else html.Div()  # Top 25 Report Pack
    paper_trading_block = _paper_build(_admin_card) if _paper_build else html.Div()  # Admin Paper Trading

    # ── Content Hub -- blog + social teaser drafts for one symbol (drafts only, nothing posts). ──
    content_hub_block = _admin_card([
        html.Div("CONTENT HUB", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE, "marginBottom": "6px"}),
        html.Div("Enter a symbol to draft a blog post for the Research & Intelligence page plus a teaser for LinkedIn, "
                 "X, Reddit, Pinterest, Facebook and TikTok. Each teaser is checked against that platform's limits and "
                 "a banned-phrase list. Nothing is posted anywhere.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"}),
        html.Div([
            dcc.Input(id="content-hub-symbol", type="text", placeholder="Symbol (e.g. AAPL)", debounce=False,
                      style={"width": "160px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}),
            html.Button("Generate drafts", id="content-hub-run-btn", n_clicks=0,
                style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                       "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer"}),
            dcc.Checklist(id="content-hub-flagship", options=[{"label": " Flagship report (pre-market macro or weekly "
                                                               "white paper): request indexing by hand", "value": "y"}],
                          value=[], style={"display": "inline-block", "marginLeft": "14px", "fontSize": "11px",
                                           "color": MUTED}),
        ], style={"marginBottom": "14px"}),
        dcc.Loading(html.Div(id="content-hub-result", style={"fontSize": "12px", "color": WHITE}),
                    type="dot", color=TEAL),
        html.Details([
            html.Summary("Check a blog post or white paper against the publishing checklist",
                         style={"color": WHITE, "fontSize": "12px", "fontWeight": "700", "cursor": "pointer"}),
            html.Div("Paste the post's HTML (and its headline and ticker if you have them). It is checked for a level-driven "
                     "headline, a two-sentence Bottom Line, 2-3 level bullets beneath every chart image, 1-2 links to "
                     "earlier Sigmalytic posts and the standard byline. Nothing is saved or posted.",
                     style={"fontSize": "11px", "color": MUTED, "margin": "8px 0", "lineHeight": "1.6"}),
            html.Div([
                dcc.Input(id="content-hub-check-title", type="text", placeholder="Headline (optional if the HTML has an H1)",
                          style={**{"width": "160px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}, "width": "420px"}),
                dcc.Input(id="content-hub-check-symbol", type="text", placeholder="Ticker (optional)", style={"width": "160px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}),
                dcc.Input(id="content-hub-check-url", type="text", placeholder="Post URL (optional)",
                          style={**{"width": "160px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}, "width": "300px"}),
            ], style={"marginBottom": "8px"}),
            dcc.Textarea(id="content-hub-check-html", placeholder="Paste the post HTML here",
                         style={"width": "100%", "height": "140px", "background": "rgba(0,0,0,.3)",
                                "border": f"1px solid {BORDER}", "borderRadius": "8px", "color": WHITE,
                                "fontSize": "12px", "padding": "8px", "fontFamily": "DM Mono, monospace"}),
            html.Div([
                html.Button("Check post", id="content-hub-check-btn", n_clicks=0,
                            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                                   "padding": "8px 14px", "fontSize": "12px", "fontWeight": "700", "cursor": "pointer"}),
                dcc.Checklist(id="content-hub-check-flagship", options=[{"label": " Flagship report", "value": "y"}],
                              value=[], style={"display": "inline-block", "marginLeft": "14px", "fontSize": "11px",
                                               "color": MUTED}),
            ], style={"marginTop": "8px"}),
            dcc.Loading(html.Div(id="content-hub-check-result", style={"fontSize": "12px", "color": WHITE,
                                                                       "marginTop": "10px"}), type="dot", color=TEAL),
        ], style={"marginTop": "14px"}),
    ], sx={"marginBottom": "16px"})

    # ── AI Sigmalytic Assistant -- plain-English questions answered by Claude from Sigmalytic's own data only. ──
    assistant_block = _admin_card([
        html.Div("AI SIGMALYTIC ASSISTANT", style={
            "fontSize": "13px", "fontWeight": "800", "letterSpacing": "0.06em", "color": "#34D399",
            "marginBottom": "6px",
            "textShadow": "0 0 6px rgba(52,211,153,.85), 0 0 14px rgba(52,211,153,.55), 0 0 28px rgba(52,211,153,.35)"}),
        html.Div("Ask a question in plain English. The AI assistant looks up Sigmalytic's latest scan, symbol levels, "
                 "setup states, RSI and stored daily reports, then answers. Attach an image, PDF, spreadsheet or "
                 "positions file to ask about it. It can suggest buying, selling or holding for your own decisions, "
                 "following your standing rules, and add a Research context section with linked sources. Numbers "
                 "about your data are checked before they are shown, and every question is logged. Admin only. "
                 "Nothing is traded, changed or posted.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"}),
        dcc.Store(id="assistant-history", storage_type="session", data=[]),
        dcc.Loading(html.Div(id="assistant-thread", style={"fontSize": "13px", "color": WHITE}),
                    type="dot", color=TEAL),
        dcc.Textarea(id="assistant-question", value="",
                     placeholder="e.g. Which semiconductor stocks broke down in the last 3 sessions?",
                     style={"width": "100%", "minHeight": "70px", "boxSizing": "border-box", "marginTop": "10px",
                            "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}", "borderRadius": "8px",
                            "padding": "10px 12px", "color": WHITE, "fontSize": "13px", "resize": "vertical"}),
        html.Div([
            dcc.Upload(id="assistant-upload", multiple=False, max_size=10 * 1024 * 1024,
                       accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,.csv,.tsv,.txt,.md,.json,.xlsx,.docx",
                       children=html.Div("Attach a file: image, PDF, CSV, Excel, Word or text (drag here or click)"),
                       style={"border": "1px dashed rgba(52,211,153,.55)", "borderRadius": "8px",
                              "padding": "9px 12px", "fontSize": "12px", "color": "#34D399", "cursor": "pointer",
                              "textAlign": "center"}),
            html.Div([
                html.Span(id="assistant-attachment-label", style={"fontSize": "12px", "color": WHITE}),
                html.Button("Remove", id="assistant-attachment-remove", n_clicks=0,
                            style={"background": "transparent", "color": MUTED, "border": f"1px solid {BORDER}",
                                   "borderRadius": "6px", "padding": "3px 10px", "fontSize": "11px",
                                   "cursor": "pointer", "marginLeft": "10px"}),
            ], id="assistant-attachment-row", style={"display": "none", "marginTop": "8px"}),
        ], style={"marginTop": "10px"}),
        html.Div([
            html.Button("Ask", id="assistant-ask-btn", n_clicks=0,
                        style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                               "padding": "10px 20px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                               "marginRight": "8px"}),
            html.Button("New conversation", id="assistant-clear-btn", n_clicks=0,
                        style={"background": "transparent", "color": WHITE, "border": f"1px solid {BORDER}",
                               "borderRadius": "8px", "padding": "10px 16px", "fontSize": "13px",
                               "cursor": "pointer"}),
        ], style={"marginTop": "10px"}),
        _quantum_voice_panel(),
    ], sx={"marginBottom": "16px", "border": "1px solid rgba(52,211,153,.55)",
           "boxShadow": "0 0 18px rgba(52,211,153,.25), 0 8px 32px rgba(0,0,0,.32)"})

    # ── Platform Review -- weekly AI review of the platform's own results, with suggested improvements. ──
    platform_review_block = _admin_card([
        html.Div("PLATFORM REVIEW", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE,
                                           "marginBottom": "6px"}),
        html.Div("Claude reads the platform's own results (signal outcomes by grade and type, the grade mix, "
                 "Content Hub runs and Assistant answers) for the last 7 days against the 28 days before, and "
                 "writes findings with suggested improvements. Every number is checked against the evidence. "
                 "Nothing in the platform is changed: each suggestion waits for your decision. Automatic runs "
                 "every Friday at 9:15 pm Eastern; Manual skips the scheduled run. Run review now works in "
                 "either mode.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"}),
        dcc.Store(id="platform-review-state", data={}),
        dcc.Interval(id="platform-review-poll", interval=15 * 1000, n_intervals=0, disabled=True),
        html.Div([
            dcc.RadioItems(id="platform-review-mode",
                           options=[{"label": " Automatic", "value": "automatic"},
                                    {"label": " Manual", "value": "manual"}],
                           value=None, inline=True,
                           inputStyle={"marginRight": "4px"},
                           labelStyle={"marginRight": "16px", "fontSize": "13px", "color": WHITE,
                                       "cursor": "pointer"}),
            html.Button("Run review now", id="platform-review-run-btn", n_clicks=0,
                        style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                               "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700",
                               "cursor": "pointer", "marginLeft": "8px"}),
        ], style={"display": "flex", "alignItems": "center", "flexWrap": "wrap", "gap": "8px",
                  "marginBottom": "10px"}),
        html.Div(id="platform-review-msg", style={"fontSize": "12px", "color": YELLOW_DIM, "marginBottom": "6px"}),
        dcc.Loading(html.Div(id="platform-review-result", style={"fontSize": "12px", "color": WHITE}),
                    type="dot", color=TEAL),
    ], sx={"marginBottom": "16px"})

    # ── Daily Report -> Content Hub: tap a symbol from a stored daily report to get the full Content Hub package
    # (blog draft, share image, platform teasers). Same backend as Content Hub; drafts only, nothing posts.
    report_hub_block = _admin_card([
        html.Div("DAILY REPORT \u2192 CONTENT HUB", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE,
                                                          "marginBottom": "6px"}),
        html.Div("The latest daily report's symbols load automatically; pick another date to switch. Tap any symbol. You get the same output as Content Hub: the blog "
                 "draft for the Research & Intelligence page, the share image and the checked teasers for every "
                 "platform. A symbol already drafted today opens instantly at no extra AI cost; use Regenerate for a "
                 "fresh draft. Nothing is posted anywhere.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"}),
        html.Div([
            dcc.Dropdown(id="report-hub-date", options=[], value=None, placeholder="Latest report", clearable=True,
                         style={"width": "190px", "display": "inline-block", "verticalAlign": "middle",
                                "marginRight": "8px", "color": "#0b0f14"}),
            html.Button("Reload", id="report-hub-load-btn", n_clicks=0,
                        style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                               "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                               "marginRight": "8px"}),
            html.Button("Regenerate last symbol", id="report-hub-regen-btn", n_clicks=0,
                        style={"background": "transparent", "color": WHITE, "border": f"1px solid {BORDER}",
                               "borderRadius": "8px", "padding": "10px 16px", "fontSize": "13px",
                               "fontWeight": "700", "cursor": "pointer"}),
        ], style={"marginBottom": "12px"}),
        dcc.Store(id="report-hub-last"),
        dcc.Loading(html.Div(id="report-hub-symbols", style={"fontSize": "12px", "color": WHITE}), type="dot", color=TEAL),
        dcc.Loading(html.Div(id="report-hub-result", style={"fontSize": "12px", "color": WHITE, "marginTop": "14px"}),
                    type="dot", color=TEAL),
    ], sx={"marginBottom": "16px"})

    # ── Moving Average Study: crossings, time spent above/below, run lengths, volume and follow-through around one
    # simple moving average, from Alpaca daily bars. Backend: /api/admin/ma-study/run. Research only.
    _ma_in = {"background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}", "borderRadius": "8px",
              "padding": "8px 12px", "color": WHITE, "fontSize": "13px", "marginRight": "8px"}
    ma_study_block = _admin_card([
        html.Div("MOVING AVERAGE STUDY", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE, "marginBottom": "6px"}),
        html.Div("Enter a symbol and an average length (default 20 days). Shows how often price crossed the average, how long "
                 "it stayed on each side, whether heavy-volume crossings lasted longer, what happened 5/10/20 days after each "
                 "cross, the average's own trend, and where the current run stands. Use Copy to paste the full result.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"}),
        html.Div([
            dcc.Input(id="ma-study-symbol", type="text", placeholder="Symbol (e.g. APP)", debounce=False,
                      style={**_ma_in, "width": "150px"}),
            dcc.Input(id="ma-study-length", type="number", value=20, min=5, max=200, style={**_ma_in, "width": "80px"}),
            dcc.Input(id="ma-study-years", type="number", value=10, min=1, max=20, style={**_ma_in, "width": "80px"}),
            html.Button("Run study", id="ma-study-run-btn", n_clicks=0,
                        style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                               "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer"}),
        ], style={"marginBottom": "14px"}),
        dcc.Loading(html.Div(id="ma-study-result", style={"fontSize": "12px", "color": WHITE}), type="dot", color=TEAL),
    ], sx={"marginBottom": "16px"})

    # ── Multi-Catalyst Alignment Engine -- earnings reactions, pre-earnings catalysts and an optional
    # keyword pre-announcement for any symbol (research only). Backend: /api/admin/catalyst-engine/run.
    _ce_in = {"background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}", "borderRadius": "8px",
              "padding": "8px 12px", "color": WHITE, "fontSize": "13px", "marginRight": "8px"}
    catalyst_engine_block = _admin_card([
        html.Div("MULTI-CATALYST ALIGNMENT ENGINE", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE,
                                                         "marginBottom": "6px"}),
        html.Div("Enter any symbol. The engine finds every earnings report in SEC filings, measures the reaction, "
                 "finds the biggest move between reports and matches it to news headlines and 8-K filings, and "
                 "checks whether the run-up (or a pre-announcement you name by keyword, e.g. \"deliveries\" for TSLA) "
                 "lined up with the earnings move. Research output only. Takes up to a minute.",
                 style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"}),
        html.Div([
            dcc.Input(id="catalyst-symbol", type="text", placeholder="Symbol (e.g. TSLA)", debounce=False,
                      style={**_ce_in, "width": "150px"}),
            dcc.Input(id="catalyst-years", type="number", value=4, min=2, max=8,
                      style={**_ce_in, "width": "70px"}),
            dcc.Input(id="catalyst-keyword", type="text", placeholder="Pre-announcement keyword (optional)",
                      debounce=False, style={**_ce_in, "width": "250px"}),
            html.Button("Run engine", id="catalyst-run-btn", n_clicks=0,
                        style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                               "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer"}),
        ], style={"marginBottom": "14px"}),
        dcc.Loading(html.Div(id="catalyst-result", style={"fontSize": "12px", "color": WHITE}), type="dot", color=TEAL),
    ], sx={"marginBottom": "16px"})

    # Astro Research: its own collapsed entry inside Admin; the builder itself re-checks admin access.
    astro_research_block = html.Details([
        html.Summary("ASTRO RESEARCH (admin only)", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE,
                                                          "cursor": "pointer", "padding": "8px 0"}),
        _safe_astro_tab(session),
    ], style={"marginBottom": "16px"}) if is_astro_owner(session) else None

    # ── Symbol Backtest -- single-symbol, full-history check against the
    # production lookup table's own profile definitions, powered by the
    # new /api/admin/symbol-backtest/{symbol} endpoint. Defined here,
    # unconditionally appended like setup_deployment_block above, so it's
    # available regardless of whether the admin report data itself loads.
    symbol_backtest_block = _admin_card([
        html.Div("SYMBOL BACKTEST", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Runs a real, single-symbol backtest against the full available "
            "Alpaca history, using the same production classification logic "
            "as the live radar scan -- for checking whether a specific "
            "profile (Compression Breakout Candidate / Compression to "
            "Expansion Attempt / 90+ Elite readiness) holds up over a longer "
            "timeframe than the current 2-year production lookup table. Can "
            "take a minute or more to run.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Div([
            dcc.Input(id="backtest-symbol", type="text", placeholder="Symbol (e.g. TDY)",
                      style={"width": "160px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}),
            dcc.Input(id="backtest-years", type="number", placeholder="Years", value=5, min=1, max=6,
                      style={"width": "80px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}),
            html.Button("Run Backtest", id="backtest-run-btn", n_clicks=0,
                style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                       "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer"}),
        ], style={"marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="backtest-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    # ── Portfolio Rankings + Decay Monitor -- same pattern as Generate
    # Report and Symbol Backtest above: real, working admin actions that
    # previously required dev tools/manual fetch() calls to trigger.
    # No symbol/date inputs needed -- both operate across the full
    # active-campaign set, not a single symbol.
    portfolio_rankings_block = _admin_card([
        html.Div("PORTFOLIO RANKINGS (Layer 4)", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Deduplicates active campaigns down to one current record per "
            "symbol, scores each on strength/analog/risk, and writes "
            "priority-banded rankings to the campaigns database. Runs "
            "across the full active-campaign set.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Button("Run Portfolio Rankings", id="portfolio-rankings-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="portfolio-rankings-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    decay_monitor_block = _admin_card([
        html.Div("DECAY MONITOR (Layer 7)", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Scores every active campaign into HEALTHY/MONITOR/WEAKENING/"
            "EXIT_CANDIDATE bands per the research's own decay methodology, "
            "and persists results back to the campaigns database.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Button("Run Decay Monitor", id="decay-monitor-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="decay-monitor-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    # ── Subscriber Alerts -- distinct from the other admin actions above:
    # this genuinely sends real emails to real subscribers, not an
    # internal-only batch operation. Clearly warned in the UI itself.
    closure_engine_block = _admin_card([
        html.Div("CLOSURE ENGINE", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Evaluates active campaigns for closure (target reached, stop "
            "hit, operator exit, timeout, or invalidation) and closes them "
            "in the campaigns database. This endpoint was already correctly "
            "wired on the backend -- just missing a way to trigger it "
            "without dev tools.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Button("Run Closure Engine", id="closure-engine-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="closure-engine-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    state_transition_block = _admin_card([
        html.Div("STATE TRANSITION ENGINE", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Computes calibrated advance/failure probabilities for every "
            "active campaign, blending each lifecycle state's base "
            "expectation with real historical rates. A direct dependency "
            "of Campaign Outcome Engine below -- run this first for "
            "genuinely calibrated results.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Button("Run State Transition Engine", id="state-transition-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="state-transition-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    campaign_outcome_block = _admin_card([
        html.Div("CAMPAIGN OUTCOME ENGINE", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Computes Expected Return using a live blend of campaign lifecycle "
            "state, operator dominance, decay, and real current evidence -- "
            "not the static historical average discussed earlier tonight. "
            "Writes results back to the campaigns database.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Button("Run Campaign Outcome Engine", id="campaign-outcome-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="campaign-outcome-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    # ARCHIVED (later session, at explicit request): moved to
    # scoreboard_tab.py alongside the archived Scoreboard tab it exists
    # to maintain -- see that file's docstring to restore.

    # ARCHIVED (later session, at explicit request): moved to
    # scoreboard_tab.py alongside the archived Scoreboard tab it exists
    # to maintain -- see that file's docstring to restore.

    journal_correction_block = _admin_card([
        html.Div("JOURNAL ENTRY CORRECTION", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "For support use when a subscriber reports a mistake in "
            "their journal entry (wrong symbol, price, or shares "
            "typed in). Deletes the specified entry so the subscriber "
            "can simply re-log a corrected one. Requires the exact "
            "journal_id -- ask the subscriber for it, or look it up "
            "via their trade history.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Div([
            dcc.Input(id="journal-delete-id", type="text", placeholder="journal_id (e.g. jrn_...)",
                      style={"width": "260px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}),
            html.Button("Delete Entry", id="journal-delete-btn", n_clicks=0,
                style={"background": RED_DIM, "color": NAVY, "border": "none", "borderRadius": "8px",
                       "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer"}),
        ], style={"marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="journal-delete-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=RED_DIM,
        ),
    ], sx={"marginBottom": "16px"})

    bme_memory_status_block = _admin_card([
        html.Div("BME MEMORY BANK STATUS", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Real, direct check of the Behavioral Memory Engine's "
            "actual current state -- how many symbols have genuinely "
            "been trained. If a symbol shows 'Deep engine confirms "
            "radar (+0.0)' on the Radar Screen, this tells you whether "
            "that's expected (the symbol simply isn't trained yet) or "
            "a real, ongoing problem (it's trained but still showing "
            "the neutral default).",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Button("Check Memory Status", id="bme-status-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="bme-status-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    operator_footprint_block = _admin_card([
        html.Div("EARLY OPERATOR FOOTPRINT REVIEW", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Real, read-only diagnostic (confirmed database-only, never "
            "called from the frontend until now) showing early Composite "
            "Operator footprint evidence across all active campaigns -- "
            "distributions by archetype, risk context, and footprint "
            "count, sorted by footprint strength.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Button("Load Footprint Review", id="operator-footprint-btn", n_clicks=0,
            style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="operator-footprint-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    enriched_campaign_table_block = _admin_card([
        html.Div("ENRICHED CAMPAIGN TABLE (7-Year ODS Evidence)", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "A real, already-built endpoint (confirmed live but never called "
            "from the frontend until now) that formally confirms Operator "
            "Dominance/Control only from direct evidence in 7 years of real "
            "price/volume history -- supply exhaustion, demand/support "
            "validation, structural location, absence of contrary failure. "
            "Fetches real Alpaca bars for each symbol, so this can take a "
            "while for larger limits.",
            style={"fontSize": "11px", "color": MUTED, "marginBottom": "14px", "lineHeight": "1.6"},
        ),
        html.Div([
            dcc.Input(id="enriched-table-limit", type="number", placeholder="Limit", value=25, min=1, max=250,
                      style={"width": "80px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                             "borderRadius": "8px", "padding": "8px 12px", "color": WHITE, "fontSize": "13px",
                             "marginRight": "8px"}),
            html.Button("Load Enriched Table", id="enriched-table-btn", n_clicks=0,
                style={"background": TEAL, "color": WHITE, "border": "none", "borderRadius": "8px",
                       "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer"}),
        ], style={"marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="enriched-table-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
    ], sx={"marginBottom": "16px"})

    subscriber_alerts_block = _admin_card([
        html.Div("SEND SUBSCRIBER ALERTS", style={"fontSize": "12px", "fontWeight": "800",
                  "color": WHITE, "marginBottom": "6px"}),
        html.Div(
            "Sends real email alerts to real subscribers for currently-active "
            "TIER_1/TIER_2 campaigns. This genuinely sends live emails -- "
            "not a preview or dry run.",
            style={"fontSize": "11px", "color": YELLOW_DIM, "marginBottom": "14px",
                   "lineHeight": "1.6", "fontWeight": "700"},
        ),
        html.Button("Send Subscriber Alerts", id="subscriber-alerts-btn", n_clicks=0,
            style={"background": RED_DIM, "color": WHITE, "border": "none", "borderRadius": "8px",
                   "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700", "cursor": "pointer",
                   "marginBottom": "14px", "marginRight": "8px"}),
        html.Button("Review Drafts", id="subscriber-alerts-preview-btn", n_clicks=0,
            style={"background": "transparent", "color": BLUE_DIM, "border": f"1px solid {BLUE_DIM}",
                   "borderRadius": "8px", "padding": "10px 16px", "fontSize": "13px", "fontWeight": "700",
                   "cursor": "pointer", "marginBottom": "14px"}),
        dcc.Loading(
            html.Div(id="subscriber-alerts-result", style={"fontSize": "12px", "color": WHITE}),
            type="dot", color=TEAL,
        ),
        dcc.Loading(
            html.Div(id="subscriber-alerts-preview-result", style={"marginTop": "12px"}),
            type="dot", color=BLUE_DIM,
        ),
    ], sx={"marginBottom": "16px"})

    if not data:
        # FIX: was `_admin_card([...])` -- _card only exists as a local nested
        # function inside build_preferences_tab and is not visible here.
        # _admin_card is the real module-level equivalent already defined above.
        no_report = _admin_card([
            html.Div("Could not load admin report.", style={"color":YELLOW_DIM,"fontSize":"14px"}),
            html.Div("Backend may be initializing. Switch tabs and come back in 30 seconds.",
                     style={"color":WHITE,"fontSize":"12px","marginTop":"8px"}),
        ], sx={"marginBottom": "16px"})
        available = {
            "assistant": assistant_block, "platform_review": platform_review_block,
            "content_hub": content_hub_block, "report_hub": report_hub_block,
            "report_pack": report_pack_block, "paper": paper_trading_block,
            "catalyst": catalyst_engine_block, "ma_study": ma_study_block,
            "astro": astro_research_block, "setup": setup_deployment_block,
            "journal_correction": journal_correction_block, "subscriber_alerts": subscriber_alerts_block,
        }
        return available.get(section, no_report)

    live          = data.get("live_stats", {})
    accuracy      = data.get("accuracy_stats", {})
    snap_health   = data.get("snapshot_health", {})
    top_scores    = data.get("top_scores", [])
    top_movers    = data.get("top_movers", [])
    anomalies     = data.get("anomalies", [])
    narrative     = data.get("narrative","—")
    regimes       = data.get("regime_distribution", {})
    generated_at  = data.get("generated_at","")

    # Format timestamp
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(generated_at.replace("Z","+00:00"))
        gen_label = dt.strftime("%b %d, %Y  %I:%M %p UTC")
    except:
        gen_label = generated_at

    # ── Header ────────────────────────────────────────────────────────────
    header = _admin_card([
        html.Div([
            html.Div([
                html.Div([
                    html.Span("", style={"fontSize":"18px"}),
                    html.Span("ADMIN PERFORMANCE MONITOR",
                              style={"fontSize":"16px","fontWeight":"900","color":GOLD,
                                     "letterSpacing":".08em"}),
                ], style={"display":"flex","alignItems":"center","gap":"8px","marginBottom":"4px"}),
                html.Div("Private · Internal Use Only · Sigmalytic Quant Corporation",
                         style={"fontSize":"11px","color":WHITE,"letterSpacing":".06em"}),
            ]),
            html.Div([
                html.Span(snap_health.get("status","—"), style={
                    "fontSize":"10px","fontWeight":"800",
                    "color": TEAL_DIM if "Active" in snap_health.get("status","") else YELLOW_DIM,
                    "border": f"1px solid {BORDER_T}","borderRadius":"999px",
                    "padding":"4px 12px","background":TEAL_GLOW,
                }),
                html.Div(f"Generated: {gen_label}",
                         style={"fontSize":"10px","color":WHITE,"marginTop":"4px","textAlign":"right"}),
            ]),
        ], style={"display":"flex","justifyContent":"space-between","alignItems":"flex-start"}),
    ], sx={"borderColor": "rgba(245,200,66,.3)", "marginBottom":"16px"})

    # ── Accuracy stats block (mirrors your PDF scoreboard) ───────────────
    hit  = accuracy.get("hit_rate", 0)
    conf = accuracy.get("conf_rate", 0)
    neut = accuracy.get("neutral_rate", 0)
    miss = accuracy.get("miss_rate", 0)
    perf_num = accuracy.get("a_grade",0)
    perf_den = accuracy.get("total",0)

    accuracy_block = _admin_card([
        html.Div("CLOSED-LOOP PERFORMANCE AUDIT",
                 style={"fontSize":"10px","fontWeight":"900","color":GOLD,
                        "letterSpacing":".2em","textTransform":"uppercase","marginBottom":"16px"}),
        html.Div([
            _tile("CONF",  f"{conf:.0f}%", TEAL_DIM,  "A-grade rate"),
            _tile("HIT",   f"{hit:.0f}%",  TEAL_DIM,  "A + B rate"),
            _tile("NEUTRAL",f"{neut:.0f}%",YELLOW_DIM,"C rate"),
            _tile("MISS",  f"{miss:.0f}%", RED_DIM,   "F rate"),
            _tile("PERF",  f"{perf_num}/{perf_den}" if perf_den else "—",
                  GOLD,   "A grades / total"),
            _tile("SYMBOLS",str(live.get("total_symbols",0)), BLUE_DIM, "in universe"),
            _tile("ARMED",  str(live.get("armed",0)),   TEAL_DIM, "live now"),
            _tile("TRIGGERED",str(live.get("triggered",0)),BLUE_DIM,"live now"),
        ], style={"display":"grid","gridTemplateColumns":"repeat(8,1fr)","gap":"10px"}),
    ], sx={"marginBottom":"16px","borderColor":"rgba(245,200,66,.2)"})

    # ── Snapshot writer health ────────────────────────────────────────────
    snap_block = _admin_card([
        html.Div([
            html.Div("SNAPSHOT WRITER", style={"fontSize":"12px","fontWeight":"800",
                      "color":WHITE,"marginBottom":"4px"}),
            html.Div([
                html.Span("Status: ", style={"color":WHITE,"fontSize":"11px"}),
                html.Span(snap_health.get("status","—"),
                          style={"color": TEAL_DIM if "Active" in snap_health.get("status","") else YELLOW_DIM,
                                 "fontWeight":"700","fontSize":"11px"}),
                html.Span("  ·  Last write: ", style={"color":WHITE,"fontSize":"11px","marginLeft":"12px"}),
                html.Span(snap_health.get("last_write","—")[:19] if snap_health.get("last_write") else "—",
                          style={"color":WHITE,"fontSize":"11px"}),
                html.Span("  ·  Writes in last 10 min: ", style={"color":WHITE,"fontSize":"11px","marginLeft":"12px"}),
                html.Span(str(snap_health.get("recent_count",0)),
                          style={"color":TEAL_DIM,"fontWeight":"700","fontSize":"11px"}),
            ]),
        ]),
    ], sx={"marginBottom":"16px","padding":"14px 20px"})

    # ── Narrative block ───────────────────────────────────────────────────
    narrative_block = _admin_card([
        html.Div("REGIME NARRATIVE", style={"fontSize":"10px","fontWeight":"900","color":GOLD,
                  "letterSpacing":".2em","marginBottom":"12px"}),
        html.Div(narrative, style={"fontSize":"14px","color":WHITE,"lineHeight":"1.7",
                                   "fontStyle":"italic"}),

        html.Div(style={"height":"16px"}),

        # Regime distribution pills
        html.Div("REGIME DISTRIBUTION", style={"fontSize":"10px","fontWeight":"700","color":WHITE,
                  "letterSpacing":".16em","marginBottom":"8px"}),
        html.Div([
            html.Div([
                html.Span(regime, style={"fontSize":"11px","fontWeight":"700","color":WHITE,
                                         "marginRight":"6px"}),
                html.Span(f"{count}", style={"fontSize":"11px","color":TEAL_DIM,"fontWeight":"900"}),
            ], style={"background":"rgba(0,0,0,.3)","border":f"1px solid {BORDER}",
                       "borderRadius":"999px","padding":"4px 12px","display":"inline-flex",
                       "alignItems":"center","marginRight":"6px","marginBottom":"4px"})
            for regime, count in sorted(regimes.items(), key=lambda x: x[1], reverse=True)
        ], style={"display":"flex","flexWrap":"wrap"}),
    ], sx={"marginBottom":"16px"})

    # ── Anomaly flags ─────────────────────────────────────────────────────
    anomaly_rows = []
    for a in anomalies:
        sev_color = _severity_color(a.get("severity","INFO"))
        anomaly_rows.append(html.Div([
            html.Span(a.get("severity",""), style={
                "fontSize":"9px","fontWeight":"900","color":sev_color,
                "border":f"1px solid {sev_color}","borderRadius":"4px",
                "padding":"2px 6px","marginRight":"10px","minWidth":"40px",
                "textAlign":"center","display":"inline-block",
            }),
            html.Span(a.get("symbol",""), style={
                "fontSize":"11px","fontWeight":"800","color":WHITE,
                "fontFamily":"monospace","marginRight":"10px","minWidth":"60px",
                "display":"inline-block",
            }),
            html.Span(a.get("message",""), style={"fontSize":"12px","color":WHITE}),
        ], style={"padding":"8px 0","borderBottom":f"1px solid {BORDER}",
                  "display":"flex","alignItems":"center"}))

    anomaly_block = _admin_card([
        html.Div([
            html.Div("ANOMALY FLAGS", style={"fontSize":"12px","fontWeight":"800","color":WHITE}),
            html.Div(f"{len(anomalies)} issues detected",
                     style={"fontSize":"11px","color": RED_DIM if anomalies else TEAL_DIM}),
        ], style={"display":"flex","justifyContent":"space-between","marginBottom":"12px"}),
        html.Div(anomaly_rows if anomaly_rows else [
            html.Div("No anomalies detected — system running clean.",
                     style={"color":TEAL_DIM,"fontSize":"13px","padding":"12px 0"})
        ]),
    ], sx={"marginBottom":"16px"})

    # ── Top 10 scores table ───────────────────────────────────────────────
    # FIX: s.get(key, 0) only falls back to 0 when the key is MISSING --
    # not when it's present with value None, which is exactly what the
    # backend's _slim() (snapshot_service.py) sends for any symbol whose
    # score/price/etc. hasn't been computed yet. That None then hit an
    # f"{x:.0f}" format spec and crashed the whole Admin tab with
    # "unsupported format string passed to NoneType.__format__". Every
    # numeric field read here now also coerces via `or 0`, so a None
    # value (key present) is caught the same as a missing key.
    def _sym_row(s):
        # Colour by the Weis direction (a short setup is not shown in green).
        sc = RED_DIM if s.get("status_direction") == "short" else TEAL_DIM
        chg   = s.get("change_pct", 0) or 0
        price = s.get("price", 0) or 0
        return html.Div([
            html.Span(s.get("symbol","") or "", style={
                "flex":"1","fontWeight":"800","fontSize":"13px","color":WHITE,
                "fontFamily":"monospace",
            }),
            html.Span(f"${price:,.2f}", style={
                "flex":"1","fontSize":"12px","color":WHITE,
            }),
            html.Span(f"{chg:+.2f}%", style={
                "flex":"1","fontSize":"12px","fontWeight":"700",
                "color": TEAL_DIM if chg >= 0 else RED_DIM,
            }),
            html.Span(
                (s.get("status") or "-") + (f" · {s.get('status_direction')}" if s.get("status_direction") and s.get("status") not in (None, "", "No setup") else ""),
                style={"flex":"2","fontSize":"11px","fontWeight":"700","color":sc,"fontFamily":"monospace"}),
        ], style={"display":"flex","alignItems":"center","gap":"12px",
                  "padding":"10px 0","borderBottom":f"1px solid {BORDER}"})

    score_table = _admin_card([
        html.Div("TOP 10 — WEIS SETUP STATE (Armed first, then relative volume)", style={"fontSize":"12px","fontWeight":"800",
                  "color":WHITE,"marginBottom":"12px"}),
        # Header
        html.Div([
            html.Span("Symbol",   style={"flex":"1","fontSize":"9px","color":WHITE,"fontWeight":"700","textTransform":"uppercase","letterSpacing":".1em"}),
            html.Span("Price",    style={"flex":"1","fontSize":"9px","color":WHITE,"fontWeight":"700","textTransform":"uppercase","letterSpacing":".1em"}),
            html.Span("Chg%",     style={"flex":"1","fontSize":"9px","color":WHITE,"fontWeight":"700","textTransform":"uppercase","letterSpacing":".1em"}),
            html.Span("Weis state", style={"flex":"2","fontSize":"9px","color":WHITE,"fontWeight":"700","textTransform":"uppercase","letterSpacing":".1em"}),
        ], style={"display":"flex","gap":"12px","paddingBottom":"8px",
                  "borderBottom":f"1px solid {BORDER}","marginBottom":"4px"}),
        html.Div([_sym_row(s) for s in top_scores]),
    ], sx={"marginBottom":"16px"})

    # ── Weis setup state preview (read-only diagnostic) ───────────────────
    weis_state_block = _admin_card([
        html.Div("WEIS SETUP STATE PREVIEW", style={"fontSize":"12px","fontWeight":"800","color":WHITE,"marginBottom":"6px"}),
        html.Div("Read-only. Runs the Weis-only setup states (spring / upthrust, with failed setups flipping to the "
                 "other side) on a live sample and shows them next to today's radar status. Swing reads daily bars "
                 "against the weekly trend. Day reads 15-minute bars against the 1-hour and daily trends. Nothing is "
                 "saved or changed; the radar score and Status are untouched. The 45 degree angle cutoff, price unit "
                 "and timeframe pairings are not from Weis. Takes about a minute.",
                 style={"fontSize":"11px","color":WHITE,"marginBottom":"10px"}),
        html.Button("Run swing preview (60 symbols)", id="btn-weis-state-swing", n_clicks=0,
                    style={"background":"transparent","border":f"1px solid {BORDER}","color":WHITE,
                           "borderRadius":"8px","padding":"6px 12px","fontSize":"11px","fontWeight":"700",
                           "cursor":"pointer","marginBottom":"10px","marginRight":"8px"}),
        html.Button("Run day preview (30 symbols)", id="btn-weis-state-day", n_clicks=0,
                    style={"background":"transparent","border":f"1px solid {BORDER}","color":WHITE,
                           "borderRadius":"8px","padding":"6px 12px","fontSize":"11px","fontWeight":"700",
                           "cursor":"pointer","marginBottom":"10px","marginRight":"8px"}),
        dcc.Loading(html.Div(id="weis-state-output"), type="default"),
    ], sx={"marginBottom":"16px"})


    # ── Radar bars vs fresh bars (read-only diagnostic) ───────────────────
    radar_bars_block = _admin_card([
        html.Div("RADAR BARS CHECK", style={"fontSize":"12px","fontWeight":"800","color":WHITE,"marginBottom":"6px"}),
        html.Div("Read-only. For 16 symbols (the 14 whose radar Status differed from the preview, plus ATI and VOYA "
                 "as controls) compares the daily bars the radar holds in memory with freshly fetched bars, and the "
                 "Weis state each produces. Nothing is saved or changed.",
                 style={"fontSize":"11px","color":WHITE,"marginBottom":"10px"}),
        html.Button("Run bars check (16 symbols)", id="btn-radar-bars-check", n_clicks=0,
                    style={"background":"transparent","border":f"1px solid {BORDER}","color":WHITE,
                           "borderRadius":"8px","padding":"6px 12px","fontSize":"11px","fontWeight":"700",
                           "cursor":"pointer","marginBottom":"10px"}),
        dcc.Loading(html.Div(id="radar-bars-check-output"), type="default"),
    ], sx={"marginBottom":"16px"})

    # ── Radar bar count (user setting) ────────────────────────────────────
    radar_bar_count_block = _admin_card([
        html.Div("RADAR BAR COUNT", style={"fontSize":"12px","fontWeight":"800","color":WHITE,"marginBottom":"6px"}),
        html.Div("How many completed daily bars the Weis state reads, for the radar Status and the swing preview. "
                 "Weis gives no number, so you set it (60 to 1000; the default is 289). It applies at the next scan, "
                 "within about a minute, with no deploy. Raising it above what the radar holds triggers a bar reload.",
                 style={"fontSize":"11px","color":WHITE,"marginBottom":"10px"}),
        dcc.Input(id="radar-bar-count-input", type="number", min=60, max=1000, step=1, value=289,
                  style={"width":"100px","marginRight":"8px","padding":"6px","fontSize":"12px"}),
        html.Button("Save", id="btn-radar-bar-count-save", n_clicks=0,
                    style={"background":"transparent","border":f"1px solid {BORDER}","color":WHITE,
                           "borderRadius":"8px","padding":"6px 12px","fontSize":"11px","fontWeight":"700",
                           "cursor":"pointer","marginRight":"8px"}),
        html.Button("Show current", id="btn-radar-bar-count-show", n_clicks=0,
                    style={"background":"transparent","border":f"1px solid {BORDER}","color":WHITE,
                           "borderRadius":"8px","padding":"6px 12px","fontSize":"11px","fontWeight":"700",
                           "cursor":"pointer"}),
        html.Div(id="radar-bar-count-message", style={"fontSize":"12px","color":WHITE,"marginTop":"8px"}),
    ], sx={"marginBottom":"16px"})

    # ── Return only the requested section (the tab opens folded) ─────────
    sections = {
        "monitor": html.Div([
            header,
            snap_block,
            html.Div([
                html.Div(anomaly_block, style={"flex":"1","minWidth":"0"}),
            ], style={"marginBottom":"0"}),
        ]),
        "assistant": assistant_block,
        "platform_review": platform_review_block,
        "content_hub": content_hub_block,
        "report_hub": report_hub_block,
        "report_pack": report_pack_block,
        "paper": paper_trading_block,
        "catalyst": catalyst_engine_block,
        "ma_study": ma_study_block,
        "astro": astro_research_block,
        "weis_state": weis_state_block,
        "radar_bars": radar_bars_block,
        "radar_bar_count": radar_bar_count_block,
        "setup": setup_deployment_block,
        "journal_correction": journal_correction_block,
        "subscriber_alerts": subscriber_alerts_block,
    }
    return sections.get(section, html.Div(f"Unknown admin section: {section}",
                                          style={"color": YELLOW_DIM, "fontSize": "12px"}))




# ── App ────────────────────────────────────────────────────────────────────────

LOGO = html.Div([
    html.Div("Σ",style={"fontSize":"28px","fontWeight":"900","color":TEAL_DIM,"lineHeight":"1",
                         "fontFamily":"Georgia, serif","marginRight":"4px","flexShrink":"0"}),
    html.Div([
        html.Span("SIGMALYTIC",style={"fontSize":"18px","fontWeight":"900","color":WHITE,"letterSpacing":".08em","lineHeight":"1"}),
        html.Span("QUANT CORPORATION",style={"fontSize":"9px","fontWeight":"700","color":TEAL_DIM,"letterSpacing":".22em","display":"block","marginTop":"2px"}),
    ]),
], style={"display":"flex","alignItems":"center","gap":"10px"})

app = dash.Dash(__name__, title="Sigmalytic Quant Corporation — Decision Intelligence",
                update_title=None, suppress_callback_exceptions=True,
                meta_tags=[{"name":"viewport","content":"width=device-width, initial-scale=1"},
                           {"name":"theme-color","content":NAVY}])
server = app.server

# Live Opportunity Center callbacks are registered once against the Dash app.
# The center itself remains dynamically rendered only when its tab is opened.
if register_live_opportunity_center_callbacks is not None:
    try:
        register_live_opportunity_center_callbacks(app)
    except Exception as _loc_callback_exc:
        print(
            f"[LIVE_OPPORTUNITY_CENTER_CALLBACK_REGISTRATION_FAIL] "
            f"{type(_loc_callback_exc).__name__}: {_loc_callback_exc}",
            flush=True,
        )

# FIX (2026-10-02): register_preferences_callbacks() was defined (further up
# in this file) but never actually called anywhere -- confirmed via a
# full-file search, and matching the exact symptom reported directly by a
# user: clicking Save Score, Save Sensitivity, Delivery Mode, Alert Types,
# Market Hours, Hurst Profile, Watchlist, and the new Portfolio Value field
# all silently did nothing, while the one Preferences control defined as its
# own standalone @app.callback outside this function (Daily Report Email
# Yes/No) worked fine. This has been dead on arrival since whenever this
# function was last touched -- every one of those controls has never worked
# in production, not just the new one added today.
try:
    register_preferences_callbacks(app)
except Exception as _prefs_callback_exc:
    print(
        f"[PREFERENCES_CALLBACK_REGISTRATION_FAIL] "
        f"{type(_prefs_callback_exc).__name__}: {_prefs_callback_exc}",
        flush=True,
    )

def _admin_section_content(key: str, session: dict):
    """Build one admin section on demand (see ADMIN_SECTIONS / _admin_lazy_section)."""
    if key == "imbalance":
        if build_imbalance_tab is None:
            return note_box("Imbalance tab module did not import. Check frontend/imbalance_tab.py.", "blue")
        return build_imbalance_tab(session=session, admin=True)
    if key == "d3f1b":
        return _build_d3f1b_controlled_persistence_lifecycle_panel(session)
    if key == "cache":
        return build_cache_diagnostics_panel()
    return build_admin_tab(session=session, backend_url=BACKEND_HTTP, section=key)


@app.callback(Output({"type": "admin-lazy-body", "key": MATCH}, "children"),
              Input({"type": "admin-lazy-sum", "key": MATCH}, "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def _admin_lazy_load(n_clicks, session):
    # Built once, on the first click that opens the section; later clicks only fold
    # and unfold it in the browser, so nothing is re-fetched.
    if not n_clicks or n_clicks > 1:
        return no_update
    session = session if isinstance(session, dict) else {}
    if not is_admin(session):
        return html.Div("Admin access only.", style={"color": YELLOW_DIM, "fontSize": "12px"})
    key = (callback_context.triggered_id or {}).get("key", "")
    try:
        return _admin_section_content(key, session)
    except Exception as e:
        return note_box(f"Could not load this section: {e}", "blue")


# ADDED (2026-08-20): "Market Radio" -- continuous, ambient spoken
# narration, browser TTS based. See the i-radio/s-radio-* component
# comments near i-clock for the full design rationale.

def _radio_narrate_market_wire(wire_data):
    """
    Turns real market-wire data (already fetched elsewhere, reused
    here -- no new backend load) into short spoken lines. Time-bucketed
    IDs (changes every 5 minutes) give a natural, predictable "periodic
    market update" cadence, like a real radio station, without needing
    any extra server-side state to track what was last announced.

    FIX (2026-08-20): wire_data is the raw list of items directly
    (confirmed against the real fetch_market_wire() callback, which
    stores payload.get("items", []) straight into s-market-wire.data)
    -- not a dict wrapping an "items" key as first assumed. Caught by
    checking the real populating callback before shipping this, not by
    trusting the assumption.
    """
    if not wire_data or not isinstance(wire_data, list):
        return []
    items = wire_data
    if not items:
        return []

    bucket = int(datetime.now(timezone.utc).timestamp() // 300)  # changes every 5 minutes
    parts = []
    for it in items:
        label = it.get("label")
        chg = it.get("change_pct")
        if label is None or chg is None:
            continue
        direction = "up" if chg >= 0 else "down"
        parts.append(f"{label} {direction} {abs(chg):.1f} percent")

    if not parts:
        return []
    text = "Market update. " + ", ".join(parts) + "."
    return [{"id": f"market_snapshot_{bucket}", "text": text}]


def _radio_state(s):
    """The radar Status (Weis setup state) when the row has one, else the old opportunity state."""
    st = s.get("status")
    if st in ("No setup", "Watching", "Setting Up", "Armed", "Avoid"):
        return st
    return str(s.get("opportunity_state") or "")


def _radio_narrate_alerts_headline(signals):
    """
    Cheap, every-30s headline: just counts, from data already fetched
    for the radar tab -- no additional backend calls. Bucketed to a
    5-minute window (same pattern as the market snapshot) so the same
    counts aren't repeated every single 30-second tick.
    """
    if not signals:
        return []
    armed = [s for s in signals if isinstance(s, dict) and "armed" in _radio_state(s).lower()]
    setting_up = [s for s in signals if isinstance(s, dict) and "setting" in _radio_state(s).lower()]
    if not armed and not setting_up:
        return []
    bucket = int(datetime.now(timezone.utc).timestamp() // 300)
    text = f"{len(armed)} symbols armed, {len(setting_up)} setting up."
    return [{"id": f"headline_{bucket}", "text": text}]


def _radio_narrate_detailed(signals):
    """
    ADDED (2026-08-20): real structural detail for the strongest
    symbols, reusing the already-live, already-tested
    /api/research/trap-door-check/{symbol} endpoint (which returns
    is_trap_door_alert, weis_exhaustion_tag, and gamma_wall_tag --
    real work verified earlier this same session, not new/unverified
    logic).

    HONEST SCOPE NOTE: Spring/Upthrust specifically live in a separate
    engine (confluence_engine.py) not yet wired into this endpoint or
    verified today -- deliberately left out of this version rather
    than bolted on unverified, given the real cost of the ordering bug
    caught earlier this session. This version covers Trap Door,
    exhaustion, and gamma-wall proximity only.

    Real per-symbol backend cost (bar fetches + PnF + live options) is
    why this only runs once every 5 minutes (gated by the caller on
    n_intervals), not every 30-second tick like the headline above --
    up to 12 of these every 30s would be real, avoidable backend load.
    """
    if not signals:
        return []

    def _safe_float_local(x, key):
        try:
            v = x.get(key)
            return float(v) if v not in (None, "") else 0.0
        except Exception:
            return 0.0

    # FIX (2026-08-20): confirmed against the real, exact ranking
    # logic the backend itself uses (backend/radar_service.py's own
    # _rank_key, which genuinely determines what order the real Radar
    # screen displays) -- previously sorted by composite_score alone,
    # which can produce a real, different "top 10" than what's
    # actually visible on the live screen. This is the SAME 4-part
    # tuple the real screen sorts by: Armed status first, then Setting
    # Up status, then readiness_score, then composite_score as the
    # final tiebreaker -- not an approximation.
    def _real_rank_key(x):
        # Same order as the backend: Weis state first, then signal strength.
        return (
            _radio_state(x) == "Armed",
            _radio_state(x) == "Setting Up",
            _safe_float_local(x, "rel_volume"),
        )

    armed = [s for s in signals if isinstance(s, dict) and "armed" in _radio_state(s).lower()]
    setting_up = [s for s in signals if isinstance(s, dict) and "setting" in _radio_state(s).lower()]
    armed.sort(key=_real_rank_key, reverse=True)
    detail_targets = armed[:10] + setting_up

    import requests as _rq
    bucket = int(datetime.now(timezone.utc).timestamp() // 300)
    items = []

    if armed:
        items.append({"id": f"top10_intro_{bucket}", "text": "Top 10 armed setups."})

    for s in detail_targets:
        symbol = s.get("symbol")
        if not symbol:
            continue
        _dir = {"long": "long", "short": "short"}.get(s.get("status_direction"))
        score_txt = f", {_dir}" if _dir else ""

        structural_bits = []
        try:
            r = _rq.get(f"{BACKEND_HTTP}/api/research/trap-door-check/{symbol}", timeout=20)
            detail = r.json() if r.ok else {}
            if detail.get("is_trap_door_alert"):
                structural_bits.append("trap door active")
            exhaustion = (detail.get("weis_exhaustion_tag") or {}).get("reading")
            if exhaustion == "EXHAUSTED":
                structural_bits.append("exhausted selling")
            elif exhaustion == "CONTESTED":
                structural_bits.append("contested volume")
            gamma = (detail.get("gamma_wall_tag") or {}).get("reading")
            if gamma == "AT_GUARD_RAIL":
                structural_bits.append("at a gamma guard rail")
        except Exception as e:
            print(f"[RADIO] detail fetch failed for {symbol}: {e}", flush=True)

        detail_txt = f" {', '.join(structural_bits)}." if structural_bits else ""
        text = f"{symbol}{score_txt}.{detail_txt}"
        items.append({"id": f"detail_{symbol}_{bucket}", "text": text})

    return items


@app.callback(
    Output("s-radio-script", "data"),
    Input("i-radio", "n_intervals"),
    State("s-radio-enabled", "data"),
    State("s-market-wire", "data"),
    prevent_initial_call=True,
)
def generate_radio_script(n_intervals, enabled, market_wire_data):
    """
    Python side of Market Radio: prepares narration TEXT only. The
    actual browser speech playback happens client-side (see the
    matching clientside_callback below) -- Dash callbacks run
    server-side and can't call the browser's speechSynthesis API
    directly, so this hands off real text through s-radio-script and
    lets JS take it from there.

    Two cadences, deliberately: the cheap market snapshot + headline
    count run every tick (30s), reusing data already being fetched
    elsewhere -- no new backend load. The expensive, real per-symbol
    structural detail (_radio_narrate_detailed) only runs once every 5
    minutes (n_intervals % 10 == 0, at interval=30s) since it makes a
    real backend call per symbol -- see that function's own docstring
    for the full reasoning.
    """
    if not enabled:
        return no_update

    import requests as _rq
    items = []
    items.extend(_radio_narrate_market_wire(market_wire_data))

    try:
        # FIX (2026-08-20): confirmed against the real Radar tab
        # (build_radar_tab) that it calls this endpoint with NO limit
        # param at all -- this call previously added ?limit=25, which
        # silently capped the radio's view of the universe far below
        # what the actual Radar screen shows. Root cause of a real,
        # reported mismatch: radio said "2 armed, 0 setting up" while
        # the real screen showed 37 armed, 13 setting up. Now matches
        # the real tab's call exactly, so counts genuinely agree.
        r = _rq.get(f"{BACKEND_HTTP}/api/radar/scores", timeout=15)
        data = r.json() if r.ok else {}
        signals = data.get("symbols") or data.get("signals") or data.get("scores") or data.get("data") or []
        if isinstance(signals, list):
            items.extend(_radio_narrate_alerts_headline(signals))
            if n_intervals % 10 == 0:
                items.extend(_radio_narrate_detailed(signals))
    except Exception as e:
        print(f"[RADIO] alert fetch failed: {e}", flush=True)

    return items


@app.callback(
    Output("s-radio-enabled", "data"),
    Output("i-radio", "disabled"),
    Output("btn-radio-toggle", "children"),
    Output("btn-radio-toggle", "style"),
    Input("btn-radio-toggle", "n_clicks"),
    State("s-radio-enabled", "data"),
    prevent_initial_call=True,
)
def toggle_radio(n_clicks, currently_enabled):
    new_state = not currently_enabled
    label = "🔊 Market Radio (On)" if new_state else "🔊 Market Radio"
    # ADDED (2026-08-20): real color feedback on the button itself --
    # green when actually narrating, red when off -- rather than only
    # a small text-label change that's easy to miss at a glance.
    base_style = {"borderRadius":"10px","cursor":"pointer","fontSize":"11px","fontWeight":"700",
                  "padding":"6px 12px","fontFamily":"DM Sans, sans-serif"}
    if new_state:
        style = {**base_style, "background":"rgba(34,197,94,.15)","border":"1px solid rgba(34,197,94,.4)","color":"#4ade80"}
    else:
        style = {**base_style, "background":"rgba(239,68,68,.1)","border":"1px solid rgba(239,68,68,.3)","color":"#f87171"}
    return new_state, (not new_state), label, style


# ADDED (2026-08-21): Morning Report -- see the layout comments near
# morning-report-admin-panel / btn-morning-report-play for the full
# design rationale (real macro/news content, admin-pasted since no
# automated news source exists, playback independent of the ambient
# radio's own on/off state).

@app.callback(
    Output("morning-report-admin-panel", "style"),
    Input("s-session", "data"),
)
def toggle_morning_report_admin_visibility(session):
    base = {"width": "100%", "marginBottom": "8px"}
    return {**base, "display": "block"} if is_admin(session) else {**base, "display": "none"}


@app.callback(
    Output("weis-state-output", "children"),
    Input("btn-weis-state-swing", "n_clicks"),
    Input("btn-weis-state-day", "n_clicks"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def run_weis_state_preview(n_swing, n_day, session):
    trig = callback_context.triggered_id
    if trig not in ("btn-weis-state-swing", "btn-weis-state-day"):
        return no_update
    if not is_admin(session):
        return "Admin access required."
    mode, limit = ("day", 30) if trig == "btn-weis-state-day" else ("swing", 60)
    try:
        r = req.get(f"{BACKEND_HTTP}/api/admin/weis-state-preview", params={"mode": mode, "limit": limit},
                    headers=_auth_headers(session), timeout=170)
        if not r.ok:
            return f"The preview failed: HTTP {r.status_code}"
        if render_weis_state_preview is None:
            return "Result view did not import. Check frontend/weis_state_preview_view.py."
        return render_weis_state_preview(r.json())
    except Exception as exc:
        return f"Could not run the preview: {exc}"


RADAR_BARS_CHECK_SYMBOLS = "HUM,NIQ,TRV,ALSN,MKL,WPC,SNDK,GM,JAN,SHC,IONQ,CCL,XEL,P,ATI,VOYA"


@app.callback(
    Output("radar-bar-count-message", "children"),
    Output("radar-bar-count-input", "value"),
    Input("btn-radar-bar-count-save", "n_clicks"),
    Input("btn-radar-bar-count-show", "n_clicks"),
    State("radar-bar-count-input", "value"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def radar_bar_count_setting(n_save, n_show, value, session):
    trig = callback_context.triggered_id
    if trig not in ("btn-radar-bar-count-save", "btn-radar-bar-count-show"):
        return no_update, no_update
    if not is_admin(session):
        return "Admin access required.", no_update
    url = f"{BACKEND_HTTP}/api/admin/radar-bar-count"
    try:
        if trig == "btn-radar-bar-count-save":
            r = req.post(url, json={"bar_count": value}, headers=_auth_headers(session), timeout=20)
            if not r.ok:
                try:
                    detail = r.json().get("detail")
                except Exception:
                    detail = f"HTTP {r.status_code}"
                return f"Not saved: {detail}", no_update
            n = r.json().get("bar_count")
            return f"Saved. The radar and the preview now read the last {n} completed daily bars.", n
        r = req.get(url, headers=_auth_headers(session), timeout=20)
        if not r.ok:
            return f"Could not read the setting: HTTP {r.status_code}", no_update
        n = r.json().get("bar_count")
        return f"Current setting: {n} completed daily bars.", n
    except Exception as exc:
        return f"Could not reach the setting: {exc}", no_update


@app.callback(
    Output("radar-bars-check-output", "children"),
    Input("btn-radar-bars-check", "n_clicks"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def run_radar_bars_check(n_clicks, session):
    if callback_context.triggered_id != "btn-radar-bars-check":
        return no_update
    if not is_admin(session):
        return "Admin access required."
    try:
        r = req.get(f"{BACKEND_HTTP}/api/admin/radar-bars-check", params={"symbols": RADAR_BARS_CHECK_SYMBOLS},
                    headers=_auth_headers(session), timeout=120)
        if not r.ok:
            return f"The check failed: HTTP {r.status_code}"
        if render_radar_bars_check is None:
            return "Result view did not import. Check frontend/radar_bars_check_view.py."
        return render_radar_bars_check(r.json())
    except Exception as exc:
        return f"Could not run the check: {exc}"


# ADDED (2026-08-25): Weis Radar manual "Run Scan Now" trigger --
# same enqueue-then-poll pattern already proven for Generate Report.
@app.callback(
    Output("weis-radar-run-message", "children"),
    Output("i-weis-radar-poll", "disabled"),
    Input("btn-run-weis-radar", "n_clicks"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def handle_run_weis_radar(n_clicks, session):
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/weis-radar/run-now",
                      headers=_auth_headers(session), timeout=15)
        payload = r.json() if r.ok else {"ok": False, "error": f"HTTP {r.status_code}"}
        if payload.get("ok"):
            return "Scan started -- this can take several minutes for the full Russell 1000.", False
        return f"Could not start scan: {payload.get('error', 'unknown error')}", True
    except Exception as exc:
        return f"Could not reach the backend: {exc}", True


@app.callback(
    Output("weis-radar-run-message", "children", allow_duplicate=True),
    Output("i-weis-radar-poll", "disabled", allow_duplicate=True),
    Output("s-weis-radar-refresh", "data"),
    Input("i-weis-radar-poll", "n_intervals"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def poll_weis_radar_status(n_intervals, session):
    """Same 4s polling pattern as Reports' own status check, capped at
    ~200 polls (~13 minutes) since a full Russell 1000 scan genuinely
    takes longer than a report generation does."""
    try:
        r = req.get(f"{BACKEND_HTTP}/api/admin/weis-radar/status",
                     headers=_auth_headers(session), timeout=15)
        payload = r.json() if r.ok else {"status": "unknown"}
    except Exception:
        payload = {"status": "unknown"}

    status = payload.get("status", "unknown")
    if status == "done":
        # Tell the page to reload the latest scan results by itself (see render_main's weis_radar branch).
        note = f"Scan complete -- {payload.get('hits', 0)} hits out of {payload.get('scanned', 0)} scanned. Results below are updated."
        return note, True, {"note": note, "ts": time.time()}
    if status == "error":
        return f"Scan failed: {payload.get('error', 'unknown error')}", True, no_update
    if n_intervals and n_intervals >= 200:
        return "Lost track of the scan's progress. Check Render logs, or refresh in a few minutes.", True, no_update
    return f"Scanning... ({(n_intervals or 0) * 4}s elapsed)", no_update, no_update


@app.callback(
    Output("weis-radar-config-alert-signals", "options"),
    Output("weis-radar-config-alert-signals", "value"),
    Input("weis-radar-config-display-signals", "value"),
    State("weis-radar-config-alert-signals", "value"),
    prevent_initial_call=True,
)
def sync_weis_radar_alert_choices(display_signals, alert_signals):
    selected = set(display_signals or [])
    options = [option for option in WEIS_RADAR_SIGNAL_OPTIONS if option["value"] in selected]
    values = [signal for signal in (alert_signals or []) if signal in selected]
    return options, values


@app.callback(
    Output("weis-radar-config-lookback-label", "children"),
    Output("weis-radar-config-lookback", "max"),
    Output("weis-radar-config-lookback", "value"),
    Input("weis-radar-config-timeframe", "value"),
    State("s-weis-radar-lookback-limits", "data"),
    State("weis-radar-config-lookback", "value"),
    prevent_initial_call=True,
)
def sync_weis_radar_lookback_limit(timeframe, lookback_limits, current_lookback):
    limits = lookback_limits or {}
    maximum = int(limits.get(timeframe, 500))
    try:
        value = max(10, min(maximum, int(current_lookback or 252)))
    except (TypeError, ValueError):
        value = min(252, maximum)
    return f"Lookback bars (10–{maximum:,})", maximum, value


@app.callback(
    Output("weis-radar-chart-lookback", "options"),
    Output("weis-radar-chart-lookback", "value"),
    Input("weis-radar-chart-timeframe", "value"),
    State("weis-radar-chart-lookback", "value"),
    prevent_initial_call=True,
)
def sync_weis_radar_chart_lookbacks(timeframe, current_lookback):
    maximum = WEIS_RADAR_LOOKBACK_LIMITS.get(timeframe, 500)
    try:
        value = max(60, min(maximum, int(current_lookback or 252)))
    except (TypeError, ValueError):
        value = min(252, maximum)
    options = _weis_radar_lookback_options(timeframe)
    option_values = {option["value"] for option in options}
    if value not in option_values:
        options.append({"label": f"{value:,} bars", "value": value})
        options.sort(key=lambda option: option["value"])
    return options, value


@app.callback(
    Output("weis-radar-config-message", "children"),
    Input("btn-save-weis-radar-config", "n_clicks"),
    State("weis-radar-config-display-signals", "value"),
    State("weis-radar-config-timeframe", "value"),
    State("weis-radar-config-lookback", "value"),
    State("weis-radar-config-alert-signals", "value"),
    State("weis-radar-config-channels", "value"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def save_weis_radar_config(
    n_clicks, display_signals, timeframe, lookback, alert_signals, channels, session
):
    if not is_admin(session):
        return "Admin access is required to change the production scan."
    if not display_signals:
        return "Select at least one signal to display."

    payload = {
        "display_signals": list(display_signals),
        "timeframe": timeframe,
        "lookback": int(lookback or 252),
        "alert_signals": list(alert_signals or []),
        "email_enabled": "email" in (channels or []),
        "sms_enabled": "sms" in (channels or []),
    }
    try:
        response = req.post(
            f"{BACKEND_HTTP}/api/radar/config",
            json=payload,
            headers=_auth_headers(session),
            timeout=15,
        )
        result = response.json()
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

    if not response.ok or not result.get("ok"):
        return f"Settings were not saved: {result.get('error') or result.get('detail') or f'HTTP {response.status_code}'}"
    return "Settings saved permanently. Click Run Scan Now to apply them immediately."


def _build_weis_radar_chart_html(chart_data, ma_period=20):
    """
    REPLACED (later session): this chart no longer builds a server-side
    Plotly go.Figure at all. Per explicit request, the standalone
    vibration-wave test tool (already validated against real AAPL data
    and separately screenshotted working in production with real
    Call/Put Wall/Gamma Flip values) IS the chart now, not an
    approximation of it rebuilt through Dash/Plotly's Python layer.

    This function fetches nothing itself -- it takes the same
    chart_data dict the old _build_weis_radar_chart_figure() consumed
    (bars/hits/call_wall/put_wall/gamma_flip, already fetched server-
    side by show_weis_radar_chart()) and bakes it as embedded JSON into
    a complete, self-contained HTML document -- the exact tool, with
    live data instead of the AAPL test file. This avoids needing CORS
    on the backend for browser-side fetches: the trusted Dash server
    still does the actual data fetch, then hands the result to the
    browser as an iframe's srcDoc.

    All annotation controls (vibration slider, Line 1/2, Secondary
    Channels, S/R, Effort/Result, wall toggles, volume-MA period, zoom)
    are now self-contained INSIDE this HTML, recomputing entirely
    client-side with no further Dash round-trip -- matching the
    standalone tool's actual behavior exactly, not a Dash-styled
    approximation of it. Only a fresh symbol/timeframe/lookback/MA
    request re-fetches from the backend and rebuilds this whole
    document; every other interaction (dragging the vibration slider,
    typing a trendline date, toggling a wall) is instant, client-side,
    and mirrors the reference tool exactly because it IS the reference
    tool's code.

    Pattern hits (Spring/Upthrust/Breakout/Breakdown/Building) from the
    existing Weis Radar scan are ported into this template's own JS
    (see PATTERN_COLORS/SUPPORT_TYPES in the embedded template) so that
    functionality carries over unchanged rather than being lost in the
    replacement.

    Cross-checked directly against real AAPL data before this was
    considered done: with the same embedded bars, this template's own
    JS reproduces the exact pivot count (84 at 4% vibration), the
    exact trendline extension values, S/R level count (21), and
    effort/result callout count (8) already validated for the
    standalone tool -- confirming the port introduced no drift.
    """
    bars = chart_data.get("bars", [])
    hits = chart_data.get("hits", [])
    symbol = chart_data.get("symbol", "")
    call_wall = chart_data.get("call_wall")
    put_wall = chart_data.get("put_wall")
    gamma_flip = chart_data.get("gamma_flip")

    # Bars only need date/open/high/low/close/volume for this chart --
    # the old wave_dir/cumulative_volume fields (confirmed-reversal
    # method) are no longer read anywhere in the new template, since
    # the vibration ZigZag computes its own wave/volume entirely
    # client-side.
    bars_for_js = [
        {"date": b["date"], "open": b["open"], "high": b["high"],
         "low": b["low"], "close": b["close"], "volume": b["volume"]}
        for b in bars
    ]
    hits_for_js = [
        {"type": h.get("type"), "level": h.get("level"), "date": h.get("date")}
        for h in hits
    ]
    # weis_lines.py (PR #15) output, if the backend chart endpoint
    # computed it successfully -- passed through as-is (already JSON-
    # serializable via its own *_records() helpers). None when the
    # backend's own weis_lines block failed or was unavailable; the
    # client-side code below treats that the same as "no data yet"
    # and simply doesn't draw those layers, same degrade pattern as
    # the existing call_wall/put_wall/gamma_flip fields.
    weis_lines_data = chart_data.get("weis_lines")
    trend_boxes_data = chart_data.get("trend_boxes")   # None when no active breakout/breakdown

    def wall_fields(value):
        if value is None:
            return "", "0", '<span class="missing-note">not available</span>'
        return "checked", f"{value:g}", ""

    call_checked, call_value, call_note = wall_fields(call_wall)
    put_checked, put_value, put_note = wall_fields(put_wall)
    gamma_checked, gamma_value, gamma_note = wall_fields(gamma_flip)

    html_doc = _WEIS_RADAR_CHART_TEMPLATE
    html_doc = html_doc.replace("__SYMBOL_JSON__", json.dumps(str(symbol)))
    html_doc = html_doc.replace("__SYMBOL__", symbol)
    html_doc = html_doc.replace("__TIMEFRAME_LABEL__", str(chart_data.get("timeframe") or "5m"))
    html_doc = html_doc.replace("__TIMEFRAME__", json.dumps(chart_data.get("timeframe") or "5m"))
    html_doc = html_doc.replace("__SESSION_HOURS__", json.dumps(chart_data.get("session_hours") or "all"))
    html_doc = html_doc.replace("__MA_PERIOD__", str(int(ma_period) if ma_period else 20))
    html_doc = html_doc.replace("__BARS_JSON__", json.dumps(bars_for_js))
    html_doc = html_doc.replace("__HITS_JSON__", json.dumps(hits_for_js))
    html_doc = html_doc.replace("__WEIS_LINES_JSON__", json.dumps(weis_lines_data))
    html_doc = html_doc.replace("__TREND_BOXES_JSON__", json.dumps(trend_boxes_data))
    html_doc = html_doc.replace("__CALL_WALL_CHECKED__", call_checked)
    html_doc = html_doc.replace("__CALL_WALL_VALUE__", call_value)
    html_doc = html_doc.replace("__CALL_WALL_NOTE__", call_note)
    html_doc = html_doc.replace("__PUT_WALL_CHECKED__", put_checked)
    html_doc = html_doc.replace("__PUT_WALL_VALUE__", put_value)
    html_doc = html_doc.replace("__PUT_WALL_NOTE__", put_note)
    html_doc = html_doc.replace("__GAMMA_FLIP_CHECKED__", gamma_checked)
    html_doc = html_doc.replace("__GAMMA_FLIP_VALUE__", gamma_value)
    html_doc = html_doc.replace("__GAMMA_FLIP_NOTE__", gamma_note)
    return html_doc


# The standalone vibration-wave chart tool, embedded verbatim as a
# template string. Dynamic values (__SYMBOL__, __BARS_JSON__, etc.) are
# filled in by _build_weis_radar_chart_html() above via simple string
# replacement -- not an f-string, since the template's own JS is full
# of literal {} braces that would otherwise need escaping throughout.
_WEIS_RADAR_CHART_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>__SYMBOL__ Weis Radar Chart</title>
<script src="https://cdn.jsdelivr.net/npm/plotly.js@2.32.0/dist/plotly.min.js"></script>
<style>
  html { overflow:auto; }
  body { font-family: -apple-system, Segoe UI, Roboto, Arial, sans-serif; background:#0b0f14; color:#e6e9ee; margin:0; padding:16px; box-sizing:border-box; overflow:auto; }
  html:fullscreen, html:fullscreen body { width:100%; height:100%; }
  #chartSettings { background:#121821; border:1px solid #232c38; border-radius:7px; margin-bottom:4px; }
  #chartSettings summary { cursor:pointer; padding:5px 9px; color:#dbeafe; font-size:11px; font-weight:700; }
  .controls { display:flex; flex-wrap:wrap; gap:18px; align-items:flex-end; background:#121821; border:1px solid #232c38; border-radius:10px; padding:14px 16px; margin-bottom:14px; }
  .ctrl { display:flex; flex-direction:column; gap:4px; }
  .ctrl label { font-size:11px; text-transform:uppercase; letter-spacing:.04em; color:#8b98a5; }
  .ctrl input[type=number] { width:90px; background:#0b0f14; border:1px solid #2a3441; color:#e6e9ee; padding:6px 8px; border-radius:6px; }
  .ctrl input[type=range] { width:160px; }
  .ctrl input[type=text] { background:#0b0f14; border:1px solid #2a3441; color:#e6e9ee; padding:6px 8px; border-radius:6px; }
  .ctrl select { background:#0b0f14; border:1px solid #2a3441; color:#e6e9ee; padding:6px 8px; border-radius:6px; }
  .radio-group { display:flex; flex-wrap:wrap; gap:10px; font-size:13px; }
  .vibval { font-weight:600; color:#7ee787; min-width:34px; display:inline-block; }
  .stats { display:flex; gap:22px; font-size:12px; color:#a9b4bf; margin:10px 2px 4px 2px; flex-wrap:wrap; }
  .stats b { color:#e6e9ee; }
  .legend-note { font-size:12px; color:#8b98a5; margin-top:6px; }
  #chart { width:100%; min-width:0; }
  #chartHost { position:relative; width:100%; }
  .volume-ladder { position:absolute; right:0; width:76px; z-index:3; cursor:ns-resize;
    touch-action:none; background:transparent; border-left:1px solid transparent; box-sizing:border-box; }
  .volume-ladder:hover, .volume-ladder:focus-visible { background:rgba(74,222,128,.1); border-left-color:#4ade80; outline:none; }
  .volume-ladder span { opacity:0; transition:opacity .15s;}
  .volume-ladder:hover span, .volume-ladder:focus-visible span { opacity:1; }
  .volume-ladder span { position:absolute; top:3px; right:4px; padding:2px 4px; border-radius:3px;
    font-size:10px; color:#dbeafe; background:#193d37; pointer-events:none; }
  .missing-note { font-size:11px; color:#5c6773; font-style:italic; }
  .calibration-box { background:#101722; border:1px solid #2b3b4e; border-radius:8px; padding:10px 12px; margin:0 0 12px 0; font-size:12px; color:#a9b4bf; display:none; }
  .calibration-box b { color:#e6e9ee; }
  .calib-high { color:#4ade80; font-weight:700; }
  .calib-medium { color:#facc15; font-weight:700; }
  .calib-low { color:#f87171; font-weight:700; }
  .calib-btn { background:#17324f; border:1px solid #2f6aa3; color:#dbeafe; padding:7px 10px; border-radius:6px; font-weight:700; font-size:12px; cursor:pointer; }
  .calib-btn:disabled { opacity:.45; cursor:not-allowed; }
</style>
</head>
<body>

<div id="chartActions" style="display:flex;gap:8px;align-items:center;justify-content:space-between;font-size:11px;min-height:26px;">
  <span><b>__SYMBOL__</b> · __TIMEFRAME_LABEL__ · <span id="sessionCaption">Regular hours</span></span>
  <button type="button" id="fullscreenBtn" style="background:#193d37;color:#dbeafe;border:1px solid #366c5d;border-radius:5px;padding:3px 9px;cursor:pointer;">⛶ Full screen</button>
</div>
<details id="chartSettings">
<summary>⚙ Settings, studies and annotations (click to open)</summary>
<div class="controls">
  <div class="ctrl" style="border-right:1px solid #2a3441; padding-right:18px;">
    <label>Symbol</label>
    <input type="text" id="symbolInput" value="__SYMBOL__" readonly style="width:100px; text-transform:uppercase;">
  </div>
  <div class="ctrl" style="border-right:1px solid #2a3441; padding-right:18px;">
    <label>Data</label>
    <span style="font-size:13px; color:#7ee787; font-weight:700; padding:6px 0;">Live Alpaca feed</span>
    <span style="font-size:11px; color:#8b98a5;">__TIMEFRAME_LABEL__</span>
  </div>
  <div class="ctrl" style="justify-content:flex-end;">
    <button id="generateReportBtn" style="background:#1f6feb; border:none; color:#fff; padding:10px 20px;
             border-radius:6px; font-weight:700; font-size:13px; cursor:pointer;">Generate Report</button>
    <span id="reportStatus" style="font-size:11px; color:#8b98a5; margin-top:4px;"></span>
  </div>
  <div class="ctrl">
    <label>Vibration (% reversal)</label>
    <div style="display:flex; align-items:center; gap:8px;">
      <input type="range" id="vibSlider" min="0.1" max="20" step="0.1" value="4">
      <input type="number" id="vibNumber" min="0.01" max="100" step="0.01" value="4"
             style="width:66px; background:#0b0f14; border:1px solid #2a3441; color:#e6e9ee; padding:5px 6px; border-radius:6px;">
      <span class="vibval" id="vibVal">4%</span>
    </div>
  </div>

  <div class="ctrl" style="min-width:260px;">
    <label>Vibration selection</label>
    <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
      <select id="vibrationMode">
        <option value="auto" selected>Empirical Auto</option>
        <option value="manual">Manual Override</option>
      </select>
      <button id="calibrateBtn" class="calib-btn" disabled>Calibrate from History</button>
    </div>
    <span id="calibrationStatus" style="font-size:11px; color:#8b98a5; margin-top:4px;">Auto-calibrates after data is activated.</span>
  </div>

  <div class="ctrl">
    <label>Wave volume mode</label>
    <div class="radio-group">
      <label><input type="radio" name="volmode" value="total" checked> Total</label>
      <label><input type="radio" name="volmode" value="average"> Average</label>
    </div>
  </div>

  <div class="ctrl">
    <label>Daily volume MA period</label>
    <input type="number" id="volMaPeriod" value="__MA_PERIOD__" min="1" max="200" step="1" style="width:70px;">
  </div>

  <div class="ctrl">
    <label><input type="checkbox" id="showCallWall" __CALL_WALL_CHECKED__> Call Wall</label>
    <input type="number" id="callWall" value="__CALL_WALL_VALUE__" step="0.5">
    __CALL_WALL_NOTE__
  </div>
  <div class="ctrl">
    <label><input type="checkbox" id="showPutWall" __PUT_WALL_CHECKED__> Put Wall</label>
    <input type="number" id="putWall" value="__PUT_WALL_VALUE__" step="0.5">
    __PUT_WALL_NOTE__
  </div>
  <div class="ctrl">
    <label><input type="checkbox" id="showGammaFlip" __GAMMA_FLIP_CHECKED__> Gamma Flip Point</label>
    <input type="number" id="gammaFlip" value="__GAMMA_FLIP_VALUE__" step="0.01">
    __GAMMA_FLIP_NOTE__
  </div>

  <div class="ctrl">
    <label>Annotation layers</label>
    <div class="radio-group">
      <label><input type="checkbox" id="showSecUpper"> Sec. Channel Upper</label>
      <label><input type="checkbox" id="showSecLower"> Sec. Channel Lower</label>
      <label><input type="checkbox" id="showSR"> S/R levels</label>
      <label><input type="checkbox" id="showEffort"> Effort/Result</label>
      <label><input type="checkbox" id="showSOSSOW"> SOS/SOW</label>
      <label><input type="checkbox" id="showSOT"> Shortening of Thrust</label>
      <label><input type="checkbox" id="showEOM"> Ease of Movement</label>
      <label><input type="checkbox" id="showMOC"> Meaning of Close</label>
      <label><input type="checkbox" id="showAbsorption"> Absorption</label>
      <label><input type="checkbox" id="showManualLine1"> Line 1</label>
      <label><input type="checkbox" id="showManualLine2"> Line 2</label>
    </div>
  </div>

  <div class="ctrl">
    <label>Line 1 (resistance, pink): type / from / to</label>
    <div style="display:flex; gap:6px;">
      <select id="manualType1">
        <option value="H" selected>High</option>
        <option value="L">Low</option>
      </select>
      <input type="text" id="manualDate1a" placeholder="YYYY-MM-DD" style="width:100px;">
      <input type="text" id="manualDate1b" placeholder="YYYY-MM-DD" style="width:100px;">
    </div>
  </div>

  <div class="ctrl">
    <label>Line 2 (support, cyan): type / from / to</label>
    <div style="display:flex; gap:6px;">
      <select id="manualType2">
        <option value="H">High</option>
        <option value="L" selected>Low</option>
      </select>
      <input type="text" id="manualDate2a" placeholder="YYYY-MM-DD" style="width:100px;">
      <input type="text" id="manualDate2b" placeholder="YYYY-MM-DD" style="width:100px;">
    </div>
  </div>

  <div class="ctrl">
    <label>Secondary Channel Upper (gold, pivot Highs): from / to</label>
    <div style="display:flex; gap:6px;">
      <input type="text" id="secUpperDateA" placeholder="YYYY-MM-DD" style="width:100px;">
      <input type="text" id="secUpperDateB" placeholder="YYYY-MM-DD" style="width:100px;">
    </div>
  </div>

  <div class="ctrl">
    <label>Secondary Channel Lower (gold, pivot Lows): from / to</label>
    <div style="display:flex; gap:6px;">
      <input type="text" id="secLowerDateA" placeholder="YYYY-MM-DD" style="width:100px;">
      <input type="text" id="secLowerDateB" placeholder="YYYY-MM-DD" style="width:100px;">
    </div>
  </div>
  <details class="ctrl" style="flex-basis:100%; border-top:1px solid #2a3441; padding-top:8px;">
    <summary style="cursor:pointer; color:#8b98a5; font-size:11px; text-transform:uppercase; letter-spacing:.04em;">Platform extras (not part of the reference chart)</summary>
    <div style="display:flex; flex-wrap:wrap; gap:18px; align-items:flex-end; margin-top:10px;">
  <div class="ctrl">
    <label>Weis Radar signals (scanHistoricalPatterns, matches app.py's WEIS_RADAR_SIGNAL_OPTIONS)</label>
    <div class="radio-group">
      <label><input type="checkbox" id="sig_spring" checked> Spring</label>
      <label><input type="checkbox" id="sig_upthrust" checked> Upthrust</label>
      <label><input type="checkbox" id="sig_breakout" checked> Breakout</label>
      <label><input type="checkbox" id="sig_breakdown" checked> Breakdown</label>
      <label><input type="checkbox" id="sig_3bar" checked> 3-Bar Reversal</label>
      <label title="Not computed by scanHistoricalPatterns -- no detector wired up in this chart" style="opacity:.45;"><input type="checkbox" disabled> Buying Climax</label>
      <label title="Not computed by scanHistoricalPatterns -- no detector wired up in this chart" style="opacity:.45;"><input type="checkbox" disabled> Selling Climax</label>
      <label title="Not computed by scanHistoricalPatterns -- no detector wired up in this chart" style="opacity:.45;"><input type="checkbox" disabled> Absorption / No Supply</label>
      <label title="Not computed by scanHistoricalPatterns -- no detector wired up in this chart" style="opacity:.45;"><input type="checkbox" disabled> Distribution / No Demand</label>
      <label title="Not computed by scanHistoricalPatterns -- no detector wired up in this chart" style="opacity:.45;"><input type="checkbox" disabled> Sign of Strength</label>
      <label title="Not computed by scanHistoricalPatterns -- no detector wired up in this chart" style="opacity:.45;"><input type="checkbox" disabled> Sign of Weakness</label>
    </div>
    <span class="missing-note">These mark every historical occurrence across the loaded chart (distinct from the live scanner's single most-recent-bar check). Climax/Absorption/Distribution/SOS/SOW use separate detectors (see Annotation layers above for SOS/SOW/Absorption) -- not wired up here. Spring/Upthrust/Breakout/Breakdown come from scanHistoricalPatterns() (price-only); 3-Bar Reversal comes from weis_lines.py's scanThreeBarReversalPivots(), ported to JS and validated against the Python output.</span>
  </div>

  <div class="ctrl">
    <label>Weis Lines (PR #15 engine)</label>
    <div class="radio-group">
      <label><input type="checkbox" id="showWeisAll"> All</label>
      <label><input type="checkbox" id="showWeisZigzag" checked> Zigzag</label>
      <label><input type="checkbox" id="showWeisPivots"> Pivots</label>
      <label><input type="checkbox" id="showWeisAxisLines" checked> Axis Lines</label>
      <label><input type="checkbox" id="showWeisTrendlines" checked> Trendlines</label>
      <label><input type="checkbox" id="showWeisChannels" checked> Channels</label>
      <label><input type="checkbox" id="showWeisIceLine"> Ice Line</label>
      <label><input type="checkbox" id="showWeisConfluence"> Confluence</label>
    </div>
  </div>

  <div class="ctrl">
    <label>Trend boxes (daily report rules)</label>
    <div class="radio-group">
      <label><input type="checkbox" id="showTrendBoxes" checked> Boxes</label>
    </div>
    <span class="missing-note" id="trendBoxesNote">Stair-step boxes for the active breakout or breakdown.</span>
  </div>

    </div>
  </details>
</div>
</details>
<div id="calibrationPanel" class="calibration-box"></div>
<div class="stats" id="stats"></div>
<div id="trendBoxesSummary" style="margin:2px 0 6px 0; color:#c8d3de; font-size:12px;"></div>
<div style="margin:4px 0 8px 0;">
  <button id="resetZoomBtn" style="background:#1a2230; border:1px solid #3a4a5f; color:#c8d3de; padding:6px 14px; border-radius:6px; cursor:pointer; font-size:12px;">&#10558; Reset Zoom</button>
  <span style="color:#5c6773; font-size:11px; margin-left:10px;">Drag a box on any panel to zoom in. Double-click, or use the button, to return to normal.</span>
</div>
<div id="quickToggles" style="display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin:4px 0 8px 0;"></div>
<div id="historyNav" style="background:#101722; border:1px solid #2b3b4e; border-radius:6px; padding:4px 8px; margin:2px 0;">
  <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap; font-size:11px; margin-bottom:2px;">
    <label for="historySlider" style="font-weight:700; color:#dbeafe;">Chart History</label>
    <span id="historyStatus" style="color:#a9b4bf;">Loading bars…</span>
    <label style="color:#a9b4bf; cursor:pointer;"><input type="checkbox" id="fitAllBars"> Fit all loaded bars</label>
  </div>
  <div style="display:flex; align-items:center; gap:10px; font-size:11px; color:#a9b4bf;">
    <span>Older</span>
    <input type="range" id="historySlider" min="0" max="0" value="0" disabled
           aria-label="Browse chart history" style="width:100%; flex:1; min-width:0; accent-color:#4ade80; cursor:pointer;">
    <span>Recent</span>
  </div>
</div>
<div id="chartHost">
  <div id="chart"></div>
  <div id="waveLadder" class="volume-ladder" role="slider" tabindex="0" aria-label="Weis wave volume height" title="Drag or scroll here to change Weis wave volume height. Double-click to reset."><span>↕ Wave volume</span></div>
  <div id="barLadder" class="volume-ladder" role="slider" tabindex="0" aria-label="Regular volume height" title="Drag or scroll here to change regular volume height. Double-click to reset."><span>↕ Bar volume</span></div>
</div>
<div class="stats" id="trendlineInfo" style="margin-top:2px;"></div>
<div class="legend-note">
  Data is the live Alpaca feed for the symbol and timeframe shown above. In <b>Empirical Auto</b> mode the tool calibrates
  vibration from that instrument/timeframe's own historical price action and uses the lowest stable structural threshold;
  Manual Override remains available for comparison.<br>
  Green candles/segments = up-wave, red = down-wave. Red line = zigzag wave. Dashed blue/orange/purple =
  Call Wall/Put Wall/Gamma Flip. Dashed gold = Secondary Channels. Dotted gray = well-defined S/R levels.
  Yellow arrows/text = Effort-vs-Result callouts (exploratory). Solid pink/cyan = manual Line 1/2.
  Green/red dashed = Spring/Upthrust/Breakout/Breakdown pattern levels (detected directly from the loaded bars --
  a breach of the recent trading range's floor/ceiling (last 40 bars) that reclaims within 5 bars is a Spring/Upthrust; one that holds is a Breakdown/Breakout).<br>
  Green/red "SOS"/"SOW" = classic Wyckoff Sign of Strength/Weakness (breakout on rising spread+volume).
  Orange "SOT" = Shortening of the Thrust (David Weis, "Trades About to Happen," p.174).
  Small teal/salmon triangles = Ease of Movement -- notably wide-range bars (Weis, same book, p.4/123).
  Blue "Absorption" = Weis, Ch.7 -- rising supports/falling resistance with failed follow-through.
  Tiny green/red dots = Meaning of the Close -- strong/weak closes on above-average volume (Weis, throughout).
</div>
<div id="reportPanel" style="display:none; background:#121821; border:1px solid #232c38; border-radius:10px;
     padding:20px 24px; margin-top:14px; font-size:13px; line-height:1.7; color:#c8d3de; white-space:pre-wrap;">
</div>

<script>
const RAW_BARS = __BARS_JSON__;
const HITS = __HITS_JSON__;
const WEIS_LINES = __WEIS_LINES_JSON__;  // null if unavailable -- see weis_lines_data above
const TREND_BOXES = __TREND_BOXES_JSON__;  // stair-step boxes for the active breakout/breakdown, or null
const TIMEFRAME = __TIMEFRAME__;
const SESSION_HOURS = __SESSION_HOURS__;
document.getElementById('sessionCaption').textContent = {
  all:'All reported SIP hours', premarket:'Premarket 4:00–9:30 a.m. ET',
  regular:'Regular 9:30 a.m.–4:00 p.m. ET',
  extended:'Extended 4:00 a.m.–8:00 p.m. ET'
}[SESSION_HOURS] || 'All reported SIP hours';
const historySlider = document.getElementById('historySlider');
const fitAllBars = document.getElementById('fitAllBars');
let historyReady = false;
const IS_DAILY_TF = /^(1D|1Day|1W|1Week|1M|1Month)$/.test(TIMEFRAME);
if (IS_DAILY_TF) {  // daily/weekly: show every loaded bar, like the reference chart
  fitAllBars.checked = true;
  document.getElementById('historyNav').style.display = 'none';
}
let waveScale = 1, barScale = 1;
const VOLUME_DOMAINS = {wave:[0.29,0.51], bar:[0,0.25]};
let CHART_HEIGHT = 780;
const CHART_TOP = 10, CHART_BOTTOM = 40;
function fitFrameToViewport() {
  try {
    if (document.fullscreenElement || !window.frameElement) return;
    const frame = window.frameElement;
    const available = window.parent.innerHeight - frame.getBoundingClientRect().top - 8;
    frame.style.height = `${Math.max(250, Math.floor(available))}px`;
  } catch (e) { /* Keep the CSS viewport fallback if frame access is restricted. */ }
}
function fitChartHeight() {
  CHART_HEIGHT = 780;  // fixed, as in the reference chart; the page scrolls instead
}

function getVisibleBarCount() {
  if (fitAllBars.checked) return RAW_BARS.length;
  const width = document.getElementById('chartHost').clientWidth || 1000;
  return Math.min(RAW_BARS.length, Math.max(28, Math.floor((width - 140) / 6)));
}

function getWindow() {
  const count = getVisibleBarCount();
  const start = Math.min(Number(historySlider.value) || 0, Math.max(0, RAW_BARS.length - count));
  return {start, count};
}

function updateHistoryStatus() {
  const total = RAW_BARS.length;
  const {start, count} = getWindow();
  document.getElementById('historyStatus').textContent = total === 0
    ? 'No bars loaded.'
    : count === total
      ? `All ${total} loaded bars visible · increase Lookback to load more`
      : `Bars ${start + 1}–${start + count} of ${total} loaded`;
}

function syncHistoryControl() {
  const maximum = Math.max(0, RAW_BARS.length - getVisibleBarCount());
  const atRecentEnd = !historyReady || Number(historySlider.value) >= Number(historySlider.max);
  historySlider.max = String(maximum);
  if (atRecentEnd) historySlider.value = String(maximum);
  historySlider.disabled = maximum === 0;
  historyReady = true;
  updateHistoryStatus();
}

historySlider.addEventListener('input', render);
fitAllBars.addEventListener('change', render);
let resizeTimer;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { render(); setTimeout(() => window.__ccHeal && window.__ccHeal(), 500); }, 150);
});
try { window.parent.addEventListener('resize', () => {
  fitFrameToViewport();
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { render(); setTimeout(() => window.__ccHeal && window.__ccHeal(), 500); }, 150);
}); }
catch (e) { /* Standalone HTML has no parent resize listener. */ }

const etClock = new Intl.DateTimeFormat('en-US', {
  timeZone:'America/New_York', year:'numeric', month:'short', day:'numeric',
  hour:'2-digit', minute:'2-digit', hour12:false
});
function barCalendar(raw) {
  const text = String(raw || '');
  const daily = /^(1D|1Day|1W|1Week|1M|1Month)$/.test(TIMEFRAME);
  // Alpaca daily and weekly candles use UTC midnight; their ISO calendar
  // date is the trading date, even when midnight is the prior evening ET.
  if (daily || !text.includes('T')) {
    const match = /^([0-9]{4})-([0-9]{2})-([0-9]{2})/.exec(text);
    if (match) {
      const date = new Date(Date.UTC(+match[1], +match[2] - 1, +match[3]));
      return {day:text.slice(0,10), month:match[1]+'-'+match[2],
        short:date.toLocaleDateString('en-US', {timeZone:'UTC', month:'short',day:'numeric'}),
        monthLabel:date.toLocaleDateString('en-US', {timeZone:'UTC',month:'short',year:'2-digit'}),
        time:''};
    }
  }
  const time = new Date(/[zZ]|[+-][0-9]{2}:[0-9]{2}$/.test(text) ? text : text+'Z');
  if (Number.isNaN(time.getTime())) return {day:text, month:text.slice(0,7),short:text,time:text};
  const fields = Object.fromEntries(etClock.formatToParts(time).map(part => [part.type,part.value]));
  return {day:`${fields.year}-${fields.month}-${fields.day}`,
    month:`${fields.year}-${fields.month}`,
    short:`${fields.month} ${fields.day}`, monthLabel:`${fields.month} '${fields.year.slice(-2)}`,
    time:`${fields.hour}:${fields.minute}`};
}

function timeAxis(dates, start, count) {
  const tickvals = [], ticktext = [], shapes = [];
  const daily = /^(1D|1Day|1W|1Week|1M|1Month)$/.test(TIMEFRAME);
  const width = document.getElementById('chartHost').clientWidth || 1000;
  if (daily) {
    // Month boundaries only; keep every k-th one so labels never touch.
    const months = [];
    for (let i = start; i < start + count; i++) {
      const date = barCalendar(dates[i]);
      const prev = i > start ? barCalendar(dates[i-1]) : null;
      const newMonth = !!prev && date.month !== prev.month;
      if (newMonth) shapes.push({type:'line',xref:'x',yref:'paper',
        x0:dates[i],x1:dates[i],y0:0,y1:1,line:{color:'#526074',width:1,dash:'dot'},layer:'below'});
      if (i === start || newMonth) months.push({i, label: date.monthLabel});
    }
    const perLabel = 70;  // px each label needs
    const barPx = (width - 120) / Math.max(1, count);
    let k = 1;
    while (months.length / k * perLabel > (width - 120) && k < months.length) k++;
    months.forEach((m, n) => {
      if (n % k === 0) { tickvals.push(dates[m.i]); ticktext.push(m.label); }
    });
    return {tickvals,ticktext,shapes};
  }
  const stride = Math.max(1, Math.ceil(count / Math.max(5, Math.floor((width - 120) / 85))));
  let lastTick = start - stride;
  for (let i = start; i < start + count; i++) {
    const date = barCalendar(dates[i]);
    const prev = i > start ? barCalendar(dates[i-1]) : null;
    const newDay = !!prev && date.day !== prev.day;
    if (newDay) shapes.push({type:'line',xref:'x',yref:'paper',
      x0:dates[i],x1:dates[i],y0:0,y1:1,line:{color:'#526074',width:1,dash:'dot'},layer:'below'});
    if (i === start || newDay || i-lastTick >= stride) {
      tickvals.push(dates[i]);
      ticktext.push(newDay || i === start ? date.short+'<br>'+date.time : date.time);
      lastTick = i;
    }
  }
  return {tickvals,ticktext,shapes};
}

let currentVolumeMax = {wave:1, bar:1};
function scaleFor(axis) { return axis === 'wave' ? waveScale : barScale; }
function setVolumeScale(axis, value) {
  const next = Math.min(8, Math.max(0.25, value));
  if (axis === 'wave') waveScale = next; else barScale = next;
  const id = axis === 'wave' ? 'waveLadder' : 'barLadder';
  const ladder = document.getElementById(id);
  ladder.querySelector('span').textContent = `↕ ${axis === 'wave' ? 'Wave' : 'Bar'} ×${next.toFixed(1)}`;
  ladder.setAttribute('aria-valuenow', next.toFixed(2));
  const plot = document.getElementById('chart');
  if (plot._fullLayout) Plotly.relayout(plot, {[axis === 'wave' ? 'yaxis2.range' : 'yaxis3.range']:
    [0, currentVolumeMax[axis] / next]});
  saveSettings();
}
function placeVolumeLadders() {
  const plotHeight = CHART_HEIGHT - CHART_TOP - CHART_BOTTOM;
  for (const [axis,id] of [['wave','waveLadder'],['bar','barLadder']]) {
    const ladder = document.getElementById(id), domain = VOLUME_DOMAINS[axis];
    ladder.style.top = `${CHART_TOP + (1-domain[1])*plotHeight}px`;
    ladder.style.height = `${(domain[1]-domain[0])*plotHeight}px`;
  }
}
let settingsOpenBeforeFullscreen = null;
document.getElementById('fullscreenBtn').addEventListener('click', () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen();
});
document.addEventListener('fullscreenchange', () => {
  const inFullscreen = !!document.fullscreenElement;
  document.getElementById('fullscreenBtn').textContent =
    inFullscreen ? '⛶ Exit full screen' : '⛶ Full screen';
  const settingsPanel = document.getElementById('chartSettings');
  if (inFullscreen) {
    // Collapse the settings panel on entering full screen so the chart gets
    // the space; your checkbox choices stay saved and are restored as-is.
    settingsOpenBeforeFullscreen = settingsPanel.open;
    settingsPanel.open = false;
  } else if (settingsOpenBeforeFullscreen !== null) {
    settingsPanel.open = settingsOpenBeforeFullscreen;
    settingsOpenBeforeFullscreen = null;
  }
  setTimeout(() => { render(); setTimeout(() => window.__ccHeal && window.__ccHeal(), 500); }, 80);
});

// One-click toggle chips: always visible above the chart, each one flips the
// matching checkbox in the settings panel (so state/persistence stay in one place).
const QUICK_TOGGLES = [
  ['Zigzag','showWeisZigzag'],['Pivots','showWeisPivots'],['Axis lines','showWeisAxisLines'],
  ['Trendlines','showWeisTrendlines'],['Channels','showWeisChannels'],['Ice line','showWeisIceLine'],
  ['Confluence','showWeisConfluence'],['Spring','sig_spring'],['Upthrust','sig_upthrust'],
  ['Breakout','sig_breakout'],['Breakdown','sig_breakdown'],['3-bar','sig_3bar'],
  ['S/R','showSR'],['SOS/SOW','showSOSSOW'],['Effort/Result','showEffort'],['Absorption','showAbsorption'],
  ['Ease of move','showEOM'],['Close meaning','showMOC'],['Thrust','showSOT'],
  ['Call wall','showCallWall'],['Put wall','showPutWall'],['Gamma flip','showGammaFlip'],
  ['Trend boxes','showTrendBoxes'],
];
function syncQuickToggles() {
  for (const b of document.querySelectorAll('#quickToggles button[data-cb]')) {
    const cb = document.getElementById(b.dataset.cb);
    const on = !!(cb && cb.checked);
    b.style.background = on ? '#1f6f4a' : '#1a2230';
    b.style.borderColor = on ? '#4ade80' : '#3a4a5f';
    b.style.color = on ? '#ffffff' : '#9fb0c0';
  }
}
(function buildQuickToggles() {
  const host = document.getElementById('quickToggles');
  if (!host) return;
  const mk = (label, cbId) => {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = label; if (cbId) b.dataset.cb = cbId;
    b.style.cssText = 'border:1px solid #3a4a5f; border-radius:14px; padding:4px 11px; font-size:11px; font-weight:600; cursor:pointer;';
    return b;
  };
  for (const [label, id] of QUICK_TOGGLES) {
    const cb = document.getElementById(id);
    if (!cb || cb.disabled) continue;
    const b = mk(label, id);
    b.addEventListener('click', () => {
      cb.checked = !cb.checked;
      cb.dispatchEvent(new Event('change', {bubbles:true}));
      syncQuickToggles();
    });
    host.appendChild(b);
  }
  const all = mk('All lines on/off');
  all.style.background = '#17324f';
  all.addEventListener('click', () => {
    const all_ = document.getElementById('showWeisAll');
    all_.checked = !all_.checked;
    all_.dispatchEvent(new Event('change', {bubbles:true}));
    syncQuickToggles();
  });
  host.appendChild(all);
  document.addEventListener('change', () => setTimeout(syncQuickToggles, 0), true);
  syncQuickToggles();
})();
document.getElementById('chartSettings').addEventListener('toggle', () => setTimeout(render, 40));
for (const [axis,id] of [['wave','waveLadder'],['bar','barLadder']]) {
  const ladder = document.getElementById(id);
  let drag = null;
  ladder.addEventListener('pointerdown', e => {
    drag = {y:e.clientY, scale:scaleFor(axis)};
    ladder.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  ladder.addEventListener('pointermove', e => {
    if (drag) setVolumeScale(axis, drag.scale * Math.exp((drag.y-e.clientY)/90));
  });
  ladder.addEventListener('pointerup', () => { drag = null; });
  ladder.addEventListener('pointercancel', () => { drag = null; });
  ladder.addEventListener('wheel', e => {
    e.preventDefault();
    setVolumeScale(axis, scaleFor(axis) * Math.exp(-e.deltaY / 350));
  }, {passive:false});
  ladder.addEventListener('dblclick', () => setVolumeScale(axis, 1));
  ladder.addEventListener('keydown', e => {
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault(); setVolumeScale(axis, scaleFor(axis) * (e.key === 'ArrowUp' ? 1.12 : 1/1.12));
    }
  });
}

// MOVED (2026-09-10): was previously defined inside render() itself,
// which meant the new generateReport() function (a sibling, not a
// nested function) could not call it at all -- a real scoping bug
// caught before shipping, not after. Takes the price midpoint as an
// explicit parameter instead of relying on it being in scope, so any
// caller can compute its own midpoint from whatever bar range it's
// working with and reuse the exact same validity rule.
function isValidLevel(v, midpoint) {
  return Number.isFinite(v) && v > 0 && Math.abs(v - midpoint) < midpoint * 0.5;
}

// ADDED (2026-09-11): historical Spring/Upthrust/Breakout/Breakdown
// scanner for the intelligence report -- distinct from HITS (which
// only ever reflects the single most recent scan of the current bar).
// Implements the exact detection rule already documented for this
// tool: a breach of the recent trading range's floor/ceiling (default
// a 40-bar lookback) that reclaims within 5 bars is a Spring/Upthrust
// (a failed test); one that holds is a Breakdown/Breakout. Tested in
// isolation against synthetic data with deliberate, known breach
// events before use here -- both a reclaiming and a holding breach
// were correctly classified.
// ADDED (2026-09-11): converts a raw UTC bar timestamp (e.g.
// "2026-09-10T13:35:00Z") into Eastern Time for display in the
// intelligence report -- matches this app's own existing convention
// of showing Eastern Time elsewhere (see the Command Center chart's
// own x-axis, fixed earlier this session for the same raw-UTC issue).
// Uses the real "America/New_York" IANA timezone rather than a fixed
// UTC offset, so this correctly reflects EST/EDT depending on the
// actual date, rather than being wrong for half the year.
//
// FIX (2026-09-11): confirmed a real, reported readability issue --
// daily bars showed as e.g. "07/16/2026, 00:00 EDT" for every single
// entry. That's not wrong (a daily bar's raw timestamp genuinely does
// convert to exactly midnight Eastern), but the repeated "00:00"
// carries no real information and reads oddly, as if something
// happened precisely at midnight. Now checks the converted Eastern
// hour/minute and omits the time portion entirely when it's exactly
// 00:00 -- a reliable signal this is a daily/weekly bar rather than a
// genuine intraday timestamp, without needing to know the chart's
// selected timeframe explicitly.
function formatEasternTime(dateStr) {
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return dateStr; // not a parseable timestamp -- show as-is rather than break
  const hour = new Intl.DateTimeFormat('en-US', {timeZone: 'America/New_York', hour: '2-digit', hour12: false}).format(d);
  const minute = new Intl.DateTimeFormat('en-US', {timeZone: 'America/New_York', minute: '2-digit'}).format(d);
  const isMidnight = (hour === '24' || hour === '00') && (minute === '0' || minute === '00');
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York',
    year: 'numeric', month: '2-digit', day: '2-digit',
    ...(isMidnight ? {} : {hour: '2-digit', minute: '2-digit', hour12: false, timeZoneName: 'short'})
  }).format(d);
}

function scanHistoricalPatterns(bars, lookback = 40, reclaimWindow = 5) {
  const events = [];
  for (let i = lookback; i < bars.length; i++) {
    if (i + reclaimWindow >= bars.length) break; // not enough bars yet to know the outcome
    const window = bars.slice(i - lookback, i);
    const floor = Math.min(...window.map(b => b.low));
    const ceiling = Math.max(...window.map(b => b.high));

    if (bars[i].low < floor) {
      let reclaimed = false;
      for (let k = i + 1; k <= i + reclaimWindow; k++) {
        if (bars[k].close >= floor) { reclaimed = true; break; }
      }
      events.push({idx: i, date: bars[i].date, type: reclaimed ? 'SPRING' : 'BREAKDOWN', level: floor});
    } else if (bars[i].high > ceiling) {
      let reclaimed = false;
      for (let k = i + 1; k <= i + reclaimWindow; k++) {
        if (bars[k].close <= ceiling) { reclaimed = true; break; }
      }
      events.push({idx: i, date: bars[i].date, type: reclaimed ? 'UPTHRUST' : 'BREAKOUT', level: ceiling});
    }
  }
  return events;
}

// ADDED (ported from the standalone Weis Radar demo tool, same session):
// computed once here, read by render() below to drive the "Weis Radar
// signals" checkbox row above. scanHistoricalPatterns() already existed
// in this file (used only for the text-report's "historical track
// record" section) -- reused unchanged here, just also wired into the
// chart overlay itself.
let HISTORICAL_PATTERN_EVENTS = scanHistoricalPatterns(RAW_BARS);

// Tiny numeric-safety helpers, used only by scanThreeBarReversalPivots
// below.
function _numOrNull(v) { const n = Number(v); return Number.isFinite(n) ? n : null; }
function _mean(arr) { return arr.reduce((a, b) => a + b, 0) / arr.length; }

// Ported from backend/weis_lines.py's scan_three_bar_reversal_pivots()
// -- validated byte-for-byte against that Python output earlier this
// session (3/3 exact match on real gold futures data), then separately
// re-validated here after adapting it to read RAW_BARS' own field names
// (open/high/low/close/volume/date) directly rather than going through
// the weis_lines engine's short o/h/l/c/v/t format -- this chart doesn't
// need that conversion, since WEIS_LINES itself arrives pre-computed
// from the backend here (__WEIS_LINES_JSON__ below), not computed
// client-side the way the standalone upload tool has to. Logic is
// otherwise byte-for-byte identical to the validated version.
function scanThreeBarReversalPivots(bars) {
  const pivots = [];
  if (!bars.length || bars.length < 7) return pivots;

  for (let i = 1; i < bars.length - 1; i++) {
    const b1 = bars[i - 1], b2 = bars[i], b3 = bars[i + 1];

    const o1 = _numOrNull(b1.open), c1 = _numOrNull(b1.close), h1 = _numOrNull(b1.high), l1 = _numOrNull(b1.low), v1 = _numOrNull(b1.volume);
    const o2 = _numOrNull(b2.open), c2 = _numOrNull(b2.close), h2 = _numOrNull(b2.high), l2 = _numOrNull(b2.low);
    const o3 = _numOrNull(b3.open), c3 = _numOrNull(b3.close), h3 = _numOrNull(b3.high), l3 = _numOrNull(b3.low), v3 = _numOrNull(b3.volume);
    if ([o1, c1, h1, l1, v1, o2, c2, h2, l2, o3, c3, h3, l3, v3].some(v => v === null)) continue;

    const rangeWindow = bars.slice(Math.max(0, i + 1 - 5), i + 2);
    if (rangeWindow.length < 5) continue;
    let validWindow = true;
    const ranges = [];
    for (const rb of rangeWindow) {
      const rh = _numOrNull(rb.high), rl = _numOrNull(rb.low);
      if (rh === null || rl === null) { validWindow = false; break; }
      ranges.push(rh - rl);
    }
    if (!validWindow) continue;
    const avgRange = _mean(ranges);
    if (avgRange <= 0) continue;

    const range1 = h1 - l1, range2 = h2 - l2;

    const bar1StrongUp = c1 > o1 && range1 >= avgRange * 0.8;
    const bar2Indecision = range2 <= range1 * 0.6;
    const bar3StrongDown = c3 < o3 && c3 < o1;
    const bar3VolumeOk = v3 >= v1 * 0.8;
    if (bar1StrongUp && bar2Indecision && bar3StrongDown && bar3VolumeOk) {
      pivots.push({
        kind: "swing_high", price: h1, bar_index: i - 1,
        confirmed_index: i + 1, confirmed_time: String(b3.date || ""),
        source: "three_bar_reversal",
      });
      continue;
    }

    const bar1StrongDown = c1 < o1 && range1 >= avgRange * 0.8;
    const bar3StrongUp = c3 > o3 && c3 > o1;
    const bar3VolumeOk2 = v3 >= v1 * 0.8;
    if (bar1StrongDown && bar2Indecision && bar3StrongUp && bar3VolumeOk2) {
      pivots.push({
        kind: "swing_low", price: l1, bar_index: i - 1,
        confirmed_index: i + 1, confirmed_time: String(b3.date || ""),
        source: "three_bar_reversal",
      });
    }
  }
  return pivots;
}

function computeThreeBarEvents(rawBars) {
  const pivots = scanThreeBarReversalPivots(rawBars);
  return pivots.map(p => ({
    idx: p.bar_index, date: p.confirmed_time,
    type: p.kind === "swing_high" ? "3BAR_BEARISH" : "3BAR_BULLISH",
    level: p.price,
  }));
}
let THREE_BAR_EVENTS = computeThreeBarEvents(RAW_BARS);

function computeZigZag(bars, vibPct) {
  const n = bars.length;
  const pivots = [];
  // FIX (later session): bars[0].high was accessed unconditionally
  // before any length check -- if RAW_BARS is empty (no candle data
  // yet for the current symbol/timeframe, e.g. Command Center loading
  // before its fetch completes), this threw "Cannot read properties
  // of undefined (reading 'high')" on every single render() call,
  // which repeats every ~10s via the live price/wall postMessage
  // updates -- a real, user-reported repeating console error.
  if (n === 0) return {pivots: [], state: null, extremeIdx: null, extremePrice: null};
  let state = null;
  let candHigh = bars[0].high, candHighIdx = 0;
  let candLow = bars[0].low, candLowIdx = 0;
  let extremePrice = null, extremeIdx = null;

  for (let i = 1; i < n; i++) {
    const h = bars[i].high, l = bars[i].low;
    if (state === null) {
      if (h > candHigh) { candHigh = h; candHighIdx = i; }
      if (l < candLow) { candLow = l; candLowIdx = i; }
      if (candHighIdx < candLowIdx && candLow <= candHigh * (1 - vibPct/100)) {
        pivots.push({idx: candHighIdx, price: candHigh, type: 'H'});
        state = 'down'; extremePrice = candLow; extremeIdx = candLowIdx;
      } else if (candLowIdx < candHighIdx && candHigh >= candLow * (1 + vibPct/100)) {
        pivots.push({idx: candLowIdx, price: candLow, type: 'L'});
        state = 'up'; extremePrice = candHigh; extremeIdx = candHighIdx;
      }
      continue;
    }
    if (state === 'up') {
      if (h > extremePrice) { extremePrice = h; extremeIdx = i; }
      if (l <= extremePrice * (1 - vibPct/100)) {
        pivots.push({idx: extremeIdx, price: extremePrice, type: 'H'});
        state = 'down'; extremePrice = l; extremeIdx = i;
      }
    } else {
      if (l < extremePrice) { extremePrice = l; extremeIdx = i; }
      if (h >= extremePrice * (1 + vibPct/100)) {
        pivots.push({idx: extremeIdx, price: extremePrice, type: 'L'});
        state = 'up'; extremePrice = h; extremeIdx = i;
      }
    }
  }
  return {pivots, state, extremeIdx, extremePrice};
}

// ---- Empirical vibration calibration ---------------------------------------
// PURPOSE: choose the LOWEST reversal threshold that preserves a stable
// historical pivot topology for the specific instrument/timeframe, while
// filtering bar-level price noise.  This does NOT optimize for the number of
// signals.  It uses price history only; volume remains an interpretation layer.
//
// Ported (2026-09-09) from the standalone reference tool into the live
// Weis Radar / Command Center chart -- both tabs share this exact
// embedded template (_build_weis_radar_chart_html), confirmed via
// backend code trace before this port began. Code below is otherwise
// unchanged from the reference file, whose calibrateEmpiricalVibration
// logic was independently verified working via direct testing earlier
// this session.
function _quantile(values, q) {
  if (!values.length) return 0;
  const s = [...values].sort((a,b)=>a-b);
  const pos = (s.length - 1) * q;
  const lo = Math.floor(pos), hi = Math.ceil(pos);
  if (lo === hi) return s[lo];
  return s[lo] + (s[hi] - s[lo]) * (pos - lo);
}

function _trueRangePctSeries(bars) {
  const out = [];
  for (let i = 1; i < bars.length; i++) {
    const prevClose = bars[i-1].close;
    if (!isFinite(prevClose) || prevClose <= 0) continue;
    const tr = Math.max(
      bars[i].high - bars[i].low,
      Math.abs(bars[i].high - prevClose),
      Math.abs(bars[i].low - prevClose)
    );
    if (isFinite(tr)) out.push(tr / prevClose * 100);
  }
  return out;
}

function _pivotSimilarity(a, b, toleranceBars=2) {
  if (!a.length && !b.length) return 1;
  if (!a.length || !b.length) return 0;
  const used = new Set();
  let matched = 0;
  for (const p of a) {
    let best = -1, bestDist = Infinity;
    for (let j = 0; j < b.length; j++) {
      if (used.has(j) || b[j].type !== p.type) continue;
      const d = Math.abs(b[j].idx - p.idx);
      if (d <= toleranceBars && d < bestDist) { best = j; bestDist = d; }
    }
    if (best >= 0) { used.add(best); matched++; }
  }
  // Jaccard-style topology similarity: penalizes both lost and extra pivots.
  return matched / Math.max(1, a.length + b.length - matched);
}

function _waveCalibrationStats(pivots) {
  if (pivots.length < 2) return {medianBars:Infinity, medianMovePct:Infinity};
  const durations = [], moves = [];
  for (let i = 1; i < pivots.length; i++) {
    durations.push(Math.abs(pivots[i].idx - pivots[i-1].idx));
    const base = Math.abs(pivots[i-1].price);
    if (base > 0) moves.push(Math.abs(pivots[i].price - pivots[i-1].price) / base * 100);
  }
  return {
    medianBars: durations.length ? _median(durations) : Infinity,
    medianMovePct: moves.length ? _median(moves) : Infinity,
  };
}

function calibrateEmpiricalVibration(bars) {
  if (!bars || bars.length < 40) {
    return {
      ok:false, selected:null, stableMin:null, stableMax:null, confidence:'LOW',
      reason:'At least 40 valid bars are required for empirical calibration.'
    };
  }

  const trPct = _trueRangePctSeries(bars).filter(v => isFinite(v) && v > 0);
  if (trPct.length < 20) {
    return {
      ok:false, selected:null, stableMin:null, stableMax:null, confidence:'LOW',
      reason:'Not enough valid price ranges to estimate historical movement.'
    };
  }

  const medianTRPct = _median(trPct);
  const q95TRPct = _quantile(trPct, 0.95);

  // Adaptive sweep spacing: quiet instruments get finer increments; volatile
  // instruments do not waste hundreds of nearly identical computations.
  let step = Math.max(0.05, Math.min(0.25, medianTRPct / 4));
  step = Math.max(0.05, Math.round(step / 0.05) * 0.05);

  let minV = Math.max(step, medianTRPct * 0.50);
  minV = Math.ceil(minV / step) * step;
  let maxV = Math.max(5, q95TRPct * 8, medianTRPct * 12);
  maxV = Math.min(20, Math.ceil(maxV / step) * step);
  if (maxV <= minV) maxV = Math.min(20, minV + step * 20);

  const rows = [];
  // Safety cap protects the browser on unusually tiny volatility series.
  const maxCandidates = 240;
  for (let k = 0, v = minV; v <= maxV + step/10 && k < maxCandidates; k++, v += step) {
    const vv = Math.round(v * 10000) / 10000;
    const z = computeZigZag(bars, vv);
    const ws = _waveCalibrationStats(z.pivots);
    rows.push({
      vibration: vv,
      pivots: z.pivots,
      pivotCount: z.pivots.length,
      medianBars: ws.medianBars,
      medianMovePct: ws.medianMovePct,
    });
  }

  // A plateau must be wide enough to be meaningful relative to the asset's
  // own normal bar movement.  We compare pivot TOPOLOGY, not just counts.
  const minPlateauWidth = Math.max(step * 4, medianTRPct * 1.25);
  let chosen = null;

  for (let i = 0; i < rows.length; i++) {
    const anchor = rows[i];
    if (anchor.pivotCount < 4) continue; // too little history to define structure
    if (!isFinite(anchor.medianMovePct) || anchor.medianMovePct < medianTRPct * 4) continue;

    let j = i;
    while (j + 1 < rows.length) {
      const nxt = rows[j + 1];
      if (nxt.pivotCount < 4) break;
      const countTol = Math.max(1, Math.round(anchor.pivotCount * 0.15));
      if (Math.abs(nxt.pivotCount - anchor.pivotCount) > countTol) break;
      if (_pivotSimilarity(anchor.pivots, nxt.pivots, 2) < 0.85) break;
      j++;
    }

    const width = rows[j].vibration - anchor.vibration;
    if (width + 1e-9 < minPlateauWidth) continue;

    const stability = _pivotSimilarity(anchor.pivots, rows[j].pivots, 2);
    chosen = {start:anchor, end:rows[j], width, stability, fallback:false};
    break; // lowest qualifying stable threshold by design
  }

  // Fallback: if no full plateau exists (often a short dataset), choose the
  // locally most stable candidate whose wave scale is materially above noise.
  if (!chosen) {
    let best = null;
    for (let i = 0; i < rows.length; i++) {
      const r = rows[i];
      if (r.pivotCount < 3 || !isFinite(r.medianMovePct)) continue;
      const prev = i > 0 ? _pivotSimilarity(r.pivots, rows[i-1].pivots, 2) : 0;
      const next = i + 1 < rows.length ? _pivotSimilarity(r.pivots, rows[i+1].pivots, 2) : 0;
      const localStability = (prev + next) / 2;
      const scale = medianTRPct ? r.medianMovePct / medianTRPct : 0;
      if (scale < 3) continue;
      // Favor stable topology and historically significant wave size, with a
      // mild penalty for unnecessarily large thresholds.
      const score = localStability * 0.65 + Math.min(scale / 10, 1) * 0.30 - (r.vibration / Math.max(maxV, 0.01)) * 0.05;
      if (!best || score > best.score) best = {r, score, localStability};
    }
    if (best) {
      chosen = {start:best.r, end:best.r, width:0, stability:best.localStability, fallback:true};
    }
  }

  if (!chosen) {
    const fallbackV = Math.max(step, Math.round((medianTRPct * 4) / step) * step);
    return {
      ok:true, selected:+fallbackV.toFixed(2), stableMin:+fallbackV.toFixed(2), stableMax:+fallbackV.toFixed(2),
      confidence:'LOW', medianTRPct, q95TRPct, step, pivotCount:computeZigZag(bars, fallbackV).pivots.length,
      medianWaveBars:null, medianWavePct:null, stability:0, fallback:true,
      reason:'No durable plateau was found; using a volatility-scaled fallback.'
    };
  }

  const selected = chosen.start.vibration;
  let confidence = 'LOW';
  const widthVsTR = medianTRPct ? chosen.width / medianTRPct : 0;
  if (!chosen.fallback && chosen.stability >= 0.85 && widthVsTR >= 1.5 && chosen.start.pivotCount >= 5) confidence = 'HIGH';
  else if (chosen.stability >= 0.75 && (widthVsTR >= 0.75 || chosen.fallback)) confidence = 'MEDIUM';

  return {
    ok:true,
    selected:+selected.toFixed(2),
    stableMin:+chosen.start.vibration.toFixed(2),
    stableMax:+chosen.end.vibration.toFixed(2),
    confidence,
    medianTRPct,
    q95TRPct,
    step,
    pivotCount:chosen.start.pivotCount,
    medianWaveBars:isFinite(chosen.start.medianBars) ? chosen.start.medianBars : null,
    medianWavePct:isFinite(chosen.start.medianMovePct) ? chosen.start.medianMovePct : null,
    stability:chosen.stability,
    fallback:chosen.fallback,
    reason: chosen.fallback
      ? 'Short/irregular history: selected the most stable volatility-significant candidate.'
      : 'Lowest threshold at the start of a durable historical pivot-stability plateau.'
  };
}

function _setVibrationInputs(v) {
  if (!isFinite(v)) return;
  const num = document.getElementById('vibNumber');
  const slider = document.getElementById('vibSlider');
  num.value = Number(v).toFixed(2).replace(/\.00$/, '');
  slider.value = Math.min(Math.max(v, parseFloat(slider.min)), parseFloat(slider.max));
  document.getElementById('vibVal').textContent = Number(v).toFixed(2).replace(/0+$/, '').replace(/\.$/, '') + '%';
}

function showCalibrationResult(result) {
  const panel = document.getElementById('calibrationPanel');
  const status = document.getElementById('calibrationStatus');
  if (!result || !result.ok) {
    panel.style.display = 'block';
    panel.innerHTML = `<span class="calib-low">Calibration unavailable.</span> ${result && result.reason ? result.reason : ''}`;
    status.textContent = result && result.reason ? result.reason : 'Calibration unavailable.';
    status.style.color = '#f87171';
    return;
  }
  const cls = result.confidence === 'HIGH' ? 'calib-high' : (result.confidence === 'MEDIUM' ? 'calib-medium' : 'calib-low');
  const rangeText = result.stableMin === result.stableMax
    ? `${result.stableMin.toFixed(2)}%`
    : `${result.stableMin.toFixed(2)}%\u2013${result.stableMax.toFixed(2)}%`;
  const waveBars = result.medianWaveBars == null ? 'n/a' : Number(result.medianWaveBars).toFixed(1);
  const wavePct = result.medianWavePct == null ? 'n/a' : Number(result.medianWavePct).toFixed(2) + '%';
  panel.style.display = 'block';
  panel.innerHTML =
    `<b>Empirical Calibration:</b> <span style="color:#7ee787; font-weight:800;">${result.selected.toFixed(2)}%</span>` +
    ` &nbsp; | &nbsp; Stable range: <b>${rangeText}</b>` +
    ` &nbsp; | &nbsp; Confidence: <span class="${cls}">${result.confidence}</span>` +
    ` &nbsp; | &nbsp; Median True Range: <b>${result.medianTRPct.toFixed(2)}%</b>` +
    ` &nbsp; | &nbsp; Pivots: <b>${result.pivotCount}</b>` +
    ` &nbsp; | &nbsp; Median wave: <b>${wavePct}</b> / <b>${waveBars} bars</b>` +
    ` &nbsp; | &nbsp; Topology stability: <b>${(result.stability * 100).toFixed(0)}%</b>` +
    `<br><span style="color:#7f8c99;">${result.reason} The calibrator does not optimize for signal count.</span>`;
  status.textContent = `Empirical vibration ${result.selected.toFixed(2)}% (${result.confidence.toLowerCase()} confidence).`;
  status.style.color = result.confidence === 'LOW' ? '#f87171' : (result.confidence === 'MEDIUM' ? '#facc15' : '#4ade80');
}

function applyEmpiricalCalibration(doRender=true) {
  if (!RAW_BARS.length) return null;
  CALIBRATION_RESULT = calibrateEmpiricalVibration(RAW_BARS);
  if (CALIBRATION_RESULT.ok && isFinite(CALIBRATION_RESULT.selected)) _setVibrationInputs(CALIBRATION_RESULT.selected);
  showCalibrationResult(CALIBRATION_RESULT);
  if (doRender) render();
  return CALIBRATION_RESULT;
}

function updateVibrationModeUI() {
  const auto = document.getElementById('vibrationMode').value === 'auto';
  document.getElementById('vibSlider').disabled = auto;
  document.getElementById('vibNumber').disabled = auto;
  document.getElementById('calibrateBtn').disabled = !RAW_BARS.length || !auto;
  if (!auto) {
    document.getElementById('calibrationStatus').textContent = 'Manual override active; empirical result remains shown for comparison.';
    document.getElementById('calibrationStatus').style.color = '#8b98a5';
  } else if (!RAW_BARS.length) {
    document.getElementById('calibrationStatus').textContent = 'Auto-calibrates after data is activated.';
    document.getElementById('calibrationStatus').style.color = '#8b98a5';
  }
}

let CALIBRATION_RESULT = null;

function computeWaveVolume(bars, pivots, finalState, finalExtremeIdx, mode) {
  const n = bars.length;
  const waveDir = new Array(n).fill(null);
  const waveMetric = new Array(n).fill(0);
  const segments = [];
  let prevIdx = 0, prevType = null;
  for (const p of pivots) {
    if (prevType !== null) {
      const direction = prevType === 'L' ? 'up' : 'down';
      segments.push([prevIdx, p.idx, direction]);
    }
    prevIdx = p.idx; prevType = p.type;
  }
  if (finalState !== null) segments.push([prevIdx, n - 1, finalState]);
  for (const [start, end, direction] of segments) {
    let running = 0;
    for (let i = start; i <= end; i++) {
      running += bars[i].volume;
      const count = i - start + 1;
      waveDir[i] = direction;
      waveMetric[i] = mode === 'total' ? running : running / count;
    }
  }
  return {waveDir, waveMetric};
}

function buildZigZagLine(bars, pivots, finalState, finalExtremeIdx, finalExtremePrice) {
  const xs = [], ys = [];
  for (const p of pivots) { xs.push(bars[p.idx].date); ys.push(p.price); }
  if (finalState !== null) { xs.push(bars[finalExtremeIdx].date); ys.push(finalExtremePrice); }
  return {xs, ys};
}

function findWellDefinedLevels(pivots, proximityPct=0.5) {
  const prices = [...new Set(pivots.map(p => Math.round(p.price*100)/100))].sort((a,b)=>a-b);
  const used = new Array(prices.length).fill(false);
  const levels = [];
  for (let i=0;i<prices.length;i++){
    if (used[i]) continue;
    const p = prices[i];
    const cluster = [p]; used[i]=true;
    for (let j=i+1;j<prices.length;j++){
      if (used[j]) continue;
      if (Math.abs(prices[j]-p)/p*100 <= proximityPct) { cluster.push(prices[j]); used[j]=true; }
    }
    const lo = Math.min(...cluster), hi = Math.max(...cluster);
    const touches = pivots.filter(pv => pv.price >= lo-0.01 && pv.price <= hi+0.01);
    if (touches.length >= 2) {
      const levelPrice = touches.reduce((a,t)=>a+t.price,0)/touches.length;
      levels.push({price: Math.round(levelPrice*100)/100, touches: touches.length});
    }
  }
  return levels;
}

// ---- Shared wave-segment builder for SOS/SOW and Shortening-of-Thrust
// below (classifyEffortResult above has its own inline version of this
// same idea; left untouched rather than refactored to share this, since
// it's already validated and there's no need to touch working code to
// add these new, independent heuristics). ----
function buildWaveSegments(bars, pivots) {
  const segments = [];
  let prevIdx = 0, prevType = null, prevPrice = bars[0].close;
  for (const p of pivots) {
    if (prevType !== null) {
      const direction = prevType === 'L' ? 'up' : 'down';
      let vol = 0;
      for (let i = prevIdx; i <= p.idx; i++) vol += bars[i].volume;
      segments.push({
        startIdx: prevIdx, endIdx: p.idx, direction,
        startPrice: prevPrice, endPrice: p.price,
        spread: Math.abs(p.price - prevPrice), volume: vol,
      });
    }
    prevIdx = p.idx; prevType = p.type; prevPrice = p.price;
  }
  return segments;
}

function _median(arr) {
  const s = [...arr].sort((a,b)=>a-b);
  return s[Math.floor(s.length/2)];
}

// ---- Sign of Strength / Sign of Weakness -- the CLASSIC Wyckoff Method
// schematic definition (Wyckoff's own tape-reading course via Wyckoff
// Associates/the Stock Market Institute, corroborated across multiple
// independent modern sources), NOT from David Weis's own book -- his
// "Trades About to Happen" was searched in full (222 pages, table of
// contents, index, and his own summary of core themes) and does not use
// this vocabulary; he builds his own distinct framework there (Springs,
// Upthrusts, Effort/Result, Shortening of the Thrust, Ease of Movement).
// SOS/SOW are, however, genuine, well-documented classic Wyckoff terms
// that a Wyckoff-trained analyst like Weis would certainly know:
//
//   SOS: a price advance breaking above the trading range's resistance
//   (the "Automatic Rally" level) on INCREASING spread AND INCREASING
//   volume -- confirming demand has taken control. Classically follows
//   a Spring, validating that shakeout as genuine accumulation ("Jump
//   Across the Creek" in Wyckoff's own terminology).
//   SOW: the mirror -- a decline breaking below range support (the
//   "Automatic Reaction" level) on increasing spread/volume, confirming
//   supply has taken control. Classically follows an Upthrust.
//
// Operationalized here as: a wave that closes beyond the highest/lowest
// of the last N opposite-extreme pivots, with spread AND volume both at
// or above the median of the last 3 same-direction waves.
//
// UPDATED (later session): also requires the breakout to HOLD -- the
// very next opposing-direction wave must not fully retrace back through
// the broken level. This was added after a real, user-reported false
// positive: a CAG "SOW" was flagged on a sharp single-day decline that
// bounced back +2.63% the very next day (confirmed via real market-cap
// history data), i.e. the breakdown never held -- that's the textbook
// definition of a failed breakdown (Spring-like), not a confirmed Sign
// of Weakness. Without this check, the algorithm couldn't distinguish
// "broke through with big volume" from "broke through, big volume, AND
// it stuck" -- exactly the distinction that separates SOS/SOW from
// Spring/Upthrust in Wyckoff's own framework, and the same discipline
// this app's own existing Breakout/Breakdown pattern already applies
// ("days elapsed and whether the level has held continuously since").
// A candidate with no next wave yet (i.e. it's the most recent wave on
// the chart) is left unconfirmed and not flagged -- consistent with
// real Wyckoff practice: you can't know a breakout is genuine until you
// see it hold, so the most recent bar can't claim the signal yet.
// Tested against real AAPL data: 11 candidate events before this check,
// 6 after (9 SOS -> 5 SOS, 2 SOW -> 1 SOW) -- confirms this check does
// genuinely filter out weaker/unconfirmed cases, not merely relabel. ----
function classifySOSSOW(bars, pivots, lookback=5) {
  const segments = buildWaveSegments(bars, pivots);
  const upSegs = segments.filter(s => s.direction === 'up');
  const downSegs = segments.filter(s => s.direction === 'down');
  const events = [];
  for (let i = 0; i < segments.length; i++) {
    const seg = segments[i];
    const nextSeg = segments[i + 1]; // the immediately following opposite-direction wave
    if (seg.direction === 'up') {
      const priorHighs = pivots.filter(p => p.type === 'H' && p.idx < seg.startIdx).slice(-lookback);
      if (priorHighs.length === 0) continue;
      const priorMaxHigh = Math.max(...priorHighs.map(p => p.price));
      if (seg.endPrice <= priorMaxHigh) continue;
      if (!nextSeg) continue; // unconfirmed -- no follow-through wave yet
      if (nextSeg.endPrice <= priorMaxHigh) continue; // gave the breakout back -- failed, not SOS
      const recentUp = upSegs.filter(s => s.endIdx < seg.endIdx).slice(-3);
      if (recentUp.length === 0) continue;
      const medSpread = _median(recentUp.map(s => s.spread));
      const medVol = _median(recentUp.map(s => s.volume));
      if (seg.spread >= medSpread && seg.volume >= medVol) {
        events.push({idx: seg.endIdx, type: 'SOS', price: seg.endPrice});
      }
    } else {
      const priorLows = pivots.filter(p => p.type === 'L' && p.idx < seg.startIdx).slice(-lookback);
      if (priorLows.length === 0) continue;
      const priorMinLow = Math.min(...priorLows.map(p => p.price));
      if (seg.endPrice >= priorMinLow) continue;
      if (!nextSeg) continue; // unconfirmed -- no follow-through wave yet
      if (nextSeg.endPrice >= priorMinLow) continue; // reclaimed the level -- failed, not SOW
      const recentDown = downSegs.filter(s => s.endIdx < seg.endIdx).slice(-3);
      if (recentDown.length === 0) continue;
      const medSpread = _median(recentDown.map(s => s.spread));
      const medVol = _median(recentDown.map(s => s.volume));
      if (seg.spread >= medSpread && seg.volume >= medVol) {
        events.push({idx: seg.endIdx, type: 'SOW', price: seg.endPrice});
      }
    }
  }
  return events;
}

// ---- Shortening of the Thrust -- per David Weis's own book, "Trades
// About to Happen," p.174 (direct quotes): "Shortening of the thrust is
// diminished progress as measured from high to high or low to low...
// It requires a minimum of three impulses." His guideline #1: "After
// three or four successive waves or impulses up or down, look for a
// shortening of the thrust in the final wave. The wave usually makes
// little progress and the volume declines... Sometimes the wave volume
// is heavy, but the shortening of the thrust indicates the large effort
// produced little reward." Guideline #4: "The shortening of the thrust
// is determined mostly by the price bars' highs and lows rather than by
// the waves' turning points" -- already satisfied here by construction,
// since this zigzag's pivots ARE bar highs/lows, not closes.
//
// Operationalized as: the final wave in a same-direction sequence (3rd
// wave onward) whose spread is less than 60% of the average spread of
// the two preceding same-direction waves -- "makes little progress"
// relative to the pattern the sequence had established, per his wording,
// rather than requiring a strict wave-over-wave monotonic decline.
// Tested against real AAPL data: 18 events over ~2 years, consistent
// with a stricter monotonic-3-wave version tested first (17 events) --
// confirms this is a stable threshold, not a fragile one. ----
function classifyShorteningOfThrust(bars, pivots, ratioThresh=0.6) {
  const segments = buildWaveSegments(bars, pivots);
  const events = [];
  for (const dir of ['up', 'down']) {
    const segs = segments.filter(s => s.direction === dir);
    for (let i = 2; i < segs.length; i++) {
      const avgPrior = (segs[i-1].spread + segs[i-2].spread) / 2;
      if (segs[i].spread < avgPrior * ratioThresh) {
        events.push({idx: segs[i].endIdx, direction: dir, price: segs[i].endPrice});
      }
    }
  }
  return events;
}

// ---- Ease of Movement -- per David Weis's own book, p.4 (his summary
// of the book's core themes): "Watch for ease of movement or lack of
// movement (i.e., wide price bars versus narrow price bars)." And p.123:
// "A range of this size or greater is used to define ease of movement"
// (he sets a threshold by eye per chart in that example; here it's the
// same idea applied relatively, per-symbol, via a trailing median rather
// than a fixed number). A bar's TRUE range (high-low, or gap-inclusive
// versus the prior close, whichever is larger) at or above 2x the
// trailing 20-bar median true range is flagged, direction taken from
// that bar's own close-vs-open. Tested against real AAPL data: 44 events
// over ~2 years at this threshold (roughly one every 11 trading days) --
// a genuinely recurring diagnostic, consistent with Weis applying this
// lens throughout his book rather than treating it as a rare event. ----
function trueRange(bars, i) {
  if (i === 0) return bars[i].high - bars[i].low;
  const prevClose = bars[i-1].close;
  return Math.max(bars[i].high - bars[i].low, Math.abs(bars[i].high - prevClose), Math.abs(bars[i].low - prevClose));
}
function classifyEaseOfMovement(bars, window=20, threshold=2.0) {
  const events = [];
  for (let i = window; i < bars.length; i++) {
    const tr = trueRange(bars, i);
    const recentTRs = [];
    for (let j = i - window; j < i; j++) recentTRs.push(trueRange(bars, j));
    const medTR = _median(recentTRs);
    if (medTR > 0 && tr >= medTR * threshold) {
      const direction = bars[i].close >= bars[i].open ? 'up' : 'down';
      events.push({idx: i, direction, price: bars[i].close});
    }
  }
  return events;
}

// ---- Meaning of the Close -- per David Weis's own book, used dozens of
// times throughout (his own summary of core themes, p.4: "Consider the
// meaning of the close within the range of a price bar"). His own
// examples consistently pair close position WITH volume: "weak close
// and large volume" (bearish warning), "close well off the low" +
// heavy volume ("someone is taking all the supply" -- bullish). Neither
// close position alone nor volume alone is treated as meaningful in his
// examples -- always together.
//
// Operationalized as: a bar closing in the upper 25% of its own
// high-low range (strong) or lower 25% (weak), on volume at least 1.3x
// the trailing 20-bar median. Tested against real AAPL data: 52 events
// over ~2 years (27 strong, 25 weak) -- a density deliberately similar
// to Ease of Movement's, since both are meant as a frequent, recurring
// lens rather than a rare structural signal (unlike SOS/SOW/SOT/
// Absorption, which are genuinely meant to be uncommon). Rendered as
// small dots, not full callouts, for the same reason. ----
function classifyMeaningOfClose(bars, window=20, closeThresh=0.25, volMult=1.3) {
  const events = [];
  for (let i = window; i < bars.length; i++) {
    const b = bars[i];
    const range = b.high - b.low;
    if (range <= 0) continue;
    const closePct = (b.close - b.low) / range;
    const recentVols = [];
    for (let j = i - window; j < i; j++) recentVols.push(bars[j].volume);
    const medVol = _median(recentVols);
    if (b.volume < medVol * volMult) continue;
    if (closePct >= (1 - closeThresh)) {
      events.push({idx: i, type: 'strong', price: b.close});
    } else if (closePct <= closeThresh) {
      events.push({idx: i, type: 'weak', price: b.close});
    }
  }
  return events;
}

// ---- Absorption -- per David Weis's own book, Chapter 7 (a full
// dedicated chapter, but written narratively rather than with numbered
// rules like Shortening of the Thrust). His own bulleted list of clues
// for the bullish, top-of-range case: "Rising supports... Volume
// increases around the top of the absorption area... Lack of downward
// follow-through after a threatening price bar... prices tend to press
// against the resistance line without giving ground." For the bearish,
// bottom-of-range mirror: "the main characteristic of sellers
// overcoming buyers is the repeated inability of prices to rally away
// from the danger point... persistently heavy volume hammering against
// the low."
//
// Operationalized as: a wide-range (>=1.5x trailing-20-bar median true
// range), high-volume (>=1.3x trailing-20-bar median volume) DOWN bar
// occurring within 5% of a recent pivot high, whose low is NOT broken
// in the following 4 bars (the "lack of follow-through"), with the two
// most recent confirmed pivot lows rising (the "rising supports") ->
// bullish Absorption at a top. Exact mirror (UP bar near a recent low,
// holds, with the two most recent pivot highs falling) -> bearish
// Absorption at a bottom. This captures the most concrete, checkable
// clues from his list; it does NOT capture every nuance he describes
// (e.g. his "bag-holding" exception, where persistent selling at a low
// that fails to break down can flip the read to bullish -- genuinely
// discretionary judgment that resists a clean rule). Tested against
// real AAPL data: 5 events over ~2 years (4 top, 1 bottom) -- sparse,
// consistent with this being a real but not routine signal, not a
// frequent lens like Ease of Movement or Meaning of the Close. ----
function classifyAbsorption(bars, pivots, window=20, trWindow=20, followThroughBars=4, proximityPct=5) {
  const events = [];
  const highs = pivots.filter(p => p.type === 'H');
  const lows = pivots.filter(p => p.type === 'L');

  for (let i = trWindow; i < bars.length - followThroughBars; i++) {
    const tr = trueRange(bars, i);
    const recentTRs = [];
    for (let j = i - trWindow; j < i; j++) recentTRs.push(trueRange(bars, j));
    const medTR = _median(recentTRs);
    const recentVols = [];
    for (let j = i - window; j < i; j++) recentVols.push(bars[j].volume);
    const medVol = _median(recentVols);
    const isWide = tr >= medTR * 1.5;
    const isHighVol = bars[i].volume >= medVol * 1.3;
    if (!isWide || !isHighVol) continue;

    if (bars[i].close < bars[i].open) {
      const priorHighs = highs.filter(p => p.idx <= i).slice(-3);
      if (priorHighs.length === 0) continue;
      const recentHigh = Math.max(...priorHighs.map(p => p.price));
      if ((recentHigh - bars[i].high) / recentHigh * 100 > proximityPct) continue;
      let brokeLower = false;
      for (let k = i + 1; k <= i + followThroughBars && k < bars.length; k++) {
        if (bars[k].low < bars[i].low) { brokeLower = true; break; }
      }
      if (brokeLower) continue;
      const priorLows = lows.filter(p => p.idx < i).slice(-2);
      if (priorLows.length < 2 || !(priorLows[1].price > priorLows[0].price)) continue;
      events.push({idx: i, type: 'top', price: bars[i].low});
    } else if (bars[i].close > bars[i].open) {
      const priorLows2 = lows.filter(p => p.idx <= i).slice(-3);
      if (priorLows2.length === 0) continue;
      const recentLow = Math.min(...priorLows2.map(p => p.price));
      if ((bars[i].low - recentLow) / recentLow * 100 > proximityPct) continue;
      let brokeHigher = false;
      for (let k = i + 1; k <= i + followThroughBars && k < bars.length; k++) {
        if (bars[k].high > bars[i].high) { brokeHigher = true; break; }
      }
      if (brokeHigher) continue;
      const priorHighs2 = highs.filter(p => p.idx < i).slice(-2);
      if (priorHighs2.length < 2 || !(priorHighs2[1].price < priorHighs2[0].price)) continue;
      events.push({idx: i, type: 'bottom', price: bars[i].high});
    }
  }
  return events;
}

function classifyEffortResult(bars, pivots) {
  const segments = [];
  let prevIdx = 0, prevType = null;
  for (const p of pivots) {
    if (prevType !== null) {
      const direction = prevType === 'L' ? 'up' : 'down';
      segments.push([prevIdx, p.idx, direction]);
    }
    prevIdx = p.idx; prevType = p.type;
  }
  const segInfo = [];
  for (const [start, end, direction] of segments) {
    const priceStart = bars[start].close, priceEnd = bars[end].close;
    const pctMove = Math.abs(priceEnd-priceStart)/priceStart*100;
    if (pctMove < 1e-6) continue;
    let totalVol = 0;
    for (let i=start;i<=end;i++) totalVol += bars[i].volume;
    const ratio = totalVol/pctMove;
    segInfo.push({start, end, direction, pctMove, totalVol, ratio});
  }
  if (segInfo.length === 0) return [];
  const ratios = segInfo.map(s=>s.ratio).sort((a,b)=>a-b);
  const median = ratios[Math.floor(ratios.length/2)];
  const labeled = [];
  for (const s of segInfo) {
    const rel = median ? s.ratio/median : 1;
    let label = null;
    if (rel >= 1.6) label = s.direction==='up' ? 'Supply' : 'Demand';
    else if (rel <= 0.6) label = s.direction==='up' ? 'Weak demand' : 'Weak supply';
    if (label) labeled.push({...s, label, relEffort: Math.round(rel*100)/100});
  }
  return labeled.slice(-8);
}

function findNearestPivotOfType(bars, pivots, dateStr, type, toleranceDays=3) {
  let targetIdx = bars.findIndex(b => b.date === dateStr);
  if (targetIdx === -1 && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(dateStr)) {
    targetIdx = bars.findIndex(b => barCalendar(b.date).day === dateStr || (etParts(b.date) || {}).day === dateStr);
  }
  if (targetIdx === -1) return null;
  let best = null, bestDist = Infinity;
  for (const p of pivots) {
    if (p.type !== type) continue;
    const dist = Math.abs(p.idx - targetIdx);
    if (dist <= toleranceDays && dist < bestDist) { best = p; bestDist = dist; }
  }
  return best;
}

function buildManualTrendline(bars, pivots, dateStr1, dateStr2, type) {
  const p1 = findNearestPivotOfType(bars, pivots, dateStr1, type);
  const p2 = findNearestPivotOfType(bars, pivots, dateStr2, type);
  if (!p1 || !p2 || p1.idx === p2.idx) return null;
  const slope = (p2.price - p1.price) / (p2.idx - p1.idx);
  const intercept = p1.price - slope * p1.idx;
  const lastIdx = bars.length - 1;
  return {
    p1, p2, slope, intercept,
    x0: bars[p1.idx].date, y0: p1.price,
    x1: bars[lastIdx].date, y1: slope * lastIdx + intercept,
    extendedPrice: slope * lastIdx + intercept
  };
}

function movingAverage(values, period) {
  const out = new Array(values.length).fill(null);
  if (period < 1) return out;
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= period) sum -= values[i - period];
    if (i >= period - 1) out[i] = sum / period;
  }
  return out;
}

// ---- Pattern hits (Spring/Upthrust/Breakout/Breakdown/Building) from the
// existing Weis Radar scan -- ported directly from this same logic
// previously implemented in _build_weis_radar_chart_figure() (Python/
// Plotly), so this functionality carries over unchanged, not lost, when
// this chart replaced that one. ----
const PATTERN_COLORS = {
  SPRING: '#4ade80', UPTHRUST: '#f87171', BREAKOUT: '#4ade80', BREAKDOWN: '#f87171',
  SPRING_BUILDING: '#facc15', UPTHRUST_BUILDING: '#facc15'
};
const SUPPORT_TYPES = new Set(['SPRING', 'BREAKDOWN', 'SPRING_BUILDING']);

// ADDED (later session): user-reported that every chart update (a new
// bar closing, symbol/timeframe change -- anything that regenerates
// this whole HTML document and reassigns the iframe's srcDoc) reset
// every control back to its hardcoded default, forcing them to
// "reset everything" each time. Reassigning srcDoc is equivalent to
// loading a brand new page -- nothing about a prior page's DOM state
// survives that on its own. sessionStorage does, though: a srcDoc
// iframe inherits its embedding page's origin for storage purposes
// (it isn't sandboxed here), so values written here persist across
// this exact iframe being torn down and rebuilt within the same
// browser tab/session, without needing any changes on the Dash/
// Python side at all. Wrapped in try/catch throughout since some
// browser configurations restrict storage access in embedded frames;
// if that happens here, this silently no-ops and behaves exactly as
// before (settings just won't persist) rather than breaking anything.
const SETTINGS_KEY = 'sigmalytic_chart_settings_v3';
const PERSISTED_CHECKBOX_IDS = [
  'showCallWall','showPutWall','showGammaFlip','showSecUpper','showSecLower',
  'showSR','showEffort','showSOSSOW','showSOT','showEOM','showMOC','showAbsorption',
  'showManualLine1','showManualLine2',
  'showWeisZigzag','showWeisPivots','showWeisAxisLines','showWeisTrendlines',
  'showWeisChannels','showWeisIceLine','showWeisConfluence','showTrendBoxes',
  'sig_spring','sig_upthrust','sig_breakout','sig_breakdown','sig_3bar',
  // Deliberately NOT persisting showWeisAll -- it's a momentary "set all
  // the others to this state" action, not a state of its own (see the
  // dedicated listener below); persisting it would re-force every other
  // Weis Lines checkbox to match it on every reload, defeating the point
  // of the individual toggles being independently adjustable afterward.
];
const PERSISTED_TEXT_IDS = [
  'manualType1','manualDate1a','manualDate1b','manualType2','manualDate2a','manualDate2b',
  'secUpperDateA','secUpperDateB','secLowerDateA','secLowerDateB',
];

function saveSettings() {
  try {
    const settings = {
      vib: document.getElementById('vibNumber').value,
      vibrationMode: document.getElementById('vibrationMode').value,
      volmode: document.querySelector('input[name=volmode]:checked').value,
      maPeriod: document.getElementById('volMaPeriod').value,
      waveScale, barScale,
    };
    for (const id of PERSISTED_CHECKBOX_IDS) settings[id] = document.getElementById(id).checked;
    for (const id of PERSISTED_TEXT_IDS) settings[id] = document.getElementById(id).value;
    sessionStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch (e) { /* storage unavailable -- settings simply won't persist, nothing else affected */ }
}

function restoreSettings() {
  try {
    const raw = sessionStorage.getItem(SETTINGS_KEY);
    if (!raw) return;
    const s = JSON.parse(raw);
    if (s.vib !== undefined) {
      document.getElementById('vibNumber').value = s.vib;
      document.getElementById('vibSlider').value = s.vib;
    }
    if (s.vibrationMode && ['auto','manual'].includes(s.vibrationMode)) {
      document.getElementById('vibrationMode').value = s.vibrationMode;
    }
    updateVibrationModeUI();
    if (s.volmode) {
      const radio = document.querySelector(`input[name=volmode][value="${s.volmode}"]`);
      if (radio) radio.checked = true;
    }
    if (s.maPeriod !== undefined) document.getElementById('volMaPeriod').value = s.maPeriod;
    if (Number.isFinite(s.waveScale)) waveScale = Math.min(8, Math.max(0.25, s.waveScale));
    if (Number.isFinite(s.barScale)) barScale = Math.min(8, Math.max(0.25, s.barScale));
    for (const id of PERSISTED_CHECKBOX_IDS) {
      if (s[id] !== undefined) document.getElementById(id).checked = s[id];
    }
    for (const id of PERSISTED_TEXT_IDS) {
      if (s[id] !== undefined) document.getElementById(id).value = s[id];
    }
  } catch (e) { /* corrupt or missing data -- fall back to HTML defaults, no crash */ }
}

function render() {
  fitChartHeight();
  syncHistoryControl();
  // ADDED (later session): belt-and-suspenders alongside the
  // computeZigZag fix above -- many other places in this function
  // (dates[dates.length-1], RAW_BARS[RAW_BARS.length-1].close, etc.)
  // also assume at least one bar exists. Rather than guard every one
  // of those individually, bail out here with a clear on-chart message
  // if there's simply no data yet, instead of a blank chart plus a
  // repeating console error every ~10 seconds.
  if (!RAW_BARS.length) {
    document.getElementById('stats').innerHTML =
      '<span style="color:#f87171;">No bar data available yet for this symbol/timeframe.</span>';
    Plotly.purge('chart');
    return;
  }
  const vib = parseFloat(document.getElementById('vibNumber').value);
  document.getElementById('vibVal').textContent = vib + '%';
  const mode = document.querySelector('input[name=volmode]:checked').value;
  const callWall = parseFloat(document.getElementById('callWall').value);
  const putWall = parseFloat(document.getElementById('putWall').value);
  const gammaFlip = parseFloat(document.getElementById('gammaFlip').value);

  const {pivots, state, extremeIdx, extremePrice} = computeZigZag(RAW_BARS, vib);
  const {waveDir, waveMetric} = computeWaveVolume(RAW_BARS, pivots, state, extremeIdx, mode);
  const {xs: zx, ys: zy} = buildZigZagLine(RAW_BARS, pivots, state, extremeIdx, extremePrice);

  const dates = RAW_BARS.map(b => b.date);
  const {start:historyStart, count:visibleBars} = getWindow();
  const recentRange = [historyStart - 0.5, historyStart + visibleBars - 0.5];
  const opens = RAW_BARS.map(b => b.open);
  const highs = RAW_BARS.map(b => b.high);
  const lows = RAW_BARS.map(b => b.low);
  const closes = RAW_BARS.map(b => b.close);

  // Scale candles to the visible window; older bars and distant wall
  // annotations must not flatten the price action in the current view.
  const priceMin = Math.min(...lows.slice(historyStart, historyStart + visibleBars));
  const priceMax = Math.max(...highs.slice(historyStart, historyStart + visibleBars));
  const priceMid = (priceMin + priceMax) / 2;
  const pricePad = Math.max((priceMax - priceMin) * 0.07, priceMid * 0.001, 0.01);

  const candleTrace = {
    type: 'candlestick', x: dates, open: opens, high: highs, low: lows, close: closes,
    increasing: {line: {color:'#2ecc71'}},
    decreasing: {line:{color:'#e74c3c'}},
    name: 'Price', xaxis:'x', yaxis:'y'
  };

  // GATED (new): the existing client-side zigzag now sits behind its own
  // "Zigzag" checkbox under the new "Weis Lines" layer group, so it can
  // be compared against / turned off in favor of the backend-computed
  // weis_lines.py pivots below -- the two are meant to coexist, not
  // replace one another, per explicit product decision.
  const showZigzag = document.getElementById('showWeisZigzag').checked;
  const waveTraces = showZigzag ? [{
    type: 'scatter', mode: 'lines', x: zx, y: zy,
    line: {color:'#ff3b3b', width:1.5}, name: 'Wave', xaxis:'x', yaxis:'y'
  }] : [];

  let allShapes = [];
  let allAnnotations = [];
  const trendlineSummaries = [];

  // ---- Pattern hits (existing Weis Radar scan results) ----
  const lastDate = dates.length ? dates[dates.length-1] : null;
  const ALL_HITS = mergeHits(HITS, classifySpringsUpthrusts(RAW_BARS));
  // Each current-signal line follows its own chip/checkbox, like the
  // historical markers below: switched off means not drawn.
  const HIT_CHECKBOX_PREFIX = [['SPRING','sig_spring'],['UPTHRUST','sig_upthrust'],
    ['BREAKOUT','sig_breakout'],['BREAKDOWN','sig_breakdown'],['3BAR','sig_3bar']];
  const hitEnabled = (type) => {
    const t = String(type || '').toUpperCase();
    const hit = HIT_CHECKBOX_PREFIX.find(([p]) => t.startsWith(p));
    if (!hit) return true;
    const cb = document.getElementById(hit[1]);
    return !cb || cb.checked;
  };
  for (const h of ALL_HITS) {
    if (!hitEnabled(h.type)) continue;
    const color = PATTERN_COLORS[h.type] || '#94a3b8';
    const level = h.level;
    const eventDate = h.date || lastDate; // Spring/Upthrust have no date -- always "today" by design
    if (level !== null && level !== undefined) {
      let isSupport = SUPPORT_TYPES.has(h.type);
      // Explicit override, requested independently of the general
      // support/resistance convention above: Breakdown's label sits
      // ABOVE its line, Breakout's label sits BELOW its line -- the
      // reverse of the default for just these two types. Spring/
      // Upthrust/Building states are untouched.
      if (h.type === 'BREAKOUT') isSupport = true;
      if (h.type === 'BREAKDOWN') isSupport = false;
      allShapes.push({type:'line', xref:'x', yref:'y', x0:dates[0], x1:dates[dates.length-1],
        y0:level, y1:level, line:{color, width:1.5, dash:'dash'}, opacity:0.6});
      allAnnotations.push({
        xref:'x', yref:'y', x: dates[dates.length-1], y: level,
        text: h.type, showarrow:false, xanchor:'left',
        yanchor: isSupport ? 'top' : 'bottom', yshift: isSupport ? -18 : 18,
        font:{color, size:10}
      });
    }
    if (eventDate) {
      allShapes.push({type:'line', xref:'x', yref:'y domain', x0:eventDate, x1:eventDate,
        y0:0, y1:1, line:{color, width:1, dash:'dot'}, opacity:0.4});
    }
  }

  if (document.getElementById('showCallWall').checked && isValidLevel(callWall, priceMid)) {
    allShapes.push({type:'line', xref:'x', yref:'y', x0:dates[0], x1:dates[dates.length-1], y0:callWall, y1:callWall,
      line:{color:'#4da3ff', width:1.5, dash:'dash'}});
    allAnnotations.push({xref:'x', yref:'y', x:dates[dates.length-1], y:callWall, text:'Call Wall', showarrow:false, xanchor:'left', font:{color:'#4da3ff', size:10}});
  }
  if (document.getElementById('showPutWall').checked && isValidLevel(putWall, priceMid)) {
    allShapes.push({type:'line', xref:'x', yref:'y', x0:dates[0], x1:dates[dates.length-1], y0:putWall, y1:putWall,
      line:{color:'#ffa64d', width:1.5, dash:'dash'}});
    allAnnotations.push({xref:'x', yref:'y', x:dates[dates.length-1], y:putWall, text:'Put Wall', showarrow:false, xanchor:'left', font:{color:'#ffa64d', size:10}});
  }
  // FIX (2026-09-10): now uses isValidLevel() instead of just isNaN()
  // -- confirmed the reported "Gamma Flip at 0" case specifically:
  // 0 passes isNaN() (it's a real number), so the old check let it
  // through and drew a line at y=0, which is what stretched the
  // y-axis autorange down to include it. isValidLevel() rejects this
  // and any other implausible level explicitly.
  if (document.getElementById('showGammaFlip').checked && isValidLevel(gammaFlip, priceMid)) {
    allShapes.push({type:'line', xref:'x', yref:'y', x0:dates[0], x1:dates[dates.length-1], y0:gammaFlip, y1:gammaFlip,
      line:{color:'#b06dff', width:1.5, dash:'dot'}});
    allAnnotations.push({xref:'x', yref:'y', x:dates[dates.length-1], y:gammaFlip, text:'Gamma Flip', showarrow:false, xanchor:'left', font:{color:'#b06dff', size:10}});
  }

  const secondaryChannelConfigs = [
    {enabledId:'showSecUpper', type:'H', d1Id:'secUpperDateA', d2Id:'secUpperDateB', label:'Secondary Channel Upper'},
    {enabledId:'showSecLower', type:'L', d1Id:'secLowerDateA', d2Id:'secLowerDateB', label:'Secondary Channel Lower'}
  ];
  for (const cfg of secondaryChannelConfigs) {
    if (!document.getElementById(cfg.enabledId).checked) continue;
    const d1 = document.getElementById(cfg.d1Id).value.trim();
    const d2 = document.getElementById(cfg.d2Id).value.trim();
    if (!d1 || !d2) continue;
    const line = buildManualTrendline(RAW_BARS, pivots, d1, d2, cfg.type);
    if (!line) continue;
    allShapes.push({type:'line', xref:'x', yref:'y',
      x0: line.x0, x1: line.x1, y0: line.y0, y1: line.y1,
      line:{color:'#ffd166', width:1.3, dash:'dash'}});
    trendlineSummaries.push(
      `<span style="color:#ffd166">■ ${cfg.label}: ${d1} ($${line.p1.price.toFixed(2)}) → ${d2} ($${line.p2.price.toFixed(2)}), extended to ${displayBarDate(RAW_BARS[RAW_BARS.length-1].date)}: $${line.extendedPrice.toFixed(2)}</span>`
    );
  }

  let srCount = 0;
  if (document.getElementById('showSR').checked) {
    const levels = findWellDefinedLevels(pivots, 0.5);
    srCount = levels.length;
    for (const lv of levels) {
      allShapes.push({type:'line', xref:'x', yref:'y',
        x0:dates[0], x1:dates[dates.length-1], y0:lv.price, y1:lv.price,
        line:{color:'#8b98a5', width:1, dash:'dot'}, opacity:0.55});
    }
  }

  // ---- weis_lines.py (PR #15) overlay: pivots / axis lines / trendlines /
  // channels / ice line / confluence. Independent of the existing
  // client-side zigzag above -- coexists with it, same bar-indexed
  // dates[] array is reused so both overlays line up on the same x-axis.
  // WEIS_LINES is null when the backend couldn't compute it for this
  // request (see weis_lines_data in _build_weis_radar_chart_html);
  // every checkbox here is a no-op in that case.
  const weisPivotTrace = {type:'scatter', mode:'markers', x:[], y:[], marker:{size:7, symbol:[], color:[]},
    name:'Pivots', xaxis:'x', yaxis:'y', showlegend:false, hoverinfo:'skip'};
  const weisConfluenceTrace = {type:'scatter', mode:'markers', x:[], y:[], marker:{size:10, symbol:'diamond',
    color:'#eab308', line:{color:'#78350f', width:1}}, name:'Confluence', xaxis:'x', yaxis:'y', showlegend:false,
    hoverinfo:'skip'};
  const weisExtraTraces = [];

  // ---- Stair-step trend boxes (backend/trend_boxes.py): each box spans
  // from the trend high (low for breakdowns) that started the pause to the
  // bar that closed out of it, or to the latest bar while still open.
  {
    const note = document.getElementById('trendBoxesNote');
    const summary = document.getElementById('trendBoxesSummary');
    if (!TREND_BOXES) {
      if (note) note.textContent = 'No active breakout or breakdown on this timeframe, so no boxes.';
      if (summary) summary.textContent = '';
    } else {
      const tb = TREND_BOXES;
      const kind = tb.direction === 'Bullish' ? 'Bullish breakout' : 'Bearish breakdown';
      const text = `${kind}, day ${tb.day} (crossed ${tb.crossing_date} at ${Number(tb.level).toFixed(2)}): ${tb.trend_label}` +
        (tb.pivots_label ? ` | ${tb.pivots_label}` : '');
      if (note) note.textContent = text;
      if (summary) summary.textContent = 'Trend boxes: ' + text;
      if (document.getElementById('showTrendBoxes').checked) {
        const col = tb.direction === 'Bullish' ? '46,204,113' : '231,76,60';
        const lastDate = dates[dates.length - 1];
        for (const b of tb.boxes || []) {
          if (!dates.includes(b.top_date)) continue;
          const x1 = dates.includes(b.end_date) ? b.end_date : lastDate;
          const open = !b.exit;
          allShapes.push({type:'rect', xref:'x', yref:'y', x0:b.top_date, x1, y0:b.low, y1:b.high,
            fillcolor:`rgba(${col},0.10)`, line:{color:`rgba(${col},0.85)`, width:1.4, dash: b.fixed ? 'solid' : 'dot'},
            layer:'below'});
          allAnnotations.push({xref:'x', yref:'y', x:b.top_date, y:b.high, xanchor:'left', yanchor:'bottom',
            text:`Box ${b.number}${open ? ' (open)' : ''}`, showarrow:false,
            font:{color:`rgb(${col})`, size:10}});
        }
      }
    }
  }

  if (WEIS_LINES) {
    const wlBarIndex = (i) => (i >= 0 && i < dates.length) ? dates[i] : null;
    const wlLineX = [dates[0], dates[dates.length - 1]];
    const wlLineY = (slope, intercept) => [slope * 0 + intercept, slope * (dates.length - 1) + intercept];

    if (document.getElementById('showWeisPivots').checked) {
      for (const p of WEIS_LINES.pivots || []) {
        const x = wlBarIndex(p.bar_index);
        if (x === null) continue;
        weisPivotTrace.x.push(x);
        weisPivotTrace.y.push(p.price);
        weisPivotTrace.marker.symbol.push(p.kind === 'swing_high' ? 'triangle-down' : 'triangle-up');
        weisPivotTrace.marker.color.push(p.kind === 'swing_high' ? '#f23645' : '#00d95b');
      }
    }

    if (document.getElementById('showWeisAxisLines').checked) {
      const iceLevel = WEIS_LINES.ice_line_level;
      for (const a of WEIS_LINES.axis_lines || []) {
        const isIce = iceLevel !== null && iceLevel !== undefined && Math.abs(a.level - iceLevel) < 1e-6;
        if (isIce) continue; // drawn separately below, emphasized
        allShapes.push({type:'line', xref:'x', yref:'y', x0:wlLineX[0], x1:wlLineX[1],
          y0:a.level, y1:a.level, line:{color:'#64748b', width:1.3, dash:'dash'}, opacity:0.7});
      }
    }
    if (document.getElementById('showWeisIceLine').checked && WEIS_LINES.ice_line_level != null) {
      const lvl = WEIS_LINES.ice_line_level;
      allShapes.push({type:'line', xref:'x', yref:'y', x0:wlLineX[0], x1:wlLineX[1],
        y0:lvl, y1:lvl, line:{color:'#0ea5b7', width:2.2}});
      allAnnotations.push({xref:'x', yref:'y', x:wlLineX[1], y:lvl, text:'ICE', showarrow:false,
        xanchor:'left', font:{color:'#0ea5b7', size:10, weight:700}});
    }

    if (document.getElementById('showWeisTrendlines').checked) {
      for (const t of WEIS_LINES.support_trendlines || []) {
        const [y0, y1] = wlLineY(t.slope, t.intercept);
        allShapes.push({type:'line', xref:'x', yref:'y', x0:wlLineX[0], x1:wlLineX[1],
          y0, y1, line:{color:'#00d95b', width:1.6}});
      }
      for (const t of WEIS_LINES.resistance_trendlines || []) {
        const [y0, y1] = wlLineY(t.slope, t.intercept);
        allShapes.push({type:'line', xref:'x', yref:'y', x0:wlLineX[0], x1:wlLineX[1],
          y0, y1, line:{color:'#f23645', width:1.6}});
      }
    }
    if (document.getElementById('showWeisChannels').checked) {
      for (const c of WEIS_LINES.channels || []) {
        const [y0, y1] = wlLineY(c.parallel_slope, c.parallel_intercept);
        const isSupportBase = c.trendline.kind === 'swing_low';
        allShapes.push({type:'line', xref:'x', yref:'y', x0:wlLineX[0], x1:wlLineX[1],
          y0, y1, line:{color: isSupportBase ? '#7fd1ae' : '#f0a08f', width:1.2, dash:'dot'}});
      }
    }
    if (document.getElementById('showWeisConfluence').checked) {
      for (const z of WEIS_LINES.confluence || []) {
        const x = wlBarIndex(z.bar_index);
        if (x === null) continue;
        weisConfluenceTrace.x.push(x);
        weisConfluenceTrace.y.push(z.price);
      }
    }
  }
  if (weisPivotTrace.x.length) weisExtraTraces.push(weisPivotTrace);
  if (weisConfluenceTrace.x.length) weisExtraTraces.push(weisConfluenceTrace);

  // ---- Callout collision avoidance ----
  // Effort/Result, SOS/SOW, and Shortening-of-Thrust can all legitimately
  // fire on the SAME bar (a wave can simultaneously be high-effort-low-
  // result AND a Sign of Weakness AND part of a shortening sequence).
  // Each layer used to push its own annotation straight into
  // allAnnotations with a fixed ax/ay, so when more than one fired on
  // the same bar and side, their text boxes landed directly on top of
  // each other -- unreadable except when zoomed in tight, which is
  // exactly how this was originally reported. Instead, every callout is
  // queued here first with just its bar index and side (up/down); once
  // all three layers have queued theirs, groupAndPlaceCallouts() below
  // fans out any bar+side that has more than one, increasing the arrow
  // length AND staggering left/right, so every label stays readable and
  // its own arrow still points at the exact candle it's about.
  const calloutQueue = [];

  let effortCount = 0;
  if (document.getElementById('showEffort').checked) {
    const callouts = classifyEffortResult(RAW_BARS, pivots);
    effortCount = callouts.length;
    for (const c of callouts) {
      calloutQueue.push({
        barIdx: c.end, side: c.direction, color: '#ffd166',
        text: (c.direction === 'up' ? '▲ ' : '▼ ') + c.label, fontSize: 10, baseGap: 28,
      });
    }
  }

  let sosSowCount = 0;
  if (document.getElementById('showSOSSOW').checked) {
    const events = classifySOSSOW(RAW_BARS, pivots, 5);
    sosSowCount = events.length;
    for (const e of events) {
      const color = e.type === 'SOS' ? '#4ade80' : '#f87171';
      calloutQueue.push({
        barIdx: e.idx, side: e.type === 'SOS' ? 'up' : 'down', color,
        text: e.type, fontSize: 11, baseGap: 30,
      });
    }
  }

  let sotCount = 0;
  if (document.getElementById('showSOT').checked) {
    const events = classifyShorteningOfThrust(RAW_BARS, pivots);
    sotCount = events.length;
    for (const e of events) {
      calloutQueue.push({
        barIdx: e.idx, side: e.direction, color: '#ffa64d',
        text: 'SOT', fontSize: 10, baseGap: 22,
      });
    }
  }

  let absorptionCount = 0;
  if (document.getElementById('showAbsorption').checked) {
    const events = classifyAbsorption(RAW_BARS, pivots);
    absorptionCount = events.length;
    for (const e of events) {
      calloutQueue.push({
        barIdx: e.idx, side: e.type === 'top' ? 'up' : 'down', color: '#38bdf8',
        text: 'Absorption', fontSize: 10, baseGap: 26,
      });
    }
  }

  // ---- Weis Radar signals (historical, full-chart) -- ADDED (ported
  // from the standalone demo tool, same session). scanHistoricalPatterns()
  // marks every historical Spring/Upthrust/Breakout/Breakdown occurrence
  // across the whole loaded chart, gated by the checkbox row added above
  // Annotation layers. Distinct from the HITS array/PATTERN_COLORS further
  // up (the live backend scanner's own single most-recent-bar check,
  // rendered unconditionally as dashed lines) -- these are independent
  // overlays, not a replacement for it.
  const HIST_PATTERN_COLORS = {
    SPRING: '#4ade80', UPTHRUST: '#f87171', BREAKOUT: '#60a5fa', BREAKDOWN: '#fb923c',
    '3BAR_BULLISH': '#a3e635', '3BAR_BEARISH': '#fb7185',
  };
  const HIST_PATTERN_CHECKBOX = {
    SPRING: 'sig_spring', UPTHRUST: 'sig_upthrust', BREAKOUT: 'sig_breakout', BREAKDOWN: 'sig_breakdown',
    '3BAR_BULLISH': 'sig_3bar', '3BAR_BEARISH': 'sig_3bar',
  };
  const HIST_PATTERN_SIDE = {
    SPRING: 'up', UPTHRUST: 'down', BREAKOUT: 'up', BREAKDOWN: 'down',
    '3BAR_BULLISH': 'up', '3BAR_BEARISH': 'down',
  };
  const HIST_PATTERN_LABEL = { '3BAR_BULLISH': '3BAR', '3BAR_BEARISH': '3BAR' };
  const histPatternCounts = { SPRING: 0, UPTHRUST: 0, BREAKOUT: 0, BREAKDOWN: 0, '3BAR_BULLISH': 0, '3BAR_BEARISH': 0 };
  for (const e of [...HISTORICAL_PATTERN_EVENTS, ...THREE_BAR_EVENTS]) {
    const cbId = HIST_PATTERN_CHECKBOX[e.type];
    if (!cbId || !document.getElementById(cbId).checked) continue;
    histPatternCounts[e.type]++;
    calloutQueue.push({
      barIdx: e.idx, side: HIST_PATTERN_SIDE[e.type], color: HIST_PATTERN_COLORS[e.type],
      text: HIST_PATTERN_LABEL[e.type] || e.type, fontSize: 10, baseGap: 24,
    });
  }

  function groupAndPlaceCallouts(queue) {
    const groups = {};
    for (const c of queue) {
      const key = c.barIdx + '_' + c.side;
      (groups[key] = groups[key] || []).push(c);
    }
    for (const key in groups) {
      const group = groups[key];
      // Largest baseGap first, so the most "important"-looking callout
      // (already given the biggest default clearance) stays closest and
      // the rest stack further out beyond it, rather than in queue order.
      group.sort((a, b) => b.baseGap - a.baseGap);
      group.forEach((c, i) => {
        const magnitude = c.baseGap + i * 20;
        const ay = c.side === 'up' ? -magnitude : magnitude;
        const ax = i === 0 ? 0 : (i % 2 === 1 ? 1 : -1) * Math.ceil(i / 2) * 26;
        allAnnotations.push({
          xref: 'x', yref: 'y', x: dates[c.barIdx], y: RAW_BARS[c.barIdx].close,
          text: c.text, showarrow: true, arrowhead: 2, arrowsize: 0.8, arrowcolor: c.color,
          ax, ay, font: {color: c.color, size: c.fontSize}, bgcolor: 'rgba(11,15,20,0.78)',
        });
      });
    }
  }
  groupAndPlaceCallouts(calloutQueue);

  let eomCount = 0;
  if (document.getElementById('showEOM').checked) {
    const events = classifyEaseOfMovement(RAW_BARS);
    eomCount = events.length;
    for (const e of events) {
      const color = e.direction === 'up' ? '#60d4a8' : '#e0785c';
      allAnnotations.push({
        xref:'x', yref:'y', x: dates[e.idx], y: e.price,
        text: e.direction === 'up' ? '▲' : '▼',
        showarrow: false, font: {color, size:9},
        yshift: e.direction === 'up' ? -12 : 12,
      });
    }
  }

  let mocCount = 0;
  let mocTrace = null;
  if (document.getElementById('showMOC').checked) {
    const events = classifyMeaningOfClose(RAW_BARS);
    mocCount = events.length;
    mocTrace = {
      type: 'scatter', mode: 'markers', xaxis:'x', yaxis:'y',
      x: events.map(e => dates[e.idx]),
      y: events.map(e => e.price),
      marker: {
        symbol: 'circle', size: 5,
        color: events.map(e => e.type === 'strong' ? '#4ade80' : '#f87171'),
      },
      showlegend: false, hoverinfo: 'skip',
    };
  }

  const manualLineConfigs = [
    {enabledId:'showManualLine1', typeId:'manualType1', d1Id:'manualDate1a', d2Id:'manualDate1b', color:'#ff6ec7'},
    {enabledId:'showManualLine2', typeId:'manualType2', d1Id:'manualDate2a', d2Id:'manualDate2b', color:'#4dd8e6'}
  ];
  for (const cfg of manualLineConfigs) {
    if (!document.getElementById(cfg.enabledId).checked) continue;
    const type = document.getElementById(cfg.typeId).value;
    const d1 = document.getElementById(cfg.d1Id).value.trim();
    const d2 = document.getElementById(cfg.d2Id).value.trim();
    if (!d1 || !d2) continue;
    const line = buildManualTrendline(RAW_BARS, pivots, d1, d2, type);
    if (!line) continue;
    allShapes.push({type:'line', xref:'x', yref:'y',
      x0: line.x0, x1: line.x1, y0: line.y0, y1: line.y1,
      line:{color: cfg.color, width:2}});
    const label = type === 'H' ? 'Resistance' : 'Support';
    trendlineSummaries.push(
      `<span style="color:${cfg.color}">■ ${label}: ${d1} ($${line.p1.price.toFixed(2)}) → ${d2} ($${line.p2.price.toFixed(2)}), extended to ${displayBarDate(RAW_BARS[RAW_BARS.length-1].date)}: $${line.extendedPrice.toFixed(2)}</span>`
    );
  }

  const volTrace = {
    type:'bar', x: dates, y: waveMetric, marker:{color: waveDir.map(d => d === 'up' ? '#2ecc71' : (d === 'down' ? '#e74c3c' : '#555'))},
    name: mode === 'total' ? 'Wave Total Volume' : 'Wave Average Volume',
    xaxis:'x', yaxis:'y2'
  };

  const dailyVolumes = RAW_BARS.map(b => b.volume);
  const dailyVolColors = RAW_BARS.map(b => b.close >= b.open ? '#2ecc71' : '#e74c3c');
  const dailyVolTrace = {
    type:'bar', x: dates, y: dailyVolumes, marker:{color: dailyVolColors, opacity:0.85},
    name: 'Daily Volume', xaxis:'x', yaxis:'y3'
  };
  const maPeriod = Math.max(1, parseInt(document.getElementById('volMaPeriod').value, 10) || 10);
  const maValues = movingAverage(dailyVolumes, maPeriod);
  const maTrace = {
    type:'scatter', mode:'lines', x: dates, y: maValues,
    line:{color:'#ffd166', width:1.5}, name:`${maPeriod}-bar Vol MA`,
    xaxis:'x', yaxis:'y3'
  };

  const visibleWave = waveMetric.slice(historyStart, historyStart + visibleBars);
  const visibleVolume = dailyVolumes.slice(historyStart, historyStart + visibleBars);
  const visibleMa = maValues.slice(historyStart, historyStart + visibleBars).filter(Number.isFinite);
  currentVolumeMax.wave = Math.max(1, ...visibleWave) * 1.12;
  currentVolumeMax.bar = Math.max(1, ...visibleVolume, ...visibleMa) * 1.12;
  const ticks = timeAxis(dates, historyStart, visibleBars);

  const layout = {
    paper_bgcolor:'#0b0f14', plot_bgcolor:'#0b0f14', font:{color:'#c8d3de'},
    margin:{t:CHART_TOP, r:70, l:50, b:CHART_BOTTOM},
    height: CHART_HEIGHT,
    showlegend: false,
    uirevision: `command-chart-${TIMEFRAME}-${historyStart}-${visibleBars}`,
    dragmode: 'zoom',
    // Category positions collapse closed market hours and weekends.
    // Tick labels use the selected interval and New York session time.
    xaxis: {domain:[0,1], anchor:'y3', range:recentRange,
      rangeslider:{visible:false},
      gridcolor:'#1c232d', type:'category',
      tickmode:'array', tickvals:ticks.tickvals, ticktext:ticks.ticktext,
      tickangle:0, automargin:false, tickfont:{size:10}},
    yaxis:  {domain:[0.55, 1], title:'Price', gridcolor:'#1c232d',
      range: [priceMin - pricePad, priceMax + pricePad]},
    yaxis2: {domain:VOLUME_DOMAINS.wave, title: (mode === 'total' ? 'Wave Total Vol' : 'Wave Avg Vol') + ' (cumulative)',
      gridcolor:'#1c232d', rangemode:'tozero', range:[0,currentVolumeMax.wave/waveScale]},
    yaxis3: {domain:VOLUME_DOMAINS.bar, title: `Daily Vol (${maPeriod}-bar MA)`,
      gridcolor:'#1c232d', rangemode:'tozero', range:[0,currentVolumeMax.bar/barScale]},
    shapes: [...ticks.shapes, ...allShapes],
    annotations: allAnnotations
  };

  Plotly.react('chart', [candleTrace, ...waveTraces, ...weisExtraTraces, volTrace, dailyVolTrace, maTrace, ...(mocTrace ? [mocTrace] : [])], layout, {
    responsive:true, displayModeBar:true, displaylogo:false,
    modeBarButtonsToRemove:['select2d','lasso2d','autoScale2d','toggleSpikelines','hoverClosestCartesian','hoverCompareCartesian']
  });
  placeVolumeLadders();
  for (const [axis,id] of [['wave','waveLadder'],['bar','barLadder']]) {
    const scale = scaleFor(axis);
    const ladder = document.getElementById(id);
    ladder.querySelector('span').textContent = `↕ ${axis === 'wave' ? 'Wave' : 'Bar'} ×${scale.toFixed(1)}`;
    ladder.setAttribute('aria-valuenow', scale.toFixed(2));
    ladder.setAttribute('aria-valuemin', '0.25');
    ladder.setAttribute('aria-valuemax', '8');
  }

  document.getElementById('trendlineInfo').innerHTML = trendlineSummaries.join('');

  const upBars = waveDir.filter(d => d === 'up').length;
  const downBars = waveDir.filter(d => d === 'down').length;
  const calibrationStat = (document.getElementById('vibrationMode').value === 'auto' && CALIBRATION_RESULT && CALIBRATION_RESULT.ok)
    ? `<span><b>${CALIBRATION_RESULT.selected.toFixed(2)}%</b> empirical vibration (${CALIBRATION_RESULT.confidence})</span>`
    : `<span><b>${vib}%</b> manual vibration</span>`;
  document.getElementById('stats').innerHTML =
    `<span><b>__SYMBOL__</b></span>` +
    calibrationStat +
    `<span><b>${pivots.length}</b> confirmed pivots</span>` +
    `<span><b>${upBars}</b> up-wave bars</span>` +
    `<span><b>${downBars}</b> down-wave bars</span>` +
    `<span><b>${srCount}</b> S/R levels</span>` +
    `<span><b>${effortCount}</b> effort/result callouts</span>` +
    `<span><b>${sosSowCount}</b> SOS/SOW</span>` +
    `<span><b>${sotCount}</b> shortening of thrust</span>` +
    `<span><b>${absorptionCount}</b> absorption</span>` +
    `<span><b>${eomCount}</b> ease of movement</span>` +
    `<span><b>${mocCount}</b> meaning of close</span>` +
    `<span><b>${ALL_HITS.length}</b> scan hits</span>` +
    `<span><b>${RAW_BARS.length}</b> total bars</span>` +
    (WEIS_LINES ? `<span><b>${(WEIS_LINES.pivots||[]).length}</b> weis pivots</span>` +
      `<span><b>${(WEIS_LINES.confluence||[]).length}</b> confluence zones</span>` : '');

  // ADDED (later session): persist current control state on every
  // render -- see saveSettings()/restoreSettings() above render(). This
  // is what lets settings survive a genuine chart reload (new bar
  // closing, symbol/timeframe change) instead of resetting to the
  // hardcoded HTML defaults every time, which is what the user
  // reported as "have to reset everything."
  saveSettings();
}

document.getElementById('vibSlider').addEventListener('input', () => {
  document.getElementById('vibNumber').value = document.getElementById('vibSlider').value;
  render();
});
document.getElementById('vibNumber').addEventListener('input', () => {
  const v = parseFloat(document.getElementById('vibNumber').value);
  const slider = document.getElementById('vibSlider');
  if (!isNaN(v)) {
    // Clamp only the SLIDER's visual position to its own min/max -- the
    // number input itself keeps whatever precise value was typed, even
    // outside the slider's physical range (e.g. 0.03% for very granular
    // intraday use, which the slider's 0.1 step can't represent at all).
    slider.value = Math.min(Math.max(v, parseFloat(slider.min)), parseFloat(slider.max));
  }
  render();
});
document.getElementById('vibrationMode').addEventListener('change', () => {
  updateVibrationModeUI();
  if (document.getElementById('vibrationMode').value === 'auto' && RAW_BARS.length) {
    applyEmpiricalCalibration(true);
  } else {
    render();
  }
  saveSettings();
});
document.getElementById('calibrateBtn').addEventListener('click', () => {
  if (document.getElementById('vibrationMode').value === 'auto') applyEmpiricalCalibration(true);
  saveSettings();
});
document.querySelectorAll('input[name=volmode]').forEach(r => r.addEventListener('change', render));
document.getElementById('volMaPeriod').addEventListener('input', render);
document.getElementById('callWall').addEventListener('input', render);
document.getElementById('putWall').addEventListener('input', render);
document.getElementById('gammaFlip').addEventListener('input', render);
document.getElementById('showCallWall').addEventListener('change', render);
document.getElementById('showPutWall').addEventListener('change', render);
document.getElementById('showGammaFlip').addEventListener('change', render);
document.getElementById('showSecUpper').addEventListener('change', render);
document.getElementById('showSecLower').addEventListener('change', render);
document.getElementById('secUpperDateA').addEventListener('change', render);
document.getElementById('secUpperDateB').addEventListener('change', render);
document.getElementById('secLowerDateA').addEventListener('change', render);
document.getElementById('secLowerDateB').addEventListener('change', render);
document.getElementById('showSR').addEventListener('change', render);
document.getElementById('showEffort').addEventListener('change', render);
document.getElementById('showManualLine1').addEventListener('change', render);
document.getElementById('manualType1').addEventListener('change', render);
document.getElementById('manualDate1a').addEventListener('change', render);
document.getElementById('manualDate1b').addEventListener('change', render);
document.getElementById('showManualLine2').addEventListener('change', render);
document.getElementById('sig_spring').addEventListener('change', render);
document.getElementById('sig_upthrust').addEventListener('change', render);
document.getElementById('sig_breakout').addEventListener('change', render);
document.getElementById('sig_breakdown').addEventListener('change', render);
document.getElementById('sig_3bar').addEventListener('change', render);
document.getElementById('showTrendBoxes').addEventListener('change', render);
document.getElementById('manualType2').addEventListener('change', render);
document.getElementById('manualDate2a').addEventListener('change', render);
document.getElementById('manualDate2b').addEventListener('change', render);

// Weis Lines (PR #15) layer toggles. "All" is a momentary action, not a
// persisted state of its own (see PERSISTED_CHECKBOX_IDS note above):
// checking it sets every other Weis Lines checkbox to checked, so each
// one remains individually adjustable afterward rather than being
// permanently slaved to "All".
const WEIS_LINES_CHECKBOX_IDS = [
  'showWeisZigzag', 'showWeisPivots', 'showWeisAxisLines',
  'showWeisTrendlines', 'showWeisChannels', 'showWeisIceLine', 'showWeisConfluence',
];
for (const id of WEIS_LINES_CHECKBOX_IDS) {
  document.getElementById(id).addEventListener('change', render);
}
document.getElementById('showWeisAll').addEventListener('change', (e) => {
  const checked = e.target.checked;
  for (const id of WEIS_LINES_CHECKBOX_IDS) {
    document.getElementById(id).checked = checked;
  }
  saveSettings();
  render();
});

// ADDED (2026-09-10): on-screen, on-demand report summarizing the
// stock/market's own behavior for the currently loaded symbol --
// explicitly scoped (per direct request) to market/symbol behavior,
// not the user's own trading decisions. Built entirely from data
// already available client-side for the chart itself; recomputes
// the same zigzag/wave-volume analysis render() already performs
// rather than introducing new shared state to pass values out of
// render()'s own local scope.
const currentSymbol = __SYMBOL_JSON__;
const etNumeric = new Intl.DateTimeFormat('en-CA', {
  timeZone:'America/New_York', year:'numeric', month:'2-digit', day:'2-digit',
  hour:'2-digit', minute:'2-digit', hour12:false
});
function etParts(raw) {
  const t = new Date(/[zZ]|[+-][0-9]{2}:[0-9]{2}$/.test(String(raw)) ? raw : raw + 'Z');
  if (Number.isNaN(t.getTime())) return null;
  const f = Object.fromEntries(etNumeric.formatToParts(t).map(p => [p.type, p.value]));
  return {day: f.year + '-' + f.month + '-' + f.day, time: (f.hour === '24' ? '00' : f.hour) + ':' + f.minute};
}
function displayBarDate(raw) {
  if (IS_DAILY_TF) return barCalendar(raw).day;
  const p = etParts(raw);
  return p ? p.day + ' ' + p.time + ' ET' : String(raw);
}
function mergeHits(backendHits, clientHits) {
  const seen = new Set(), out = [];
  for (const h of [...(backendHits || []), ...(clientHits || [])]) {
    const key = [h.type, Number.isFinite(Number(h.level)) ? Number(h.level).toFixed(2) : '', h.date || ''].join('|');
    if (seen.has(key)) continue;
    seen.add(key); out.push(h);
  }
  return out;
}
function classifySpringsUpthrusts(bars, lookback=40, followThroughBars=5, maxBreachPct=15) {
  const events = [];
  let lastFlaggedIdx = -Infinity;
  const minGap = followThroughBars;
  for (let i = lookback; i < bars.length; i++) {
    if (i - lastFlaggedIdx < minGap) continue;
    const windowLows = bars.slice(i - lookback, i).map(b => b.low);
    const windowHighs = bars.slice(i - lookback, i).map(b => b.high);
    const rangeLow = Math.min(...windowLows);
    const rangeHigh = Math.max(...windowHighs);
    if (bars[i].low < rangeLow) {
      const breachPct = (rangeLow - bars[i].low) / rangeLow * 100;
      if (breachPct <= maxBreachPct) {
        const windowEnd = Math.min(i + followThroughBars, bars.length - 1);
        let reclaimedAt = -1;
        for (let k = i; k <= windowEnd; k++) {
          if (bars[k].close >= rangeLow) { reclaimedAt = k; break; }
        }
        if (reclaimedAt !== -1) {
          events.push({idx: reclaimedAt, type: 'SPRING', level: rangeLow, date: bars[reclaimedAt].date});
          lastFlaggedIdx = reclaimedAt;
        } else if (windowEnd === bars.length - 1 && windowEnd - i < followThroughBars) {
          events.push({idx: bars.length - 1, type: 'SPRING_BUILDING', level: rangeLow, date: bars[bars.length-1].date});
          lastFlaggedIdx = bars.length;
        } else {
          events.push({idx: windowEnd, type: 'BREAKDOWN', level: rangeLow, date: bars[windowEnd].date});
          lastFlaggedIdx = windowEnd;
        }
        continue;
      }
    }
    if (bars[i].high > rangeHigh) {
      const breachPct = (bars[i].high - rangeHigh) / rangeHigh * 100;
      if (breachPct <= maxBreachPct) {
        const windowEnd = Math.min(i + followThroughBars, bars.length - 1);
        let reclaimedAt = -1;
        for (let k = i; k <= windowEnd; k++) {
          if (bars[k].close <= rangeHigh) { reclaimedAt = k; break; }
        }
        if (reclaimedAt !== -1) {
          events.push({idx: reclaimedAt, type: 'UPTHRUST', level: rangeHigh, date: bars[reclaimedAt].date});
          lastFlaggedIdx = reclaimedAt;
        } else if (windowEnd === bars.length - 1 && windowEnd - i < followThroughBars) {
          events.push({idx: bars.length - 1, type: 'UPTHRUST_BUILDING', level: rangeHigh, date: bars[bars.length-1].date});
          lastFlaggedIdx = bars.length;
        } else {
          events.push({idx: windowEnd, type: 'BREAKOUT', level: rangeHigh, date: bars[windowEnd].date});
          lastFlaggedIdx = windowEnd;
        }
      }
    }
  }
  return events;
}
function fmtPct(x) { return (x >= 0 ? '+' : '') + x.toFixed(2) + '%'; }
function generatePsychologicalNarrative(bars, pivots, n, sosSow, sot, eom, moc, absorption, effortResult, patterns, srLevels, state, extremeIdx) {
  // ---- Weaves the same real, dated signals used in the factual
  // sections below into ONE connected story, the way a person reading
  // the tape actually would. Three things this version does that the
  // first pass didn't: (1) opens by sizing the current move against
  // the broader trend, so a pullback reads as "how big, compared to
  // what"
  // rather than floating context-free; (2) checks the wave that
  // LED INTO the current swing, not just the last two-to-three legs,
  // since "was the move that got us here contested" is real evidence
  // even when it falls just outside a narrow recent window; (3)
  // explicitly checks the last 10 Meaning-of-the-Close readings
  // against the wave's own labeled direction and names it when they're
  // in tension -- a down-wave with mostly strong closes underneath it
  // is a genuinely different, more specific situation than a down-wave
  // with mostly weak ones, and the earlier version never surfaced that
  // distinction at all.
  const segments = buildWaveSegments(bars, pivots);
  if (extremeIdx !== null && extremeIdx !== undefined && state && pivots.length) {
    const lastPivot = pivots[pivots.length - 1];
    segments.push({startIdx: lastPivot.idx, endIdx: extremeIdx, direction: state, forming: true, startPrice: lastPivot.price});
  }
  if (!segments.length) {
    return ["Not enough confirmed wave structure yet to build a psychological read -- try a lower vibration setting, or more data."];
  }
  function effortFor(seg) {
    return effortResult.find(e => e.start === seg.startIdx && e.end === seg.endIdx);
  }
  function sotFor(seg) {
    return sot.find(s => s.idx === seg.endIdx);
  }
  function effortClauseFor(ef) {
    if (!ef) return '';
    if (ef.label === 'Supply') return `, but only after real sellers pushed back hard enough to force ${ef.relEffort}x the usual volume for a move this size -- genuine resistance, not an empty path higher`;
    if (ef.label === 'Demand') return `, but only after real buyers defended hard enough to force ${ef.relEffort}x the usual volume for a move this size -- genuine support, not a freefall`;
    if (ef.label === 'Weak demand') return `, and did so on just ${ef.relEffort}x the usual volume -- more a case of sellers stepping aside than buyers pressing with conviction`;
    if (ef.label === 'Weak supply') return `, and did so on just ${ef.relEffort}x the usual volume -- more a lack of buying interest than sellers pressing with conviction`;
    return '';
  }
  function describeWave(seg, isForming) {
    const startPrice = (seg.startPrice !== undefined) ? seg.startPrice : bars[seg.startIdx].close;
    const endPrice = isForming ? bars[seg.endIdx].close : (seg.endPrice !== undefined ? seg.endPrice : bars[seg.endIdx].close);
    const startDate = bars[seg.startIdx].date, endDate = bars[seg.endIdx].date;
    const dirWord = seg.direction === 'up' ? 'rally' : 'decline';
    const ef = effortFor(seg);
    const st = sotFor(seg);
    const effortClause = effortClauseFor(ef);
    let thrustClause = '';
    if (st) thrustClause = ` This leg also made noticeably less progress than the ${seg.direction}-waves before it -- the move was already losing steam before it ended.`;
    const formingNote = isForming ? ' (still developing)' : '';
    return `From ${startPrice.toFixed(2)} on ${startDate} to ${endPrice.toFixed(2)} on ${endDate}${formingNote}, the ${dirWord} ran its course${effortClause}.${thrustClause}`;
  }
  const paragraphs = [];
  const recentSegs = segments.slice(-3); // last 2 confirmed + the forming one, when available
  // Opening: size the current move against the broader trend, so the
  // reader knows whether this is a minor wobble or something bigger.
  {
    const first = bars[0], lastBar = bars[n - 1];
    const totalChangePct = (lastBar.close - first.close) / first.close * 100;
    const current = segments[segments.length - 1];
    const priorExtreme = current.startPrice !== undefined ? current.startPrice : bars[current.startIdx].close;
    const nowPrice = bars[n - 1].close;
    const legPct = (nowPrice - priorExtreme) / priorExtreme * 100;
    const trendWord = totalChangePct >= 0 ? 'advanced' : 'declined';
    let sizeWord;
    const absLeg = Math.abs(legPct);
    if (absLeg < 2) sizeWord = 'a minor, so-far unremarkable';
    else if (absLeg < 5) sizeWord = 'a moderate';
    else sizeWord = 'a sharp, sizeable';
    paragraphs.push(`${bars[0] === first ? '' : ''}Over the full period shown, price has ${trendWord} ${fmtPct(totalChangePct)}. The current ${current.direction === 'up' ? 'rally' : 'pullback'} off ${priorExtreme.toFixed(2)} is, so far, ${sizeWord} move (${fmtPct(legPct)}) -- worth keeping in mind as scale for everything below: not every wiggle in the data is structurally significant, and this framing is here so the signals that follow aren't read as more dramatic than the price action actually justifies.`);
  }
  const waveNarrative = recentSegs.map((seg, i) => describeWave(seg, seg.forming === true)).join(' ');
  paragraphs.push(waveNarrative);
  // The wave that LED INTO the story -- not just the last 2-3 legs.
  // Whether the move that produced the current swing's starting point
  // was itself contested is real, relevant evidence for whether the
  // current swing is likely to hold or reverse, even when it falls
  // just outside a narrow "last 3 waves" window.
  if (segments.length > recentSegs.length) {
    const leadIn = segments[segments.length - recentSegs.length - 1];
    const ef = effortFor(leadIn);
    if (ef) {
      const leadInPrice = leadIn.endPrice !== undefined ? leadIn.endPrice : bars[leadIn.endIdx].close;
      const leadInDate = bars[leadIn.endIdx].date;
      paragraphs.push(`Worth noting for context: the ${leadIn.direction}-wave that led into this stretch (ending ${leadInPrice.toFixed(2)} on ${leadInDate})${effortClauseFor(ef)}. That's relevant to how much weight the current swing deserves -- ${ef.label.startsWith('Weak') ? "the move that set up this level wasn't itself built on much conviction" : "real effort was already being spent defending or contesting this level before the current swing even began"}.`);
    }
  }
  // Neither leg built on conviction -- drift, not a fight
  if (recentSegs.length >= 2) {
    const a = effortFor(recentSegs[recentSegs.length - 2]);
    const b = effortFor(recentSegs[recentSegs.length - 1]);
    const aWeak = a && a.label.startsWith('Weak');
    const bWeak = b && b.label.startsWith('Weak');
    if (aWeak && bWeak) {
      paragraphs.push(`Neither leg was built on real conviction from either side -- that combination usually reads as drift within an existing trend rather than a genuine change of control.`);
    }
  }
  // Last-10-closes tension check against the wave's own labeled
  // direction -- this is the specific thing the first version missed
  // entirely. A down-wave riding mostly strong closes underneath it is
  // a meaningfully different, more specific read than a down-wave with
  // mostly weak ones, and it's a real point of interest either way.
  if (moc.length >= 3) {
    const recentMoc = moc.slice(-10);
    const strongCount = recentMoc.filter(e => e.type === 'strong').length;
    const weakCount = recentMoc.filter(e => e.type === 'weak').length;
    const current = segments[segments.length - 1];
    if (current.direction === 'down' && strongCount > weakCount) {
      paragraphs.push(`There's a real tension worth naming here: the wave structure is currently labeled a decline, but of the last ${recentMoc.length} notable closes, ${strongCount} were strong versus ${weakCount} weak -- buyers have been reasserting themselves into the close more often than not, even while the broader swing points down. That combination often shows up when a pullback is running out of sellers rather than gathering new ones -- worth watching for confirmation rather than assuming the down-wave has full control.`);
    } else if (current.direction === 'up' && weakCount > strongCount) {
      paragraphs.push(`There's a real tension worth naming here: the wave structure is currently labeled a rally, but of the last ${recentMoc.length} notable closes, ${weakCount} were weak versus ${strongCount} strong -- sellers have been reasserting themselves into the close more often than not, even while the broader swing points up. That combination often shows up when a rally is running out of genuine demand rather than gathering more of it -- worth watching for confirmation rather than assuming the up-wave has full control.`);
    } else if (current.direction === 'down' && weakCount > strongCount) {
      paragraphs.push(`The last ${recentMoc.length} notable closes lean the same way as the broader wave -- ${weakCount} weak versus ${strongCount} strong -- meaning the day-to-day closing behavior is confirming the decline, not contradicting it.`);
    } else if (current.direction === 'up' && strongCount > weakCount) {
      paragraphs.push(`The last ${recentMoc.length} notable closes lean the same way as the broader wave -- ${strongCount} strong versus ${weakCount} weak -- meaning the day-to-day closing behavior is confirming the rally, not contradicting it.`);
    }
  }
  // Current wave volume vs. its own recent history
  const current = segments[segments.length - 1];
  const sameDir = segments.filter(s => s.direction === current.direction).slice(0, -1).slice(-3);
  if (sameDir.length) {
    let curVol = 0;
    for (let i = current.startIdx; i <= current.endIdx; i++) curVol += bars[i].volume;
    const medVol = _median(sameDir.map(s => {
      let v = 0; for (let i = s.startIdx; i <= s.endIdx; i++) v += bars[i].volume; return v;
    }));
    const ratio = medVol ? curVol / medVol : 1;
    if (ratio >= 1.15) {
      paragraphs.push(`The ${current.direction}-wave now underway is running at ${ratio.toFixed(2)}x the volume of its recent predecessors -- real, fresh participation behind this specific move, not just an absence of the other side.`);
    } else if (ratio <= 0.85) {
      paragraphs.push(`The ${current.direction}-wave now underway is running at just ${ratio.toFixed(2)}x the volume of its recent predecessors -- this move has less committed participation behind it than the pattern that came before it.`);
    }
  }
  // Absorption, SOS/SOW -- woven in when they fall within the wave structure just narrated
  const storyStartIdx = recentSegs[0].startIdx;
  const recentAbsorption = absorption.filter(a => a.idx >= storyStartIdx);
  if (recentAbsorption.length) {
    const latest = recentAbsorption[recentAbsorption.length - 1];
    const date = bars[latest.idx].date;
    const text = latest.type === 'top'
      ? `Also within this stretch, on ${date}: a wide, high-volume bar near the high failed to follow through, with support levels still rising behind it -- the signature of large, patient buying quietly absorbing supply rather than panicking out.`
      : `Also within this stretch, on ${date}: a wide, high-volume bar near the low failed to follow through, with resistance levels still falling behind it -- the signature of persistent selling quietly overwhelming buying interest.`;
    paragraphs.push(text);
  }
  const recentSosSow = sosSow.filter(e => e.idx >= storyStartIdx);
  if (recentSosSow.length) {
    const latest = recentSosSow[recentSosSow.length - 1];
    const date = bars[latest.idx].date;
    const text = latest.type === 'SOS'
      ? `This same stretch also produced a confirmed Sign of Strength on ${date} at ${latest.price.toFixed(2)} -- a genuine break above a meaningful prior high that the next wave held rather than gave back.`
      : `This same stretch also produced a confirmed Sign of Weakness on ${date} at ${latest.price.toFixed(2)} -- a genuine break below a meaningful prior low that the next wave held rather than reclaimed.`;
    paragraphs.push(text);
  }
  // Pattern TRACK RECORD, not just the single latest event -- how
  // reliable have breakouts/breakdowns actually been in this
  // instrument's own recent history, versus failed springs/upthrusts.
  if (patterns.length) {
    const recent = patterns.slice(-5);
    const held = recent.filter(p => p.type === 'BREAKOUT' || p.type === 'BREAKDOWN').length;
    const failed = recent.filter(p => p.type === 'SPRING' || p.type === 'UPTHRUST').length;
    const latest = recent[recent.length - 1];
    let latestText = null;
    if (latest.type === 'SPRING') latestText = `a Spring confirmed on ${latest.date} at ${latest.level.toFixed(2)} -- anyone who sold that breakdown expecting it to hold is now trapped and facing pressure to cover`;
    else if (latest.type === 'UPTHRUST') latestText = `an Upthrust confirmed on ${latest.date} at ${latest.level.toFixed(2)} -- anyone who bought that breakout expecting it to hold is now trapped and facing pressure to sell`;
    else if (latest.type === 'BREAKDOWN') latestText = `a genuine Breakdown confirmed on ${latest.date} at ${latest.level.toFixed(2)} -- that level gave way for real, not a shakeout`;
    else if (latest.type === 'BREAKOUT') latestText = `a genuine Breakout confirmed on ${latest.date} at ${latest.level.toFixed(2)} -- that level gave way for real, not a failed test`;
    let trackText = '';
    if (held > failed && recent.length >= 3) trackText = ` More broadly, ${held} of the last ${recent.length} level tests in this data have genuinely held versus ${failed} that failed and trapped one side -- a track record that's favored whichever side breaks a level cleanly, which matters for how much weight to put on the most recent one.`;
    else if (failed > held && recent.length >= 3) trackText = ` More broadly, ${failed} of the last ${recent.length} level tests in this data have been failed springs or upthrusts versus only ${held} that genuinely held -- a track record of false breaks, which argues for more caution before assuming the most recent one is different.`;
    if (latestText) paragraphs.push(`The most recent level test was ${latestText}.${trackText}`);
  }
  // Close on the nearest real level
  if (srLevels && srLevels.length) {
    const lastClose = bars[n - 1].close;
    const nearby = srLevels
      .map(lv => ({...lv, dist: (lv.price - lastClose) / lastClose * 100}))
      .sort((a, b) => Math.abs(a.dist) - Math.abs(b.dist))[0];
    if (nearby && Math.abs(nearby.dist) <= 3) {
      const direction = nearby.dist >= 0 ? 'above' : 'below';
      const verb = nearby.dist >= 0 ? 'push through' : 'hold';
      paragraphs.push(`The level to watch is ${nearby.price.toFixed(2)} (${nearby.touches} touches, ${Math.abs(nearby.dist).toFixed(1)}% ${direction} the current close) -- whether price can genuinely ${verb} it, especially on continued volume, is the next real test of which side actually has the upper hand here.`);
    }
  }
  if (!paragraphs.length) {
    return ["Not enough distinct signal activity in the current wave structure to build a connected psychological read -- try a lower vibration setting for a finer-grained view."];
  }
  return paragraphs;
}
function generateReport() {
  const BARS = RAW_BARS.map(b => Object.assign({}, b, {date: displayBarDate(b.date)}));
  if (!BARS.length) return;
  const vib = parseFloat(document.getElementById('vibNumber').value);
  const {pivots, state, extremeIdx, extremePrice} = computeZigZag(BARS, vib);
  const n = BARS.length;
  const first = BARS[0], last = BARS[n - 1];
  const totalChangePct = (last.close - first.close) / first.close * 100;
  const sosSow = classifySOSSOW(BARS, pivots, 5);
  const sot = classifyShorteningOfThrust(BARS, pivots);
  const eom = classifyEaseOfMovement(BARS);
  const moc = classifyMeaningOfClose(BARS);
  const absorption = classifyAbsorption(BARS, pivots);
  const effortResult = classifyEffortResult(BARS, pivots);
  const srLevels = findWellDefinedLevels(pivots, 0.5);
  const patterns = classifySpringsUpthrusts(BARS);
  const lines = [];
  lines.push(`WEIS RADAR REPORT -- ${currentSymbol || '(symbol not entered)'}`);
  const vibrationMode = document.getElementById('vibrationMode').value;
  const vibLabel = vibrationMode === 'auto' ? `${vib}% empirically calibrated vibration` : `${vib}% manual vibration`;
  lines.push(`${first.date} through ${last.date}  (${n} bars, ${vibLabel})`);
  lines.push('='.repeat(70));
  lines.push('');
  lines.push('VIBRATION CALIBRATION');
  if (CALIBRATION_RESULT && CALIBRATION_RESULT.ok) {
    const c = CALIBRATION_RESULT;
    lines.push(`  Mode: ${vibrationMode === 'auto' ? 'EMPIRICAL AUTO' : 'MANUAL OVERRIDE (empirical result shown for comparison)'}`);
    lines.push(`  Empirically calibrated threshold: ${c.selected.toFixed(2)}%`);
    lines.push(`  Stable historical range: ${c.stableMin.toFixed(2)}% to ${c.stableMax.toFixed(2)}%`);
    lines.push(`  Confidence: ${c.confidence}`);
    lines.push(`  Historical median True Range: ${c.medianTRPct.toFixed(2)}%`);
    lines.push(`  Pivot topology stability: ${(c.stability * 100).toFixed(0)}%`);
    if (c.medianWavePct != null) lines.push(`  Median completed wave at calibrated threshold: ${c.medianWavePct.toFixed(2)}% over ${Number(c.medianWaveBars).toFixed(1)} bars`);
    lines.push(`  Method: ${c.reason}`);
    lines.push("  Principle: select the lowest threshold that preserves stable behavioral structure from the instrument\\'s own historical price action; do not optimize for the number of signals.");
  } else {
    lines.push('  Empirical calibration unavailable for this dataset.');
  }
  lines.push('');
  lines.push('PRICE ACTION');
  lines.push(`  ${first.close.toFixed(2)} -> ${last.close.toFixed(2)}  (${fmtPct(totalChangePct)} over the full period)`);
  lines.push(`  Current wave: ${state || 'not yet confirmed'} (${pivots.length} confirmed pivots at this vibration setting)`);
  if (pivots.length >= 2) {
    const recentPivots = pivots.slice(-3);
    lines.push(`  Most recent pivots: ` + recentPivots.map(p => `${p.type}@${p.price.toFixed(2)} (${BARS[p.idx].date})`).join('  ->  '));
  }
  lines.push('');
  lines.push('PSYCHOLOGICAL READ (most recent signals)');
  lines.push('  The section below interprets what the signals above suggest about');
  lines.push('  market participants\\' likely behavior -- this is inference, not');
  lines.push('  certainty. The same signal can sometimes be read more than one way,');
  lines.push('  and markets can behave irrationally regardless of what the tape');
  lines.push('  suggests. Treat this as a hypothesis to test against your own');
  lines.push('  reading, not a conclusion.');
  lines.push('');
  const psychNarrative = generatePsychologicalNarrative(BARS, pivots, n, sosSow, sot, eom, moc, absorption, effortResult, patterns, srLevels, state, extremeIdx);
  psychNarrative.forEach(p => { lines.push('  ' + p); lines.push(''); });
  lines.push('VOLUME');
  {
    // Wave volume: include the current, still-forming wave (from the
    // last confirmed pivot to the present bar) alongside the fully
    // confirmed ones, since "what's the volume doing right now" is
    // exactly the question this section exists to answer.
    const segments = buildWaveSegments(BARS, pivots);
    if (extremeIdx !== null && extremeIdx !== undefined && state) {
      const lastPivotIdx = pivots.length ? pivots[pivots.length - 1].idx : 0;
      let curVol = 0;
      for (let i = lastPivotIdx; i <= extremeIdx; i++) curVol += BARS[i].volume;
      segments.push({direction: state, volume: curVol, startIdx: lastPivotIdx, endIdx: extremeIdx, forming: true});
    }
    if (segments.length) {
      const current = segments[segments.length - 1];
      const sameDir = segments.filter(s => s.direction === current.direction).slice(0, -1).slice(-3);
      if (sameDir.length) {
        const medVol = _median(sameDir.map(s => s.volume));
        const ratio = medVol ? current.volume / medVol : 1;
        lines.push(`  Current ${current.direction}-wave${current.forming ? ' (still forming)' : ''}: ${current.volume.toLocaleString()} volume, ${ratio.toFixed(2)}x the median of the last ${sameDir.length} ${current.direction}-waves.`);
      } else {
        lines.push(`  Current ${current.direction}-wave${current.forming ? ' (still forming)' : ''}: ${current.volume.toLocaleString()} volume (no prior same-direction waves yet to compare against).`);
      }
    }
    // Daily volume trend: recent average vs. the preceding period, plus
    // the single highest-volume bar in the dataset as a climax marker.
    const recentN = Math.min(10, n);
    const recent = BARS.slice(-recentN).map(b => b.volume);
    const priorN = Math.min(10, n - recentN);
    const recentAvg = recent.reduce((a, v) => a + v, 0) / recent.length;
    if (priorN > 0) {
      const prior = BARS.slice(-(recentN + priorN), -recentN).map(b => b.volume);
      const priorAvg = prior.reduce((a, v) => a + v, 0) / prior.length;
      const changePct = priorAvg ? (recentAvg - priorAvg) / priorAvg * 100 : 0;
      lines.push(`  Daily volume, last ${recentN} bars vs. the ${priorN} before that: ${fmtPct(changePct)} (${changePct >= 0 ? 'expanding' : 'contracting'}).`);
    }
    let maxVolIdx = 0;
    for (let i = 1; i < n; i++) if (BARS[i].volume > BARS[maxVolIdx].volume) maxVolIdx = i;
    const barsAgo = n - 1 - maxVolIdx;
    lines.push(`  Highest single-bar volume in this dataset: ${BARS[maxVolIdx].volume.toLocaleString()} on ${BARS[maxVolIdx].date} (${barsAgo === 0 ? 'the most recent bar' : barsAgo + ' bars ago'}).`);
  }
  lines.push('');
  lines.push('EFFORT VS. RESULT (Weis -- core theme throughout the book)');
  if (effortResult.length) {
    effortResult.slice(-5).forEach(c => {
      lines.push(`  ${BARS[c.end].date}  ${c.direction === 'up' ? 'up-wave' : 'down-wave'} -- ${c.label} (relative effort ${c.relEffort}x median)`);
    });
  } else {
    lines.push('  None detected at the current vibration setting.');
  }
  lines.push('');
  lines.push('SHORTENING OF THE THRUST (Weis, "Trades About to Happen," p.174)');
  if (sot.length) {
    sot.slice(-5).forEach(e => lines.push(`  ${BARS[e.idx].date}  ${e.direction}-wave thrust notably shorter than the two preceding it`));
  } else {
    lines.push('  None detected.');
  }
  lines.push('');
  lines.push('EASE OF MOVEMENT (Weis, p.4 / p.123)');
  if (eom.length) {
    const upCount = eom.filter(e => e.direction === 'up').length;
    const downCount = eom.filter(e => e.direction === 'down').length;
    lines.push(`  ${eom.length} notably wide-range bars (${upCount} up, ${downCount} down). Most recent: ${BARS[eom[eom.length-1].idx].date} (${eom[eom.length-1].direction}).`);
  } else {
    lines.push('  None detected.');
  }
  lines.push('');
  lines.push('MEANING OF THE CLOSE (Weis, throughout the book)');
  if (moc.length) {
    const strongCount = moc.filter(e => e.type === 'strong').length;
    const weakCount = moc.filter(e => e.type === 'weak').length;
    const recentMoc = moc.slice(-10);
    const recentStrong = recentMoc.filter(e => e.type === 'strong').length;
    const recentWeak = recentMoc.filter(e => e.type === 'weak').length;
    lines.push(`  ${moc.length} total (${strongCount} strong, ${weakCount} weak) on above-average volume. Of the last 10: ${recentStrong} strong, ${recentWeak} weak.`);
  } else {
    lines.push('  None detected.');
  }
  lines.push('');
  lines.push('ABSORPTION (Weis, Ch.7)');
  if (absorption.length) {
    absorption.forEach(e => lines.push(`  ${BARS[e.idx].date}  ${e.type === 'top' ? 'bullish, at a high' : 'bearish, at a low'} -- wide, high-volume bar with no follow-through, rising supports/falling resistance behind it`));
  } else {
    lines.push('  None detected.');
  }
  lines.push('');
  lines.push('SIGN OF STRENGTH / SIGN OF WEAKNESS (classic Wyckoff Method, not from Weis\\'s own book)');
  if (sosSow.length) {
    sosSow.slice(-5).forEach(e => lines.push(`  ${BARS[e.idx].date}  ${e.type} confirmed at ${e.price.toFixed(2)} (held on the following wave)`));
  } else {
    lines.push('  None confirmed at the current vibration setting.');
  }
  lines.push('');
  lines.push('SPRING / UPTHRUST / BREAKOUT / BREAKDOWN (classic Wyckoff Method)');
  if (patterns.length) {
    patterns.slice(-5).forEach(e => lines.push(`  ${e.date}  ${e.type} at ${e.level.toFixed(2)}`));
  } else {
    lines.push('  None detected.');
  }
  lines.push('');
  lines.push('WELL-DEFINED SUPPORT/RESISTANCE (2+ pivot touches within 0.5%)');
  if (srLevels.length) {
    const nearby = srLevels.map(lv => ({...lv, dist: Math.abs(lv.price - last.close) / last.close * 100}))
                            .sort((a, b) => a.dist - b.dist).slice(0, 5);
    nearby.forEach(lv => lines.push(`  ${lv.price.toFixed(2)}  (${lv.touches} touches, ${lv.dist.toFixed(1)}% from current close)`));
  } else {
    lines.push('  None found.');
  }
  lines.push('');
  lines.push('='.repeat(70));
  lines.push('This is an algorithmic summary of the pattern-detection layers built into this');
  lines.push('tool -- it is not David Weis\\'s own judgment, and it is not a recommendation.');
  lines.push('Weis himself is explicit that reading a chart this way "is an art, not an');
  lines.push('automatic trading device." Use this as a starting point for your own reading');
  lines.push('of the chart, not a substitute for it.');
  const panel = document.getElementById('reportPanel');
  panel.textContent = lines.join('\\n');
  panel.style.display = 'block';
  document.getElementById('reportStatus').textContent = 'Report generated.';
}
document.getElementById('generateReportBtn').addEventListener('click', generateReport);
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    const panel = document.getElementById('reportPanel');
    if (panel.style.display === 'block') panel.style.display = 'none';
  }
});

document.getElementById('resetZoomBtn').addEventListener('click', () => {
  const {start,count} = getWindow();
  const shown = RAW_BARS.slice(start,start+count);
  if (!shown.length) return;
  const low = Math.min(...shown.map(b => b.low));
  const high = Math.max(...shown.map(b => b.high));
  const pad = Math.max((high-low)*0.07, (low+high)*0.0005, 0.01);
  Plotly.relayout('chart', {
    'xaxis.range': [start-0.5,start+count-0.5],
    'yaxis.range': [low-pad,high+pad],
    'yaxis2.range': [0,currentVolumeMax.wave/waveScale],
    'yaxis3.range': [0,currentVolumeMax.bar/barScale]
  });
});

// ADDED (later session): receives live price pushes from the parent
// Dash page (see push_live_price_to_command_chart clientside_callback)
// and updates the CURRENT bar's close/high/low in place, then
// re-renders via the existing render() function below -- which calls
// Plotly.react(), an efficient in-place update, NOT a full page
// reload. This is what lets Command Center's chart stay genuinely
// live (price moves every ~10s) without ever reassigning this
// iframe's srcDoc, which was the actual cause of the reported
// "blinking" -- the whole iframe (Plotly.js re-fetch, every trace
// rebuilt from scratch) was reloading just to reflect one bar's price
// tick. Harmless no-op for Weis Radar's own chart, which never
// receives this message since nothing posts to its iframe.
//
// UPDATED (later session): also applies callWall/putWall/gammaFlip if
// present on the message -- these used to be part of the Python-side
// rebuild fingerprint, which meant wall drift (present on both the
// real and synthetic options-data paths, since both are recomputed
// against the live price) forced a full reload roughly every 10
// seconds regardless of timeframe. They now update the same three
// number inputs render() already reads from, so wall drift moves the
// dashed lines in place exactly like a price tick moves the last
// candle -- no reload either way.
// UPDATED (later session): also appends msg.newBar if present -- set
// by build_command_tab() only on the specific tick where exactly one
// bar was appended to the same prior series (a routine live-tick
// rollover, not a symbol/timeframe/lookback change). Without this, a
// genuinely new 1m/5m/15m bar closing was the one remaining case still
// forcing a full chart reload every time it happened -- confirmed via
// Network-tab evidence (plotly.min.js loading fresh from about:srcdoc)
// after price and wall drift had already been excluded from the
// rebuild trigger. Appended BEFORE the price update below, so a price
// arriving in the same message lands on the bar that's now actually
// current, not the one it just replaced.
// UPDATED (later session): user reported the blink was specifically
// the PRESENT CANDLE, expecting it to "only be moving to match the
// last trade." Root cause: even with the reload eliminated, EVERY
// price tick still called the full render() below -- which recomputes
// the entire zigzag, every overlay (SOS/SOW, Shortening of Thrust,
// Absorption, Meaning of the Close, S/R levels, etc.), rebuilds every
// trace from scratch, and hands it all to Plotly.react(). That's a lot
// of redraw work happening every ~10 seconds even without a page
// reload, and very plausibly what was visibly flickering the current
// candle specifically.
//
// A pure price tick (no new bar, no wall change) now takes a much
// lighter path instead: mutate just the last bar's close/high/low and
// call Plotly.restyle() on only the candlestick trace -- a targeted
// attribute patch that leaves every shape, annotation, and other
// trace completely untouched, rather than recomputing and redrawing
// the whole chart. The full render() is still used for the genuinely
// structural cases (a new bar arriving, or a wall level moving),
// since those really do need shapes/annotations to update.
function updateLivePriceOnly(price, volume) {
  if (!RAW_BARS.length) return;
  const last = RAW_BARS[RAW_BARS.length - 1];
  last.close = price;
  last.high = Math.max(last.high, price);
  last.low = Math.min(last.low, price);
  const closes = RAW_BARS.map(b => b.close);
  const highs = RAW_BARS.map(b => b.high);
  const lows = RAW_BARS.map(b => b.low);
  Plotly.restyle('chart', {close: [closes], high: [highs], low: [lows]}, [0]);
  const plot = document.getElementById('chart');
  const iVol = plot.data.findIndex(t => /^Wave (Total|Average) Volume$/.test(t.name || ''));
  const iBar = plot.data.findIndex(t => t.name === 'Daily Volume');
  const iMa = plot.data.findIndex(t => /Vol MA$/.test(t.name || ''));
  const barColors = iBar >= 0 && plot.data[iBar].marker.color;
  const lastColor = last.close >= last.open ? '#2ecc71' : '#e74c3c';
  if (Array.isArray(barColors) && barColors[barColors.length-1] !== lastColor) {
    Plotly.restyle(plot, {'marker.color':[RAW_BARS.map(b => b.close >= b.open ? '#2ecc71' : '#e74c3c')]}, [iBar]);
  }
  const priceRange = plot._fullLayout && plot._fullLayout.yaxis.range;
  if (priceRange && (price > priceRange[1] || price < priceRange[0])) {
    const {start,count} = getWindow();
    const visible = RAW_BARS.slice(start,start+count);
    const low = Math.min(...visible.map(b => b.low));
    const high = Math.max(...visible.map(b => b.high));
    const pad = Math.max((high-low)*0.07,(low+high)*0.0005,0.01);
    Plotly.relayout(plot, {'yaxis.range':[low-pad,high+pad]});
  }
  if (Number.isFinite(volume) && volume >= 0 && last.volume !== volume) {
    last.volume = volume;
    const volumes = RAW_BARS.map(b => b.volume);
    const period = Math.max(1, parseInt(document.getElementById('volMaPeriod').value, 10) || 10);
    const colors = RAW_BARS.map(b => b.close >= b.open ? '#2ecc71' : '#e74c3c');
    Plotly.restyle(plot, {y:[volumes], 'marker.color':[colors]}, [iBar]);
    Plotly.restyle(plot, {y:[movingAverage(volumes, period)]}, [iMa]);
    const vib = parseFloat(document.getElementById('vibNumber').value);
    const {pivots,state,extremeIdx} = computeZigZag(RAW_BARS, vib);
    const mode = document.querySelector('input[name=volmode]:checked').value;
    const {waveMetric,waveDir} = computeWaveVolume(RAW_BARS, pivots, state, extremeIdx, mode);
    Plotly.restyle(plot, {y:[waveMetric], 'marker.color':[waveDir.map(d => d === 'up' ? '#2ecc71' : (d === 'down' ? '#e74c3c' : '#555'))]}, [iVol]);
    const {start,count} = getWindow();
    const barMax = Math.max(...volumes.slice(start,start+count));
    const waveMax = Math.max(...waveMetric.slice(start,start+count));
    if (barMax > currentVolumeMax.bar / barScale) {
      currentVolumeMax.bar = barMax * 1.12;
      Plotly.relayout(plot, {'yaxis3.range':[0,currentVolumeMax.bar/barScale]});
    }
    if (waveMax > currentVolumeMax.wave / waveScale) {
      currentVolumeMax.wave = waveMax * 1.12;
      Plotly.relayout(plot, {'yaxis2.range':[0,currentVolumeMax.wave/waveScale]});
    }
  }
}

// DIAGNOSTIC (2026-10-08): small grey note, bottom-right, newest last. Records full
// redraws, in-place wall moves and ANY script error, so a blink or a blank chart can be
// matched to a cause without opening the browser console.
function noteLog(text) {
  try {
    let box = document.getElementById('redrawLog');
    if (!box) {
      box = document.createElement('div');
      box.id = 'redrawLog';
      box.style.cssText = 'display:none;position:fixed;left:8px;bottom:4px;font:10px monospace;color:#6b7280;text-align:left;pointer-events:none;z-index:5;white-space:pre';
      document.body.appendChild(box);
      window.__redrawLines = [];
    }
    window.__redrawLines.push(new Date().toLocaleTimeString('en-US', {timeZone: 'America/New_York'}) + ' ' + text);
    window.__redrawLines = window.__redrawLines.slice(-6);
    box.textContent = 'chart log:\\n' + window.__redrawLines.join('\\n');
  } catch (e) { /* diagnostic only */ }
  // Also report to the server (shows up in its logs as [CC_BROWSER]) so nobody has to
  // read the note off the screen. Fire-and-forget; never throws.
  try {
    fetch('/cc-client-log', {method: 'POST', keepalive: true,
      headers: {'Content-Type': 'text/plain'},
      body: (window.__ccSym || '') + ' ' + text}).catch(() => {});
  } catch (e) { /* diagnostic only */ }
}
window.addEventListener('error', (e) => noteLog('ERROR ' + (e.message || e.error) + ' @' + (e.lineno || '?')));
window.addEventListener('unhandledrejection', (e) => noteLog('ERROR (promise) ' + (e.reason && e.reason.message || e.reason)));
window.__ccSym = __SYMBOL_JSON__;
noteLog('chart document loaded (a reload of the whole chart)');
setInterval(() => {
  const p = document.getElementById('chart');
  if (!p || !p.data || !p.data.length) noteLog('BLANK: no chart data on screen (bars=' + (typeof RAW_BARS !== 'undefined' ? RAW_BARS.length : '?') + ')');
}, 15000);

// SELF-HEAL + EVIDENCE (2026-10-08): the chart sometimes looks blank while the page still
// reports its data and a normal size. Look at what is actually DRAWN: count the candles
// whose on-screen box overlaps the price panel. If none are visible (stale zoom range,
// hidden/empty drawing, anything), log exactly what the drawing and the ranges look like,
// then repair: first reset the zoom and redraw, and if that does not bring candles back
// by the next check, reload this chart document (at most once a minute).
const __loadedAt = Date.now();
let __emptyStrikes = 0;
function drawnCandles() {
  const p = document.getElementById('chart');
  const area = p && p.querySelector('.draglayer .xy .nsewdrag');
  if (!area) return {drawn: 0, visible: 0, areaW: 0, areaH: 0};
  const a = area.getBoundingClientRect();
  const boxes = p.querySelectorAll('.subplot.xy path.box');
  let visible = 0;
  boxes.forEach(b => {
    const r = b.getBoundingClientRect();
    if (r.width > 0 && r.height >= 0 && r.right > a.left && r.left < a.right && r.bottom > a.top && r.top < a.bottom) visible++;
  });
  return {drawn: boxes.length, visible: visible, areaW: Math.round(a.width), areaH: Math.round(a.height)};
}
let __lastStrikeAt = 0;
function healEmptyChart() {
  try {
    if (document.hidden || Date.now() - __loadedAt < 3000) return;
    const p = document.getElementById('chart');
    if (!p || !p._fullLayout || typeof RAW_BARS === 'undefined' || !RAW_BARS.length) return;
    const d = drawnCandles();
    if (window.innerWidth < 100 || window.innerHeight < 100) return;   // frame itself is tiny/hidden: not a drawing fault
    if (d.visible > 0) { __emptyStrikes = 0; return; }
    if (Date.now() - __lastStrikeAt < 1500) return;
    __lastStrikeAt = Date.now();
    __emptyStrikes++;
    const xr = p._fullLayout.xaxis.range, yr = p._fullLayout.yaxis.range;
    const last = RAW_BARS[RAW_BARS.length - 1];
    noteLog('EMPTY CHART strike ' + __emptyStrikes + ': candles drawn ' + d.drawn + ', visible ' + d.visible +
      ' | panel ' + d.areaW + 'x' + d.areaH + ' | bars ' + RAW_BARS.length +
      ' | x ' + (xr ? Number(xr[0]).toFixed(1) + '..' + Number(xr[1]).toFixed(1) : 'none') +
      ' | y ' + (yr ? Number(yr[0]).toFixed(2) + '..' + Number(yr[1]).toFixed(2) : 'none') +
      ' | last close ' + last.close.toFixed(2) + ' | traces ' + p.data.length);
    if (__emptyStrikes === 1) {
      noteLog('repair: reset zoom + redraw');
      document.getElementById('resetZoomBtn').click();
      render();
    } else {
      let lastReload = 0;
      try { lastReload = Number(sessionStorage.getItem('ccReloadAt') || 0); } catch (e) { /* storage blocked */ }
      if (Date.now() - lastReload > 60000) {
        noteLog('repair: reloading the chart document');
        try { sessionStorage.setItem('ccReloadAt', String(Date.now())); } catch (e) { /* storage blocked */ }
        window.location.reload();
      }
    }
  } catch (e) { noteLog('health check error ' + e.message); }
}
window.__ccHeal = healEmptyChart;
setInterval(healEmptyChart, 2000);

// DIAGNOSTIC (2026-10-08, after "chart goes blank" with no chart-side error): the chart's
// own data was intact when it looked blank, so also record what the PAGE does to the chart
// frame -- its size, whether it is hidden, and whether the tab was hidden/shown.
(function () {
  let lastSize = '';
  function frameState() {
    const plot = document.getElementById('chart');
    const r = plot ? plot.getBoundingClientRect() : null;
    let fe = '';
    try {
      const f = window.frameElement;
      if (f) {
        const cs = getComputedStyle(f);
        fe = ' frame ' + Math.round(f.getBoundingClientRect().width) + 'x' + Math.round(f.getBoundingClientRect().height) +
          ' display=' + cs.display + ' visibility=' + cs.visibility + ' opacity=' + cs.opacity;
      }
    } catch (e) { fe = ' frame (not readable)'; }
    return 'window ' + window.innerWidth + 'x' + window.innerHeight +
      ' plot ' + (r ? Math.round(r.width) + 'x' + Math.round(r.height) : 'missing') + fe;
  }
  function check(why) {
    const s = frameState();
    if (s !== lastSize) { lastSize = s; noteLog(why + ': ' + s); }
  }
  window.addEventListener('resize', () => check('SIZE changed'));
  document.addEventListener('visibilitychange', () => noteLog('tab ' + (document.hidden ? 'hidden' : 'shown') + ' (' + frameState() + ')'));
  setInterval(() => {
    const plot = document.getElementById('chart');
    const r = plot ? plot.getBoundingClientRect() : null;
    if (!r || r.width < 50 || r.height < 50 || window.innerHeight < 50) noteLog('TINY/HIDDEN chart: ' + frameState());
    check('SIZE changed');
  }, 5000);
  check('start size');
})();

// Move the option-wall lines in place (Plotly.relayout) instead of redrawing the whole
// chart. 2026-10-08: the on-screen redraw log showed these walls (the Gamma Flip in
// particular) drifting past the $0.05 threshold every few minutes by design -- each
// time a full render() followed, which flashed the chart. A line moving a few cents
// needs no recompute. Returns true only if EVERY wall that changed was found on the
// chart and moved; otherwise the caller falls back to the full redraw as before.
function applyWallsInPlace(msg) {
  const plot = document.getElementById('chart');
  if (!plot || !plot.layout || !Array.isArray(plot.layout.shapes)) return false;
  const defs = [
    {key: 'callWall', inputId: 'callWall', color: '#4da3ff', text: 'Call Wall'},
    {key: 'putWall', inputId: 'putWall', color: '#ffa64d', text: 'Put Wall'},
    {key: 'gammaFlip', inputId: 'gammaFlip', color: '#b06dff', text: 'Gamma Flip'},
  ];
  const update = {};
  const newInputs = [];
  for (const d of defs) {
    const v = msg[d.key];
    if (typeof v !== 'number' || isNaN(v)) continue;
    const cur = parseFloat(document.getElementById(d.inputId).value);
    if (!isNaN(cur) && Math.abs(v - cur) <= 0.05) continue;   // not a real change
    const si = plot.layout.shapes.findIndex(sh => sh && sh.line && sh.line.color === d.color && sh.line.width === 1.5);
    const ai = (plot.layout.annotations || []).findIndex(a => a && a.text === d.text);
    if (si < 0 || ai < 0) return false;                        // line not drawn: let render() decide
    update['shapes[' + si + '].y0'] = v;
    update['shapes[' + si + '].y1'] = v;
    update['annotations[' + ai + '].y'] = v;
    newInputs.push([d.inputId, v]);
  }
  if (!newInputs.length) return false;
  Plotly.relayout(plot, update);
  noteLog('walls moved in place ' + newInputs.map(([id, v]) => id + ' ' + v.toFixed(2)).join(' '));
  for (const [id, v] of newInputs) document.getElementById(id).value = v;
  return true;
}

window.addEventListener('message', (event) => {
  const msg = event.data;
  if (!msg || msg.type !== 'sigmalytic_live_price') return;
  if (!RAW_BARS.length) return;

  function bucketTime(value, tf) {
    const d = new Date(value);
    if (!Number.isFinite(d.getTime())) return null;
    d.setUTCSeconds(0, 0);
    const interval = /^([1-9][0-9]?)(m|H)$/.exec(tf || '');
    if (interval && SESSION_HOURS !== 'all') {
      const calendar = barCalendar(d.toISOString());
      const [hour, minute] = calendar.time.split(':').map(Number);
      const opening = SESSION_HOURS === 'regular' ? 570 : 240;
      const closing = SESSION_HOURS === 'premarket' ? 570 : (SESSION_HOURS === 'regular' ? 960 : 1200);
      const minuteOfDay = hour * 60 + minute;
      if (minuteOfDay < opening || minuteOfDay >= closing) return null;
      const size = Number(interval[1]) * (interval[2] === 'H' ? 60 : 1);
      const delta = (minuteOfDay - opening) % size;
      d.setUTCMinutes(d.getUTCMinutes() - delta);
      return d.toISOString();
    }
    if (interval) {
      const size = Number(interval[1]) * (interval[2] === 'H' ? 60 : 1);
      const minuteOfDay = d.getUTCHours() * 60 + d.getUTCMinutes();
      d.setUTCHours(0, Math.floor(minuteOfDay / size) * size);
      return d.toISOString();
    }
    if (tf === '5m' || tf === '15m') {
      const size = tf === '5m' ? 5 : 15;
      d.setUTCMinutes(Math.floor(d.getUTCMinutes() / size) * size);
    } else if (tf === '1H' || tf === '2H' || tf === '4H') {
      const size = tf === '1H' ? 1 : (tf === '2H' ? 2 : 4);
      d.setUTCHours(Math.floor(d.getUTCHours() / size) * size, 0);
    } else if (tf === '1D' || tf === '1W') {
      d.setUTCHours(0, 0);
      if (tf === '1W') d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
    } else if (tf === '1M') {
      d.setUTCDate(1); d.setUTCHours(0,0,0,0);
    }
    return d.toISOString();
  }
  const lastDate = RAW_BARS[RAW_BARS.length - 1].date;
  const liveBucket = msg.tradeTimestamp ? bucketTime(msg.tradeTimestamp, msg.timeframe) : null;
  if (SESSION_HOURS !== 'all' && msg.tradeTimestamp && !liveBucket) return;
  const lastBucket = bucketTime(lastDate, msg.timeframe);
  const tradeRolled = liveBucket && lastBucket && Date.parse(liveBucket) > Date.parse(lastBucket);
  const sameVerifiedBar = !tradeRolled && msg.barDate &&
    Date.parse(msg.barDate) === Date.parse(lastDate);
  if (liveBucket && lastBucket && Date.parse(liveBucket) < Date.parse(lastBucket)) return;
  if (tradeRolled) {
    // A real last trade opened the next bucket before the 10s history
    // refresh. Its OHLC is observed; volume waits for an actual bar.
    RAW_BARS.push({date: liveBucket, open: msg.price, high: msg.price,
      low: msg.price, close: msg.price, volume: 0});
  }
  const hasNewBar = msg.newBar && typeof msg.newBar === 'object' &&
    Date.parse(msg.newBar.date) > Date.parse(RAW_BARS[RAW_BARS.length - 1].date);
  // FIX (2026-09-11): confirmed the actual, definitive root cause of
  // persistent "blinking/hiccupping," reported as still happening
  // despite the fingerprint excluding wall values from the RELOAD
  // decision (see build_command_tab() above) and despite the earlier
  // stale-while-revalidate cache fix. This is a SEPARATE, downstream
  // decision -- whether THIS message triggers a full render() versus
  // the lightweight price-only path -- and it had the same class of
  // bug: msg.callWall/putWall/gammaFlip are set on every single
  // message by design (the Python side refreshes these hidden-div
  // attributes on every render), so "is a wall value present" was
  // true on every tick, unconditionally triggering a full render()
  // roughly every ~10 seconds forever -- recomputing the entire
  // zigzag and every overlay just to redraw a chart that, in the
  // common case, hadn't actually changed at all. Now compares each
  // incoming value against what's CURRENTLY DISPLAYED (the same
  // input fields render() itself reads from) and only counts it as a
  // real change if it differs by more than a tiny floating-point
  // epsilon -- not merely present.
  const curCallWall = parseFloat(document.getElementById('callWall').value);
  const curPutWall = parseFloat(document.getElementById('putWall').value);
  const curGammaFlip = parseFloat(document.getElementById('gammaFlip').value);
  // FIX (2026-09-11): epsilon deliberately set to $0.05, not a tiny
  // floating-point tolerance -- a separate, already-documented comment
  // elsewhere in this file confirms these wall levels genuinely drift
  // slightly on every single tick BY DESIGN, since they're recomputed
  // against the live, continuously-moving price. A too-small epsilon
  // would still trigger a full render() on nearly every tick, since
  // that routine drift would almost always exceed it. These are
  // coarse, approximate options-derived levels, not precise tick
  // prices -- a nickel of routine drift carries no real information
  // and isn't something a user needs the chart to visibly react to.
  const EPS = 0.05;
  const hasWallChange =
    (typeof msg.callWall === 'number' && (isNaN(curCallWall) || Math.abs(msg.callWall - curCallWall) > EPS)) ||
    (typeof msg.putWall === 'number' && (isNaN(curPutWall) || Math.abs(msg.putWall - curPutWall) > EPS)) ||
    (typeof msg.gammaFlip === 'number' && (isNaN(curGammaFlip) || Math.abs(msg.gammaFlip - curGammaFlip) > EPS));

  if (!tradeRolled && !hasNewBar && !hasWallChange) {
    // Common case, every ~10s: pure price movement within the current
    // bar. Lightweight path only -- no recompute, no reload, no
    // full redraw of anything but the current candle's own position.
    if (typeof msg.price === 'number' && !isNaN(msg.price)) {
      updateLivePriceOnly(msg.price, sameVerifiedBar ? msg.volume : undefined);
    }
    return;
  }

  if (hasWallChange && !tradeRolled && !hasNewBar && applyWallsInPlace(msg)) {
    // Only the option walls moved: the lines were moved in place, no full redraw.
    if (typeof msg.price === 'number' && !isNaN(msg.price)) {
      updateLivePriceOnly(msg.price, sameVerifiedBar ? msg.volume : undefined);
    }
    return;
  }

  // DIAGNOSTIC (2026-10-08): why this chart is doing a FULL redraw.
  {
    const why = [];
    if (tradeRolled) why.push('new-bucket');
    if (hasNewBar) why.push('new-bar');
    if (hasWallChange) why.push('walls ' +
      [['call', msg.callWall, curCallWall], ['put', msg.putWall, curPutWall], ['flip', msg.gammaFlip, curGammaFlip]]
        .filter(w => typeof w[1] === 'number' && (isNaN(w[2]) || Math.abs(w[1] - w[2]) > EPS))
        .map(w => w[0] + ' ' + (isNaN(w[2]) ? '?' : w[2].toFixed(2)) + '>' + w[1].toFixed(2)).join(' '));
    noteLog('FULL redraw: ' + why.join(' + '));
  }

  if (hasNewBar) {
    const nb = msg.newBar;
    if (typeof nb.date === 'string' && typeof nb.close === 'number' &&
        Date.parse(nb.date) > Date.parse(RAW_BARS[RAW_BARS.length - 1].date)) {
      RAW_BARS.push({
        date: nb.date, open: nb.open, high: nb.high,
        low: nb.low, close: nb.close, volume: nb.volume || 0,
      });
    }
  }
  const price = msg.price;
  if (typeof price === 'number' && !isNaN(price)) {
    const last = RAW_BARS[RAW_BARS.length - 1];
    last.close = price;
    last.high = Math.max(last.high, price);
    last.low = Math.min(last.low, price);
  }
  if (sameVerifiedBar && Number.isFinite(msg.volume) && msg.volume >= 0) {
    RAW_BARS[RAW_BARS.length - 1].volume = msg.volume;
  }
  if (typeof msg.callWall === 'number' && !isNaN(msg.callWall)) {
    document.getElementById('callWall').value = msg.callWall;
  }
  if (typeof msg.putWall === 'number' && !isNaN(msg.putWall)) {
    document.getElementById('putWall').value = msg.putWall;
  }
  if (typeof msg.gammaFlip === 'number' && !isNaN(msg.gammaFlip)) {
    document.getElementById('gammaFlip').value = msg.gammaFlip;
  }
  render();
  {
    const pd = document.getElementById('chart').data;
    if (!pd || !pd.length) noteLog('BLANK after render (bars=' + RAW_BARS.length + ')');
  }
});

restoreSettings(); if (typeof syncQuickToggles === "function") syncQuickToggles();
fitFrameToViewport();
// Initial auto-calibration: unlike the standalone reference tool (which
// triggers this from its "Activate" button after a CSV upload), this
// live chart's RAW_BARS is already populated by the time this script
// runs -- so calibration happens here instead, once, on load. Respects
// a restored manual override (updateVibrationModeUI() above already
// set vibrationMode from sessionStorage before this runs) -- only
// auto-calibrates if the mode is genuinely 'auto'. doRender=false since
// the render() call immediately below already covers it; no need to
// render twice on every page load.
if (document.getElementById('vibrationMode').value === 'auto' && RAW_BARS.length) {
  applyEmpiricalCalibration(false);
}
render();
</script>
</body>
</html>
"""


# ADDED (2026-11-06): the chart sits below the setup-state and finder tables,
# so a click near the top of the page opened it out of sight. Scroll the
# chart title into view whenever a new chart document arrives.
app.clientside_callback(
    """
    function(srcDoc) {
        if (srcDoc) {
            setTimeout(function () {
                var el = document.getElementById('weis-radar-chart-title') || document.getElementById('weis-radar-chart');
                if (el) { el.scrollIntoView({behavior: 'smooth', block: 'start'}); }
            }, 150);
        }
        return Date.now();
    }
    """,
    Output("s-weis-radar-chart-scrolled", "data"),
    Input("weis-radar-chart", "srcDoc"),
    prevent_initial_call=True,
)


@app.callback(
    Output("weis-radar-chart", "srcDoc"),
    Output("weis-radar-chart", "style"),
    Output("s-weis-radar-current-symbol", "data"),
    Output("s-weis-radar-chart-rawdata", "data"),
    Output("weis-radar-chart-title", "children"),
    Output("weis-radar-chart-title", "style"),
    Input({"type": "weis-radar-row", "symbol": ALL}, "n_clicks"),
    Input({"type": "weis-state-row", "symbol": ALL}, "n_clicks"),
    Input("weis-radar-chart-timeframe", "value"),
    Input("weis-radar-chart-lookback", "value"),
    Input("weis-radar-chart-ma", "value"),
    Input("btn-close-weis-radar-chart", "n_clicks"),
    State("s-weis-radar-current-symbol", "data"),
    prevent_initial_call=True,
)
def show_weis_radar_chart(n_clicks_list, state_clicks_list, timeframe, lookback, ma_period, close_clicks, current_symbol):
    """
    Click-to-chart, the Dash-idiomatic substitute for hover (Dash's
    architecture doesn't support passive hover-triggered callbacks the
    way raw JS does -- click is the robust, native equivalent).
    callback_context.triggered_id gives the exact {"type":...,
    "symbol":...} dict of whichever row was actually clicked, out of
    however many rows exist.

    SIMPLIFIED (later session): this callback used to also manage two
    volume-scale sliders and four annotation-control-row visibility
    states, all wired to a server-side-rebuilt Plotly figure. Now that
    the chart is a self-contained HTML document (see
    _build_weis_radar_chart_html()) with every annotation control
    living INSIDE that document's own JS, none of that Dash-side
    state exists anymore -- this callback's only job is: on a genuine
    data-changing trigger (row click, timeframe, lookback, MA period,
    or the close button), fetch fresh bars/hits/wall data and set the
    iframe's srcDoc. Every other interaction the user has with the
    chart (vibration, trendlines, S/R, effort, wall toggles, zoom)
    happens entirely inside the iframe with no further round-trip
    through this callback at all.

    Also fires on the explicit "Close Chart" button -- hides the chart
    and clears the stored symbol.
    """
    triggered = callback_context.triggered_id
    if triggered == "btn-close-weis-radar-chart":
        return "", {"display": "none", "width": "100%"}, None, None, "", {"display": "none"}

    control_ids = {"weis-radar-chart-timeframe", "weis-radar-chart-lookback", "weis-radar-chart-ma"}
    if isinstance(triggered, dict):
        # Rows re-rendered by a scan refresh or a sort fire with n_clicks 0;
        # only a real click opens a chart.
        if not (callback_context.triggered and callback_context.triggered[0].get("value")):
            return (no_update,) * 6
        symbol = triggered.get("symbol")
    elif triggered in control_ids:
        symbol = current_symbol
    else:
        symbol = None
    if not symbol:
        return (no_update,) * 6

    try:
        r = req.get(f"{BACKEND_HTTP}/api/weis-radar/chart/{symbol}",
                     params={"timeframe": timeframe or "1Day", "limit": lookback or 252}, timeout=20)
        data = r.json() if r.ok else {"ok": False}
    except Exception as e:
        data = {"ok": False, "error": str(e)}

    if not data.get("ok"):
        error_html = (
            f"<body style='background:#0b0f14;color:#f87171;font-family:sans-serif;padding:20px;'>"
            f"Could not load chart for {symbol}: {data.get('error', 'unknown error')}</body>"
        )
        return (error_html, {"display": "block", "width": "100%", "height": "120px", "border": "none"},
                symbol, None, "", {"display": "none"})

    hits = data.get("hits", [])
    title_text = f"{symbol} -- {', '.join(h.get('type', '') for h in hits)}" if hits else symbol

    html_doc = _build_weis_radar_chart_html(data, ma_period=ma_period or 20)

    return (html_doc, {"display": "block", "width": "100%", "height": "max(260px, calc(100dvh - 355px))", "border": "none"},
            symbol, data, title_text,
            {"display": "block", "color": WHITE, "fontSize": "13px", "fontWeight": "700", "marginBottom": "4px"})


@app.callback(
    Output("weis-radar-table-container", "children"),
    Input("weis-radar-filter-type", "value"),
    Input("weis-radar-sort-by", "value"),
    State("s-weis-radar-raw-results", "data"),
    prevent_initial_call=True,
)
def update_weis_radar_table(filter_type, sort_by, raw_results):
    """
    ADDED (2026-08-25): re-renders the table locally from the full,
    already-fetched results (s-weis-radar-raw-results) whenever either
    dropdown changes -- no backend round-trip needed, since filtering
    and sorting are both pure client-visible operations on data
    already in the page.
    """
    if not raw_results:
        return no_update
    return _render_weis_radar_table(raw_results, filter_type=filter_type, sort_by=sort_by)


@app.callback(
    Output("morning-report-save-message", "children"),
    Input("btn-save-morning-report", "n_clicks"),
    State("morning-report-text", "value"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def save_morning_report_callback(n_clicks, text, session):
    if not text or not text.strip():
        return "Please enter report text first."
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/morning-report",
                      json={"text": text}, headers=_auth_headers(session), timeout=15)
        payload = r.json() if r.ok else {"ok": False, "error": f"HTTP {r.status_code}"}
        if payload.get("ok"):
            return f"Saved at {datetime.now(timezone.utc).strftime('%H:%M UTC')}."
        return f"Save failed: {payload.get('error', 'unknown error')}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"


@app.callback(
    Output("s-morning-report-play-request", "data"),
    Input("btn-morning-report-play", "n_clicks"),
    prevent_initial_call=True,
)
def request_morning_report_playback(n_clicks):
    """
    Deliberately NOT gated on s-radio-enabled (the ambient radio's own
    on/off state) or session/admin status -- any signed-in subscriber
    can play today's morning report regardless of whether they've
    turned on the separate ambient radio feature. A fresh timestamp on
    every click means clicking again always re-speaks it, rather than
    being silently deduped the way ambient radio content is.
    """
    try:
        r = req.get(f"{BACKEND_HTTP}/api/morning-report", timeout=15)
        payload = r.json() if r.ok else {}
        text = payload.get("text")
    except Exception:
        text = None

    if not text:
        text = "No morning report has been posted yet today."
    return {"text": text, "ts": datetime.now(timezone.utc).isoformat()}


# ADDED (later session): the new Morning Report Player tab's own Play
# button gets its own, completely separate callback rather than being
# added as a second Input to request_morning_report_playback above.
# This project has already hit a documented, real bug from exactly the
# pattern being avoided here: a component living inside dynamically-
# rendered tab content, referenced as an Input by a callback that isn't
# itself scoped to that tab, caused a genuine repeated client-side
# error that suppress_callback_exceptions=True did NOT cover (see the
# 2026-08-13 fix note above, for the removed manual-refresh button).
# That specific failure was driven by an always-firing timer callback;
# this one only evaluates on an actual click, which can't happen while
# btn-briefing-play doesn't exist -- but given the project's own
# history with this exact class of bug, duplicating this small, simple
# fetch rather than reusing it across two Inputs was the safer call.
@app.callback(
    Output("s-morning-report-play-request", "data", allow_duplicate=True),
    Input("btn-briefing-play", "n_clicks"),
    prevent_initial_call=True,
)
def request_morning_report_playback_from_briefing_tab(n_clicks):
    try:
        r = req.get(f"{BACKEND_HTTP}/api/morning-report", timeout=15)
        payload = r.json() if r.ok else {}
        text = payload.get("text")
    except Exception:
        text = None
    if not text:
        text = "No morning report has been posted yet today."
    return {"text": text, "ts": datetime.now(timezone.utc).isoformat()}


app.clientside_callback(
    r"""
    function(request) {
        if (!request || !request.text) {
            return window.dash_clientside.no_update;
        }

        // ADDED (later session): the Morning Report Player tab needs
        // pause/resume/stop/skip-sentence controls. window.speechSynthesis
        // has no seekable timeline (it's live synthesis, not a decoded
        // audio file), so "rewind"/"fast-forward" are implemented here as
        // skip-to-previous/next-sentence -- the closest real equivalent.
        // These helpers are attached to `window` (not local variables)
        // specifically so the separate Pause/Stop/Previous/Next
        // clientside_callbacks below -- each its own independent function
        // string -- can reach the same shared player state; all
        // clientside callbacks execute in the same browser window, so a
        // window-level assignment here is visible to them once this has
        // run at least once (each guards for the case it hasn't).
        // FIX: user reported a middle chunk of the report vanishing
        // during playback -- reproduced exactly: any period NOT
        // followed by whitespace (e.g. the one inside "corp.com", as
        // opposed to the sentence-ending period after it) broke the
        // old [^.!?]+[.!?]+(\s+|$) pattern's matching entirely at that
        // point, silently dropping the rest of that sentence up to the
        // next successful match. Confirmed against the user's exact
        // real script text: the old pattern turned "...opens.
        // BEFORE...sigma lyticquantcorp.com. Let us know..." into just
        // ["...opens.", "com.", "Let us know..."] -- the entire
        // website-announcement sentence silently gone. This splits
        // BETWEEN sentences instead of matching each one as a whole
        // unit -- only at whitespace that is itself preceded by
        // sentence-ending punctuation (a lookbehind), so a period with
        // no following whitespace, like the one inside a domain name,
        // is correctly left alone rather than being treated as a
        // boundary at all.
        window.__briefingSplitSentences = window.__briefingSplitSentences || function(text) {
            var trimmed = text.trim();
            if (!trimmed) return [];
            var parts = trimmed.split(/(?<=[.!?])\s+/);
            return parts.map(function(s) { return s.trim(); }).filter(function(s) { return s.length > 0; });
        };

        window.__briefingUpdateDisplay = window.__briefingUpdateDisplay || function() {
            var player = window.__briefingPlayer;
            var display = document.getElementById('briefing-text-display');
            var status = document.getElementById('briefing-status');
            if (display && player.sentences.length) {
                display.innerHTML = player.sentences.map(function(s, i) {
                    return i === player.index ? '<mark>' + s + '</mark>' : s;
                }).join(' ');
            }
            if (status) {
                status.textContent = (player.sentences.length && player.index >= 0)
                    ? ('Sentence ' + (player.index + 1) + ' of ' + player.sentences.length)
                    : (player.sentences.length ? 'Stopped' : '');
            }
        };

        window.__briefingPlaySentence = window.__briefingPlaySentence || function(idx) {
            var player = window.__briefingPlayer;
            if (!player || idx < 0 || idx >= player.sentences.length) return;
            window.speechSynthesis.cancel();
            player.index = idx;
            window.__briefingUpdateDisplay();
            var utter = new SpeechSynthesisUtterance(player.sentences[idx]);
            utter.rate = 1.0;
            utter.onend = function() {
                if (player.index === idx && idx + 1 < player.sentences.length) {
                    window.__briefingPlaySentence(idx + 1);
                }
            };
            window.speechSynthesis.speak(utter);
        };

        window.__briefingPlayer = {sentences: window.__briefingSplitSentences(request.text), index: -1};
        if (window.__briefingPlayer.sentences.length) {
            window.__briefingPlaySentence(0);
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output("morning-report-audio-sink", "children"),
    Input("s-morning-report-play-request", "data"),
    prevent_initial_call=True,
)


app.clientside_callback(
    """
    function(n_clicks) {
        if (window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
            window.speechSynthesis.pause();
        } else if (window.speechSynthesis.paused) {
            window.speechSynthesis.resume();
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output("briefing-pauseresume-sink", "children"),
    Input("btn-briefing-pauseresume", "n_clicks"),
    prevent_initial_call=True,
)


app.clientside_callback(
    """
    function(n_clicks) {
        window.speechSynthesis.cancel();
        if (window.__briefingPlayer) {
            window.__briefingPlayer.index = -1;
            if (window.__briefingUpdateDisplay) window.__briefingUpdateDisplay();
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output("briefing-stop-sink", "children"),
    Input("btn-briefing-stop", "n_clicks"),
    prevent_initial_call=True,
)


app.clientside_callback(
    """
    function(n_clicks) {
        if (!window.__briefingPlayer || !window.__briefingPlaySentence) return window.dash_clientside.no_update;
        window.__briefingPlaySentence(Math.max(0, window.__briefingPlayer.index - 1));
        return window.dash_clientside.no_update;
    }
    """,
    Output("briefing-prev-sink", "children"),
    Input("btn-briefing-prev", "n_clicks"),
    prevent_initial_call=True,
)


app.clientside_callback(
    """
    function(n_clicks) {
        if (!window.__briefingPlayer || !window.__briefingPlaySentence) return window.dash_clientside.no_update;
        window.__briefingPlaySentence(window.__briefingPlayer.index + 1);
        return window.dash_clientside.no_update;
    }
    """,
    Output("briefing-next-sink", "children"),
    Input("btn-briefing-next", "n_clicks"),
    prevent_initial_call=True,
)


# ADDED (later session): fixes the Command Center chart "blinking" on
# every 10-second live tick, without freezing the price display in
# between (the earlier fingerprint-cache alone stopped the blink but
# also stopped the chart from reflecting genuinely live price movement
# -- correctly called out as not actually solving the problem). Rather
# than reload the whole iframe (which the cache was trying to avoid),
# this posts just the current price INTO the already-loaded iframe;
# its own message listener (see the embedded chart template) updates
# the current bar in place and calls Plotly.react() -- fast, no
# reload, and the price genuinely moves every tick. Silently does
# nothing if the iframe isn't currently in the DOM (e.g. user isn't on
# the Command Center tab) or s-live has no numeric price yet.
# ADDED (later session): fixes the Command Center chart "blinking" on
# every 10-second live tick, without freezing the price display in
# between (the earlier fingerprint-cache alone stopped the blink but
# also stopped the chart from reflecting genuinely live price movement
# -- correctly called out as not actually solving the problem). Rather
# than reload the whole iframe (which the cache was trying to avoid),
# this posts just the current price INTO the already-loaded iframe;
# its own message listener (see the embedded chart template) updates
# the current bar in place and calls Plotly.react() -- fast, no
# reload, and the price genuinely moves every tick. Silently does
# nothing if the iframe isn't currently in the DOM (e.g. user isn't on
# the Command Center tab) or s-live has no numeric price yet.
#
# UPDATED (later session): also reads the hidden cc-wall-values div
# (see build_command_tab()) and includes call/put/gamma wall values in
# the same message -- these were still forcing a full chart reload via
# the fingerprint every ~10 seconds regardless of real vs. synthetic
# options data, since wall levels are recomputed against the live
# price either way. They're excluded from the fingerprint now and ride
# this same no-reload channel instead.
# UPDATED (later session): also reads data-new-bar off the same hidden
# div -- set by build_command_tab() only on the specific tick where
# exactly one bar was appended to the same prior series (a routine
# live-tick rollover, not a symbol/timeframe/lookback change). Posting
# it here instead of letting that new bar force a full chart rebuild
# is what stops the iframe from reloading every time a 1m/5m bar
# closes, which Network-tab evidence (plotly.min.js loading fresh from
# about:srcdoc) confirmed was still happening and still visibly
# "blinking" on short timeframes even after price/wall drift were
# already excluded from the rebuild trigger.
app.clientside_callback(
    """
    function(live, quote, symbol, tf) {
        var iframe = document.getElementById('cc-weis-chart');
        if (!iframe || !iframe.contentWindow) {
            return window.dash_clientside.no_update;
        }
        var price = live && (live.sequence > 0 || live.verified) && live.symbol === symbol ? live.price : null;
        var tradeTimestamp = price !== null ? live.timestamp : null;
        var liveAt = price !== null ? Date.parse(live.timestamp) : NaN;
        if (quote && quote.symbol === symbol && typeof quote.price === 'number' &&
            Number.isFinite(Date.parse(quote.last_timestamp)) &&
            (!Number.isFinite(liveAt) || Date.parse(quote.last_timestamp) >= liveAt)) {
            price = quote.price;
            tradeTimestamp = quote.last_timestamp;
        }
        if (typeof price !== 'number' || !Number.isFinite(price)) {
            return window.dash_clientside.no_update;
        }
        var headerPrice = document.getElementById('cc-chart-last-price');
        if (headerPrice) headerPrice.textContent = '$' + price.toFixed(2);
        var msg = {type: 'sigmalytic_live_price', price: price,
                   tradeTimestamp: tradeTimestamp, timeframe: tf};
        var wallDiv = document.getElementById('cc-wall-values');
        if (wallDiv) {
            var cw = wallDiv.getAttribute('data-call-wall');
            var pw = wallDiv.getAttribute('data-put-wall');
            var gf = wallDiv.getAttribute('data-gamma-flip');
            var nb = wallDiv.getAttribute('data-new-bar');
            var vol = wallDiv.getAttribute('data-bar-volume');
            msg.barDate = wallDiv.getAttribute('data-bar-time');
            if (cw) msg.callWall = parseFloat(cw);
            if (pw) msg.putWall = parseFloat(pw);
            if (gf) msg.gammaFlip = parseFloat(gf);
            if (vol !== '') msg.volume = Number(vol);
            if (nb) {
                try { msg.newBar = JSON.parse(nb); } catch (e) { /* malformed -- ignore, price/walls still apply */ }
            }
        }
        iframe.contentWindow.postMessage(msg, '*');
        return window.dash_clientside.no_update;
    }
    """,
    Output("cc-live-price-sink", "children"),
    Input("s-live", "data"),
    Input("s-quote-box", "data"),
    State("s-symbol", "data"),
    State("s-tf", "data"),
    prevent_initial_call=True,
)


app.clientside_callback(
    """
    function(scriptItems, enabled) {
        if (!enabled || !scriptItems || !scriptItems.length) {
            return window.dash_clientside.no_update;
        }
        if (!window._radioSpokenIds) {
            window._radioSpokenIds = new Set();
        }
        if (!window._radioQueue) {
            window._radioQueue = [];
        }
        if (!window._radioSpeaking) {
            window._radioSpeaking = false;
        }

        function processQueue() {
            if (window._radioSpeaking || window._radioQueue.length === 0) return;
            window._radioSpeaking = true;
            var text = window._radioQueue.shift();
            var utter = new SpeechSynthesisUtterance(text);
            utter.rate = 1.0;
            utter.onend = function() {
                window._radioSpeaking = false;
                processQueue();
            };
            utter.onerror = function() {
                window._radioSpeaking = false;
                processQueue();
            };
            window.speechSynthesis.speak(utter);
        }

        for (var i = 0; i < scriptItems.length; i++) {
            var item = scriptItems[i];
            if (!window._radioSpokenIds.has(item.id)) {
                window._radioSpokenIds.add(item.id);
                window._radioQueue.push(item.text);
            }
        }
        processQueue();
        return window.dash_clientside.no_update;
    }
    """,
    Output("radio-audio-sink", "children"),
    Input("s-radio-script", "data"),
    State("s-radio-enabled", "data"),
    prevent_initial_call=True,
)


_CC_CLIENT_LOG_WINDOW = {"minute": 0, "count": 0}


@server.route("/cc-client-log", methods=["POST"])
def cc_client_log():
    """The Command Center chart reports its own redraws / errors / blanks here so they can be
    read from the server logs ([CC_BROWSER]) instead of off the screen. Text only, length
    capped, and rate limited so it cannot be used to flood the logs."""
    now_min = int(time.time() // 60)
    if _CC_CLIENT_LOG_WINDOW["minute"] != now_min:
        _CC_CLIENT_LOG_WINDOW["minute"] = now_min
        _CC_CLIENT_LOG_WINDOW["count"] = 0
    _CC_CLIENT_LOG_WINDOW["count"] += 1
    if _CC_CLIENT_LOG_WINDOW["count"] <= 120:
        text = request.get_data(as_text=True)[:300].replace("\n", " ").replace("\r", " ")
        print(f"[CC_BROWSER] {text}", flush=True)
    return Response(status=204)


if _es_terminal is not None:
    _es_terminal.register_route(server)   # ES/SPX/VX Confluence Terminal page (shown in its tab's iframe)
if _horizonx is not None:
    _horizonx.register_route(server)      # HorizonX monitor page (sandboxed; shown in its tab's iframe)
if _macro_radar is not None:
    _macro_radar.register_route(server, BACKEND_HTTP)   # Macro Early Warning Radar page (sandboxed; shown in its tab's iframe)
if _ai_radar is not None:
    _ai_radar.register_route(server, BACKEND_HTTP)   # AI Enterprise radar dashboard (readings from the backend)
if _fin_radar is not None:
    _fin_radar.register_route(server, BACKEND_HTTP)  # Financial System radar dashboard (readings from the backend)


@server.route("/cc-chart/<token>")
def serve_cc_chart(token):
    """Serve a Command Center chart document registered by _cc_chart_url."""
    chart_html = _CC_CHART_BY_TOKEN.get(token)
    if chart_html is None:
        return Response("Chart expired - it refreshes on the next update.",
                        status=404, mimetype="text/plain")
    resp = Response(chart_html, mimetype="text/html")
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


# Allow Stripe scripts and iframes via CSP
@server.after_request
def add_csp_headers(response):
    if response.headers.pop("X-Sigmalytic-CSP", None) in ("horizonx", "macro_radar"):
        return response   # these sandboxed pages carry their own, stricter policy
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://js.stripe.com https://cdn.jsdelivr.net; "
        "frame-src 'self' https://js.stripe.com https://hooks.stripe.com https://sigmalytic-backend.onrender.com; "
        "connect-src 'self' https://api.stripe.com https://sigmalytic-backend.onrender.com; "
        "img-src 'self' data: https:; "
        # Sigmalytic Quantum: spoken answers arrive as audio data and play from a Blob (assets/quantum_voice.js).
        "media-src 'self' blob: data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com data:;"
    )
    return response


# Extracts a Supabase password-recovery access_token from the URL
# fragment (e.g. #access_token=...&type=recovery). This MUST run
# client-side: the fragment is never sent to the server at all, so no
# Python/server-side code can read it -- only JavaScript in the
# browser can. Runs once per page load, triggered by the existing
# dcc.Location component's href updating.
app.clientside_callback(
    """
    function(href) {
        if (!href) { return null; }
        var hash = window.location.hash;
        if (!hash || hash.indexOf('type=recovery') === -1) { return null; }
        var params = new URLSearchParams(hash.substring(1));
        var token = params.get('access_token');
        return token || null;
    }
    """,
    Output("s-recovery-token", "data"),
    Input("url", "href"),
)


@app.callback(
    Output("pref-btn-report-email-yes", "style"),
    Output("pref-btn-report-email-no", "style"),
    Output("prefs-report-email-cur", "data"),
    Output("prefs-report-email-status", "children"),
    Input("pref-btn-report-email-yes", "n_clicks"),
    Input("pref-btn-report-email-no", "n_clicks"),
    State("prefs-report-email-cur", "data"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def save_daily_report_email_preference(_yes_clicks, _no_clicks, enabled, session):
    user_id = (session or {}).get("user_id")
    if not user_id or user_id == "demo_user_001" or not _auth_headers(session):
        return no_update, no_update, no_update, "Sign in to change report email delivery."
    trigger = callback_context.triggered[0]["prop_id"].split(".")[0]
    if trigger not in ("pref-btn-report-email-yes", "pref-btn-report-email-no"):
        return (no_update,) * 4
    new_value = trigger == "pref-btn-report-email-yes"
    if enabled is new_value:
        return no_update, no_update, no_update, "Preference already saved."
    try:
        response = req.patch(
            f"{BACKEND_HTTP}/api/preferences/{user_id}/daily-report-email",
            json={"enabled": new_value}, headers=_auth_headers(session), timeout=10,
        )
        response.raise_for_status()
        if not response.json().get("ok"):
            raise ValueError("The preference was not saved")
    except req.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 401:
            return no_update, no_update, no_update, "Sign-in could not be verified. Sign out and sign in again."
        if exc.response is not None and exc.response.status_code == 403:
            return no_update, no_update, no_update, "This account cannot change its preferences. Please contact support."
        return no_update, no_update, no_update, "Could not save this preference. Please retry."
    except (req.RequestException, ValueError):
        return no_update, no_update, no_update, "Could not save this preference. Please retry."
    def choice_style(selected):
        return {"background": TEAL_GLOW if selected else "rgba(0,0,0,.2)",
                "border": f"1px solid {BORDER_T if selected else BORDER}",
                "borderRadius": "8px", "color": TEAL_DIM if selected else WHITE,
                "fontFamily": "DM Sans, sans-serif", "fontSize": "12px", "fontWeight": "700",
                "padding": "8px 16px", "cursor": "pointer"}

    return (choice_style(new_value), choice_style(not new_value), new_value,
            "Nightly report email enabled." if new_value else "Nightly report email disabled.")


@app.callback(
    Output("reports-iframe", "srcDoc"),
    Output("reports-download-btn", "href"),
    Output("reports-download-btn", "download"),
    Output("reports-print-btn", "disabled"),
    Input("reports-date-picker", "value"),
    prevent_initial_call=True,
)
def update_report_view(selected_date):
    if not selected_date:
        return no_update, no_update, no_update, True
    download_href = f"{BACKEND_HTTP}/api/reports/{selected_date}/pdf?download=true"
    download_name = f"Sigmalytic_Daily_Report_{selected_date}.pdf"
    try:
        r = req.get(f"{BACKEND_HTTP}/api/reports/{selected_date}", timeout=20)
        payload = r.json() if r.ok else {}
        if payload.get("ok"):
            return payload.get("html"), download_href, download_name, False
    except Exception:
        pass
    return "<p style='font-family:sans-serif;padding:20px;'>Report content unavailable.</p>", download_href, download_name, True


app.clientside_callback(
    """function(n) {
        if (!n) return window.dash_clientside.no_update;
        const frame = document.getElementById('reports-iframe');
        if (!frame || !frame.contentWindow || !frame.srcdoc || !frame.srcdoc.includes('<html')) {
            return 'Open a saved report before printing.';
        }
        try {
            frame.contentWindow.focus();
            frame.contentWindow.print();
            return '';
        } catch (error) {
            return 'Printing is unavailable here. Use Download PDF above.';
        }
    }""",
    Output("reports-print-status", "children"),
    Input("reports-print-btn", "n_clicks"),
    prevent_initial_call=True,
)


@app.callback(Output("reports-generate-message","children"),
              Output("reports-generate-poll","disabled"),
              Output("reports-generate-poll","n_intervals"),
              Output("reports-generate-job-date","data"),
              Input("reports-generate-btn","n_clicks"),
              State("reports-generate-date","value"),
              State("s-session","data"),
              prevent_initial_call=True)
def handle_generate_report(n_clicks, date_str, session):
    """
    Admin-only 'Generate Report' button. Replaces the direct-URL-visit
    workflow (visiting /api/admin/generate-report?date=... in a browser)
    now that that endpoint requires a proper Bearer token -- a plain
    browser navigation can't attach one, so this needed a real in-app
    control that sends the auth header via a normal HTTP request instead.

    FIX (2026-08-20): this used to make one long, synchronous HTTP call
    (timeout=180) and wait for the entire report to finish generating
    before returning anything -- confirmed root cause of a real,
    reported freeze followed by a raw 502 (the underlying computation
    grew heavy enough over time, through several genuine feature
    additions, that a cold-cache run now regularly exceeds both this
    call's own timeout and the backend's worker timeout, killing the
    worker mid-request). Now just starts the job (the backend returns
    almost immediately, having only kicked off a background thread) and
    hands off to poll_report_generation() below via the Interval this
    enables, instead of blocking here for minutes.
    """
    if not date_str:
        return "Please enter a date in YYYY-MM-DD format.", True, 0, None

    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/admin/generate-report",
            params={"date": date_str},
            headers=_auth_headers(session),
            timeout=20,  # just starts a background job now; should return almost immediately
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again.", True, 0, None
        if r.status_code == 403:
            return "Admin access only.", True, 0, None
        if not r.ok:
            return f"Could not start generation (error {r.status_code}): {r.text[:200]}", True, 0, None
        payload = r.json()
        if not payload.get("ok"):
            return f"Could not start generation: {payload.get('error', 'unknown error')}", True, 0, None

        return (
            f"Generating report for {date_str}... this can take a few minutes. "
            f"You can keep using the app while it works.",
            False,   # enable polling
            0,       # reset interval count
            date_str,
        )
    except Exception as exc:
        return f"Could not reach the backend: {exc}", True, 0, None


@app.callback(Output("reports-generate-message","children", allow_duplicate=True),
              Output("reports-generate-poll","disabled", allow_duplicate=True),
              Output("reports-date-picker","options"),
              Output("reports-date-picker","value"),
              Output("s-reports-refresh","data"),
              Input("reports-generate-poll","n_intervals"),
              State("reports-generate-job-date","data"),
              State("s-session","data"),
              prevent_initial_call=True)
def poll_report_generation(n_intervals, job_date, session):
    """
    Polling companion to handle_generate_report() above -- see that
    callback's 2026-08-20 fix note for the full context. Fires every 4s
    while the Interval is enabled, checking the real job status the
    backend is tracking in Redis, until it reaches done/error (at which
    point polling is disabled again) or a safety cap is hit (12
    attempts, ~48s past the point Redis itself would have to be
    unreachable for status to still read "unknown" -- distinct from
    "running," which is expected and keeps polling normally).
    """
    if not job_date:
        return no_update, True, no_update, no_update, no_update

    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/admin/generate-report-status",
            params={"date": job_date},
            headers=_auth_headers(session),
            timeout=15,
        )
        payload = r.json() if r.ok else {"status": "unknown", "error": f"HTTP {r.status_code}"}
    except Exception as exc:
        payload = {"status": "unknown", "error": f"could not reach backend: {exc}"}

    status = payload.get("status", "unknown")

    if status == "running":
        return no_update, False, no_update, no_update, no_update

    if status == "unknown":
        if n_intervals >= 12:
            # FIX (2026-08-20): this used to show only a generic message,
            # discarding whatever real error the backend's
            # get_report_generation_status() had already captured
            # (e.g. a genuine Redis exception) -- confirmed a real gap
            # after a report generation genuinely failed to appear and
            # this message gave no actual diagnostic to work from. Now
            # surfaces the real underlying reason when the backend
            # provided one, falling back to the generic explanation
            # only when it genuinely has nothing more specific (a
            # truly-missing key, not a caught exception).
            reason = payload.get("error")
            detail = f" (real reason: {reason})" if reason else ""
            return (f"Lost track of the report's progress{detail}. "
                    f"Check the Reports list in a few minutes, or try again.", True,
                    no_update, no_update, no_update)
        return no_update, False, no_update, no_update, no_update

    # status is "done" or "error" -- either way, stop polling and refresh the list
    try:
        list_resp = req.get(f"{BACKEND_HTTP}/api/reports/list", timeout=15)
        catalog = list_resp.json() if list_resp.ok else {}
        dates = (catalog.get("dates") or []) if catalog.get("ok") else []
    except Exception:
        dates = []

    if status == "done":
        if job_date not in dates:
            return ("Generation finished, but the report is missing from storage. "
                    "No report was added to the list.", True, no_update, no_update, no_update)
        try:
            read_resp = req.get(f"{BACKEND_HTTP}/api/reports/{job_date}", timeout=20)
            read_payload = read_resp.json() if read_resp.ok else {}
            if not read_payload.get("ok") or not read_payload.get("html"):
                raise ValueError("Report content missing")
        except Exception:
            return ("Generation finished, but the report content cannot be opened. "
                    "Please check report storage.", True, no_update, no_update, no_update)
        options = [{"label": d, "value": d} for d in dates]
        backup_note = (" Archive backup unavailable; report history is at risk."
                       if payload.get("backup_ok") is False else "")
        return (f"Report saved and verified for {job_date}.{backup_note}", True,
                options, job_date, {"date": job_date, "checked_at": time.time()})

    # status == "error"
    options = [{"label": d, "value": d} for d in dates] if dates else no_update
    return (f"Generation failed: {payload.get('error', 'unknown error')}", True,
            options, no_update, no_update)


@app.callback(Output("reports-delete-confirm", "message"),
              Output("reports-delete-confirm", "displayed"),
              Input("reports-delete-btn", "n_clicks"),
              State("reports-date-picker", "value"),
              prevent_initial_call=True)
def handle_delete_report_confirm(n_clicks, selected_date):
    """
    FIX (2026-08-09): user asked how to remove a report -- there was
    no way to at all. First step of the delete flow: shows a real
    confirmation dialog naming the specific, currently-selected date,
    since this is a permanent, irreversible action.
    """
    if not selected_date:
        return "No report is currently selected.", True
    return (
        f"Permanently delete the report for {selected_date}? This cannot be undone.",
        True,
    )

@app.callback(Output("reports-delete-message", "children"),
              Output("reports-date-picker", "options", allow_duplicate=True),
              Output("reports-date-picker", "value", allow_duplicate=True),
              Input("reports-delete-confirm", "submit_n_clicks"),
              State("reports-date-picker", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_delete_report(submit_n_clicks, selected_date, session):
    """
    Second step of the delete flow -- fires only after the user
    actually confirms the dialog above (submit_n_clicks, not the
    button's own n_clicks). Calls the real DELETE endpoint, then
    re-fetches the current date list and updates the dropdown, same
    pattern as handle_generate_report()'s post-action refresh.
    """
    if not selected_date:
        return "No report is currently selected.", no_update, no_update

    try:
        r = req.delete(
            f"{BACKEND_HTTP}/api/admin/reports/{selected_date}",
            headers=_auth_headers(session),
            timeout=30,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again.", no_update, no_update
        if r.status_code == 403:
            return "Admin access only.", no_update, no_update
        if not r.ok:
            return f"Delete failed (error {r.status_code}): {r.text[:200]}", no_update, no_update
        payload = r.json()
        if not payload.get("ok"):
            return f"Delete failed: {payload.get('error', 'unknown error')}", no_update, no_update

        try:
            list_resp = req.get(f"{BACKEND_HTTP}/api/reports/list", timeout=15)
            dates = (list_resp.json().get("dates") or []) if list_resp.ok else []
        except Exception:
            dates = []

        options = [{"label": d, "value": d} for d in dates]
        new_value = dates[0] if dates else None
        return (
            f"Deleted the report for {selected_date}.",
            options,
            new_value,
        )
    except Exception as exc:
        return f"Could not reach the backend: {exc}", no_update, no_update

def _astro_call(method, path, session, payload=None):
    try:
        url = f"{BACKEND_HTTP}/api/admin/astro-research/{path}"
        r = req.get(url, headers=_auth_headers(session), timeout=60) if method == "GET" else \
            req.post(url, json=payload, headers=_auth_headers(session), timeout=150)
        if r.status_code == 401:
            return None, "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return None, "Admin access only."
        if not r.ok:
            return None, f"Could not run (error {r.status_code}): {r.text[:200]}"
        return r.json(), None
    except Exception as exc:
        return None, f"Could not reach the backend: {exc}"


@app.callback(Output("imbalance-scan-result", "children"), Output("imbalance-panels", "children"),
              Input("imbalance-scan-btn", "n_clicks"), State("s-session", "data"), prevent_initial_call=True)
def handle_imbalance_scan_now(n, session):
    """Admin-only manual Imbalance scan; then reloads the track record and recent alerts."""
    if not n:
        return no_update, no_update
    if not is_admin(session):
        return "Admin access only.", no_update
    import imbalance_tab as _it
    try:
        result = _it._post("/api/imbalance/scan", session)
    except Exception as exc:
        return _it._note(f"Scan could not run: {exc}", RED_DIM), no_update
    return _it.render_scan_result(result), _it.build_panels(session)


@app.callback(Output("astro-table-result", "children"), Input("astro-table-btn", "n_clicks"),
              State("s-session", "data"), prevent_initial_call=True)
def handle_astro_table(n, session):
    if _astro_table is None:
        return "Astro Research display module did not import. Check frontend/astro_research_ui.py."
    data, err = _astro_call("GET", "symbols", session)
    return err or _astro_table(data)


@app.callback(Output("astro-run-result", "children"), Output("astro-draft", "data"), Input("astro-run-btn", "n_clicks"),
              State("astro-symbol", "value"), State("astro-start", "value"), State("astro-since", "value"),
              State("s-session", "data"), prevent_initial_call=True)
def handle_astro_run(n, symbol, day, since, session):
    if _astro_run is None:
        return "Astro Research display module did not import. Check frontend/astro_research_ui.py.", no_update
    data, err = _astro_call("POST", "report", session, {"symbol": symbol, "date": (day or "").strip(),
                                                         "pivots_since": (since or "2020-01-01").strip()})
    if err:
        return err, no_update
    return _astro_run(data), (data.get("draft") if data.get("ok") else None)


@app.callback(Output("astro-download", "data"), Input("astro-dl-btn", "n_clicks"), State("astro-draft", "data"),
              State("astro-symbol", "value"), State("astro-start", "value"), prevent_initial_call=True)
def download_astro_report(n, draft, symbol, day):
    if not draft:
        return no_update
    return {"content": draft, "filename": f"astro_report_{symbol}_{(day or '').strip()}.txt"}


@app.callback(Output("astro-bt-result", "children"), Input("astro-bt-btn", "n_clicks"),
              State("astro-symbol", "value"), State("astro-event", "value"), State("astro-years", "value"),
              State("s-session", "data"), prevent_initial_call=True)
def handle_astro_backtest(n, symbol, event, years, session):
    if _astro_bt is None:
        return "Astro Research display module did not import. Check frontend/astro_research_ui.py."
    import json as _json
    data, err = _astro_call("POST", "backtest", session, {"symbol": symbol, "event": _json.loads(event), "years": years or 8})
    return err or _astro_bt(data)


@app.callback(Output("astro-bt-result", "children", allow_duplicate=True),
              Input("astro-lt-btn", "n_clicks"), Input("astro-ltb-btn", "n_clicks"), Input("astro-ltg-btn", "n_clicks"), Input("astro-ltf-btn", "n_clicks"), Input("astro-fan-btn", "n_clicks"),
              State("astro-symbol", "value"), State("s-session", "data"), prevent_initial_call=True)
def handle_astro_level_test(n_all, n_bands, n_groups, n_fam, n_fan, symbol, session):
    """Owner-only: what happened at the report's zones and bands on real past days (Alpaca daily bars)"""
    from dash import ctx as _ctx
    if _astro_lt is None:
        return "Astro Research display module did not import. Check frontend/astro_research_ui.py."
    kinds = ["band"] if _ctx.triggered_id == "astro-ltb-btn" else ["zone", "band"]
    data, err = _astro_call("POST", "level-test", session, {"symbol": symbol, "kinds": kinds, "days": 3500,
                                                            "groups": _ctx.triggered_id == "astro-ltg-btn",
                                                            "families": _ctx.triggered_id == "astro-ltf-btn",
                                                            "fan": _ctx.triggered_id == "astro-fan-btn"})
    return err or _astro_lt(data)


@app.callback(Output("astro-bt-result", "children", allow_duplicate=True),
              Input("astro-fanchart-btn", "n_clicks"), State("astro-symbol", "value"), State("astro-fan-chart", "value"),
              State("s-session", "data"), prevent_initial_call=True)
def handle_astro_fan_chart(n, symbol, chart, session):
    """Owner-only: the Gann Fan drawn over the price bars of the chosen chart"""
    if _astro_lt is None:
        return "Astro Research display module did not import. Check frontend/astro_research_ui.py."
    data, err = _astro_call("POST", "fan-chart", session, {"symbol": symbol, "chart": chart})
    return err or _astro_lt(data)


@app.callback(Output("astro-bt-result", "children", allow_duplicate=True),
              Input("astro-pivot-btn", "n_clicks"), State("s-session", "data"), prevent_initial_call=True)
def handle_astro_pivot_scan(n, session):
    """Owner-only: Russell 1000 stocks with a Gann Fan daily pivot 6, 12 ... 60 months ago (+/- 5 days)"""
    if _astro_lt is None:
        return "Astro Research display module did not import. Check frontend/astro_research_ui.py."
    data, err = _astro_call("POST", "pivot-scan", session, {})
    return err or _astro_lt(data)


@app.callback(Output("aw-result", "children"), Output("aw-csv", "data"), Input("aw-run", "n_clicks"),
              State("aw-tool", "value"), State("aw-anchor", "value"), State("aw-end", "value"), State("aw-tz", "value"),
              State("aw-pol", "value"), State("aw-clocks", "value"), State("aw-tol", "value"), State("aw-win", "value"),
              State("aw-chart-sym", "value"), State("aw-anchor-lon", "value"), State("aw-first45", "value"),
              State("aw-anchors", "value"), State("aw-p-sym", "value"), State("aw-p-years", "value"), State("aw-p-n", "value"),
              State("aw-p-since", "value"), State("aw-p-mult", "value"), State("aw-p-cyc", "value"), State("aw-p-mode", "value"),
              State("aw-p-sort", "value"), State("aw-p-clu", "value"), State("aw-p-only", "value"), State("aw-p-even", "value"),
              State("aw-p-manual", "value"), State("s-session", "data"), prevent_initial_call=True)
def handle_astro_wheels(n, tool, *args):
    """Owner-only: Gann Cycles Decoded timing tools (Chalek, TradersWorld Oct-Dec 2026), computed from JPL DE421"""
    if _aw_ui is None:
        return "Gann Cycles timing module did not import. Check frontend/astro_wheels_ui.py.", None
    *vals, session = args
    payload = _aw_ui.build_payload(tool, *vals)
    data, err = _astro_call("POST", "wheels", session, payload)
    if err:
        return err, None
    return _aw_ui.render(tool, data)


@app.callback(Output("aw-download", "data"), Input("aw-dl-btn", "n_clicks"), State("aw-csv", "data"), prevent_initial_call=True)
def download_astro_wheels_csv(n, data):
    if not data or not data.get("csv"):
        return no_update
    return {"content": data["csv"], "filename": data.get("name") or "astro_timing.csv"}


@app.callback(Output("weis-state-tbody", "children"), Output("weis-state-sort-bars", "children"),
              Input("weis-state-sort-bars", "n_clicks"), State("s-weis-state-rows", "data"), prevent_initial_call=True)
def sort_weis_state_by_bars_ago(n_clicks, rows):
    """First click sorts Bars ago ascending, the next descending, and so on."""
    asc = (n_clicks or 0) % 2 == 1
    return _weis_state_rows(rows, "asc" if asc else "desc"), ("Bars ago \u25B2" if asc else "Bars ago \u25BC")


ASSISTANT_UPLOAD_LIMITS = {"png": 5, "jpg": 5, "jpeg": 5, "gif": 5, "webp": 5, "pdf": 10, "csv": 5, "tsv": 5,
                           "txt": 5, "md": 5, "json": 5, "xlsx": 5, "docx": 5}   # MB; the backend enforces these too


# ── Platform Review (Admin tab) ───────────────────────────────────────────
# All inputs live inside the Platform Review card, so these callbacks only fire while the Admin tab is showing.

def _platform_review_get(session):
    r = req.get(f"{BACKEND_HTTP}/api/admin/platform-review/status", headers=_auth_headers(session), timeout=30)
    if r.status_code in (401, 403):
        return None, "Admin access only, or your session expired. Please sign in again."
    if not r.ok:
        return None, f"Could not load the Platform Review (error {r.status_code})."
    return r.json(), None


def _render_platform_review(st):
    """Draws the mode line, the latest report's summary and findings, and recent history."""
    st = st or {}
    rows = []
    if st.get("mode") == "automatic":
        rows.append(html.Div(f"Automatic: next review {st.get('next_run_et')}.", style={"color": MUTED}))
    else:
        rows.append(html.Div("Manual: the Friday review is off. Use Run review now.", style={"color": MUTED}))
    if st.get("running"):
        rows.append(html.Div("A review is running. This updates by itself when it finishes (usually 1-2 minutes).",
                             style={"color": YELLOW_DIM, "marginTop": "6px"}))
    latest = st.get("latest")
    if not latest:
        rows.append(html.Div("No review yet.", style={"color": MUTED, "marginTop": "10px"}))
        return html.Div(rows)
    u = latest.get("usage") or {}
    cost = u.get("cost_usd")
    rows.append(html.Div(
        f"Latest: {latest.get('generated_at_et')} \u00b7 {latest.get('trigger', '').capitalize()}"
        + (f" \u00b7 {', '.join(u.get('models') or [])} \u00b7 ${cost:.4f}" if isinstance(cost, (int, float)) else ""),
        style={"fontWeight": "700", "marginTop": "12px"}))
    rows.append(html.Div(latest.get("summary") or "", style={"marginTop": "6px", "lineHeight": "1.6"}))
    if latest.get("note"):
        rows.append(html.Div(latest["note"], style={"color": YELLOW_DIM, "marginTop": "6px"}))
    for i, f in enumerate(latest.get("findings") or [], 1):
        rows.append(html.Div([
            html.Div(f"{i}. {f.get('title')}", style={"fontWeight": "700", "fontSize": "13px"}),
            *[html.Div([html.Span(label + ": ", style={"fontWeight": "700"}), f.get(key) or ""],
                       style={"marginTop": "4px", "lineHeight": "1.55"})
              for label, key in (("Evidence", "evidence"), ("Suggested improvement", "suggestion"),
                                 ("Expected effect", "expected_effect"), ("Risk", "risk"),
                                 ("Confidence", "confidence"))],
        ], style={"border": f"1px solid {BORDER}", "borderRadius": "8px", "padding": "10px 12px",
                  "marginTop": "10px", "background": "rgba(0,0,0,.18)"}))
    if latest.get("removed"):
        rows.append(html.Div("Removed by the number check: " + "; ".join(
            f"{x.get('title')} ({x.get('reason')})" for x in latest["removed"]),
            style={"color": MUTED, "marginTop": "8px", "fontSize": "11px"}))
    unavailable = (latest.get("evidence") or {}).get("unavailable") or []
    if unavailable:
        rows.append(html.Div("Not available this run: " + "; ".join(unavailable),
                             style={"color": MUTED, "marginTop": "6px", "fontSize": "11px"}))
    hist = [h for h in (st.get("history") or []) if h.get("id") != latest.get("id")][:5]
    if hist:
        rows.append(html.Div("Earlier reviews: " + " \u00b7 ".join(
            f"{h.get('generated_at_et')} ({h.get('trigger')})" for h in hist),
            style={"color": MUTED, "marginTop": "10px", "fontSize": "11px"}))
    return html.Div(rows)


@app.callback(Output("platform-review-result", "children"),
              Output("platform-review-mode", "value"),
              Output("platform-review-state", "data"),
              Output("platform-review-poll", "disabled"),
              Input("platform-review-poll", "n_intervals"),
              State("s-session", "data"))
def refresh_platform_review(_n, session):
    """Loads the Platform Review when the Admin tab opens, and polls every 15 seconds only while a review runs."""
    try:
        st, err = _platform_review_get(session)
    except Exception as exc:
        st, err = None, f"Could not reach the backend: {str(exc)[:160]}"
    if err:
        return html.Div(err, style={"color": YELLOW_DIM}), no_update, no_update, True
    return _render_platform_review(st), st.get("mode"), {"mode": st.get("mode")}, not st.get("running")


@app.callback(Output("platform-review-msg", "children"),
              Output("platform-review-state", "data", allow_duplicate=True),
              Input("platform-review-mode", "value"),
              State("platform-review-state", "data"),
              State("s-session", "data"),
              prevent_initial_call=True)
def set_platform_review_mode(mode, state, session):
    """Saves the Automatic / Manual toggle. Ignores the value being filled in from the saved setting on load."""
    if not mode or mode == (state or {}).get("mode"):
        return no_update, no_update
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/platform-review/mode", json={"mode": mode},
                     headers=_auth_headers(session), timeout=20)
        d = r.json() if r.ok else {"ok": False, "error": f"error {r.status_code}"}
    except Exception as exc:
        d = {"ok": False, "error": str(exc)[:160]}
    if not d.get("ok"):
        return f"Setting not saved: {d.get('error')}", no_update
    msg = ("Automatic: the review will run every Friday at 9:15 pm Eastern." if mode == "automatic"
           else "Manual: the Friday review is off. Run review now still works.")
    return msg, {"mode": mode}


@app.callback(Output("platform-review-msg", "children", allow_duplicate=True),
              Output("platform-review-poll", "disabled", allow_duplicate=True),
              Input("platform-review-run-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def run_platform_review_now(n_clicks, session):
    """Starts a review now (either mode) and turns on polling until the report is ready."""
    if not n_clicks:
        return no_update, no_update
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/platform-review/run", headers=_auth_headers(session), timeout=30)
        d = r.json() if r.ok else {"ok": False, "error": f"error {r.status_code}"}
    except Exception as exc:
        d = {"ok": False, "error": str(exc)[:160]}
    if not d.get("ok"):
        return f"Review not started: {d.get('error')}", no_update
    if d.get("status") == "running":
        return "A review is already running; the report will appear here when it finishes.", False
    return "Review started. The report will appear here when it finishes (usually 1-2 minutes).", False


@app.callback(Output("assistant-attachment", "data"),
              Output("assistant-upload", "contents"),
              Input("assistant-upload", "contents"),
              Input("assistant-attachment-remove", "n_clicks"),
              Input("assistant-clear-btn", "n_clicks"),
              State("assistant-upload", "filename"),
              prevent_initial_call=True)
def handle_assistant_attachment(contents, remove_clicks, clear_clicks, filename):
    """Keeps one attached file for the conversation until it is removed, a new conversation starts, or the page is
    reloaded. It is sent with each question while attached, so follow-up questions can refer to it. A refused file
    is kept as {"error": ...} so the message shows and nothing is sent."""
    if callback_context.triggered_id != "assistant-upload" or not contents:
        return None, None
    name = os.path.basename(filename or "file")
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ASSISTANT_UPLOAD_LIMITS:
        return {"error": f"{name}: this file type is not supported."}, None
    approx_mb = len(contents.split(",", 1)[-1]) * 3 / 4 / (1024 * 1024)
    if approx_mb > ASSISTANT_UPLOAD_LIMITS[ext]:
        return {"error": f"{name} is {approx_mb:.1f} MB; the limit for this type is "
                         f"{ASSISTANT_UPLOAD_LIMITS[ext]} MB."}, None
    return {"name": name, "data": contents, "mb": approx_mb}, None


@app.callback(Output("assistant-attachment-label", "children"),
              Output("assistant-attachment-row", "style"),
              Input("assistant-attachment", "data"),
              Input("assistant-attachment-row", "id"))
def show_assistant_attachment(att, _row_id):
    """Shows what is attached. Runs again whenever the Admin tab is rebuilt, so the label always matches the file
    that will be sent."""
    shown = {"display": "flex", "alignItems": "center", "marginTop": "8px"}
    if not att:
        return "", {"display": "none", "marginTop": "8px"}
    if att.get("error"):
        return att["error"], shown
    mb = att.get("mb") or 0
    size = f"{mb:.1f} MB" if mb >= 1 else f"{max(1, round(mb * 1024))} KB"
    return f"Attached: {att['name']} ({size}). Used for every question until you remove it.", shown


@app.callback(Output("assistant-history", "data"),
              Output("assistant-question", "value"),
              Input("assistant-ask-btn", "n_clicks"),
              Input("assistant-clear-btn", "n_clicks"),
              State("assistant-question", "value"),
              State("assistant-history", "data"),
              State("s-session", "data"),
              State("assistant-attachment", "data"),
              prevent_initial_call=True)
def handle_assistant_ask(ask_clicks, clear_clicks, question, history, session, attachment=None):
    """Admin-only: sends the question and the last few turns to the backend assistant; keeps the thread in the
    browser session. Error turns are shown but never sent back to the model."""
    if callback_context.triggered_id == "assistant-clear-btn":
        return [], ""
    q = (question or "").strip()
    if not q:
        return no_update, no_update
    history = list(history or [])
    convo = [{"role": m["role"], "content": m["content"]} for m in history
             if m.get("role") in ("user", "assistant")][-8:]
    if attachment and not attachment.get("data"):
        attachment = None                      # a refused file: its message is already showing; send nothing
    turn = {"role": "user", "content": q}
    if attachment:
        turn["attachment"] = attachment.get("name")
    history.append(turn)
    try:
        body = {"question": q, "history": convo}
        if attachment:
            body["attachment"] = {"name": attachment["name"], "data": attachment["data"]}
        r = req.post(f"{BACKEND_HTTP}/api/admin/assistant/ask", json=body,
                     headers=_auth_headers(session), timeout=150)
        if r.status_code == 401:
            reply = {"role": "error", "content": "Not signed in, or session expired. Please sign in again."}
        elif r.status_code == 403:
            reply = {"role": "error", "content": "Admin access only."}
        elif not r.ok:
            reply = {"role": "error", "content": f"The assistant failed (error {r.status_code}): {r.text[:200]}"}
        else:
            d = r.json()
            meta = {"lookups": d.get("lookups") or [], "usage": d.get("usage") or {}}
            if d.get("ok"):
                reply = {"role": "assistant", "content": d.get("answer") or "", "meta": meta,
                         "disclaimer": d.get("disclaimer") or "", "notice": d.get("notice") or ""}
            else:
                reply = {"role": "error", "content": d.get("error") or "No answer.", "meta": meta}
    except Exception as exc:
        reply = {"role": "error", "content": f"Could not reach the assistant: {str(exc)[:200]}"}
    history.append(reply)
    return history[-30:], ""


def _voice_post(path, body, session, timeout):
    """POST to a Sigmalytic Quantum voice endpoint. Returns (json, error message)."""
    try:
        r = req.post(f"{BACKEND_HTTP}{path}", json=body, headers=_auth_headers(session), timeout=timeout)
    except Exception as exc:
        return None, f"Could not reach the backend: {str(exc)[:200]}"
    if r.status_code == 401:
        return None, "Not signed in, or session expired. Please sign in again."
    if r.status_code == 403:
        return None, "Admin access only."
    if not r.ok:
        return None, f"Voice failed (error {r.status_code}): {r.text[:200]}"
    return r.json(), None


def _voice_result(outcome, token=None, kind="answer", audio=None, message=""):
    """What the browser's conversation state machine acts on. outcome: audio | text_only | error | no_speech."""
    return {"outcome": outcome, "token": token, "kind": kind, "audio": audio, "message": message,
            "at": time.time()}


@app.callback(Output("assistant-history", "data", allow_duplicate=True),
              Output("assistant-voice-result", "data"),
              Input("assistant-voice-recording", "data"),
              State("assistant-history", "data"),
              State("assistant-voice-on", "value"),
              State("s-session", "data"),
              State("assistant-attachment", "data"),
              prevent_initial_call=True)
def handle_voice_question(recording, history, voice_on, session, attachment=None):
    """Admin-only: a spoken question (recorded in the browser) goes to /api/admin/voice/ask, which transcribes it,
    asks the assistant and returns the checked answer with a spoken version. The heard question and the written
    answer join the conversation like typed turns. Every path, including an unexpected error, returns a result, so
    hands-free always leaves the Processing state."""
    if not recording or not recording.get("audio"):
        return no_update, no_update
    token = recording.get("token")
    try:
        speak = "y" in (voice_on or [])
        history = list(history or [])
        convo = [{"role": m["role"], "content": m["content"]} for m in history
                 if m.get("role") in ("user", "assistant")][-8:]
        body = {"audio": recording["audio"], "mime": recording.get("mime"),
                "duration_ms": recording.get("duration_ms"), "history": convo, "speak": speak, "token": token}
        if attachment and attachment.get("data"):
            body["attachment"] = {"name": attachment["name"], "data": attachment["data"]}
        d, err = _voice_post("/api/admin/voice/ask", body, session, timeout=200)
        if err:
            return no_update, _voice_result("error", token, message=err)
        if d.get("stage") == "listen":                 # nothing usable was heard: no turn is added
            return no_update, _voice_result("no_speech", token, message=d.get("error") or "No speech was heard.")
        turn = {"role": "user", "content": d.get("heard") or d.get("question") or "", "voice": True}
        if body.get("attachment"):
            turn["attachment"] = attachment.get("name")
        history.append(turn)
        meta = {"lookups": d.get("lookups") or [], "usage": d.get("usage") or {}}
        if not d.get("ok"):
            history.append({"role": "error", "content": d.get("error") or "No answer.", "meta": meta})
            return history[-30:], _voice_result("error", token, message="No answer this time; see the note above.")
        history.append({"role": "assistant", "content": d.get("answer") or "", "meta": meta,
                        "disclaimer": d.get("disclaimer") or "", "notice": d.get("notice") or ""})
        if d.get("audio"):
            return history[-30:], _voice_result("audio", token, audio=d["audio"])
        if not speak:
            return history[-30:], _voice_result("text_only", token)
        why = d.get("voice_error") or "no audio was returned"
        return history[-30:], _voice_result("text_only", token, message=f"Text only: the answer could not be "
                                                                       f"spoken ({why[:160]}).")
    except Exception as exc:
        return no_update, _voice_result("error", token, message=f"Something went wrong: {str(exc)[:160]}")


@app.callback(Output("assistant-voice-result", "data", allow_duplicate=True),
              Input("assistant-speak-last-btn", "n_clicks"),
              State("assistant-history", "data"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_voice_speak_last(n_clicks, history, session):
    """Admin-only: reads the latest answer aloud (a short spoken version; the full answer stays on screen)."""
    last = next((m for m in reversed(history or []) if m.get("role") == "assistant" and m.get("content")), None)
    if not last:
        return _voice_result("error", kind="manual", message="There is no answer to read yet.")
    d, err = _voice_post("/api/admin/voice/speak", {"text": last["content"], "mode": "answer"}, session, timeout=90)
    if err or not d.get("ok"):
        return _voice_result("error", kind="manual", message=err or d.get("error") or "Could not read it aloud.")
    return _voice_result("audio", kind="manual", audio=d["audio"])


@app.callback(Output("assistant-voice-result", "data", allow_duplicate=True),
              Input("assistant-voice-report-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_voice_morning_report(n_clicks, session):
    """Admin-only: today's saved morning report in the Sigmalytic Quantum voice. Unlike the browser voice, this is a
    real audio file, so the player can pause, scrub and replay; replays come from the backend's cache at no cost."""
    d, err = _voice_post("/api/admin/voice/morning-report", {}, session, timeout=240)
    if err or not d.get("ok"):
        return _voice_result("error", kind="manual",
                             message=err or d.get("error") or "The morning report could not be read aloud.")
    return _voice_result("audio", kind="manual", audio=d["audio"],
                         message="Morning report" + (" (from cache)" if d.get("cached") else ""))


# Hands the result to the browser's conversation state machine (assets/quantum_voice.js).
app.clientside_callback(
    """function (result) {
        if (result && window.SigmalyticQuantum) { window.SigmalyticQuantum.onResult(result); }
        return window.dash_clientside.no_update;
    }""",
    Output("assistant-voice-result-ack", "data"),
    Input("assistant-voice-result", "data"),
    prevent_initial_call=True,
)


def _assistant_meta_line(meta):
    meta = meta or {}
    u = meta.get("usage") or {}
    bits = []
    if meta.get("lookups"):
        bits.append("Looked up: " + "; ".join(meta["lookups"]))
    if u.get("model"):
        cost = u.get("cost_usd")
        cached = u.get("cached_input_tokens") or 0
        bits.append(f"{u['model']} · " + (f"${cost:.4f}" if isinstance(cost, (int, float)) else "cost n/a")
                    + (f" · {u['seconds']}s" if u.get("seconds") is not None else "")
                    + (f" · {cached:,} tokens from cache" if cached else ""))
    return html.Div(" · ".join(bits), style={"fontSize": "10.5px", "color": MUTED, "marginTop": "6px",
                                             "lineHeight": "1.5"}) if bits else None


@app.callback(Output("assistant-thread", "children"), Input("assistant-history", "data"))
def render_assistant_thread(history):
    """Draws the conversation: questions, answers (markdown, no raw HTML), what was looked up and what it cost."""
    if not history:
        return html.Div("No questions yet.", style={"color": MUTED, "fontSize": "12px"})
    out = []
    for m in history:
        role = m.get("role")
        if role == "user":
            text = (("\U0001F399 " if m.get("voice") else "") + m.get("content", "")
                    + (f"\n\nAttached: {m['attachment']}" if m.get("attachment") else ""))
            out.append(html.Div(text, style={
                "alignSelf": "flex-end", "maxWidth": "85%", "background": "rgba(255,255,255,.08)",
                "border": f"1px solid {BORDER}", "borderRadius": "10px", "padding": "8px 12px",
                "whiteSpace": "pre-wrap"}))
        elif role == "assistant":
            out.append(html.Div([dcc.Markdown(m.get("content", ""), style={"lineHeight": "1.55"}),
                                 html.Div(m["notice"], style={"fontSize": "11px", "color": YELLOW_DIM,
                                                              "marginTop": "6px"}) if m.get("notice") else None,
                                 _assistant_meta_line(m.get("meta")),
                                 html.Div(m.get("disclaimer", ""), style={"fontSize": "10.5px", "color": MUTED,
                                                                          "marginTop": "4px"})],
                                style={"maxWidth": "95%"}))
        else:
            out.append(html.Div([html.Div(m.get("content", ""), style={"color": YELLOW_DIM}),
                                 _assistant_meta_line(m.get("meta"))], style={"maxWidth": "95%"}))
    return html.Div(out, style={"display": "flex", "flexDirection": "column", "gap": "12px"})


if _report_pack_register is not None:  # Top 25 Report Pack callbacks (frontend/report_pack_ui.py)
    _report_pack_register(app, req, BACKEND_HTTP, _auth_headers)

if _paper_register is not None:  # Admin Paper Trading callbacks (frontend/paper_trading_ui.py)
    _paper_register(app, req, BACKEND_HTTP, _auth_headers)


@app.callback(Output("content-hub-result", "children"),
              Input("content-hub-run-btn", "n_clicks"),
              State("content-hub-symbol", "value"),
              State("content-hub-flagship", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_content_hub_generate(n_clicks, symbol, flagship, session):
    """Admin-only: asks the backend for a blog + per-platform teaser drafts. Drafts only; nothing is posted."""
    if not symbol or not symbol.strip():
        return "Please enter a symbol."
    if _content_hub_render is None:
        return "Content Hub display module did not import. Check frontend/content_hub_ui.py."
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/content-hub/generate",
                     json={"symbol": symbol.strip().upper(), "use_ai": True, "flagship": "y" in (flagship or [])},
                     headers=_auth_headers(session), timeout=150)
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Could not generate (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Could not generate: {payload.get('error', 'unknown error')}"
        return _content_hub_render(payload)
    except Exception as exc:
        return f"Could not reach the backend: {exc}"


@app.callback(Output("content-hub-check-result", "children"),
              Input("content-hub-check-btn", "n_clicks"),
              State("content-hub-check-title", "value"),
              State("content-hub-check-symbol", "value"),
              State("content-hub-check-url", "value"),
              State("content-hub-check-html", "value"),
              State("content-hub-check-flagship", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_content_hub_check(n_clicks, title, symbol, url, html_text, flagship, session):
    """Admin-only: runs the publishing checklist on a pasted blog post or white paper. Nothing is saved or posted."""
    if not (html_text or "").strip():
        return "Paste the post's HTML first."
    if _content_hub_checklist is None:
        return "Content Hub display module did not import. Check frontend/content_hub_ui.py."
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/content-hub/check",
                     json={"title": title or "", "symbol": (symbol or "").strip().upper(), "url": url or "",
                           "html": html_text, "flagship": "y" in (flagship or [])},
                     headers=_auth_headers(session), timeout=30)
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Could not check (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Could not check: {payload.get('error', 'unknown error')}"
        return _content_hub_checklist(payload)
    except Exception as exc:
        return f"Could not reach the backend: {exc}"


def _report_hub_chips(sections):
    chip = {"background": "rgba(0,0,0,.35)", "color": WHITE, "border": f"1px solid {BORDER}", "borderRadius": "14px",
            "padding": "5px 12px", "fontSize": "12px", "fontWeight": "700", "cursor": "pointer",
            "margin": "0 6px 6px 0"}
    out = []
    for si, sec in enumerate(sections or []):
        out.append(html.Div(sec.get("title", ""), style={"fontSize": "10px", "fontWeight": "800", "color": MUTED,
                                                         "letterSpacing": ".1em", "textTransform": "uppercase",
                                                         "margin": "10px 0 6px"}))
        out.append(html.Div([
            html.Button(x["symbol"], id={"type": "report-hub-sym", "key": f"{si}-{x['symbol']}"}, n_clicks=0,
                        title=" \u00b7 ".join(v for v in (x.get("detail"), x.get("price")) if v), style=chip)
            for x in sec.get("symbols") or []]))
    return out


@app.callback(Output("report-hub-symbols", "children"),
              Output("report-hub-date", "options"),
              Output("report-hub-date", "placeholder"),
              Input("report-hub-load-btn", "n_clicks"),
              Input("report-hub-date", "value"),
              State("s-session", "data"))
def handle_report_hub_load(n_clicks, date, session):
    """
    Admin-only: lists the symbols in a stored daily report as tappable chips, grouped by report section.
    Runs when the Admin page opens (latest report), when a date is picked, and on "Reload".
    """
    try:
        r = req.get(f"{BACKEND_HTTP}/api/admin/report-symbols", params={"date": date or ""},
                    headers=_auth_headers(session), timeout=40)
        if r.status_code in (401, 403):
            return "Admin access only. Sign in again if your session expired.", no_update, no_update
        if not r.ok:
            return f"Could not load the report (error {r.status_code}): {r.text[:200]}", no_update, no_update
        d = r.json()
    except Exception as exc:
        return f"Could not reach the backend: {exc}", no_update, no_update
    opts = [{"label": x, "value": x} for x in d.get("dates") or []]
    latest = (d.get("dates") or [None])[0]
    placeholder = f"Latest report ({latest})" if latest else "No reports found"
    if not d.get("ok"):
        return d.get("error", "Could not load the report."), opts, placeholder
    n = sum(len(s.get("symbols") or []) for s in d.get("sections") or [])
    head = html.Div(f"Report {d['date']}: {n} symbol listings. Tap one to build its Content Hub package.",
                    style={"fontSize": "12px", "color": WHITE, "marginBottom": "4px"})
    return [head] + _report_hub_chips(d.get("sections")), opts, placeholder


@app.callback(Output("report-hub-result", "children"),
              Output("report-hub-last", "data"),
              Input({"type": "report-hub-sym", "key": ALL}, "n_clicks"),
              Input("report-hub-regen-btn", "n_clicks"),
              State("report-hub-last", "data"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_report_hub_symbol(chip_clicks, regen_clicks, last, session):
    """Admin-only: a tapped report symbol gets the same package as the Content Hub card. Drafts only."""
    trig = callback_context.triggered_id
    if not callback_context.triggered or not (callback_context.triggered[0].get("value") or 0):
        return no_update, no_update          # chips were just drawn, nothing was tapped
    regen = trig == "report-hub-regen-btn"
    symbol = (last or "") if regen else str((trig or {}).get("key", "")).split("-", 1)[-1]
    if not symbol:
        return "Tap a symbol first.", no_update
    if _content_hub_render is None:
        return "Content Hub display module did not import. Check frontend/content_hub_ui.py.", symbol
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/content-hub/generate",
                     json={"symbol": symbol, "use_ai": True, "reuse": not regen},
                     headers=_auth_headers(session), timeout=200)
        if r.status_code in (401, 403):
            return "Admin access only. Sign in again if your session expired.", symbol
        if not r.ok:
            return f"Could not generate {symbol} (error {r.status_code}): {r.text[:200]}", symbol
        payload = r.json()
        if not payload.get("ok"):
            return f"Could not generate {symbol}: {payload.get('error', 'unknown error')}", symbol
        note = "Today's earlier draft (no new AI cost). Use Regenerate for a fresh one." if payload.get("reused") \
            else "Fresh draft."
        return html.Div([
            html.Div(f"{symbol} \u00b7 {note}", style={"fontSize": "12px", "fontWeight": "800", "color": WHITE,
                                                       "marginBottom": "8px"}),
            _content_hub_render(payload),
        ]), symbol
    except Exception as exc:
        return f"Could not reach the backend: {exc}", symbol


@app.callback(Output("ma-study-result", "children"),
              Input("ma-study-run-btn", "n_clicks"),
              State("ma-study-symbol", "value"),
              State("ma-study-length", "value"),
              State("ma-study-years", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_ma_study(n_clicks, symbol, length, years, session):
    """Admin-only: runs the Moving Average Study and shows the summary with a copy button."""
    if not symbol or not symbol.strip():
        return "Please enter a symbol."
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/ma-study/run",
                     json={"symbol": symbol.strip().upper(), "length": length or 20, "years": years or 10},
                     headers=_auth_headers(session), timeout=90)
        if r.status_code in (401, 403):
            return "Admin access only. Sign in again if your session expired."
        if not r.ok:
            return f"Could not run the study (error {r.status_code}): {r.text[:200]}"
        d = r.json()
    except Exception as exc:
        return f"Could not reach the backend: {exc}"
    if not d.get("ok"):
        return f"Could not run the study: {d.get('error', 'unknown error')}"
    cur, t, sd = d["current"], d["trend"], d["sides"]

    def tile(label, value, sub=""):
        return html.Div([html.Div(label, style={"fontSize": "10px", "fontWeight": "800", "color": MUTED,
                                                "textTransform": "uppercase", "letterSpacing": ".1em"}),
                         html.Div(value, style={"fontSize": "20px", "fontWeight": "800", "color": WHITE, "marginTop": "4px"}),
                         html.Div(sub, style={"fontSize": "11px", "color": MUTED})],
                        style={"flex": "1 1 160px", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                               "borderRadius": "10px", "padding": "12px"})

    def med(x):
        v = (x.get("run_days") or {}).get("median")
        return "n/a" if v is None else f"{v:g} days"
    tiles = html.Div([
        tile("Crossings", str(d["crossings"]), f"{d['first_date']} to {d['last_date']}"),
        tile("Median run above", med(sd["above"]), f"{sd['above']['days_total']} days above in total"),
        tile("Median run below", med(sd["below"]), f"{sd['below']['days_total']} days below in total"),
        tile("Now", f"{cur['side'].title()}, day {cur['days']}",
             f"since {cur['since']}; {t['close_vs_ma_pct']:+.2f}% from the average"),
        tile(f"{d['length']}-day average trend", f"{t['ma_20d_change_pct']:+.2f}%" if t.get("ma_20d_change_pct") is not None else "n/a",
             f"20-day change; rising {t['ma_rising_days_last_60']} of last 60 days"),
    ], style={"display": "flex", "flexWrap": "wrap", "gap": "10px", "marginBottom": "12px"})
    text = d.get("text", "")
    return html.Div([
        tiles,
        html.Div([html.Span("Full result", style={"fontSize": "11px", "fontWeight": "800", "color": MUTED}),
                  dcc.Clipboard(content=text, title="Copy", style={"display": "inline-block", "marginLeft": "8px",
                                                                   "cursor": "pointer", "color": WHITE})]),
        html.Pre(text, style={"whiteSpace": "pre-wrap", "background": "rgba(0,0,0,.3)", "border": f"1px solid {BORDER}",
                              "borderRadius": "8px", "padding": "10px", "fontSize": "12px", "color": WHITE,
                              "fontFamily": "DM Mono, monospace"}),
    ])


@app.callback(Output("catalyst-result", "children"),
              Input("catalyst-run-btn", "n_clicks"),
              State("catalyst-symbol", "value"),
              State("catalyst-years", "value"),
              State("catalyst-keyword", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_catalyst_engine(n_clicks, symbol, years, keyword, session):
    """Admin-only: runs the Multi-Catalyst Alignment Engine for one symbol. Research output only."""
    if not symbol or not symbol.strip():
        return "Please enter a symbol."
    if _catalyst_render is None:
        return "Catalyst engine display module did not import. Check frontend/catalyst_engine_ui.py."
    try:
        r = req.post(f"{BACKEND_HTTP}/api/admin/catalyst-engine/run",
                     json={"symbol": symbol.strip().upper(), "years": years or 4, "keyword": (keyword or "").strip()},
                     headers=_auth_headers(session), timeout=170)
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Could not run the engine (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Could not run the engine: {payload.get('error', 'unknown error')}"
        return _catalyst_render(payload)
    except Exception as exc:
        return f"Could not reach the backend: {exc}"


@app.callback(Output("backtest-result", "children"),
              Input("backtest-run-btn", "n_clicks"),
              State("backtest-symbol", "value"),
              State("backtest-years", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_symbol_backtest(n_clicks, symbol, years, session):
    """
    Admin-only 'Run Backtest' button, calling the new
    /api/admin/symbol-backtest/{symbol} endpoint -- follows the same
    pattern as handle_generate_report (proper Bearer auth header via a
    normal callback-driven request, generous timeout since this
    genuinely takes a while: roughly one classification call per
    trading day in the lookback window).
    """
    if not symbol:
        return "Please enter a symbol."

    sym = symbol.strip().upper()
    yrs = years or 5

    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/admin/symbol-backtest/{sym}",
            params={"years": yrs},
            headers=_auth_headers(session),
            timeout=180,  # genuinely slow -- ~1250 classification calls for 5 years
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Backtest failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Backtest failed: {payload.get('error', 'unknown error')}"

        matches = payload.get("profile_matches_found", 0)
        if matches == 0:
            return (
                f"{sym}: no matches found for this profile across "
                f"{payload.get('total_daily_bars', 0)} trading days "
                f"({yrs} years) of history."
            )

        return html.Div([
            html.Div(f"{sym} — {yrs} year(s), {payload.get('total_daily_bars', 0)} trading days scanned",
                     style={"fontWeight": "700", "marginBottom": "8px"}),
            html.Div(f"Profile matches found: {matches}", style={"marginBottom": "6px"}),
            html.Div(f"Avg return — 5d: {payload.get('avg_return_5d')}%  ·  "
                     f"10d: {payload.get('avg_return_10d')}%  ·  "
                     f"20d: {payload.get('avg_return_20d')}%  ·  "
                     f"90d: {payload.get('avg_return_90d')}%", style={"marginBottom": "6px"}),
            html.Div(f"Avg 90d MFE: {payload.get('avg_mfe_90d')}%  ·  "
                     f"Avg 90d MAE: {payload.get('avg_mae_90d')}%", style={"marginBottom": "6px"}),
            html.Div(f"Match dates: {', '.join(payload.get('match_dates', [])[:20])}",
                     style={"fontSize": "10px", "color": MUTED}),
        ])
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("enriched-table-result", "children"),
              Input("enriched-table-btn", "n_clicks"),
              State("enriched-table-limit", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_enriched_table(n_clicks, limit, session):
    """
    Calls the real, already-live /api/campaigns/read-only/full-universe-
    enriched-campaign-table endpoint (found via audit -- genuinely
    mounted and working, but confirmed never called from the frontend
    at all). Fetches real Alpaca bars per symbol, so kept on-demand
    with an admin-set limit rather than run automatically.
    """
    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/campaigns/read-only/full-universe-enriched-campaign-table",
            params={"limit": limit or 25},
            headers=_auth_headers(session),
            timeout=120,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        rows = payload.get("rows", [])
        coverage = payload.get("coverage", {})

        if not rows:
            return f"No rows returned. Coverage: {coverage}"

        header = html.Tr([
            html.Th(h, style={"textAlign": "left", "padding": "6px 10px", "fontSize": "10px",
                               "color": MUTED, "borderBottom": f"1px solid {BORDER}"})
            for h in ["Symbol", "State", "Score", "ODS Status", "ODS Label", "Price"]
        ])
        body_rows = []
        for row in rows[:100]:
            body_rows.append(html.Tr([
                html.Td(row.get("symbol", "—"), style={"padding": "6px 10px", "fontSize": "11px", "color": WHITE}),
                html.Td(row.get("state", "—"), style={"padding": "6px 10px", "fontSize": "11px", "color": WHITE}),
                html.Td(str(row.get("score", "—")), style={"padding": "6px 10px", "fontSize": "11px", "color": WHITE}),
                html.Td(row.get("ods_status", "—"), style={"padding": "6px 10px", "fontSize": "11px",
                        "color": TEAL_DIM if row.get("ods_status") == "CONFIRMED" else MUTED}),
                html.Td(row.get("ods_label", "—"), style={"padding": "6px 10px", "fontSize": "10px", "color": MUTED}),
                html.Td(f"${row.get('price', 0):,.2f}" if row.get("price") else "—",
                        style={"padding": "6px 10px", "fontSize": "11px", "color": WHITE}),
            ]))

        return html.Div([
            html.Div(f"{coverage.get('enriched_rows', len(rows))} rows · "
                     f"{coverage.get('coverage_pct', '—')}% coverage",
                     style={"fontSize": "11px", "color": MUTED, "marginBottom": "10px"}),
            html.Table([html.Thead(header), html.Tbody(body_rows)],
                       style={"width": "100%", "borderCollapse": "collapse"}),
        ], style={"maxHeight": "500px", "overflowY": "auto"})
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("operator-footprint-result", "children"),
              Input("operator-footprint-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_operator_footprint(n_clicks, session):
    """
    Calls the real, already-mounted /api/campaign/early-operator-
    footprint-review endpoint (found via full audit of campaign_api.py
    -- confirmed database-only, genuinely mounted, but never called
    from the frontend at all).
    """
    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/campaign/early-operator-footprint-review",
            headers=_auth_headers(session),
            timeout=30,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()

        rows = payload.get("review_rows", [])[:20]
        if not rows:
            return f"No footprint rows found. {payload.get('total_campaigns', 0)} total campaigns reviewed."

        header = html.Tr([
            html.Th(h, style={"textAlign": "left", "padding": "6px 10px", "fontSize": "10px",
                               "color": MUTED, "borderBottom": f"1px solid {BORDER}"})
            for h in ["Symbol", "Footprint Count", "Archetype", "Risk Context", "State"]
        ])
        body_rows = [
            html.Tr([
                html.Td(row.get("symbol", "—"), style={"padding": "6px 10px", "fontSize": "11px", "color": WHITE}),
                html.Td(str(row.get("footprint_count", "—")), style={"padding": "6px 10px", "fontSize": "11px", "color": TEAL_DIM}),
                html.Td(str(row.get("archetype", "—")), style={"padding": "6px 10px", "fontSize": "10px", "color": MUTED}),
                html.Td(str(row.get("risk_context", "—")), style={"padding": "6px 10px", "fontSize": "10px", "color": MUTED}),
                html.Td(str(row.get("campaign_state", "—")), style={"padding": "6px 10px", "fontSize": "11px", "color": WHITE}),
            ])
            for row in rows
        ]

        return html.Div([
            html.Div(f"{payload.get('total_campaigns', 0)} campaigns reviewed · "
                     f"{payload.get('review_rows_count', 0)} with footprint evidence",
                     style={"fontSize": "11px", "color": MUTED, "marginBottom": "10px"}),
            html.Table([html.Thead(header), html.Tbody(body_rows)],
                       style={"width": "100%", "borderCollapse": "collapse"}),
        ], style={"maxHeight": "500px", "overflowY": "auto"})
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

# ARCHIVED (later session, at explicit request): the real scoreboard
# stats callback moved to scoreboard_tab.py's
# register_real_stats_callbacks(app) -- see that file's docstring to
# restore.

# ARCHIVED (later session, at explicit request): the scoreboard
# maintenance callback moved to scoreboard_tab.py's
# register_scoreboard_maintenance_callbacks(app) -- see that file's
# docstring to restore.

@app.callback(Output("journal-delete-result", "children"),
              Input("journal-delete-btn", "n_clicks"),
              State("journal-delete-id", "value"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_journal_delete_entry(n_clicks, journal_id, session):
    """
    For support use when a subscriber reports a mistake in their
    journal entry. Calls the new, admin-only
    DELETE /api/journal/entry/{journal_id} endpoint.
    """
    if not n_clicks:
        return no_update
    if not journal_id or not str(journal_id).strip():
        return "Please enter a journal_id."
    try:
        r = req.delete(
            f"{BACKEND_HTTP}/api/journal/entry/{journal_id.strip()}",
            headers=_auth_headers(session), timeout=15,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if r.status_code == 404:
            return f"No journal entry found with id: {journal_id}"
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        deleted = payload.get("deleted", {})
        return (f"Deleted: {deleted.get('symbol', '—')} entry "
                f"(entered {deleted.get('entry_date', '—')}, journal_id={journal_id})")
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("bme-status-result", "children"),
              Input("bme-status-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_bme_status(n_clicks, session):
    """
    Real, authenticated call to the BME memory status diagnostic --
    a plain browser URL visit can't attach the required admin auth
    token, so this button provides the actual way to check it.
    """
    if not n_clicks:
        return no_update
    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/admin/bme-memory-status",
            headers=_auth_headers(session), timeout=15,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        trained = payload.get("symbols_trained", 0)
        symbols = payload.get("symbols", [])
        if trained == 0:
            return "0 symbols trained. Every symbol will show the neutral (+0.0) default until training accumulates."
        preview = ", ".join(symbols[:20])
        more = f" (+{len(symbols) - 20} more)" if len(symbols) > 20 else ""
        return f"{trained} symbols trained: {preview}{more}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("portfolio-rankings-result", "children"),
              Input("portfolio-rankings-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_portfolio_rankings(n_clicks, session):
    """
    Admin-only 'Run Portfolio Rankings' button, calling the real
    POST /api/admin/run-portfolio-rankings endpoint -- same pattern as
    Generate Report / Run Backtest: proper Bearer auth header via a
    normal callback-driven request, generous timeout since this scores
    the full active-campaign set, not a single symbol.
    """
    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/admin/run-portfolio-rankings",
            headers=_auth_headers(session),
            timeout=180,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        result = payload.get("result", {})
        return f"Complete: {result}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("campaign-outcome-result", "children"),
              Input("campaign-outcome-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_campaign_outcome(n_clicks, session):
    """
    Admin-only 'Run Campaign Outcome Engine' button, calling the real
    POST /api/admin/run-campaign-outcome endpoint -- same pattern as
    the other admin action buttons.
    """
    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/admin/run-campaign-outcome",
            headers=_auth_headers(session),
            timeout=180,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        result = payload.get("result", {})
        return f"Complete: {result}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("state-transition-result", "children"),
              Input("state-transition-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_state_transition(n_clicks, session):
    """
    Admin-only 'Run State Transition Engine' button, calling the real
    POST /api/admin/run-state-transition endpoint -- same pattern as
    the other admin action buttons.
    """
    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/admin/run-state-transition",
            headers=_auth_headers(session),
            timeout=180,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        result = payload.get("result", {})
        return f"Complete: {result}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("closure-engine-result", "children"),
              Input("closure-engine-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_closure_engine(n_clicks, session):
    """
    Admin-only 'Run Closure Engine' button, calling the real
    POST /api/admin/run-closure-engine endpoint -- this backend
    endpoint was already correctly wired; this adds the missing
    frontend trigger, same pattern as the other admin action buttons.
    """
    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/admin/run-closure-engine",
            headers=_auth_headers(session),
            timeout=180,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        return f"Complete: {payload}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("decay-monitor-result", "children"),
              Input("decay-monitor-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_decay_monitor(n_clicks, session):
    """
    Admin-only 'Run Decay Monitor' button, calling the real
    POST /api/admin/run-decay-monitor endpoint -- same pattern as the
    other admin action buttons.
    """
    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/admin/run-decay-monitor",
            headers=_auth_headers(session),
            timeout=180,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        result = payload.get("result", {})
        return f"Complete: {result}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("subscriber-alerts-result", "children"),
              Input("subscriber-alerts-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_subscriber_alerts(n_clicks, session):
    """
    Admin-only 'Send Subscriber Alerts' button, calling the real
    POST /api/admin/send-subscriber-alerts endpoint -- this genuinely
    sends real emails to real subscribers, unlike the other admin
    action buttons above (all internal-only batch operations).
    """
    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/admin/send-subscriber-alerts",
            headers=_auth_headers(session),
            timeout=60,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        eligible = payload.get("eligible_campaigns", 0)
        result = payload.get("result", {})
        return f"{eligible} eligible campaign(s). Result: {result}"
    except Exception as exc:
        return f"Could not reach the backend: {exc}"

@app.callback(Output("subscriber-alerts-preview-result", "children"),
              Input("subscriber-alerts-preview-btn", "n_clicks"),
              State("s-session", "data"),
              prevent_initial_call=True)
def handle_subscriber_alerts_preview(n_clicks, session):
    """
    FIX (2026-08-09): user asked whether a way to review drafts before
    the real send exists. Admin-only 'Review Drafts' button, calling
    the new, genuinely read-only GET /api/admin/preview-subscriber-alerts
    endpoint -- builds the exact same real email content the send
    button would actually email out, without sending or touching any
    subscriber data. Each draft's real HTML is rendered in its own
    isolated iframe (via srcDoc) so the email's own inline styles and
    table-based layout can't conflict with the app's own CSS.
    """
    try:
        r = req.get(
            f"{BACKEND_HTTP}/api/admin/preview-subscriber-alerts",
            headers=_auth_headers(session),
            timeout=60,
        )
        if r.status_code == 401:
            return "Not signed in, or session expired. Please sign in again."
        if r.status_code == 403:
            return "Admin access only."
        if not r.ok:
            return f"Failed (error {r.status_code}): {r.text[:200]}"
        payload = r.json()
        if not payload.get("ok"):
            return f"Failed: {payload.get('error', 'unknown error')}"
        drafts = payload.get("drafts", [])
        if not drafts:
            diag = payload.get("diagnostics") or {}
            total = diag.get("total_active_campaigns", 0)
            breakdown = diag.get("tier_breakdown", {})
            if total == 0:
                detail = "There are currently zero active campaigns of any tier."
            else:
                breakdown_text = ", ".join(f"{v} {k}" for k, v in breakdown.items())
                detail = f"{total} active campaign(s) exist, but none are TIER_1/TIER_2 right now: {breakdown_text}."
            return html.Div([
                html.Div("No TIER_1/TIER_2 campaigns currently eligible for an alert.",
                         style={"fontSize": "12px", "color": WHITE, "marginBottom": "4px"}),
                html.Div(detail, style={"fontSize": "11px", "color": WHITE, "opacity": ".7"}),
            ])
        return html.Div([
            html.Div(f"{len(drafts)} draft(s) -- exactly what \"Send Subscriber Alerts\" would email out, not sent:",
                      style={"fontSize": "12px", "color": WHITE, "fontWeight": "800", "marginBottom": "10px"}),
            *[
                html.Div([
                    html.Div(f"{d['symbol']} — {d['tier']} (Layer {d['layer']})",
                              style={"fontSize": "12px", "color": WHITE, "fontWeight": "800",
                                     "marginBottom": "6px"}),
                    html.Iframe(srcDoc=d["html"], style={
                        "width": "100%", "height": "480px", "border": f"1px solid {BORDER}",
                        "borderRadius": "10px", "background": WHITE,
                    }),
                ], style={"marginBottom": "20px"})
                for d in drafts
            ],
        ])
    except Exception as exc:
        return f"Could not reach the backend: {exc}"


@app.callback(
    Output("heatmap-treemap", "figure"),
    Output("heatmap-selected-tf", "data"),
    Output("heatmap-tf-row", "children"),
    Output("heatmap-poll", "disabled"),
    Input("heatmap-tf-hourly", "n_clicks"),
    Input("heatmap-tf-daily", "n_clicks"),
    Input("heatmap-tf-weekly", "n_clicks"),
    Input("heatmap-tf-monthly", "n_clicks"),
    prevent_initial_call=True,
)
def update_heatmap_timeframe(n_hourly, n_daily, n_weekly, n_monthly):
    ctx = callback_context
    if not ctx.triggered:
        return no_update, no_update, no_update, no_update
    triggered = ctx.triggered[0]
    if not triggered.get("value"):
        return no_update, no_update, no_update, no_update
    trigger_id = triggered["prop_id"].split(".")[0]
    timeframe = trigger_id.replace("heatmap-tf-", "")
    if timeframe not in ("hourly", "daily", "weekly", "monthly"):
        return no_update, no_update, no_update, no_update

    timeframes = [("hourly", "Hourly"), ("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")]

    def _tf_button(key, label):
        active = key == timeframe
        return html.Button(
            label,
            id=f"heatmap-tf-{key}",
            n_clicks=0,
            style={
                "background": TEAL_GLOW if active else "transparent",
                "border": f"1px solid {TEAL if active else BORDER}",
                "borderRadius": "10px",
                "color": TEAL_DIM if active else "rgba(255,255,255,.7)",
                "cursor": "pointer",
                "fontSize": "13px",
                "fontWeight": "800",
                "padding": "8px 16px",
                "marginRight": "8px",
            },
        )

    figure, loading = _heatmap_ready_or_loading(timeframe)
    return figure, timeframe, [_tf_button(k, l) for k, l in timeframes], not loading


@app.callback(
    Output("heatmap-treemap", "figure", allow_duplicate=True),
    Output("heatmap-poll", "disabled", allow_duplicate=True),
    Input("heatmap-poll", "n_intervals"),
    State("heatmap-selected-tf", "data"),
    prevent_initial_call=True,
)
def finish_heatmap_load(n_intervals, timeframe):
    if not n_intervals or timeframe not in {"hourly", "daily", "weekly", "monthly"}:
        return no_update, no_update
    with _heatmap_lock:
        cached = _heatmap_figures.get(timeframe)
    if cached and time.monotonic() - cached[0] < _HEATMAP_CACHE_SECONDS:
        return cached[1], True
    return no_update, no_update



app.index_string = f"""<!DOCTYPE html>
<html><head>{{%metas%}}<title>{{%title%}}</title>{{%favicon%}}{{%css%}}
<link rel="manifest" href="/assets/manifest.json">
<meta name="theme-color" content="#0F766E">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Sigmalytic">
<link rel="apple-touch-icon" href="/assets/icon-192.png">
<style>{GLOBAL_CSS}
.prob-pill {{
    border: 1px solid rgba(148,163,184,.24);
    background: rgba(15,35,55,.70);
    color: #FFFFFF !important;
    border-radius: 999px;
    padding: 6px 9px;
    font-size: 12px;
    font-weight: 700;
}}
</style></head>
<body>{{%app_entry%}}<footer>{{%config%}}</footer>{{%scripts%}}{{%renderer%}}
<script>
window._sigmaAudioCtx = null;
function _getAudioCtx() {{
    if (!window._sigmaAudioCtx) {{
        window._sigmaAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
    }}
    return window._sigmaAudioCtx;
}}
function sigmaBeep(freq, duration, gain) {{
    try {{
        var ctx = _getAudioCtx();
        var osc = ctx.createOscillator();
        var vol = ctx.createGain();
        osc.connect(vol);
        vol.connect(ctx.destination);
        osc.frequency.value = freq;
        osc.type = 'sine';
        vol.gain.setValueAtTime(gain || 0.3, ctx.currentTime);
        vol.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duration);
        osc.start(ctx.currentTime);
        osc.stop(ctx.currentTime + duration);
    }} catch(e) {{ console.warn('Audio error:', e); }}
}}
function sigmaAlert(level) {{
    if (level === 'A') {{
        // Three rising tones — A grade signal
        sigmaBeep(523, 0.15, 0.4);
        setTimeout(function(){{ sigmaBeep(659, 0.15, 0.4); }}, 160);
        setTimeout(function(){{ sigmaBeep(784, 0.3,  0.5); }}, 320);
    }} else if (level === 'B') {{
        // Two tones — B tactical
        sigmaBeep(440, 0.15, 0.3);
        setTimeout(function(){{ sigmaBeep(554, 0.25, 0.35); }}, 180);
    }} else if (level === 'warn') {{
        // Single low tone — warning / trap door
        sigmaBeep(220, 0.4, 0.3);
    }}
}}
// Called by Dash clientside callback
window.dash_clientside = window.dash_clientside || {{}};
window.dash_clientside.sigmalytic = {{
    fireAlert: function(live_data, prev_score, alerts_on) {{
        // FIX (2026-08-04): this used to receive the WHOLE live-data
        // object here (Input("s-live","data") passes the full
        // {{price, decision: {{score, ...}}, ...}} dict, not a plain
        // number), then compared that object directly against numbers
        // like `score >= 80`. In JavaScript that always evaluates to
        // false (an object coerces to NaN), so this alert logic never
        // actually fired correctly despite looking fully built. Now
        // extracts the real numeric score from the object first.
        var score = (live_data && live_data.decision && typeof live_data.decision.score === 'number')
            ? live_data.decision.score : null;
        if (score === null || !alerts_on) {{
            return [window.dash_clientside.no_update, window.dash_clientside.no_update];
        }}
        var banner = null;
        if (score >= 80 && prev_score < 80) {{
            sigmaAlert('A');
            banner = {{level: 'A', text: 'Score Tier A — Audio Active', ts: Date.now()}};
        }} else if (score >= 55 && score < 80 && prev_score < 55) {{
            sigmaAlert('B');
            banner = {{level: 'B', text: 'Score Tier B — Audio Active', ts: Date.now()}};
        }} else if (score < 35 && prev_score >= 35) {{
            sigmaAlert('warn');
            banner = {{level: 'warn', text: 'Trap Door', ts: Date.now()}};
        }}
        return [score, banner || window.dash_clientside.no_update];
    }}
}};
if ('serviceWorker' in navigator) {{
    window.addEventListener('load', function() {{
        navigator.serviceWorker.register('/assets/sw.js').catch(function(err) {{
            console.warn('Sigmalytic: service worker registration failed', err);
        }});
    }});
}}
// FIX (2026-08-07): confirmed, precisely-diagnosed root cause of a
// long-standing (predates this entire session, confirmed present as
// early as midnight) "Inputs do not match callback definition" error.
// Traced to Dash's own source (_validate.py's
// validate_and_group_input_args): it raises this exact error whenever
// the number of values a client sends doesn't match what the server's
// callback map currently expects for that callback. Since Dash's
// callback map is fixed once at server startup, any browser tab whose
// page load predates the server's current process (e.g. left open
// across a deploy or a worker restart) can carry a stale, mismatched
// count and will keep failing this exact way on every tick until
// manually refreshed. Rather than leaving affected users stuck
// silently failing, this intercepts fetch() specifically on Dash's
// own callback endpoint, detects this exact failure, and forces a
// clean, automatic reload -- the browser then loads fresh markup
// that genuinely matches the current server, resolving it immediately
// instead of requiring the user to notice and refresh manually.
(function() {{
    var _origFetch = window.fetch;
    var _reloading = false;
    window.fetch = function() {{
        return _origFetch.apply(this, arguments).then(function(response) {{
            if (!_reloading && response && response.status === 500
                && typeof response.url === 'string'
                && response.url.indexOf('_dash-update-component') !== -1) {{
                response.clone().text().then(function(body) {{
                    if (!_reloading && body && body.indexOf('Inputs do not match callback definition') !== -1) {{
                        _reloading = true;
                        console.warn('Sigmalytic: stale session detected (server restarted since this page loaded) -- reloading automatically.');
                        window.location.reload();
                    }}
                }}).catch(function() {{}});
            }}
            return response;
        }});
    }};
}})();

// FIX (2026-08-09): user reported the hover tooltip (Ready/Grade
// cells in the Full Opportunity Radar table) "bleeds out of the
// frame" -- confirmed root cause: the tooltip uses position:absolute,
// but it's nested inside the table's horizontally-scrolling container
// (overflowX:auto), which clips any absolutely-positioned child at
// its own boundary regardless of z-index. A pure CSS fix isn't
// possible without escaping that container. Solution: on click of any
// .sig-tooltip element, show its .sig-tooltip-text content in a
// fixed, screen-centered modal appended directly to document.body --
// entirely outside the scrolling table, so it can't be clipped.
(function() {{
    var modalEl = null;
    function closeSigModal() {{
        if (modalEl) {{ modalEl.remove(); modalEl = null; }}
    }}
    document.addEventListener('click', function(e) {{
        var trigger = e.target.closest ? e.target.closest('.sig-tooltip') : null;
        if (trigger) {{
            var textEl = trigger.querySelector('.sig-tooltip-text');
            var text = textEl ? textEl.textContent : '';
            closeSigModal();
            modalEl = document.createElement('div');
            modalEl.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:0;' +
                'background:rgba(0,0,0,.6);z-index:100000;display:flex;' +
                'align-items:center;justify-content:center;padding:24px;';
            var box = document.createElement('div');
            box.style.cssText = 'background:{NAVY_MID};border:1px solid {BORDER_T};' +
                'border-radius:12px;padding:20px;max-width:420px;max-height:70vh;' +
                'overflow-y:auto;color:{WHITE};font-size:13px;font-weight:700;' +
                'line-height:1.6;white-space:pre-line;box-shadow:0 12px 40px rgba(0,0,0,.5);';
            box.textContent = text;
            box.addEventListener('click', function(e) {{ e.stopPropagation(); }});
            modalEl.appendChild(box);
            modalEl.addEventListener('click', closeSigModal);
            document.body.appendChild(modalEl);
            e.stopPropagation();
        }} else if (modalEl) {{
            closeSigModal();
        }}
    }});
    document.addEventListener('keydown', function(e) {{
        if (e.key === 'Escape') closeSigModal();
    }});
}})();
</script>
</body></html>"""

_init_live    = create_live_update("AAPL", 280.15, 750_000, 0).to_dict()

# FIX (2026-08-13): tracks which Weis-tab cache keys already have a
# background fetch in flight, so a second, redundant thread is never
# started for the same key (e.g. rapid tab clicks, or multiple poll
# ticks firing before the first fetch finishes). Deliberately a
# one-shot trigger, not shared_cache's start_background_refresh() --
# that mechanism is built for a small, fixed set of keys refreshed
# forever, which would accumulate an unbounded number of never-
# stopped threads for a dynamic, user-chosen symbol -- a real, new
# leak risk on a service with confirmed prior memory-leak history.
_weis_fetch_in_progress = set()
_weis_fetch_lock = threading.Lock()


def _trigger_weis_background_fetch(symbol, cache_key):
    with _weis_fetch_lock:
        if cache_key in _weis_fetch_in_progress:
            return
        _weis_fetch_in_progress.add(cache_key)

    # Alpaca live streaming subscription: only requested here, at the
    # point this tab's own existing cache-miss gate decides a genuine
    # fetch is actually needed for `symbol` -- not on every global
    # symbol change, per this tab's original design (only populate when
    # this tab's own trigger fires). Same reasoning and same logging
    # fix as Command Center's hook (2026-09-07): doesn't crash the
    # existing fetch if Redis is unavailable, but now logs the real
    # exception instead of a silent "except: pass" that made this
    # undiagnosable.
    try:
        from shared_cache import shared_cache
        from subscription_manager import SubscriptionManager
        redis_client = shared_cache.get_redis_client()
        if redis_client is not None:
            SubscriptionManager(redis_client).request("weis_analysis", symbol)
            print(f"[STREAM_SUBSCRIBE] weis_analysis requested for {symbol}", flush=True)
        else:
            print("[STREAM_SUBSCRIBE_FAIL] weis_analysis: shared_cache.get_redis_client() returned None", flush=True)
    except Exception as _sub_exc:
        print(f"[STREAM_SUBSCRIBE_FAIL] weis_analysis for {symbol}: {type(_sub_exc).__name__}: {_sub_exc}", flush=True)

    def _run():
        try:
            results = _fetch_weis_raw_data(symbol)
            if shared_cache:
                # FIX (2026-08-13): user reported the PnF card stuck
                # on "Data not available" indefinitely, even after
                # switching tabs and confirming no [GET_FAIL] log ever
                # appeared -- meaning the fetch wasn't even retriggering
                # at all, not just failing silently again. Root cause:
                # this cached the entire combined `results` dict as one
                # atomic unit with a full 30-minute TTL, regardless of
                # whether every individual sub-fetch inside it actually
                # succeeded. A single, transient sub-failure (e.g. one
                # request genuinely timing out under contention) got
                # "locked in" as if it were a complete, healthy result,
                # for the same 30 minutes a genuine success would get --
                # with zero further attempts and zero visible trace,
                # since the cache itself looked perfectly warm.
                all_succeeded = all(
                    isinstance(r, dict) and (r.get("ok") or r.get("status") == "OK")
                    for r in results.values()
                )
                ttl = 1800 if all_succeeded else 60
                shared_cache.get_or_fetch(cache_key, lambda: results, ttl_seconds=ttl)
        except Exception as _bg_exc:
            print(f"[WEIS_BG_FAIL] {symbol}: {type(_bg_exc).__name__}: {_bg_exc}", flush=True)
        finally:
            with _weis_fetch_lock:
                _weis_fetch_in_progress.discard(cache_key)

    threading.Thread(target=_run, daemon=True, name=f"weis-fetch-{symbol}").start()

# FIX (2026-08-05): was `fetch_real_candles("AAPL", "5m")` here -- a
# blocking, synchronous HTTP call to the backend made unconditionally
# at MODULE IMPORT TIME, on every single process start. This runs
# before the frontend has even finished loading, with no way to skip
# it if the backend isn't ready yet -- exactly the scenario right
# after a coordinated hard reset/redeploy of both services. The
# existing live-tick callback already fetches and populates real
# candles within seconds of the first page load regardless, so this
# initial value only needs to be a safe, empty placeholder, not a
# real network call that can delay or risk startup.
_init_candles = []

ALL_TABS = [
    ("home",        "Welcome"),
    ("command",     "Command Center"),
    ("weis_radar",  "Sigma Radar"),
    ("status",      "Live Opportunity Center"),
    ("weis",        "Sigma Analysis"),
    # MOVED (2026-11-06, at explicit request): Imbalance Alerts is admin-only
    # while it is being tested, so it lives inside the Admin tab now (see the
    # tab=="admin" branch of render_main) instead of its own nav button.
    ("futures",    "Futures Market Data"),
    ("es_terminal", "ES/SPX/VX Terminal"),
    ("heatmap",     "Heat Map"),
    ("fin_radar",   "Financial Radar"),
    ("ai_radar",    "AI Radar"),
    ("macro_radar", "Macro Radar"),
    # ARCHIVED (later session, at explicit request): Radar Screen,
    # Intelligence Change Detector, and Scoreboard were removed from
    # navigation to simplify the app's active scope. None of their
    # code was deleted -- each was extracted, unmodified beyond its own
    # self-contained header, into radar_tab.py, divergence_tab.py, and
    # scoreboard_tab.py respectively. Each file's own docstring gives
    # the exact steps to restore it: re-add its ALL_TABS entry here,
    # its elif branch in render_main()'s tab routing, and its Input in
    # set_tab() -- nothing to rebuild from scratch.
    ("broker_bi",   "Broker Behavioral Intelligence"),
    ("behavior",    "Behavioral Intelligence"),
    ("import",      "Import History"),
    ("journal",     "Journal"),
    ("portfolio",   "Portfolio"),
    ("preferences", "Preferences"),
    ("horizonx",    "HorizonX"),
    ("reports",     "Reports"),
    ("briefing",    "☀️ Morning Report"),
    ("billing",     "Billing"),
    ("guide",       "User Guide"),
    ("admin",       "Admin"),
]

app.layout = html.Div([
    dcc.Location(id="url", refresh=True),
    html.Div(id="auth-overlay", children=build_login_page(),
             style={"position":"fixed","top":0,"left":0,"right":0,"bottom":0,
                    "zIndex":9999,"background":"#0a1628","overflowY":"auto"}),
    dcc.Store(id="s-live",      data=_init_live),
    dcc.Store(id="s-session",    data=None, storage_type="session"),
    # AI Sigmalytic Assistant's attached file. App level so it survives switching tabs; memory only (files are too
    # large for browser session storage), so a page reload clears it.
    dcc.Store(id="assistant-attachment", data=None, storage_type="memory"),
    dcc.Store(id="s-recovery-token", data=None),
    dcc.Store(id="s-page",       data="login"), 
    dcc.Store(id="s-candles",   data=_init_candles),
    dcc.Store(id="s-seq",       data=0),
    dcc.Store(id="s-live-mode", data=True),
    dcc.Store(id="s-symbol",    data="AAPL"),
    dcc.Store(id="s-tf",        data="5m"),
    dcc.Store(id="s-chart-hours", data="all"),
    dcc.Store(id="s-tab",       data="home"),
    dcc.Store(id="s-alert-score",    data=0),
    dcc.Store(id="s-alert-banner",   data=None),
    html.Div(id="alert-banner", style={"display": "none"}),
    dcc.Store(id="s-alerts-on",      data=True),
    dcc.Store(id="s-current-plan-id",data=None),
    dcc.Store(id="s-plan-score",     data=0),
    dcc.Store(id="s-plan-regime",    data="neutral"),
    dcc.Store(id="tp-direction",     data="long"),
    html.Div(id="audio-trigger", style={"display":"none"}),
    html.Div(id="radio-audio-sink", style={"display":"none"}),
    # FIX (2026-08-04): shortened aggressively (20s->2s, 30s->2s) per
    # request, given user confirmed they're currently the only
    # subscriber. Each of i-alpaca and i-market-wire makes 2 Alpaca API
    # calls per tick, so at 2s this is ~120 calls/min total from a
    # single browser tab -- comfortable headroom under Alpaca's typical
    # ~200 calls/min limit for one user, but this should be revisited
    # (likely lengthened, or made per-user-aware) once there are
    # multiple concurrent subscribers, since it multiplies linearly
    # with active sessions.
    # URGENT (2026-08-06): reduced from 2000ms back toward a safer
    # interval as an immediate, protective measure given a confirmed,
    # recurring (roughly hourly) production OOM crash on this service.
    # The 2s interval was a 10x increase from the original 20s, with
    # several new backend calls added to every tick since -- a real,
    # plausible driver of accumulating memory pressure over time even
    # without a classic, single-object leak. Root cause not yet fully,
    # definitively confirmed -- this is a direct, conservative lever to
    # reduce load while investigation continues, not a claim that this
    # alone fully explains the crash.
    dcc.Interval(id="i-alpaca", interval=10_000, n_intervals=0),
    dcc.Interval(id="i-clock",  interval=5_000, n_intervals=0),
    dcc.Interval(id="i-market-wire", interval=15_000, n_intervals=0),
    dcc.Store(id="s-market-wire", data=None),
    # ADDED (2026-09-14): fast, dedicated quote polling (bid/ask/sizes/
    # last/volume) -- per explicit request for TradeStation-like live
    # quote display. Deliberately SEPARATE from i-alpaca/s-live: that
    # 10s interval drives a full page rebuild (render_main), so tying
    # a 1s interval to the same path would multiply the existing
    # full-rebuild performance problem by 10x, not fix it. This new
    # interval feeds ONLY the small quote box below via its own
    # targeted callback -- confirmed this is a real, live data source
    # already, not new polling against Alpaca: it reads the SAME
    # already-live Redis data that tools/render_alpaca_stream_worker.py
    # (a separate, already-running service) writes on every real quote/
    # trade event -- this interval only controls how often the BROWSER
    # checks that already-fresh data, not how often new data arrives.
    dcc.Interval(id="i-quote-fast", interval=1_000, n_intervals=0),
    dcc.Store(id="s-quote-box", data=None),
    dcc.Store(id="s-reports-refresh", data=None),
    dcc.Store(id="s-weis-radar-refresh", data=None),
    # ADDED (2026-08-20): "Market Radio" -- continuous, ambient spoken
    # narration of live market context and radar alerts, via the
    # browser's own built-in text-to-speech (no third-party service,
    # no per-subscriber cost). Deliberately opt-in and disabled by
    # default (i-radio starts disabled) given this service's own
    # documented, recurring OOM history just above -- this must never
    # add background load for subscribers who haven't turned it on.
    # 30s cadence (not the more aggressive 5s/10s intervals elsewhere)
    # since narration doesn't need sub-minute freshness for a genuine
    # "radio" feel, and /api/radar/scores already has its own 90s
    # server-side cache regardless.
    dcc.Interval(id="i-radio", interval=30_000, n_intervals=0, disabled=True),
    dcc.Store(id="s-radio-script", data=[]),
    dcc.Store(id="s-radio-enabled", data=False),
    # ADDED (2026-08-21): Morning Report support components. Playback
    # request/sink are deliberately separate from s-radio-script /
    # radio-audio-sink above -- morning report playback must work
    # regardless of whether the ambient radio toggle is on, so it
    # can't share that pipeline's enabled-state gate.
    dcc.Store(id="s-morning-report-play-request", data=None),
    html.Div(id="morning-report-audio-sink", style={"display":"none"}),
    html.Div(id="cc-live-price-sink", style={"display":"none"}),
    # FIX (2026-08-13): the Weis Analysis tab's 4 real backend fetches
    # were blocking the single gunicorn worker for their entire
    # duration, taking the whole app down for every user at once --
    # confirmed directly, not assumed. Rather than increase worker
    # count (real risk given this service's own confirmed prior OOM
    # history, documented just above) or add new infrastructure
    # (Dash's official background=True needs a Celery/Redis manager
    # not currently set up), this reuses the already-proven,
    # already-thread-safe shared_cache as the handoff between a
    # background thread (which does the real, slow fetch without
    # blocking the request/response cycle) and a short poll that
    # picks up the result once ready.
    dcc.Store(id="s-weis-status", data=None),
    dcc.Interval(id="i-weis-poll", interval=2000, n_intervals=0, disabled=True),

    html.Div([html.Div([
        html.Div(id="market-wire", style={"marginBottom": "10px"}),
        html.Header([
            # ── Compact single-row header ──────────────────────────────────
            html.Div([
                LOGO,
                html.Div([
                    html.H1("Decision Command Center",
                            style={"fontSize":"22px","fontWeight":"900","color":WHITE,
                                   "letterSpacing":"-.02em","margin":"0"}),
                    html.Div([
                        html.Span(id="b-connected"),
                        html.Span(id="b-feed"),
                        html.Span(id="b-tick"),
                    ], style={"display":"flex","gap":"6px","marginTop":"4px"}),
                ], style={"textAlign":"center"}),
                html.Div([
                    html.Div(id="sim-label", style={"display":"none"}),
                    html.Button("🔊 Market Radio", id="btn-radio-toggle", n_clicks=0,
                        style={"background":"rgba(239,68,68,.1)","border":"1px solid rgba(239,68,68,.3)",
                               "borderRadius":"10px","color":"#f87171","cursor":"pointer",
                               "fontSize":"11px","fontWeight":"700","padding":"6px 12px",
                               "fontFamily":"DM Sans, sans-serif"}),
                    # ADDED (2026-08-21): Morning Report -- a real macro/news
                    # briefing (distinct from the ambient radio's own
                    # structural narration), pasted in by an admin each
                    # morning since no automated news-fetching exists in
                    # this codebase. Playback is independent of whether the
                    # ambient radio toggle above is on -- these are two
                    # separate features, not one gating the other.
                    html.Button("☀️ Morning Report", id="btn-morning-report-play", n_clicks=0,
                        style={"background":"rgba(251,191,36,.1)","border":"1px solid rgba(251,191,36,.3)",
                               "borderRadius":"10px","color":"#fbbf24","cursor":"pointer",
                               "fontSize":"11px","fontWeight":"700","padding":"6px 12px",
                               "fontFamily":"DM Sans, sans-serif"}),
                    html.Button("Log Out", id="btn-logout", n_clicks=0,
                        style={"background":"rgba(239,68,68,.1)","border":"1px solid rgba(239,68,68,.3)",
                               "borderRadius":"10px","color":"#f87171","cursor":"pointer",
                               "fontSize":"11px","fontWeight":"700","padding":"6px 12px",
                               "fontFamily":"DM Sans, sans-serif"}),
                ], style={"display":"flex","alignItems":"center","gap":"8px"}),
            ], style={"display":"flex","justifyContent":"space-between","alignItems":"center",
                       "width":"100%","marginBottom":"8px"}),

            # ADDED (2026-08-21): Morning Report admin paste-in panel.
            # Hidden by default (display:none) -- the base layout here
            # is global/session-independent (built once, not per-request
            # like build_reports_tab(session)), so admin-only visibility
            # can't be decided at layout-build time the way it is
            # elsewhere in this app. Shown/hidden instead via a small,
            # dedicated callback keyed off s-session, right below.
            html.Div(id="morning-report-admin-panel", style={"display":"none","width":"100%","marginBottom":"8px"}, children=[
                dcc.Textarea(id="morning-report-text", placeholder="Paste today's morning report text here...",
                    style={"width":"100%","minHeight":"100px","background":"rgba(0,0,0,.3)",
                           "border":f"1px solid {BORDER}","borderRadius":"8px","padding":"10px",
                           "color":WHITE,"fontSize":"12px","fontFamily":"DM Sans, sans-serif"}),
                html.Button("Save Morning Report", id="btn-save-morning-report", n_clicks=0,
                    style={"background":"rgba(251,191,36,.1)","border":"1px solid rgba(251,191,36,.3)",
                           "borderRadius":"8px","color":"#fbbf24","cursor":"pointer","marginTop":"6px",
                           "fontSize":"11px","fontWeight":"700","padding":"8px 14px",
                           "fontFamily":"DM Sans, sans-serif"}),
                html.Div(id="morning-report-save-message", style={"fontSize":"11px","color":TEAL_DIM,"marginTop":"6px"}),
            ]),

            # ── Controls row ───────────────────────────────────────────────
            html.Div([
                dcc.Input(id="ticker-input", value="AAPL", debounce=False,
                          style={"background":NAVY_MID,"color":WHITE,"border":f"1px solid {BORDER}",
                                 "borderRadius":"12px","padding":"10px 14px","width":"110px",
                                 "fontSize":"14px","fontWeight":"700"}),
                html.Button("Load Symbol", id="btn-load", n_clicks=0,
                            style={"background":TEAL_GLOW,"border":f"1px solid {BORDER_T}","color":TEAL_DIM,
                                   "borderRadius":"12px","padding":"10px 18px","fontSize":"13px","fontWeight":"800"}),
                html.Div(id="price-ctrl"),
                html.Div([
                    html.Button("1m",  id="tf-1m",  n_clicks=0, style=_tf_btn_style("1m",  "5m")),
                    html.Button("5m",  id="tf-5m",  n_clicks=0, style=_tf_btn_style("5m",  "5m")),
                    html.Button("15m", id="tf-15m", n_clicks=0, style=_tf_btn_style("15m", "5m")),
                    html.Button("1H",  id="tf-1H",  n_clicks=0, style=_tf_btn_style("1H",  "5m")),
                    html.Button("2H",  id="tf-2H",  n_clicks=0, style=_tf_btn_style("2H",  "5m")),
                    html.Button("4H",  id="tf-4H",  n_clicks=0, style=_tf_btn_style("4H",  "5m")),
                    html.Button("1D",  id="tf-1D",  n_clicks=0, style=_tf_btn_style("1D",  "5m")),
                    html.Button("1W",  id="tf-1W",  n_clicks=0, style=_tf_btn_style("1W",  "5m")),
                ], style={"display":"flex","gap":"2px","padding":"4px","background":NAVY_MID,
                           "border":f"1px solid {BORDER}","borderRadius":"12px"}),
                # ADDED (later session): historical lookback control --
                # fetch_real_candles() already accepted a `limit` param,
                # but nothing in this UI ever exposed it; every timeframe
                # change/symbol load silently used its 200-bar default.
                # Read by select_tf and load_symbol below.
                html.Div([
                    html.Span("Lookback", style={"fontSize":"11px","color":WHITE,
                               "textTransform":"uppercase","letterSpacing":".04em","marginRight":"6px"}),
                    dcc.Input(id="cc-lookback", type="number", value=252, min=10, max=2000, step=1,
                              style={"background":NAVY_MID,"color":WHITE,"border":f"1px solid {BORDER}",
                                     "borderRadius":"8px","padding":"8px 10px","width":"64px",
                                     "fontSize":"13px","fontWeight":"700"}),
                ], style={"display":"flex","alignItems":"center"}),
                html.Details([
                    html.Summary("Customize Bar", style={"cursor":"pointer","fontWeight":"700"}),
                    html.Div([
                        dcc.Input(id="cc-custom-amount", type="number", value=7, min=1, max=59, step=1,
                                  style={"width":"58px","padding":"5px","background":NAVY_MID,"color":WHITE}),
                        dcc.Dropdown(id="cc-custom-unit", clearable=False, value="current",
                                     options=[{"label":"Current interval","value":"current"},
                                              {"label":"Minutes","value":"m"},
                                              {"label":"Hours","value":"H"},
                                              {"label":"Monthly","value":"M"}],
                                     style={"width":"110px","color":"#111"}),
                        dcc.Dropdown(id="cc-session-hours", clearable=False, value="all",
                                     options=[{"label":"All SIP hours","value":"all"},
                                              {"label":"Premarket 4:00–9:30 a.m. ET","value":"premarket"},
                                              {"label":"Regular 9:30 a.m.–4:00 p.m. ET","value":"regular"},
                                              {"label":"Extended 4:00 a.m.–8:00 p.m. ET","value":"extended"}],
                                     style={"width":"240px","color":"#111"}),
                        html.Button("Apply", id="cc-apply-chart-view", n_clicks=0,
                                    style={"cursor":"pointer","padding":"6px 12px"}),
                    ], style={"display":"flex","gap":"6px","alignItems":"center","marginTop":"6px"}),
                    html.Div(id="cc-chart-view-status", style={"fontSize":"11px","color":WHITE}),
                    html.Div("Custom time bars use real SIP trades aggregated by Alpaca. Session choices recalculate intraday OHLC and volume. Activity bars need a historical trade stream.",
                             style={"fontSize":"10px","color":WHITE,"maxWidth":"530px"}),
                ], style={"color":WHITE,"background":NAVY_MID,"border":f"1px solid {BORDER}",
                          "borderRadius":"9px","padding":"6px 9px"}),
            ], style={"display":"flex","flexWrap":"wrap","alignItems":"center",
                       "justifyContent":"center","gap":"10px"}),
        ], style={"display":"flex","flexDirection":"column","alignItems":"center",
                   "gap":"8px","paddingBottom":"0"}),

        html.Nav([
            html.Button(label, id=f"tab-{key}", n_clicks=0,
                        style={"background":"transparent","color":WHITE,"border":"none","borderRadius":"10px",
                               "padding":"10px 20px","fontSize":"13px","fontWeight":"700","whiteSpace":"nowrap"})
            for key, label in ALL_TABS
        ], style={"display":"flex","gap":"4px","padding":"4px","borderRadius":"14px",
                   "background":NAVY_MID,"border":f"1px solid {BORDER}",
                   # FIX (2026-07-25): was justifyContent:"center". With 17 tabs
                   # (~2200px of button width) exceeding any real viewport, centering
                   # pushed the FIRST tabs (Home, Command Center) off-screen to the
                   # left by default -- the browser centers the whole overflowing row,
                   # not just what fits. flex-start makes the tab bar begin at Home/
                   # Command Center as expected, with horizontal scroll available to
                   # reach later tabs -- the standard pattern for overflowing tab bars.
                   "justifyContent":"flex-start","overflowX":"auto"}),

        html.Main(id="main-content"),

        # Keep callback Inputs mounted on every tab. A button created inside
        # main-content disappears on navigation and Dash rejects its callback.
        html.Div([
            html.Div([
                html.Strong("Start with the User Guide", style={"color": WHITE, "fontSize": "16px"}),
                html.Div("The User Guide walks through every feature and shows you how to get the most "
                         "out of the app.",
                         style={"color": WHITE, "fontSize": "13px", "lineHeight": "1.5", "marginTop": "5px"}),
            ]),
            _btn("Open User Guide", "home-open-guide", extra={"whiteSpace": "nowrap"}),
        ], id="welcome-guide-action", style={"display": "none", "flexWrap": "wrap",
                                       "alignItems": "center", "justifyContent": "space-between",
                                       "gap": "14px", "marginTop": "16px", "padding": "18px",
                                       "border": f"1px solid {BORDER_T}",
                                       "borderRadius": "12px", "background": TEAL_GLOW}),

        # Keep the foreword mounted while live prices refresh the Welcome
        # content, so its disclosure stays open until the reader closes it.
        html.Div([build_welcome_foreword(), build_welcome_copyright()],
                 id="welcome-after-main", style={"display":"none"}),

        # ── Trade plan + Behavioral Analysis — clean 2-column row, exactly
        # matching row4's Time Engine + Visual/Audio Alerts structure above
        # (both flex:1, same alignItems:stretch), per explicit request for
        # matching proportions. Active Trade Panel moved to its own separate
        # row below -- with 3 siblings sharing this row, no combination of
        # flex ratios could give Plan Trade and Behavioral Analysis a true,
        # exact 50/50 split while Active Trade Panel (typically empty) still
        # took up real space; splitting it out entirely is the only way to
        # match row4's proportions precisely rather than approximately.
        html.Div([
            # Trade plan card — header updates, inputs are static
            html.Div([
                html.Div(id="trade-plan-panel", style={"marginBottom":"16px"}),
                html.Div([
                    slabel("Direction"),
                    html.Div([
                        html.Button("Long",    id="dir-long",    n_clicks=0,
                            style={"flex":"1","padding":"9px 0","fontSize":"13px","fontWeight":"800",
                                   "cursor":"pointer","fontFamily":"inherit","borderRadius":"8px 0 0 8px",
                                   "border":f"1px solid {BORDER_T}","background":TEAL_GLOW,"color":TEAL_DIM}),
                        html.Button("Short",   id="dir-short",   n_clicks=0,
                            style={"flex":"1","padding":"9px 0","fontSize":"13px","fontWeight":"700",
                                   "cursor":"pointer","fontFamily":"inherit","borderRadius":"0",
                                   "border":f"1px solid {BORDER}","borderLeft":"none","borderRight":"none",
                                   "background":"transparent","color":WHITE}),
                        html.Button("Neutral", id="dir-neutral", n_clicks=0,
                            style={"flex":"1","padding":"9px 0","fontSize":"13px","fontWeight":"700",
                                   "cursor":"pointer","fontFamily":"inherit","borderRadius":"0 8px 8px 0",
                                   "border":f"1px solid {BORDER}","background":"transparent","color":WHITE}),
                    ], style={"display":"flex","width":"100%"}),
                ], style={"marginBottom":"12px"}),
                html.Div([
                    html.Div([slabel("Entry Price"),
                              dcc.Input(id="tp-entry", value="0.00", debounce=True, style=_input_style())],
                             style={"flex":"1"}),
                    html.Div([slabel("Stop"),
                              dcc.Input(id="tp-stop",  value="0.00", debounce=True, style=_input_style())],
                             style={"flex":"1"}),
                ], style={"display":"flex","gap":"12px","marginBottom":"12px"}),
                html.Div([
                    html.Div([slabel("Target"),
                              dcc.Input(id="tp-target", value="0.00", debounce=True, style=_input_style())],
                             style={"flex":"1"}),
                    html.Div([slabel("Size"),
                              dcc.Input(id="tp-size",   value="100",  debounce=True, style=_input_style())],
                             style={"flex":"1"}),
                ], style={"display":"flex","gap":"12px","marginBottom":"12px"}),
                html.Div([
                    slabel("Setup Notes"),
                    dcc.Textarea(id="tp-notes", value="", placeholder="Why this setup?",
                        style={**_input_style(),"height":"60px","resize":"vertical","lineHeight":"1.5"}),
                ], style={"marginBottom":"16px"}),
                html.Div([
                    _btn("Save Plan",   "btn-save-plan"),
                    _btn("Enter Trade", "btn-enter-trade",
                         color=WHITE, bg=WHITE, border=BORDER, extra={"color":NAVY}),
                ], style={"display":"flex","gap":"10px"}),
                dcc.Loading(
                    html.Div(id="tp-status", style={"marginTop":"10px","fontSize":"12px","color":TEAL_DIM}),
                    type="dot", color=TEAL,
                ),
            ], style={"flex":"1","minWidth":"0","height":"640px","overflowY":"auto",
                       "background":NAVY_CARD,"border":f"1px solid {BORDER}",
                       "borderRadius":"20px","padding":"20px","boxShadow":"0 8px 32px rgba(0,0,0,.32)"}),

            # Behavioral Analysis panel -- updates on the same live-tick
            # cycle as the rest of Command Center, independent of the
            # main tab-switching callback.
            html.Div(id="behavioral-analysis-panel", style={"flex":"1","minWidth":"0","height":"640px"}),
        ], id="trade-panels-row",
           style={"display":"none","gap":"16px","alignItems":"stretch"}),

        # Active trade panel -- separate, full-width row below, only
        # meaningfully visible when there's an actual open trade
        html.Div(id="active-trade-panel", style={"marginTop":"16px"}),

    ], style={"maxWidth":"1440px","margin":"0 auto","display":"flex","flexDirection":"column","gap":"16px"})],
    style={"minHeight":"100vh","background":NAVY,"padding":"24px"}),
], style={"margin":"0","background":NAVY})

# ── Callbacks ──────────────────────────────────────────────────────────────────

@app.callback(
    Output("s-chart-hours", "data"),
    Output("s-tf", "data", allow_duplicate=True),
    Output("s-candles", "data", allow_duplicate=True),
    Output("s-seq", "data", allow_duplicate=True),
    Output("cc-chart-view-status", "children"),
    Input("cc-apply-chart-view", "n_clicks"),
    State("cc-custom-amount", "value"), State("cc-custom-unit", "value"),
    State("cc-session-hours", "value"), State("s-tf", "data"),
    State("s-symbol", "data"), State("cc-lookback", "value"),
    prevent_initial_call=True,
)
def apply_custom_chart_view(_clicks, amount, unit, hours, current_tf, symbol, lookback):
    tf = current_tf or "5m"
    if unit != "current":
        try:
            count = 1 if unit == "M" else int(amount)
            if unit != "M" and float(amount) != count:
                raise ValueError
        except (TypeError, ValueError):
            return no_update, no_update, no_update, no_update, "Enter a whole number of minutes or hours."
        maximum = 59 if unit == "m" else 23 if unit == "H" else 1
        if count < 1 or count > maximum:
            return no_update, no_update, no_update, no_update, f"Choose 1–{maximum} for that interval."
        tf = "1M" if unit == "M" else f"{count}{unit}"
    if tf in ("1D", "1W", "1M") and hours != "all":
        return no_update, no_update, no_update, no_update, "Session hours apply to intraday candles. Select All SIP hours for daily, weekly or monthly."
    hours = hours if hours in ("all", "premarket", "regular", "extended") else "all"
    bars = fetch_real_candles(symbol or "AAPL", tf, limit=lookback or 252, chart_hours=hours)
    if not bars:
        return no_update, no_update, no_update, no_update, "No bars returned. Choose fewer Lookback bars or another session."
    return hours, tf, bars, 0, f"Showing {len(bars):,} {tf} bars · {hours} session."

@app.callback(
    Output("s-tf","data"), Output("s-candles","data",allow_duplicate=True),
    Output("s-seq","data",allow_duplicate=True),
    Output("tf-1m","style"), Output("tf-5m","style"), Output("tf-15m","style"),
    Output("tf-1H","style"), Output("tf-2H","style"), Output("tf-4H","style"),
    Output("tf-1D","style"), Output("tf-1W","style"),
    Input("tf-1m","n_clicks"), Input("tf-5m","n_clicks"), Input("tf-15m","n_clicks"),
    Input("tf-1H","n_clicks"), Input("tf-2H","n_clicks"), Input("tf-4H","n_clicks"),
    Input("tf-1D","n_clicks"), Input("tf-1W","n_clicks"),
    State("s-live","data"), State("s-session","data"),
    State("cc-lookback","value"), State("s-chart-hours","data"), prevent_initial_call=True,
)
def select_tf(_1m,_5m,_15m,_1H,_2H,_4H,_1D,_1W, live, session, lookback, chart_hours="all"):
    ctx = callback_context
    if not ctx.triggered:
        return (no_update,)*11
    btn_id = ctx.triggered[0]["prop_id"].split(".")[0]
    new_tf = btn_id.replace("tf-","")
    symbol = live.get("symbol", "AAPL") if live else "AAPL"
    price  = live.get("price", 0) if live else 0
    fresh  = fetch_real_candles(symbol, new_tf, limit=lookback or 200,
                                chart_hours=chart_hours if new_tf not in ("1D", "1W") else "all")
    if not fresh:
        return (no_update,) * 11
    # Track event
    if live:
        _track("timeframe_changed", live.get("symbol",""), price=price, timeframe=new_tf,
               regime=_regime_from_live(live),
               decision_score=live.get("decision",{}).get("score"),
               decision_status=live.get("decision",{}).get("status"), session=session)
    s0=_tf_btn_style("1m",new_tf); s1=_tf_btn_style("5m",new_tf); s2=_tf_btn_style("15m",new_tf)
    s3=_tf_btn_style("1H",new_tf); s4=_tf_btn_style("2H",new_tf); s5=_tf_btn_style("4H",new_tf)
    s6=_tf_btn_style("1D",new_tf); s7=_tf_btn_style("1W",new_tf)
    return new_tf, fresh, 0, s0, s1, s2, s3, s4, s5, s6, s7

# Live-only mode — no toggle callback needed

def _request_command_center_stream(clean: str):
    # ADDED (2026-09-15): extracted from load_symbol() into a shared
    # helper, per a confirmed, real root cause -- load_symbol() only
    # fires when the user actively clicks "Load" (Input("btn-load",
    # "n_clicks"), prevent_initial_call=True). Simply loading or
    # refreshing the page with a symbol already set NEVER called this,
    # meaning the stream worker's desired-symbols set stayed genuinely
    # empty (confirmed directly in its own logs: "desired_symbols=
    # set()", repeating indefinitely) for any session that didn't
    # involve an explicit re-entry of the ticker. Now also called from
    # on_tick(), which runs on every regular price tick regardless of
    # how the page was loaded -- reconciling this every ~10s is safe
    # and cheap (SubscriptionManager.request() is just one Redis
    # hset(), idempotent for an unchanged symbol).
    try:
        from shared_cache import shared_cache
        from subscription_manager import SubscriptionManager
        redis_client = shared_cache.get_redis_client()
        if redis_client is not None:
            SubscriptionManager(redis_client).request("command_center", clean)
            print(f"[STREAM_SUBSCRIBE] command_center requested for {clean}", flush=True)
        else:
            print("[STREAM_SUBSCRIBE_FAIL] command_center: shared_cache.get_redis_client() returned None", flush=True)
    except Exception as _sub_exc:
        print(f"[STREAM_SUBSCRIBE_FAIL] command_center for {clean}: {type(_sub_exc).__name__}: {_sub_exc}", flush=True)

@app.callback(
    Output("s-symbol","data"),
    Output("ticker-input","value"),
    Output("s-candles","data", allow_duplicate=True),
    Output("s-live","data", allow_duplicate=True),
    Input("btn-load","n_clicks"),
    State("ticker-input","value"),
    State("s-live","data"),
    State("s-tf","data"),
    State("s-session","data"),
    State("cc-lookback","value"),
    State("s-chart-hours","data"),
    prevent_initial_call=True,
)
def load_symbol(_, ticker, live, tf, session, lookback, chart_hours="all"):
    clean = sanitize_symbol(ticker or "")
    if not clean:
        return no_update, no_update, no_update, no_update

    # Alpaca live streaming subscription: declares that Command Center
    # now wants `clean` streamed. Doesn't touch Alpaca directly -- just
    # writes the request into Redis; the separate, dedicated
    # tools/render_alpaca_stream_worker.py service (running as its own
    # Render worker, not part of this frontend process) reads this and
    # reconciles its real subscriptions. Confirmed via
    # SubscriptionManager's own tests: this naturally handles both
    # unsubscribing the previous Command Center symbol and correctly
    # keeping a symbol subscribed if Weis Analysis independently still
    # wants it too. Doesn't crash symbol loading if Redis is
    # unavailable -- streaming is an enhancement layered on top of the
    # existing REST-poll on_tick path, never a hard dependency for
    # Command Center to keep working -- but DOES log the real
    # exception now (2026-09-07): the original silent "except: pass"
    # made this completely undiagnosable when nothing downstream ever
    # showed a subscribed symbol, with no way to tell whether Redis was
    # unreachable, the import failed, or something else entirely.
    _request_command_center_stream(clean)

    price = live["price"] if live else 0
    _track("symbol_loaded", clean, price=price,
           decision_score=live.get("decision",{}).get("score") if live else None, session=session)

    fresh = fetch_real_candles(clean, tf or "5m", limit=lookback or 200,
                               chart_hours=chart_hours or "all")

    # FIX (2026-08-13): previously never touched s-live at all --
    # switching symbols left the PRIOR symbol's price/decision
    # visible under the new symbol's label until whichever tick
    # happened to fire next (up to 10s later), confirmed directly:
    # user switched to GE and saw AAPL's own price shown under it.
    # Immediately fetches the new symbol's real, current price so
    # this is correct the instant the symbol actually changes.
    new_live = no_update
    try:
        r = req.get(f"{BACKEND_HTTP}/api/stock/{clean}", timeout=10)
        r.raise_for_status()
        d = r.json()
        new_price = float(d["price"])
        new_volume = int(d.get("volume", 0) or 0)
        new_live = create_live_update(clean, new_price, new_volume, 0, candles=fresh).to_dict()
        new_live["symbol"] = clean
        new_live["timestamp"] = d.get("timestamp") or datetime.now(timezone.utc).isoformat()
        new_live["verified"] = True
    except Exception as _load_exc:
        print(f"[SYMBOL_LOAD_FAIL] load_symbol {clean}: {type(_load_exc).__name__}: {_load_exc}", flush=True)

    return clean, clean, fresh, new_live

# The navigation buttons stay mounted on every page. The Welcome guide button
# has its own callback and also stays mounted, hidden outside the Welcome tab.
app.clientside_callback(
    """function() {
        const id = dash_clientside.callback_context.triggered_id;
        const buttons = [
            'tab-home', 'tab-command', 'tab-heatmap', 'tab-weis_radar',
            'tab-weis', 'tab-behavior', 'tab-import', 'tab-portfolio',
            'tab-journal', 'tab-billing', 'tab-preferences', 'tab-admin',
            'tab-status', 'tab-reports', 'tab-guide', 'tab-briefing', 'tab-broker_bi',
            'tab-futures', 'tab-es_terminal', 'tab-horizonx', 'tab-macro_radar', 'tab-ai_radar', 'tab-fin_radar'
        ];
        const index = buttons.indexOf(id);
        if (index < 0 || !arguments[index]) return dash_clientside.no_update;
        return id.substring(4);
    }""",
    Output("s-tab","data"),
    Input("tab-home","n_clicks"),         Input("tab-command","n_clicks"),      Input("tab-heatmap","n_clicks"),
    Input("tab-weis_radar","n_clicks"),
    Input("tab-weis","n_clicks"),
    Input("tab-behavior","n_clicks"),
    Input("tab-import","n_clicks"),
    Input("tab-portfolio","n_clicks"),    Input("tab-journal","n_clicks"),
    Input("tab-billing","n_clicks"),      Input("tab-preferences","n_clicks"),
    Input("tab-admin","n_clicks"),
    Input("tab-status","n_clicks"),
    Input("tab-reports","n_clicks"),
    Input("tab-guide","n_clicks"),
    Input("tab-briefing","n_clicks"),
    Input("tab-broker_bi","n_clicks"),
    Input("tab-futures","n_clicks"),
    Input("tab-es_terminal","n_clicks"),
    Input("tab-horizonx","n_clicks"),
    Input("tab-macro_radar","n_clicks"),
    Input("tab-ai_radar","n_clicks"),
    Input("tab-fin_radar","n_clicks"),
    prevent_initial_call=True,
)


@app.callback(
    Output("s-tab", "data", allow_duplicate=True),
    Input("home-open-guide", "n_clicks"),
    prevent_initial_call=True,
)
def open_guide_from_welcome(n_clicks):
    return "guide" if n_clicks else no_update


# SIGMALYTIC_STEP100R_L3_ACTIVE_TAB_STYLE_SYNC
@app.callback(
    [Output(f"tab-{key}", "style") for key, _label in ALL_TABS],
    Input("s-tab", "data"),
    Input("s-session", "data"),
)
def sync_active_tab_styles(active_tab, session=None):
    active_tab = active_tab or "home"

    base = {
        "borderRadius": "999px",
        "padding": "8px 13px",
        "fontSize": "12px",
        "fontWeight": "800",
        "cursor": "pointer",
        "fontFamily": "DM Sans, sans-serif",
        "transition": "background .12s ease, border-color .12s ease, color .12s ease",
        "whiteSpace": "nowrap",
    }

    active_style = dict(base)
    active_style.update({
        "background": "rgba(20,184,166,.22)",
        "border": f"1px solid {BORDER_T}",
        "color": TEAL_DIM,
        "boxShadow": "0 0 0 1px rgba(20,184,166,.10)",
    })

    inactive_style = dict(base)
    inactive_style.update({
        "background": "rgba(15,23,42,.62)",
        "border": f"1px solid {BORDER}",
        "color": WHITE,
        "boxShadow": "none",
    })

    out = []
    for key, _label in ALL_TABS:
        st = active_style if key == active_tab else inactive_style
        if key == "admin" and not is_admin(session):
            st = {**st, "display": "none"}   # the Admin button is not shown to guests or subscribers
        out.append(st)
    return out


@app.callback(Output("welcome-after-main", "style"),
              Output("welcome-guide-action", "style"), Input("s-tab", "data"))
def show_welcome_after_main(tab):
    if tab == "home":
        return {"display": "block"}, {"display": "flex"}
    return {"display": "none"}, {"display": "none"}

@app.callback(
    Output("s-live","data"),
    Output("s-seq","data",allow_duplicate=True),
    Output("s-candles","data",allow_duplicate=True),
    Input("i-alpaca","n_intervals"),
    State("s-live","data"), State("s-seq","data"), State("s-candles","data"),
    State("s-live-mode","data"), State("s-symbol","data"), State("s-tf","data"),
    State("cc-lookback","value"),
    State("s-chart-hours","data"),
    prevent_initial_call=True,
)
def on_tick(_, current, seq, candles, live_mode, symbol, tf, lookback=None, chart_hours="all"):
    """
    Live price refresh + real candle bucket behavior.

    Important:
    - Does NOT create a new candle on every tick.
    - Updates only the active candle's high/low/close while the selected timeframe is still open.
    - Appends a new candle only when the selected timeframe rolls over.
    """
    # DIAGNOSTIC (2026-08-06): confirmed real, recurring (~hourly) OOM
    # crashes on this service; root cause not yet definitively proven
    # from static code reading alone. Logs actual process RSS so the
    # next crash's logs show the real memory trajectory over time --
    # the same approach that directly revealed the actual backend OOM
    # cause earlier tonight, rather than continuing to infer from code
    # alone.
    # FIX: lowered from every 30 ticks (~5 min) to every 5 ticks
    # (~50s) -- confirmed the worker now recycles roughly every 20
    # requests (~3.3 min) given the aggressive max-requests=20
    # stopgap, meaning the original 30-tick interval could rarely or
    # never fire within a single worker's actual lifespan. This gives
    # several real readings across a worker's life instead of
    # possibly none.
    try:
        if (seq or 0) % 5 == 0:
            import psutil as _psutil, os as _os_mem
            rss_mb = _psutil.Process(_os_mem.getpid()).memory_info().rss / (1024 * 1024)
            print(f"[MEM] on_tick seq={seq}: {rss_mb:.1f} MB RSS", flush=True)
    except Exception as _mem_exc:
        print(f"[MEM] on_tick: failed to read memory ({_mem_exc})", flush=True)

    clean = sanitize_symbol(symbol or "AAPL") or "AAPL"

    # ADDED (2026-09-15): re-request the stream subscription on every
    # regular tick, not just when the user explicitly clicks "Load" --
    # confirmed via the stream worker's own logs that its
    # desired_symbols set stayed permanently empty, since simply
    # loading/refreshing the page with a symbol already set never
    # called this at all before. Cheap and idempotent (one Redis
    # hset() per tick, same value if the symbol hasn't changed).
    _request_command_center_stream(clean)

    # Prefer the SIP stream. A fresh last trade can still update price
    # when its minute bar is late; only verified minute-bar volume is
    # used for the volume chart. REST is the last fallback.
    streamed = None
    redis_client = None
    try:
        from shared_cache import shared_cache
        from live_tick_reader import read_coherent_tick
        redis_client = shared_cache.get_redis_client()
        if redis_client is not None:
            streamed = read_coherent_tick(redis_client, clean)
    except Exception as _stream_exc:
        print(f"[STREAM_TICK_FAIL] on_tick seq={seq} symbol={clean}: {type(_stream_exc).__name__}: {_stream_exc}", flush=True)
        streamed = None

    d = {}  # The streaming branch has no REST response.
    bar_timestamp = None
    if streamed is not None:
        price = streamed["price"]
        volume = streamed["volume"]
        tick_time = streamed["timestamp"]
        bar_timestamp = streamed.get("bar_timestamp")
        d = {"source": "alpaca_stream"}
    else:
        # The quote strip can have a fresh last trade while its minute bar
        # is briefly late. Use that same SIP trade before falling back to
        # a polled latest-bar close, which is not the latest trade.
        try:
            from live_tick_reader import read_fresh_quote
            if redis_client is not None:
                q = read_fresh_quote(redis_client, clean)
                if q is not None and q.get("price") is not None:
                    price = q["price"]
                    volume = q.get("volume", 0)
                    tick_time = q["last_timestamp"]
                    bar_timestamp = q.get("bar_timestamp")
                    d = {"source": q["source"]}
                    streamed = q
        except Exception as _quote_exc:
            print(f"[TICK_QUOTE_FAIL] {clean}: {type(_quote_exc).__name__}: {_quote_exc}", flush=True)
    if streamed is None:
        try:
            r = req.get(f"{BACKEND_HTTP}/api/stock/{clean}", timeout=10)
            r.raise_for_status()
            d      = r.json()
            price  = float(d["price"])
            volume = int(d.get("volume", 0) or 0)
            tick_time = d.get("timestamp") or datetime.now(timezone.utc).isoformat()
        except Exception as _tick_exc:
            # FIX (2026-08-13): user reported the live price stuck at the
            # exact module-load placeholder ($280.15) indefinitely, even
            # after ruling out browser caching entirely (confirmed via
            # incognito). [MEM] logs showed on_tick() genuinely executing
            # repeatedly, meaning this except block -- previously fully
            # silent -- was very likely firing every single time, with no
            # trace of it anywhere. Also widened the timeout from 4s,
            # which is tight enough that even a normally-fast backend call
            # could occasionally miss it under any momentary delay on this
            # service's own single gunicorn worker.
            print(f"[TICK_FAIL] on_tick seq={seq} symbol={clean}: {type(_tick_exc).__name__}: {_tick_exc}", flush=True)
            return no_update, no_update, no_update

    # Real, live relative-volume check -- powers the "A-grade requires
    # live-volume expansion" indicator on Command Center with actual
    # data instead of a static, always-the-same disclaimer. Best-effort:
    # if this fails or the symbol isn't in the radar universe, the
    # indicator falls back to an honest "data unavailable" state rather
    # than blocking the whole live-tick update over optional data.
    rel_volume = None
    try:
        rv_r = req.get(f"{BACKEND_HTTP}/api/radar/symbol/{clean}", timeout=4)
        if rv_r.ok:
            rv_payload = rv_r.json()
            if rv_payload.get("ok"):
                rel_volume = rv_payload.get("data", {}).get("rel_volume")
    except Exception:
        pass

    # Weis setup state for the Command Center's Direction Intelligence tile
    # (same engine and window as the Radar Status). Refreshed on the same
    # throttle; the state only changes when a daily bar completes.
    weis_state_data = (current or {}).get("weis_state")
    if (seq or 0) % 30 == 0 or (not weis_state_data and (seq or 0) % 5 == 0):
        try:
            ws_r = req.get(f"{BACKEND_HTTP}/api/radar/symbol/{clean}/weis-state", timeout=8)
            if ws_r.ok:
                ws_payload = ws_r.json()
                if ws_payload.get("ok"):
                    weis_state_data = ws_payload
        except Exception:
            pass

    # Real Historical Analog Engine -- lighter than the two above (no
    # bar fetching, just a database query), but still throttled for
    # consistency and to avoid an unnecessary query on every tick.
    campaign_analogs_data = (current or {}).get("campaign_analogs")
    if (seq or 0) % 30 == 0:
        try:
            an_r = req.get(f"{BACKEND_HTTP}/api/campaigns/{clean}/analogs", timeout=8)
            if an_r.ok:
                an_payload = an_r.json()
                if an_payload.get("ok") and an_payload.get("has_active_campaign"):
                    campaign_analogs_data = an_payload
        except Exception:
            pass

    new_seq = (seq or 0) + 1

    # FIX (2026-08-09): the Decision Engine's key levels previously
    # used a fixed-percentage synthetic formula regardless of any real
    # market structure -- confirmed to have no documented rationale,
    # genuinely leftover placeholder code. Now fetches the real
    # Wyckoff Count Guide projection (PnFWeisEngine) so the base score
    # driving Bias/Confidence/Grade/Status/Mode reflects genuine PnF
    # structure. Falls back to the old synthetic levels only if this
    # fetch fails (still better than no data at all in that case).
    # TTL shortened 30min -> 5min (2026-08-12): a stale cached value
    # from just before a deploy fix went live kept serving the old,
    # broken levels for up to 30 minutes afterward -- still well above
    # this file's other caches (90-120s), since this data is derived
    # from daily bars and doesn't change intraday, but a smaller
    # window to notice next time something like this happens.
    #
    # FIX (2026-08-13): the manual refresh button (added 2026-08-12)
    # was removed entirely -- confirmed causing a genuine, repeated
    # client-side Dash error on every tab other than "command", since
    # it lived inside dynamically-rendered tab content but was
    # referenced as an Input by the always-active on_tick() callback.
    # suppress_callback_exceptions=True does not cover this specific
    # client-side renderer issue (same limitation already documented
    # once elsewhere in this file, for a different scenario). The
    # 5-minute TTL above remains as the sole freshness mechanism.
    # FIX (2026-08-17): found while investigating a previously-unresolved
    # intermittency (documented in the Aug 15 investigation record,
    # Section 4.17.1: the live frontend's displayed trap level was
    # observed to intermittently diverge from the live backend
    # endpoint's own output at the same moment, with the backend
    # independently confirmed correct when checked directly).
    #
    # Root cause, confirmed by tracing every caller of this exact
    # endpoint path: this key (f"/api/research/pnf-weis/{clean}") was
    # being used as the cache key by THREE independent call sites at
    # once, sharing one underlying cache slot despite disagreeing on
    # both TTL and data shape:
    #   1. This function's own outer wrapper (below) -- stores just
    #      the EXTRACTED count_guide sub-dict, TTL 300s.
    #   2. _get()'s own internal caching, triggered by the bare
    #      _get(f"/api/research/pnf-weis/{clean}") call inside
    #      _fetch_count_guide() below -- stores the FULL raw envelope
    #      ({"status":..., "count_guide": {...}, ...}), default TTL 90s.
    #   3. The Weis Analysis tab's background fetch
    #      (_fetch_weis_raw_data(), same path) -- ALSO stores the full
    #      raw envelope, but with a 1800s (30-minute) TTL.
    # SharedCache's freshness check uses whatever ttl_seconds the
    # CURRENT reader passes, independent of which TTL the data was
    # originally written under -- so if the Weis Analysis tab had been
    # viewed for this symbol recently, this wrapper's read (ttl=300)
    # could silently receive #2/#3's full raw envelope instead of the
    # extracted sub-dict it expects. count_guide.get("available") on
    # that mismatched shape returns None (dict.get() never raises),
    # so this doesn't even hit the except block below -- it silently
    # produces a wrong-shaped value that get_key_levels() then
    # silently treats as "count guide unavailable," falling through to
    # the synthetic formula. That exactly reproduces the reported
    # symptom: a stale/wrong displayed trap level with zero trace in
    # the logs, while the backend itself is genuinely fine.
    #
    # Fix: give this wrapper's cache entry its own distinct key so it
    # can never collide with the plain-path key _get() and the Weis
    # Analysis tab's fetch both use for the (differently-shaped) raw
    # envelope. Those two can continue sharing the plain-path key
    # safely, since they agree on shape (both store the full envelope)
    # -- only this wrapper's extracted-sub-dict shape needed isolating.
    #
    # NOTE (2026-08-17): this fetch is intentionally hardcoded to the
    # daily-alert use case and does not take a timeframe. The backend
    # endpoint (get_pnf_weis_verdict) now accepts a real timeframe
    # parameter for the general, timeframe-selectable chart engine --
    # if a future caller here ever needs a non-daily chart view, it
    # MUST build its own separate cache key that includes the
    # timeframe (e.g. f"...::chart_view::{timeframe}"), never reusing
    # this trap_door-specific key or the plain-path key. Two callers
    # requesting different timeframes for the same symbol sharing one
    # cache slot is the exact bug this key isolation exists to prevent.
    count_guide_key = f"/api/research/pnf-weis/{clean}::trap_door_count_guide"

    count_guide = None
    try:
        def _fetch_count_guide():
            resp = _get(f"/api/research/pnf-weis/{clean}")
            return resp.get("count_guide") if resp.get("status") == "OK" else None
        if shared_cache:
            count_guide = shared_cache.get_or_fetch(
                count_guide_key, _fetch_count_guide, ttl_seconds=300)
        else:
            count_guide = _fetch_count_guide()
    except Exception:
        count_guide = None

    # Preserve backend decision/confluence if present. Fall back to local engine output.
    # FIX (2026-09-13): confirmed a real, reported bug -- candles was
    # never passed here, meaning calculate_behavioral_score(candles)
    # inside create_live_update() always received None on every
    # regular ~10s tick (the most common case), so behavioral_score
    # was silently None the entire time. This wasn't visible before
    # since nothing displayed that field directly -- it only surfaced
    # once the new Behavioral Conviction thermometer was added and
    # consistently failed to render. candles is already this
    # function's own parameter (on_tick), so this is purely a missing
    # pass-through, not new data-fetching.
    fallback_live = create_live_update(clean, price, volume, new_seq, count_guide=count_guide, candles=candles).to_dict()
    new_live = {
        **fallback_live,
        "symbol": clean,
        "price": price,
        "volume": volume,
        "rel_volume": rel_volume,
        "weis_state": weis_state_data,
        "campaign_analogs": campaign_analogs_data,
        "timestamp": tick_time,
        "sequence": new_seq,
        "source": d.get("source", "alpaca"),
        "count_guide": count_guide,
    }
    if d.get("decision"):
        new_live["decision"] = d.get("decision")
    if d.get("confluence"):
        new_live["confluence"] = d.get("confluence")

    # FIX (2026-07-30): user-reported the chart's candlesticks didn't
    # match the live price, by a large and persistent margin that a hard
    # browser refresh never fixed. Root cause: the module-level
    # _init_candles = fetch_real_candles("AAPL", "5m") at the bottom of
    # this file runs exactly once, at Python process boot -- not per
    # session, not per page load. Every user's chart started from that
    # one frozen snapshot (whatever AAPL's price was whenever this
    # server process last restarted, possibly hours or days ago), and
    # this "if not candles" check only ever re-fetched full history if
    # the store was completely empty -- which it never was after that
    # one boot-time fetch. From then on, only the single most recent
    # candle's high/low/close ever got nudged (below); the rest of the
    # historical series stayed frozen indefinitely, which is also why a
    # hard refresh never helped -- this was a server-side Python
    # variable, not anything cached in the browser.
    #
    # FIX (2026-07-30, follow-up): confirmed the ~5-minute version of
    # this self-heal window still wasn't tight enough -- it's keyed to
    # server uptime (every 15th tick since this process booted), not to
    # when an individual user loads the page. Given this backend
    # restarted many times tonight, a freshly-opened page can easily
    # land within that first ~5-minute window and still see a stale
    # snapshot, confirmed directly: user reported a mismatch on a page
    # they'd "just opened fresh." Tightened to every 3 ticks (~1 minute)
    # to substantially shrink the worst-case staleness window, while
    # still not re-fetching full history on every single 20-second tick.
    if not candles or (new_seq % 3 == 0):
        fresh_history = fetch_real_candles(clean, tf or "5m", limit=lookback or 200,
                                           chart_hours=chart_hours or "all")
        if fresh_history:
            candles = fresh_history

    new_candles = update_current_candle(
        candles=candles or [],
        price=price,
        volume=volume,
        tick_time=tick_time,
        tf=tf or "5m",
        bar_timestamp=bar_timestamp,
        limit=lookback or 200,
        chart_hours=chart_hours or "all",
    )

    return new_live, new_seq, new_candles
@app.callback(
    Output("price-ctrl","children"),
    Input("s-live-mode","data"), Input("s-live","data"), Input("s-quote-box","data"),
    State("s-symbol","data"),
)
def render_price_ctrl(live_mode, live, quote, symbol):
    price = live.get("price") if live and (live.get("sequence", 0) or live.get("verified")) and live.get("symbol") == symbol else None
    if quote and quote.get("symbol") == symbol and quote.get("price") is not None:
        try:
            quote_at = datetime.fromisoformat(quote["last_timestamp"].replace("Z", "+00:00"))
            live_at = datetime.fromisoformat(live["timestamp"].replace("Z", "+00:00")) if price is not None else None
            if live_at is None or quote_at >= live_at:
                price = quote["price"]
        except (KeyError, TypeError, ValueError):
            pass
    return html.Div([
        html.Span("LIVE PRICE",style={"fontSize":"10px","color":WHITE,"fontWeight":"700","textTransform":"uppercase","letterSpacing":".12em"}),
        html.Strong(f"${price:.2f}" if price is not None else "—",style={"fontSize":"17px","color":WHITE,"fontWeight":"900"}),
    ], style={"background":NAVY_MID,"border":f"1px solid {BORDER_T}","borderRadius":"12px",
               "padding":"8px 14px","width":"130px","minHeight":"50px","display":"flex","flexDirection":"column","justifyContent":"center"})

@app.callback(
    Output("b-connected","children"), Output("b-feed","children"), Output("b-tick","children"),
    Input("s-live","data"),
)
def update_badges(live):
    seq = live["sequence"] if live else 0
    return (badge("LIVE","teal"),
            badge("Alpaca SIP","blue"),
            badge(f"Tick #{seq}","yellow"))

@app.callback(
    Output("behavioral-analysis-panel", "children"),
    Input("s-live", "data"),
)
def update_behavioral_analysis(live):
    return _render_behavioral_analysis_panel(live)

@app.callback(
    Output("s-market-wire", "data"),
    Input("i-market-wire", "n_intervals"),
    prevent_initial_call=False,
)
def fetch_market_wire(_):
    try:
        r = req.get(f"{BACKEND_HTTP}/api/market-wire", timeout=15)
        if r.ok:
            payload = r.json()
            if payload.get("ok"):
                return payload.get("items", [])
    except Exception:
        pass
    return no_update

@app.callback(
    Output("market-wire", "children"),
    Input("s-market-wire", "data"),
)
def render_market_wire(items):
    return _render_market_wire(items)

@app.callback(
    Output("s-quote-box", "data"),
    Input("i-quote-fast", "n_intervals"),
    State("s-symbol", "data"),
    State("s-tab", "data"),
    State("s-quote-box", "data"),
    prevent_initial_call=True,
)
def fetch_quote_box(_, symbol, tab, previous):
    # ADDED (2026-09-14): only poll while actually on Command Center --
    # no reason to hit Redis every second for a box the person can't
    # currently see on any other tab.
    if tab != "command":
        return no_update
    clean = (symbol or "AAPL").upper().strip()
    try:
        from shared_cache import shared_cache
        from live_tick_reader import read_fresh_quote
        redis_client = shared_cache.get_redis_client()
        if redis_client is not None:
            streamed = read_fresh_quote(redis_client, clean)
            if streamed is not None:
                return streamed
    except Exception:
        pass

    # Alpaca's SIP snapshot contains the latest quote and trade, even if
    # the stream paused. Throttle the fallback to one fetch per five seconds
    # per open Command Center, not every one-second UI interval.
    now = time.time()
    if (isinstance(previous, dict) and previous.get("symbol") == clean
            and previous.get("source") == "alpaca_snapshot"
            and now - previous.get("checked_at", 0) < 5):
        return previous
    try:
        response = req.get(f"{BACKEND_HTTP}/api/stock/{clean}/quote-snapshot", timeout=7)
        if response.ok:
            payload = response.json()
            if payload.get("ok") and payload.get("symbol") == clean:
                payload["checked_at"] = now
                return payload
    except Exception:
        pass
    # A brief failed poll should not blank a correctly timestamped quote.
    if (isinstance(previous, dict) and previous.get("symbol") == clean
            and previous.get("source") == "alpaca_snapshot"
            and now - previous.get("checked_at", 0) < 30):
        return previous
    return None

@app.callback(
    Output("quote-box-display", "children"),
    Input("s-quote-box", "data"),
    prevent_initial_call=True,
)
def render_quote_box(q):
    # Targeted one-second redraw for the quote strip. Each number comes
    # from its own event, so give quote/trade timestamps separately.
    cell = {"fontFamily": "DM Mono, monospace", "fontSize": "13px", "fontWeight": "700"}
    label = {"fontSize": "9px", "color": MUTED, "fontWeight": "700",
             "textTransform": "uppercase", "letterSpacing": ".06em"}
    if not q:
        return html.Div(
            "No SIP quote available. Check the streaming worker or Alpaca snapshot feed.",
            style={"color": MUTED, "fontSize": "11px"})

    def market_time(value):
        if not value:
            return "—"
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(MARKET_ET).strftime("%Y-%m-%d %I:%M:%S %p %Z")
        except (AttributeError, TypeError, ValueError, OverflowError):
            return "—"

    source = q.get("source")
    source_label = "STREAMING SIP" if source == "alpaca_stream" else "SIP SNAPSHOT"
    quote_label = "Received" if source == "alpaca_stream" else "Quote time"

    def price_and_size(price, size):
        if price is None:
            return "—"
        return f"{price:.2f}" + (f"  × {size:,} shares" if size is not None else "")

    return html.Div([
        html.Div([
            html.Div("Bid", style=label),
            html.Div(price_and_size(q.get("bid_price"), q.get("bid_size")), style={**cell, "color": RED_DIM}),
        ], style={"flex": "1"}),
        html.Div([
            html.Div("Last trade", style=label),
            html.Div(f"{q['price']:.2f}" if q.get("price") is not None else "—",
                     style={**cell, "color": WHITE}),
        ], style={"flex": "1"}),
        html.Div([
            html.Div("Ask", style=label),
            html.Div(price_and_size(q.get("ask_price"), q.get("ask_size")), style={**cell, "color": TEAL_DIM}),
        ], style={"flex": "1"}),
        html.Div(
            f"{source_label} · {quote_label}: {market_time(q.get('quote_timestamp'))} · "
            f"Last trade: {market_time(q.get('last_timestamp'))}",
            style={"width": "100%", "color": MUTED, "fontSize": "10px"}),
    ], style={"display": "flex", "gap": "16px", "padding": "10px 14px",
              "flexWrap": "wrap", "background": NAVY_MID, "border": f"1px solid {BORDER}",
              "borderRadius": "10px"})

@app.callback(
    Output("main-content",       "children"),
    Output("trade-panels-row",   "style"),
    Output("trade-plan-panel",   "children"),
    Output("active-trade-panel", "children"),
    Input("s-tab","data"),
    # FIX (2026-07-29): these were States, not Inputs -- meaning this entire
    # main content area (chart, Trade Card, Price Ladder, decision panel,
    # Options Matrix) only ever re-rendered when the user switched tabs.
    # New live price ticks (i-alpaca fires every 20s) updated s-live in the
    # background, but nothing told this callback to react to it, so the
    # whole dashboard sat frozen on stale/placeholder data (visibly the
    # startup default, $280.15) while only the small top badge -- which
    # correctly already used Input("s-live","data") -- updated live.
    Input("s-live","data"),
    Input("s-candles","data"),
    Input("s-symbol","data"),
    Input("s-reports-refresh","data"),
    Input("s-weis-radar-refresh","data"),
    State("s-live-mode","data"),
    State("s-tf","data"),
    State("s-session","data"),
    State("s-quote-box","data"),
    State("s-chart-hours","data"),
)
def render_main(tab,live,candles,symbol,reports_refresh,weis_refresh,live_mode,tf,session=None,quote_data=None,chart_hours="all"):
    HIDDEN = {"display":"none"}
    SHOWN  = {"display":"flex","gap":"16px","alignItems":"start"}

    # A price tick can arrive in the same request as a tab click. Check all
    # changed Inputs so a concurrent tick cannot discard the navigation.
    changed = {
        str(item.get("prop_id") or "").split(".", 1)[0]
        for item in callback_context.triggered
        if item.get("prop_id") and item["prop_id"] != "."
    }
    tab_switched = "s-tab" in changed

    # These pages do not use every market tick. Keep their current contents
    # mounted (and their inputs intact) until navigation or other real data
    # changes. The Command Center still redraws on live price/candle updates.
    if (tab in {"weis", "behavior", "import", "portfolio", "billing", "guide"}
            and changed and changed <= {"s-live", "s-candles"}):
        return no_update, no_update, no_update, no_update

    if not live:
        live = _init_live

    if candles is None:
        candles = _init_candles

    if tab == "home":
        main = card([
            html.Div("SIGMALYTIC QUANT CORPORATION", style={
                "color": TEAL_DIM,
                "fontSize": "13px",
                "fontWeight": "900",
                "letterSpacing": ".18em",
                "textTransform": "uppercase",
                "marginBottom": "8px",
            }),
            html.H2("Welcome to Sigmalytic", style={
                "color": WHITE,
                "fontSize": "clamp(22px, 3vw, 30px)",
                "fontWeight": "900",
                "margin": "0 0 12px 0",
            }),
            html.Div(
                "We built Sigmalytic because we believe a tool is only as good as the outcomes it helps "
                "create for the people using it. Your success is the whole point — we don't measure ours "
                "any other way.",
                style={
                    "color": WHITE,
                    "fontSize": "15px",
                    "lineHeight": "1.65",
                    "maxWidth": "870px",
                    "marginBottom": "14px",
                },
            ),
            html.Div(
                "Markets generate thousands of signals every day. Sigmalytic helps you sort through the "
                "noise, save time, and focus on potential Trades About to Happen — so you can explore "
                "opportunities with a clearer view of what the market is doing, and make more informed "
                "decisions with confidence.",
                style={
                    "color": WHITE,
                    "fontSize": "15px",
                    "lineHeight": "1.65",
                    "maxWidth": "870px",
                },
            ),
            html.Div([
                html.Div([
                    html.H3("Learn from every decision", style={"color": TEAL_DIM, "fontSize": "16px", "margin": "0 0 8px"}),
                    html.Div("Behavioral Intelligence helps you see the patterns behind your own decisions "
                             "and outcomes. Use that feedback to recognize avoidable mistakes, build better "
                             "habits, and strengthen your process — trade by trade, day by day.",
                             style={"color": WHITE, "fontSize": "13px", "lineHeight": "1.6"}),
                ], style={"flex": "1", "minWidth": "240px"}),
                html.Div([
                    html.H3("Stay informed", style={"color": TEAL_DIM, "fontSize": "16px", "margin": "0 0 8px"}),
                    html.Div("Start your day with the morning audio report, follow your alerts as they come "
                             "in, and enable the nightly report in Preferences for email delivery. Wherever "
                             "your day takes you, Sigmalytic keeps you connected to the market.",
                             style={"color": WHITE, "fontSize": "13px", "lineHeight": "1.6"}),
                ], style={"flex": "1", "minWidth": "240px"}),
            ], style={"display": "flex", "flexWrap": "wrap", "gap": "24px", "marginTop": "24px"}),
            html.Div([
                html.Strong("We're listening", style={"display": "block", "fontSize": "16px", "marginBottom": "6px"}),
                "Your feedback shapes what we build next. If something's working well, or if you see a "
                "way we can do better, we want to hear it. Email us at ",
                html.A("teams@sigmalyticquantcorp.com",
                       href="mailto:teams@sigmalyticquantcorp.com",
                       style={"color": TEAL_DIM, "fontWeight": "800"}),
                " — we read every message and reply within 24–48 hours.",
            ], style={"color": WHITE, "fontSize": "13px", "lineHeight": "1.6", "marginTop": "20px"}),
        ], sx={"padding": "clamp(20px, 3vw, 34px)"})
        return main, HIDDEN, no_update, html.Div()

    if tab == "command":
        open_trade  = _get(f"/api/behavior/open-trade/{_current_user_id(session)}", headers=_auth_headers(session))
        trade_plan  = _build_trade_plan_contents(live)
        active_pane = build_active_trade_panel(open_trade, live["price"]) if open_trade else html.Div()
        # UPDATE (2026-09-06): build_weis_gamma_status_center_panel()
        # moved to the Admin tab, at explicit request -- it's an
        # internal safety self-check (see that function's own dated
        # comment on the "GAMMA PREVIEW: READ-ONLY" badge), not
        # something a subscriber needs to see or would understand.
        return (html.Div([
                    build_command_tab(live, candles, symbol, tf,
                                      quote_data=quote_data, chart_hours=chart_hours or "all"),
                ], style={"display":"flex","flexDirection":"column","gap":"16px"}),
                SHOWN, trade_plan, active_pane)

    if tab == "weis":
        # FIX (2026-08-13): proper fix, replacing the temporary full
        # disable. Root cause remained: even with parallelized fetches
        # and a 30-min cache, ANY cold-cache request still blocked the
        # single gunicorn worker for the full duration of 4 real
        # backend calls -- taking the whole app down for every user at
        # once, confirmed directly. This never blocks: peek() checks
        # the cache without ever fetching; if data isn't ready, a
        # one-shot background thread is triggered (see
        # _trigger_weis_background_fetch()) and a loading state is
        # returned immediately. The dedicated i-weis-poll interval
        # (enabled only while on this tab, via a separate small
        # callback) picks up the result once the background thread
        # finishes -- see _weis_poll() below.
        #
        # Defensive fallback: if shared_cache itself failed to import
        # (rare), the background thread would have nowhere to store
        # its result and the poll could never find it -- a permanently
        # stuck loading state. A direct, blocking fetch here is worse
        # than the non-blocking path but still recoverable, unlike that.
        if not shared_cache:
            return (build_weis_analysis_tab(symbol, _fetch_weis_raw_data(symbol)), HIDDEN, no_update, no_update)

        cache_key = f"weis-combined:{symbol}"
        cached = shared_cache.peek(cache_key, ttl_seconds=1800)
        if cached is not None:
            return (build_weis_analysis_tab(symbol, cached), HIDDEN, no_update, no_update)

        _trigger_weis_background_fetch(symbol, cache_key)
        loading = html.Div([
            html.Div(f"Loading Weis Analysis for {symbol}...", style={
                "color": WHITE, "fontSize": "14px", "fontWeight": "700", "padding": "20px",
            }),
            html.Div("Fetching four independent engine readings in the background -- this page stays responsive while it loads.",
                      style={"color": MUTED, "fontSize": "12px", "padding": "0 20px"}),
        ])
        return (loading, HIDDEN, no_update, no_update)

    if tab == "fin_radar":
        # The dashboard runs in an iframe and reloads on its own; a price tick must not reload it.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if _fin_radar is None:
            return (html.Div("The Financial Radar module did not load.", style={"color": WHITE, "padding": "20px"}),
                    HIDDEN, no_update, html.Div())
        return _fin_radar.build_tab(WHITE, MUTED, BORDER), HIDDEN, no_update, html.Div()

    if tab == "ai_radar":
        # The dashboard runs in an iframe and polls on its own; a price tick must not reload it.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if _ai_radar is None:
            return (html.Div("The AI Radar module did not load.", style={"color": WHITE, "padding": "20px"}),
                    HIDDEN, no_update, html.Div())
        return _ai_radar.build_tab(WHITE, MUTED, BORDER), HIDDEN, no_update, html.Div()

    if tab == "macro_radar":
        # The radar runs in an iframe, refreshes its own data and keeps its own state; a price tick must not reload it.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if _macro_radar is None:
            return (html.Div("The Macro Radar module did not load.", style={"color": WHITE, "padding": "20px"}),
                    HIDDEN, no_update, html.Div())
        return _macro_radar.build_tab(WHITE, MUTED, BORDER), HIDDEN, no_update, html.Div()

    if tab == "horizonx":
        # The monitor runs in an iframe and keeps its own state; rebuilding on a price tick would reload it.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if _horizonx is None:
            return (html.Div("The HorizonX module did not load.", style={"color": WHITE, "padding": "20px"}),
                    HIDDEN, no_update, html.Div())
        return _horizonx.build_tab(WHITE, MUTED, BORDER), HIDDEN, no_update, html.Div()

    if tab == "es_terminal":
        # The terminal runs in an iframe and keeps its own state; rebuilding on a price tick would reload it.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if _es_terminal is None:
            return (html.Div("The ES/SPX/VX terminal module did not load.", style={"color": WHITE, "padding": "20px"}),
                    HIDDEN, no_update, html.Div())
        return _es_terminal.build_tab(WHITE, MUTED, BORDER), HIDDEN, no_update, html.Div()

    if tab == "heatmap":
        # FIX (2026-08-03): same bug class already fixed for the Reports
        # tab -- this callback rebuilds every tab from scratch on every
        # ~20s live-price tick (needed for the Command Center), and
        # build_heatmap_tab() always defaults back to "daily" on every
        # rebuild, with no memory of what the user had selected. Only
        # rebuild on a genuine tab switch (s-tab), so a live-tick while
        # already on this tab doesn't reset the user's timeframe choice.
        if tab_switched:
            main = build_heatmap_tab()
        else:
            return no_update, no_update, no_update, no_update
    elif tab == "weis_radar":
        # FIX (2026-08-25): the original comment here said this tab had
        # "no per-user state to preserve" -- true when this was written,
        # but wrong once click-to-chart was added on top: this tab
        # rebuilds from scratch on every ~20s live-price tick, the same
        # way build_heatmap_tab() was already fixed to stop doing,
        # wiping whichever chart was open (and its volume-mode choice)
        # every single tick. Same fix, same reason: only rebuild on a
        # genuine tab switch (s-tab).
        if tab_switched or ("s-weis-radar-refresh" in changed and weis_refresh):
            main = build_weis_radar_tab(session, scan_note=(weis_refresh or {}).get("note") if not tab_switched else None)
        else:
            return no_update, no_update, no_update, no_update
    # campaign/radar/scoreboard/divergence routing removed -- see ALL_TABS comment above
    # SIGMALYTIC FUTURES NAV V1
    elif tab=="futures":
        main = html.Div([html.H2("Futures Market Data"),html.P("Tastytrade DXLink futures, VXX volatility ETN, and market-data monitoring."),html.A("OPEN FUTURES DASHBOARD",href=BACKEND_HTTP.rstrip("/")+"/api/futures/dashboard",target="_blank",style={"display":"inline-block","padding":"14px 22px","backgroundColor":"#d9b765","color":"#071321","fontWeight":"bold","borderRadius":"8px"}),html.P("VXX is connected. Cash VIX data remains unavailable.")])
    elif tab=="behavior":    main = build_behavior_tab(session=session)
    elif tab=="import":      main = build_import_tab()
    elif tab=="portfolio":
        if build_portfolio_tab is None:
            main = card([
                html.H2("Portfolio", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                note_box("Portfolio module is present but did not import. Check frontend/portfolio_tab.py.", "blue"),
            ])
        else:
            try:
                main = build_portfolio_tab(session=session)
            except Exception as e:
                main = card([
                    html.H2("Portfolio", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                    note_box("Portfolio tab error: " + str(e), "blue"),
                ])
    elif tab=="journal":
        # FIX (2026-08-06): same bug class already fixed for Heatmap,
        # Reports, and Admin tonight -- this callback rebuilds every tab
        # from scratch on every ~2s live-price tick, and
        # build_trade_journal_tab() has real trade-entry form fields
        # (symbol, entry date/price, shares, notes) with no memory of
        # what the user had typed. A user actively logging a new trade
        # could have their input wiped mid-keystroke. Only rebuild on a
        # genuine tab switch.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if build_trade_journal_tab is None:
            main = card([
                html.H2("Journal", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                note_box("Journal module is present but did not import. Check frontend/trade_journal_tab.py.", "blue"),
            ])
        else:
            try:
                main = build_trade_journal_tab(session=session)
            except Exception as e:
                main = card([
                    html.H2("Journal", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                    note_box("Journal tab error: " + str(e), "blue"),
                ])
    elif tab=="status":
        # Preserve chart and watchlist state on ordinary live ticks, but do not
        # lose an actual tab switch if a live tick arrived in the same batch.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if build_status_center is None:
            main = card([
                html.H2("Live Opportunity Center", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                note_box("Live Opportunity Center module did not import. Check frontend/live_opportunity_center.py.", "blue"),
            ])
        else:
            try:
                main = build_status_center(session=session)
            except Exception as e:
                main = card([
                    html.H2("Live Opportunity Center", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                    note_box("Live Opportunity Center error: " + str(e), "blue"),
                ])
    elif tab=="billing":
        try:
            main = build_billing_tab(session=None, perms=None)
        except Exception as e:
            main = card([
                html.H2("Billing", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                note_box(f"Billing module loading. Please refresh in a moment.", "blue"),
            ])
    elif tab=="preferences":
        # FIX (2026-08-06): same bug class already fixed for Heatmap,
        # Reports, Admin, and Journal tonight -- build_preferences_tab()
        # has a real watchlist symbol input field (prefs-sym-input) with
        # no guard against this callback's every-~2s live-tick rebuild.
        # Only rebuild on a genuine tab switch.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        try:
            main = build_preferences_tab(user_id=(session or {}).get("user_id", ""), session=session)
        except Exception as e:
            main = card([
                html.H2("️ Preferences", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                note_box("Preferences loading. Please refresh in a moment.", "blue"),
            ])
    elif tab=="admin" and not is_admin(session):
        # Admin is for the administrator only. Checked BEFORE any admin panel is built, so a
        # guest or subscriber never triggers the diagnostics or sees anything from them.
        main = build_admin_tab(session=session if isinstance(session, dict) else {}, backend_url=BACKEND_HTTP)
    elif tab=="admin":
        # FIX (2026-08-04): same bug class already fixed for Heatmap and
        # Reports -- this callback rebuilds every tab from scratch on every
        # live-price tick (now 2s, shortened earlier tonight, making this
        # especially aggressive), and a fresh rebuild recreates the Symbol
        # Backtest input with no value, wiping out whatever the user just
        # typed almost as fast as they can type it. Only rebuild on a
        # genuine tab switch (s-tab), so a live-tick while already on this
        # tab doesn't reset form inputs.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        try:
            admin_session = session if isinstance(session, dict) else {}
            # FIX (2026-11-24): every admin section now opens folded and loads on first
            # click (_admin_lazy_load) instead of all being built and sent at once.
            main = html.Div([
                html.Div("Admin tools open folded. Click a section to load it; nothing in a folded section "
                         "is fetched or refreshed.", style={"fontSize": "12px", "color": MUTED}),
                # MOVED (2026-11-06): Imbalance Alerts, admin-only while in testing.
                _admin_lazy_section("imbalance", "Imbalance Alerts (testing)"),
                # D3F.1B: developer/audit-only safety verification panel.
                # Moved here from a global page-wide mount (was showing on
                # every tab) since this is an internal diagnostic tool, not
                # customer-facing content.
                _admin_lazy_section("d3f1b", "Persistence safety check (D3F.1B, read-only)"),
                # UPDATE (2026-09-06, at explicit request): moved here
                # FROM Command Center entirely -- this used to say it was
                # deliberately NOT duplicated here because it "already
                # lives on Command Center." That was true at the time,
                # but the underlying decision changed: this is an
                # internal safety self-check (see its own dated comment
                # on the "GAMMA PREVIEW: READ-ONLY" badge -- confirms a
                # read-only evidence preview isn't accidentally claiming
                # write access), not something a subscriber needs to see
                # or would understand. Command Center's own render no
                # longer calls this function at all, so there's no
                # duplication risk to guard against anymore either.
                html.Div("Legacy Weis-Gamma campaign-status panel retired; current Radar snapshot status is displayed in Command Center.",
                         style={"fontSize":"12px","color":WHITE,"marginBottom":"12px"}),
                _admin_lazy_section("cache", "Cache diagnostics"),
                build_admin_tab(session=admin_session, backend_url=BACKEND_HTTP),
            ], style={"display":"flex","flexDirection":"column","gap":"10px"})
        except Exception as e:
            main = html.Div([
                html.Div([
                    html.Div("Admin tab error", style={
                        "color": WHITE,
                        "fontSize": "16px",
                        "fontWeight": "900",
                        "marginBottom": "8px",
                    }),
                    html.Div(str(e), style={
                        "color": YELLOW_DIM,
                        "fontSize": "12px",
                        "whiteSpace": "pre-wrap",
                    }),
                ], style={
                    "border": f"1px solid {BORDER}",
                    "background": "rgba(8,24,39,.72)",
                    "borderRadius": "16px",
                    "padding": "18px",
                }),
            ], style={"display":"flex","flexDirection":"column","gap":"16px"})
    elif tab=="reports":
        # FIX (2026-07-31): user reported the Reports tab kept "switching"
        # back to the latest date while reading an older one. Root cause:
        # this callback rebuilds every tab from scratch on every ~20s
        # live-price tick (needed for the Command Center), and
        # build_reports_tab() always defaulted to the most recent date on
        # every rebuild. First attempted fix (reading the date picker's
        # current value back in via State) broke the callback entirely --
        # confirmed via the actual browser console error -- because that
        # component is created by this same callback's own output, a
        # circular dependency Dash's client-side renderer can't resolve,
        # even with suppress_callback_exceptions=True (which only covers
        # server-side Python validation, not this).
        #
        # Correct fix: don't rebuild this tab's content at all on a
        # live-tick-only trigger -- only rebuild it on a genuine tab
        # switch. That preserves whatever the user has on screen
        # (including their date selection) untouched between real
        # navigation events, without needing to read anything back from
        # a component this same callback creates.
        if tab_switched or "s-reports-refresh" in changed:
            report_date = (reports_refresh or {}).get("date") if isinstance(reports_refresh, dict) else None
            main = build_reports_tab(selected_date=report_date, session=session)
        else:
            return no_update, no_update, no_update, no_update
    elif tab=="broker_bi":
        # Same rule as the Journal: the page holds upload boxes and typed
        # labels, so only rebuild it on a genuine tab switch.
        if not tab_switched:
            return no_update, no_update, no_update, no_update
        if build_broker_bi_tab is None:
            main = card([
                html.H2("Broker Behavioral Intelligence", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                note_box("Broker tab module did not import. Check frontend/broker_bi_tab.py.", "blue"),
            ])
        else:
            try:
                main = build_broker_bi_tab(session=session)
            except Exception as e:
                main = card([
                    html.H2("Broker Behavioral Intelligence", style={"color":WHITE,"fontSize":"18px","fontWeight":"900","marginBottom":"12px"}),
                    note_box("Broker tab error: " + str(e), "blue"),
                ])
    elif tab=="guide":       main = build_guide_tab()
    elif tab=="briefing":
        # FIX: same root cause already solved once for weis_radar above --
        # this tab was rebuilding from scratch on every ~10s live-price
        # tick (render_main()'s Inputs include s-live/s-candles, which
        # update regardless of which tab is active). Each rebuild created
        # a brand-new Play button with n_clicks=0 hardcoded, and Dash
        # fires an Input's callback on ANY prop change -- including going
        # backward to 0 -- so the Play button's own click-count silently
        # resetting every ~10 seconds kept re-triggering playback from
        # the beginning. User-reported symptom: stuck in a loop reading
        # only the opening lines, and Stop appearing to do nothing since
        # the next automatic restart followed almost immediately. Same
        # fix, same reason: only rebuild on a genuine tab switch (s-tab).
        if tab_switched:
            main = build_briefing_tab()
        else:
            return no_update, no_update, no_update, no_update
    else:                    main = html.Div("Unknown tab")

    return main, HIDDEN, no_update, no_update

# FIX (2026-08-13): dedicated, separate callbacks for the Weis tab's
# non-blocking loading pattern -- deliberately NOT added as new
# Outputs on render_main() itself, which would require updating every
# single return statement across its many tab branches. Keeping these
# separate is lower-risk and fully independent.

@app.callback(
    Output("i-weis-poll", "disabled"),
    Input("s-tab", "data"),
)
def _weis_poll_toggle(tab):
    # Only ever polls while genuinely on this tab -- never runs in
    # the background for a tab the user isn't looking at.
    return tab != "weis"


@app.callback(
    Output("main-content", "children", allow_duplicate=True),
    Output("i-weis-poll", "disabled", allow_duplicate=True),
    Input("i-weis-poll", "n_intervals"),
    State("s-tab", "data"),
    State("s-symbol", "data"),
    prevent_initial_call=True,
)
def _weis_poll(_, tab, symbol):
    # Stale poll tick landing after the user already left the tab --
    # do nothing rather than overwrite whatever's now showing.
    if tab != "weis":
        return no_update, no_update

    cache_key = f"weis-combined:{symbol}"
    cached = shared_cache.peek(cache_key, ttl_seconds=1800) if shared_cache else None
    if cached is None:
        return no_update, no_update  # still loading, keep polling

    return build_weis_analysis_tab(symbol, cached), True  # done -- stop polling

# ── Trade plan / entry / exit callbacks ───────────────────────────────────────

@app.callback(
    Output("tp-status","children"),
    Output("s-current-plan-id","data"),
    Input("btn-save-plan","n_clicks"),
    State("tp-direction","data"), State("tp-entry","value"),
    State("tp-stop","value"), State("tp-target","value"),
    State("tp-size","value"), State("tp-notes","value"),
    State("s-live","data"), State("s-session","data"), prevent_initial_call=True,
)
def save_plan(n,direction,entry,stop,target,size,notes,live,session):
    if not n: return no_update, no_update
    try:
        price  = live["price"] if live else 0
        symbol = live.get("symbol","") if live else ""
        score  = live.get("decision",{}).get("score",0) if live else 0
        regime = _regime_from_live(live) if live else "neutral"
        resp = _post("/api/behavior/trade-plan",{
            "user_id":_current_user_id(session),"symbol":symbol,"direction":direction,
            "planned_entry":float(entry),"planned_stop":float(stop),
            "planned_target":float(target),"planned_size":float(size),
            "setup_reason":notes or "","signal_score_at_plan":score,"regime_at_plan":regime,
        }, headers=_auth_headers(session))
        plan_id = resp.get("plan_id")
        _track("trade_planned",symbol,price=price,regime=regime,decision_score=score,
               metadata={"plan_id":plan_id,"direction":direction}, session=session)
        return f"Plan saved: {plan_id}", plan_id
    except Exception as e:
        return f"Error: {e}", no_update

@app.callback(
    Output("tp-status","children",allow_duplicate=True),
    Input("btn-enter-trade","n_clicks"),
    State("tp-direction","data"), State("tp-entry","value"),
    State("tp-stop","value"), State("tp-target","value"),
    State("tp-size","value"),
    State("s-current-plan-id","data"),
    State("s-live","data"), State("s-session","data"), prevent_initial_call=True,
)
def enter_trade(n,direction,entry,stop,target,size,plan_id,live,session):
    if not n: return no_update
    try:
        price  = live["price"] if live else 0
        symbol = live.get("symbol","") if live else ""
        score  = live.get("decision",{}).get("score",0) if live else 0
        regime = _regime_from_live(live) if live else "neutral"
        resp = _post("/api/behavior/trade-entry",{
            "user_id":_current_user_id(session),"symbol":symbol,"direction":direction,
            "entry_price":float(entry),"stop_price":float(stop) if stop else None,
            "target_price":float(target) if target else None,"size":float(size),
            "plan_id":plan_id,"market_regime_entry":regime,"signal_score_entry":score,
        }, headers=_auth_headers(session))
        trade_id = resp.get("trade_id")
        _track("trade_entered",symbol,price=float(entry),regime=regime,decision_score=score,
               metadata={"trade_id":trade_id,"direction":direction}, session=session)
        return f"Trade entered: {trade_id}"
    except Exception as e:
        return f"Error: {e}"

@app.callback(
    Output("exit-status","children"),
    Input("btn-exit-trade","n_clicks"),
    State("s-active-trade-id","data"),
    State("exit-flags","value"),
    State("exit-notes","value"),
    State("s-live","data"), State("s-session","data"), prevent_initial_call=True,
)
def exit_trade(n,trade_id,flags,notes,live,session):
    if not n or not trade_id: return no_update
    try:
        price  = live["price"] if live else 0
        regime = _regime_from_live(live) if live else "neutral"
        score  = live.get("decision",{}).get("score",0) if live else 0
        flags  = flags or []
        resp = _post("/api/behavior/trade-exit",{
            "trade_id":trade_id,"exit_price":price,
            "market_regime_exit":regime,"signal_score_exit":score,"notes":notes or "",
            "no_plan":            "no_plan"            in flags,
            "stop_moved_wider":   "stop_moved_wider"   in flags,
            "target_moved":       "target_moved"        in flags,
            "premature_exit":     "premature_exit"      in flags,
            "added_size_adverse": "added_size_adverse"  in flags,
            "timeframe_changed":  "timeframe_changed"   in flags,
        }, headers=_auth_headers(session))
        scores = resp.get("scores",{})
        _track("trade_exited",live.get("symbol",""),price=price,regime=regime,decision_score=score,
               metadata={"trade_id":trade_id,"pnl":resp.get("pnl"),"flag":resp.get("behavior_flag")}, session=session)
        return (f"Exited · P&L: ${resp.get('pnl',0):+.2f} ({resp.get('pnl_percent',0):+.2f}%) · "
                f"Score: {scores.get('composite',0):.0f} · Flag: {resp.get('behavior_flag','—')}")
    except Exception as e:
        return f"Error: {e}"

# ── Direction toggle buttons ─────────────────────────────────────────────────
def _dir_styles(active):
    base = {"flex":"1","padding":"9px 0","fontSize":"13px","cursor":"pointer","fontFamily":"inherit"}
    styles = {
        "long":    {**base,"fontWeight":"800","borderRadius":"8px 0 0 8px",
                    "border":f"1px solid {BORDER_T}","background":TEAL_GLOW,"color":TEAL_DIM},
        "short":   {**base,"fontWeight":"800","borderRadius":"0",
                    "border":f"1px solid rgba(239,68,68,.35)","borderLeft":"none","borderRight":"none",
                    "background":RED_GLOW,"color":RED_DIM},
        "neutral": {**base,"fontWeight":"800","borderRadius":"0 8px 8px 0",
                    "border":f"1px solid rgba(245,158,11,.35)","background":"rgba(245,158,11,.08)","color":YELLOW_DIM},
    }
    idle = {
        "long":    {**base,"fontWeight":"700","borderRadius":"8px 0 0 8px",
                    "border":f"1px solid {BORDER}","background":"transparent","color":WHITE},
        "short":   {**base,"fontWeight":"700","borderRadius":"0",
                    "border":f"1px solid {BORDER}","borderLeft":"none","borderRight":"none",
                    "background":"transparent","color":WHITE},
        "neutral": {**base,"fontWeight":"700","borderRadius":"0 8px 8px 0",
                    "border":f"1px solid {BORDER}","background":"transparent","color":WHITE},
    }
    return (styles["long"]    if active=="long"    else idle["long"],
            styles["short"]   if active=="short"   else idle["short"],
            styles["neutral"] if active=="neutral" else idle["neutral"])

@app.callback(
    Output("tp-direction", "data"),
    Output("dir-long",    "style"),
    Output("dir-short",   "style"),
    Output("dir-neutral", "style"),
    Input("dir-long",    "n_clicks"),
    Input("dir-short",   "n_clicks"),
    Input("dir-neutral", "n_clicks"),
    prevent_initial_call=True,
)
def select_direction(_l, _s, _n):
    ctx = callback_context
    if not ctx.triggered:
        return no_update, no_update, no_update, no_update
    btn = ctx.triggered[0]["prop_id"].split(".")[0]
    direction = btn.replace("dir-", "")
    sl, ss, sn = _dir_styles(direction)
    return direction, sl, ss, sn


# ── CSV upload callback ──────────────────────────────────────────────────────
@app.callback(
    Output("csv-upload-status", "children"),
    Input("csv-upload", "contents"),
    State("csv-upload", "filename"),
    prevent_initial_call=True,
)
def handle_csv_upload(contents, filename):
    if not contents:
        return no_update
    import base64, io as _io
    try:
        # Decode base64 data URI
        content_type, content_string = contents.split(",")
        decoded = base64.b64decode(content_string)
        # POST to backend
        # FIX (2026-07-28): this posted to /api/import/upload, which has no
        # matching backend route (confirmed via full route audit) -- every
        # CSV upload was silently 404ing, so nothing was ever actually
        # imported. The real, working endpoint is /api/import/upload-generic
        # in import_history_restore_api.py. Its response also uses different
        # key names than this code was reading (trades_imported, not
        # trades_closed; no broker_name field at all), so those are
        # corrected below too.
        resp = req.post(
            f"{BACKEND_HTTP}/api/import/upload-generic",
            files={"file": (filename, _io.BytesIO(decoded), "text/csv")},
            timeout=30,
        )
        if resp.ok:
            data = resp.json()
            a    = data.get("analysis", {})
            return html.Div([
                html.Span(f"{data.get('trades_imported',0)} trades imported · ",
                          style={"color":TEAL_DIM,"fontWeight":"800"}),
                html.Span(f"Win rate: {a.get('win_rate',0)}% · "
                          f"Total P&L: ${a.get('total_pnl',0):+,.2f}",
                          style={"color":WHITE}),
                html.Br(),
                html.Span("Switch to the Behavioral Intelligence tab to see your full profile.",
                          style={"color":WHITE,"fontSize":"11px"}),
            ])
        else:
            return f"Upload failed: {resp.text[:200]}"
    except Exception as e:
        return f"Error: {str(e)[:200]}"


if register_broker_bi_callbacks is not None:
    register_broker_bi_callbacks(app)


# ── Audio + Visual alert clientside callback ─────────────────────────────────
app.clientside_callback(
    """
    function(score, prev_score, alerts_on) {
        if (window.dash_clientside && window.dash_clientside.sigmalytic) {
            return window.dash_clientside.sigmalytic.fireAlert(score, prev_score, alerts_on);
        }
        return [score, window.dash_clientside.no_update];
    }
    """,
    Output("s-alert-score", "data"),
    Output("s-alert-banner", "data"),
    Input("s-live", "data"),
    State("s-alert-score", "data"),
    State("s-alerts-on", "data"),
)

@app.callback(
    Output("s-alerts-on", "data"),
    Output("btn-alerts-toggle", "children"),
    Output("btn-alerts-toggle", "style"),
    Input("btn-alerts-toggle", "n_clicks"),
    State("s-alerts-on", "data"),
    prevent_initial_call=True,
)
def toggle_alerts(n, currently_on):
    new_on = not currently_on
    label  = "ON"  if new_on else "OFF"
    style  = {"background":TEAL_GLOW,"border":f"1px solid {BORDER_T}","color":TEAL_DIM,
               "borderRadius":"20px","padding":"4px 12px","fontSize":"11px","fontWeight":"800","cursor":"pointer"}
    if not new_on:
        style.update({"background":"rgba(100,116,139,.12)","border":f"1px solid {BORDER}","color":WHITE})
    return new_on, label, style


@app.callback(Output("alert-banner", "children"),
              Output("alert-banner", "style"),
              Input("s-alert-banner", "data"),
              prevent_initial_call=True)
def show_alert_banner(banner):
    """
    Renders the visual half of "Visual + Audio Alerts" -- this panel's
    name implied both existed, but only the audio side (sigmaAlert in
    index_string) was ever built. A brief, auto-fading toast banner
    now shows the same score-tier labels alongside the sound:
      - Below 35: "Trap Door" (warning-style zone)
      - 55-79: "Score Tier B — Audio Active"
      - 80+: "Score Tier A — Audio Active"
    """
    if not banner:
        return no_update, {"display": "none"}

    level = banner.get("level")
    text = banner.get("text", "")
    ts = banner.get("ts", 0)

    if level == "A":
        color, glow = TEAL_DIM, "rgba(45,143,111,.9)"
    elif level == "B":
        color, glow = BLUE_DIM, "rgba(59,130,246,.9)"
    else:  # "warn" / Trap Door
        color, glow = RED_DIM, "rgba(239,68,68,.9)"

    outer_style = {"position": "fixed", "top": "18px", "left": "0", "width": "100%",
                   "textAlign": "center", "zIndex": 99999, "pointerEvents": "none"}
    inner_style = {
        "display": "inline-block",
        "background": NAVY_CARD, "border": f"2px solid {color}",
        "borderRadius": "14px", "padding": "14px 28px", "color": color,
        "fontSize": "15px", "fontWeight": "900", "letterSpacing": ".04em",
        "boxShadow": f"0 8px 32px {glow}",
        "animation": "sigmaAlertToast 4s ease-in-out forwards",
    }
    # key forces React to genuinely unmount and remount this specific
    # inner element on every new alert (even repeats of the same
    # level within the same window), so the CSS animation applied to
    # it reliably restarts each time rather than silently no-op'ing
    # on an element React decides to reuse.
    return html.Div(text, key=str(ts), style=inner_style), outer_style


@app.callback(Output("auth-overlay","style"),
              Input("s-session","data"))
def route_page(session):
    overlay_base = {"position":"fixed","top":0,"left":0,"right":0,"bottom":0,
                    "zIndex":9999,"background":NAVY,"overflowY":"auto"}
    hidden = {"display":"none"}
    if session and session.get("user_id"):
        return hidden
    return overlay_base

@app.callback(Output("login-section","style"), Output("signup-section","style"), Output("forgot-section","style"),
              Input("goto-signup-btn","n_clicks"), Input("goto-login-btn","n_clicks"),
              Input("goto-forgot-btn","n_clicks"), Input("goto-login-from-forgot-btn","n_clicks"),
              prevent_initial_call=True)
def toggle_auth_section(to_signup, to_login, to_forgot, to_login2):
    ctx = callback_context
    if not ctx.triggered: return no_update, no_update, no_update
    trigger = ctx.triggered[0]["prop_id"].split(".")[0]
    if trigger == "goto-signup-btn":
        return {"display":"none"}, {"display":"block"}, {"display":"none"}
    if trigger == "goto-forgot-btn":
        return {"display":"none"}, {"display":"none"}, {"display":"block"}
    # goto-login-btn or goto-login-from-forgot-btn -- both go back to Sign In
    return {"display":"block"}, {"display":"none"}, {"display":"none"}


@app.callback(Output("forgot-message","children"),
              Input("forgot-submit-btn","n_clicks"),
              State("forgot-email","value"),
              prevent_initial_call=True)
def handle_forgot_password(n_clicks, email):
    if not email:
        return "Please enter your email address."

    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        return "Password reset is not configured on this server. Contact support."

    import requests as _req
    try:
        r = _req.post(
            f"{SUPABASE_URL}/auth/v1/recover",
            headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
            json={"email": email, "options": {"redirect_to": FRONTEND_URL}},
            timeout=10,
        )
        # Supabase returns 200 regardless of whether the email exists, by
        # design (prevents leaking which emails are registered) -- so a
        # generic success message here is correct, not a bug.
        if r.ok:
            return f"If an account exists for {email}, a reset link has been sent. Check your inbox."
        return f"Could not send reset email (error {r.status_code}). Please try again."
    except Exception as exc:
        return f"Could not reach the reset service: {exc}"


@app.callback(Output("login-section","style", allow_duplicate=True),
              Output("signup-section","style", allow_duplicate=True),
              Output("forgot-section","style", allow_duplicate=True),
              Output("set-password-section","style"),
              Input("s-recovery-token","data"),
              prevent_initial_call=True)
def show_set_password_section(recovery_token):
    if not recovery_token:
        return no_update, no_update, no_update, no_update
    # A recovery token was found in the URL -- hide every other auth
    # section and show only the set-new-password form.
    return {"display":"none"}, {"display":"none"}, {"display":"none"}, {"display":"block"}


@app.callback(Output("set-password-message","children"),
              Output("s-session","data", allow_duplicate=True),
              Output("s-page","data", allow_duplicate=True),
              Input("set-password-btn","n_clicks"),
              State("set-password-new","value"),
              State("s-recovery-token","data"),
              prevent_initial_call=True)
def handle_set_new_password(n_clicks, new_password, recovery_token):
    if not new_password or len(new_password) < 6:
        return "Password must be at least 6 characters.", no_update, no_update

    if not recovery_token:
        return "Recovery link has expired or is invalid. Please request a new one.", no_update, no_update

    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        return "Password reset is not configured on this server. Contact support.", no_update, no_update

    import requests as _req
    auth_headers = {
        "apikey": SUPABASE_ANON_KEY,
        "Authorization": f"Bearer {recovery_token}",
        "Content-Type": "application/json",
    }
    try:
        r = _req.put(
            f"{SUPABASE_URL}/auth/v1/user",
            headers=auth_headers,
            json={"password": new_password},
            timeout=10,
        )
        if not r.ok:
            return f"Could not set new password (error {r.status_code}). The link may have expired -- request a new one.", no_update, no_update

        # Password updated -- the recovery token is itself a valid access
        # token, so log the user straight into the app rather than making
        # them re-enter the password they just set.
        user = r.json() or {}
        return ("", {
            "user_id": user.get("id", ""),
            "email": user.get("email", ""),
            "access_token": recovery_token,
            "is_demo": False,
        }, "app")

    except Exception as exc:
        return f"Could not reach the reset service: {exc}", no_update, no_update

@app.callback(Output("s-session","data"),Output("s-page","data"),
              Output("login-error","children"), Output("signup-error","children"),
              Input("login-btn","n_clicks"),Input("demo-btn","n_clicks"),
              Input("signup-btn","n_clicks"),
              State("login-email","value"),State("login-password","value"),
              State("signup-email","value"),State("signup-password","value"),
              State("signup-agree-terms","value"),
              prevent_initial_call=True)
def handle_auth(login_clicks, demo_clicks, signup_clicks,
                login_email, login_password, signup_email, signup_password,
                signup_agree_terms):
    ctx = callback_context
    if not ctx.triggered: return no_update, no_update, no_update, no_update
    trigger = ctx.triggered[0]["prop_id"].split(".")[0]

    if trigger == "demo-btn":
        return {
            "user_id": "demo_user_001",
            "email": "demo@sigmalytic.com",
            "is_demo": True,
            "plan": "elite",
            "plan_name": "Elite Trader",
            "features": {
                "radar_limit": 9999,
                "delayed_data": False,
                "delay_minutes": 0,
                "alerts": True,
                "sms_limit": -1,
                "live_data": True,
                "intelligence": True,
                "composite_score_only": False,
            }
        }, "app", "", ""

    if trigger == "login-btn":
        if not login_email or not login_password:
            return no_update, no_update, "Please enter both email and password.", no_update

        if not SUPABASE_URL or not SUPABASE_ANON_KEY:
            return (no_update, no_update,
                    "Sign-in is not configured on this server. Try Demo mode, or contact support.",
                    no_update)

        import requests as _req
        try:
            r = _req.post(
                f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
                headers={"apikey":SUPABASE_ANON_KEY,"Content-Type":"application/json"},
                json={"email":login_email,"password":login_password}, timeout=10,
            )
            if r.ok:
                data = r.json()
                user = data.get("user",{})
                return ({"user_id":user.get("id",""),"email":user.get("email",""),
                        "access_token":data.get("access_token",""),"is_demo":False}, "app",
                        "", no_update)

            # Non-ok response: show a real reason instead of silently doing nothing.
            if r.status_code in (400, 401, 422):
                msg = "Incorrect email or password."
            else:
                msg = f"Sign-in failed (error {r.status_code}). Please try again."
            return no_update, no_update, msg, no_update

        except Exception as exc:
            return no_update, no_update, f"Could not reach the sign-in service: {exc}", no_update

    if trigger == "signup-btn":
        if not signup_email or not signup_password:
            return no_update, no_update, no_update, "Please enter both email and password."

        if not signup_agree_terms or "agreed" not in signup_agree_terms:
            return (no_update, no_update, no_update,
                    "Please agree to the Terms of Service and Privacy Policy to create an account.")

        if not SUPABASE_URL or not SUPABASE_ANON_KEY:
            return (no_update, no_update, no_update,
                    "Sign-up is not configured on this server. Try Demo mode, or contact support.")

        import requests as _req
        try:
            r = _req.post(
                f"{SUPABASE_URL}/auth/v1/signup",
                headers={"apikey":SUPABASE_ANON_KEY,"Content-Type":"application/json"},
                json={"email":signup_email,"password":signup_password}, timeout=10,
            )
            if r.ok:
                data = r.json()
                user = data.get("user",{})
                return ({"user_id":user.get("id",""),"email":user.get("email",""),
                        "access_token":data.get("access_token",""),"is_demo":False}, "app",
                        no_update, "")

            if r.status_code in (400, 422):
                msg = "Could not create account. That email may already be registered."
            else:
                msg = f"Sign-up failed (error {r.status_code}). Please try again."
            return no_update, no_update, no_update, msg

        except Exception as exc:
            return no_update, no_update, no_update, f"Could not reach the sign-up service: {exc}"

    return no_update, no_update, no_update, no_update

# ── Main app callbacks ────────────────────────────────────────────────────────



@app.callback(
    Output("s-session", "data", allow_duplicate=True),
    Output("url", "href"),
    Input("btn-logout", "n_clicks"),
    prevent_initial_call=True,
)
def logout(n):
    if n:
        return None, "/"
    return no_update, no_update



@app.callback(
    Output("jrn-submit-result", "children"),
    Input("jrn-submit", "n_clicks"),
    State("jrn-symbol", "value"),
    State("jrn-entry-date", "value"),
    State("jrn-entry-price", "value"),
    State("jrn-shares", "value"),
    State("jrn-direction", "value"),
    State("jrn-tier", "value"),
    State("jrn-notes", "value"),
    State("jrn-portfolio-value", "value"),
    State("jrn-stop-loss", "value"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def handle_journal_submit(
    n_clicks,
    symbol,
    entry_date,
    entry_price,
    shares,
    direction,
    tier,
    notes,
    portfolio_value,
    stop_loss,
    session,
):
    if not n_clicks:
        return no_update

    symbol = (symbol or "").strip().upper()
    direction = (direction or "LONG").strip().upper()
    tier = tier or "MANUAL"
    notes = (notes or "").strip()

    if not symbol:
        return note_box("Journal entry blocked: symbol is required.", "yellow")

    if direction not in {"LONG", "SHORT"}:
        return note_box("Journal entry blocked: direction must be LONG or SHORT.", "yellow")

    if not entry_date:
        return note_box("Journal entry blocked: entry date is required.", "yellow")

    try:
        entry_price = float(entry_price)
        shares = float(shares)
        portfolio_value = float(portfolio_value or 0)
    except Exception:
        return note_box("Journal entry blocked: entry price, shares, and portfolio value must be numeric.", "yellow")

    if entry_price <= 0:
        return note_box("Journal entry blocked: entry price must be greater than zero.", "yellow")

    if shares <= 0:
        return note_box("Journal entry blocked: shares must be greater than zero.", "yellow")

    if stop_loss not in (None, ""):
        try:
            stop_loss = float(stop_loss)
        except Exception:
            return note_box("Journal entry blocked: stop loss must be numeric.", "yellow")
        if stop_loss <= 0:
            return note_box("Journal entry blocked: stop loss must be greater than zero.", "yellow")
    else:
        stop_loss = None

    payload = {
        "symbol": symbol,
        "entry_date": entry_date,
        "entry_price": entry_price,
        "shares": shares,
        "direction": direction,
        "signal_id": None,
        "campaign_id": "manual_journal_entry",
        "tier": tier,
        "notes": notes,
        "portfolio_value": portfolio_value,
        "stop_loss": stop_loss,
    }

    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/journal/entry",
            json=payload,
            headers=_auth_headers(session),
            timeout=20,
        )
        try:
            resp = r.json()
        except Exception:
            resp = {"raw": r.text}
    except Exception as exc:
        return note_box(
            f"Journal entry failed: request exception: {type(exc).__name__}: {exc}",
            "yellow",
        )

    if r.status_code >= 200 and r.status_code < 300 and isinstance(resp, dict) and resp.get("ok"):
        journal_id = resp.get("journal_id", "")
        return html.Div([
            note_box(f"Journal entry saved for {symbol}. Journal ID: {journal_id}. Auto-refreshing journal table.", "green"),
            dcc.Interval(id="jrn-entry-auto-refresh", interval=1500, n_intervals=0, max_intervals=1),
        ])

    detail = resp.get("detail") if isinstance(resp, dict) else None
    error = resp.get("error") if isinstance(resp, dict) else None
    raw = resp.get("raw") if isinstance(resp, dict) else None
    return note_box(f"Journal entry failed: HTTP {r.status_code}: " + str(detail or error or raw or resp), "yellow")


@app.callback(
    Output("jrn-exit-result", "children"),
    Input("jrn-exit-submit", "n_clicks"),
    State("jrn-exit-id", "value"),
    State("jrn-exit-date", "value"),
    State("jrn-exit-price", "value"),
    State("jrn-exit-reason", "value"),
    State("jrn-exit-notes", "value"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def handle_journal_exit(
    n_clicks,
    journal_id,
    exit_date,
    exit_price,
    exit_reason,
    notes,
    session,
):
    if not n_clicks:
        return no_update

    journal_id = (journal_id or "").strip()
    exit_reason = (exit_reason or "MANUAL").strip().upper()
    notes = (notes or "").strip()

    if not journal_id:
        return note_box("Journal exit blocked: select an open journal trade.", "yellow")

    if not exit_date:
        return note_box("Journal exit blocked: exit date is required.", "yellow")

    try:
        exit_price = float(exit_price)
    except Exception:
        return note_box("Journal exit blocked: exit price must be numeric.", "yellow")

    if exit_price <= 0:
        return note_box("Journal exit blocked: exit price must be greater than zero.", "yellow")

    payload = {
        "exit_date": exit_date,
        "exit_price": exit_price,
        "exit_reason": exit_reason,
        "notes": notes,
    }

    try:
        r = req.post(
            f"{BACKEND_HTTP}/api/journal/exit/{journal_id}",
            json=payload,
            headers=_auth_headers(session),
            timeout=20,
        )
        try:
            resp = r.json()
        except Exception:
            resp = {"raw": r.text}
    except Exception as exc:
        return note_box(
            f"Journal exit failed: request exception: {type(exc).__name__}: {exc}",
            "yellow",
        )

    if r.status_code >= 200 and r.status_code < 300 and isinstance(resp, dict) and resp.get("ok"):
        return html.Div([
            note_box(f"Journal exit saved for {journal_id}. Auto-refreshing journal table.", "green"),
            dcc.Interval(id="jrn-exit-auto-refresh", interval=1500, n_intervals=0, max_intervals=1),
        ])

    detail = resp.get("detail") if isinstance(resp, dict) else None
    error = resp.get("error") if isinstance(resp, dict) else None
    raw = resp.get("raw") if isinstance(resp, dict) else None
    return note_box(f"Journal exit failed: HTTP {r.status_code}: " + str(detail or error or raw or resp), "yellow")


@app.callback(
    Output("jrn-edit-result", "children"),
    Input("jrn-edit-submit", "n_clicks"),
    State("jrn-edit-id", "value"),
    State("jrn-edit-symbol", "value"),
    State("jrn-edit-direction", "value"),
    State("jrn-edit-entry-date", "value"),
    State("jrn-edit-entry-price", "value"),
    State("jrn-edit-shares", "value"),
    State("jrn-edit-stop-loss", "value"),
    State("jrn-edit-notes", "value"),
    State("s-session", "data"),
    prevent_initial_call=True,
)
def handle_journal_edit_submit(
    n_clicks,
    journal_id,
    symbol,
    direction,
    entry_date,
    entry_price,
    shares,
    stop_loss,
    notes,
    session,
):
    """
    Self-service edit: only fields the person actually filled in are
    sent. An empty/untouched field means "leave this alone" -- the
    backend's PATCH /api/journal/entry/{id} (update_trade_entry) only
    updates fields it receives, so this is a deliberately partial
    payload, not a full re-submission of the entry.
    """
    if not n_clicks:
        return no_update

    journal_id = (journal_id or "").strip()
    if not journal_id:
        return note_box("Edit blocked: select a journal entry to edit.", "yellow")

    payload = {}

    if symbol and symbol.strip():
        payload["symbol"] = symbol.strip().upper()

    if direction:
        direction = direction.strip().upper()
        if direction not in {"LONG", "SHORT"}:
            return note_box("Edit blocked: direction must be LONG or SHORT.", "yellow")
        payload["direction"] = direction

    if entry_date:
        payload["entry_date"] = entry_date

    if entry_price not in (None, ""):
        try:
            entry_price = float(entry_price)
        except Exception:
            return note_box("Edit blocked: entry price must be numeric.", "yellow")
        if entry_price <= 0:
            return note_box("Edit blocked: entry price must be greater than zero.", "yellow")
        payload["entry_price"] = entry_price

    if shares not in (None, ""):
        try:
            shares = int(float(shares))
        except Exception:
            return note_box("Edit blocked: shares must be numeric.", "yellow")
        if shares <= 0:
            return note_box("Edit blocked: shares must be greater than zero.", "yellow")
        payload["shares"] = shares

    if stop_loss not in (None, ""):
        try:
            stop_loss = float(stop_loss)
        except Exception:
            return note_box("Edit blocked: stop loss must be numeric.", "yellow")
        if stop_loss <= 0:
            return note_box("Edit blocked: stop loss must be greater than zero.", "yellow")
        payload["stop_loss"] = stop_loss

    if notes and notes.strip():
        payload["notes"] = notes.strip()

    if not payload:
        return note_box("Edit blocked: fill in at least one field to change.", "yellow")

    try:
        r = req.patch(
            f"{BACKEND_HTTP}/api/journal/entry/{journal_id}",
            json=payload,
            headers=_auth_headers(session),
            timeout=20,
        )
        try:
            resp = r.json()
        except Exception:
            resp = {"raw": r.text}
    except Exception as exc:
        return note_box(
            f"Edit failed: request exception: {type(exc).__name__}: {exc}",
            "yellow",
        )

    if r.status_code >= 200 and r.status_code < 300 and isinstance(resp, dict) and resp.get("ok"):
        changed = ", ".join(sorted(payload.keys()))
        return html.Div([
            note_box(f"Journal entry {journal_id} updated ({changed}). Auto-refreshing journal table.", "green"),
            dcc.Interval(id="jrn-edit-auto-refresh", interval=1500, n_intervals=0, max_intervals=1),
        ])

    detail = resp.get("detail") if isinstance(resp, dict) else None
    error = resp.get("error") if isinstance(resp, dict) else None
    raw = resp.get("raw") if isinstance(resp, dict) else None
    return note_box(f"Edit failed: HTTP {r.status_code}: " + str(detail or error or raw or resp), "yellow")


# JOURNAL_AUTO_REFRESH_CLIENTSIDE_CALLBACK
app.clientside_callback(
    """
    function(entry_ticks, exit_ticks, edit_ticks) {
        const entry = entry_ticks || 0;
        const exit = exit_ticks || 0;
        const edit = edit_ticks || 0;
        if (entry > 0 || exit > 0 || edit > 0) {
            window.location.reload();
        }
        return "";
    }
    """,
    Output("jrn-auto-refresh-dummy", "children"),
    Input("jrn-entry-auto-refresh", "n_intervals"),
    Input("jrn-exit-auto-refresh", "n_intervals"),
    Input("jrn-edit-auto-refresh", "n_intervals"),
    prevent_initial_call=True,
)

if __name__ == "__main__":
    # URGENT REVERT (2026-08-06): threaded=True was added earlier
    # tonight as a "standard, low-risk fix" for the frontend being
    # single-threaded by default. A real OOM crash was then reported
    # on this exact service, timed directly after that change went
    # live. Reverting immediately -- same lesson as the backend's
    # earlier OOM crash tonight: stop a confirmed, active production
    # risk first, investigate the actual root cause properly second,
    # rather than assume a change was safe just because it's a
    # commonly-recommended pattern in general. The real, underlying
    # "one request blocks everyone" problem this was meant to fix is
    # real and still unsolved -- but a crashing service is strictly
    # worse than a slow one. See the follow-up investigation for
    # whether this was the genuine cause or a coincidence, before
    # re-attempting any concurrency fix here.
    try:
        import psutil as _psutil_startup, os as _os_startup
        _startup_rss_mb = _psutil_startup.Process(_os_startup.getpid()).memory_info().rss / (1024 * 1024)
        print(f"[MEM] STARTUP baseline: {_startup_rss_mb:.1f} MB RSS", flush=True)
    except Exception as _startup_mem_exc:
        print(f"[MEM] STARTUP: failed to read memory ({_startup_mem_exc})", flush=True)
    app.run(debug=False, host="0.0.0.0", port=8050)

# SIGMALYTIC_HIGH_CONTRAST_TEXT_PATCH
# Note: Opportunity Dashboard inline styles already force descriptive text to WHITE.
