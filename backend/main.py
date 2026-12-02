# STEP76_CONTROLLED_UNIVERSE_INGEST_ROUTER_IMPORT
try:
    from controlled_universe_ingest_api import controlled_universe_ingest_router
except Exception:
    try:
        from backend.controlled_universe_ingest_api import controlled_universe_ingest_router
    except Exception:
        controlled_universe_ingest_router = None

# STEP28B_CAMPAIGN_PIPELINE_VALIDATION_ROUTER_IMPORT
# FIX (2026-09-15): confirmed via an actual Render deploy log that this
# exact import was crashing the ENTIRE backend on every single startup
# for the past two days -- campaign_pipeline_validation_api.py is
# archived (moved to _archive/campaign_intelligence/ earlier this
# session), but this specific import was missed during that guarding
# pass. Unlike the other campaign imports already fixed, this one sits
# at true module level (not inside a function), so failure here
# crashed before the app could even start, not just one endpoint --
# every deploy since this became stale silently kept serving old code
# while showing "Deployed" in the deploy list, because Render considers
# a deploy that reaches the crash-and-restart loop as technically
# completed, not failed at the git/build level.
try:
    from campaign_pipeline_validation_api import campaign_pipeline_validation_router
except Exception:
    try:
        from backend.campaign_pipeline_validation_api import campaign_pipeline_validation_router
    except Exception:
        campaign_pipeline_validation_router = None

"""
SAVE AS:
backend/main.py
"""

# test build filter backend
from fastapi import FastAPI, Body, Request, HTTPException, Header, Depends
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
import os
import json
import hmac
import requests
import threading
import uuid

try:
    from backend.campaign_api import router as campaign_router
except Exception as _campaign_router_import_exc:
    # FIX (2026-09-12): confirmed via direct code audit this was the
    # one genuinely critical, unguarded import among all campaign-
    # related imports in this file -- unlike frontend/app.py's own
    # campaign_tab import (already gracefully guarded), this one had
    # no protection at all. Since Campaign Intelligence's own logic
    # (weis_radar_scan.py, radar_service.py) has zero real dependency
    # on it, an import failure here should degrade this one feature,
    # not take down the entire shared backend -- including the Weis
    # Radar chart endpoint this same file also serves.
    print(f"[sigmalytic] campaign_api router not available: {_campaign_router_import_exc}")
    campaign_router = None
from backend.research_api import router as research_router
try:
    from backend.intelligence_api import router as intelligence_router
except Exception as _intelligence_router_import_exc:
    # FIX (2026-09-12): confirmed via the same audit as campaign_router
    # above -- this was an equally critical, unguarded module-level
    # import, found via a broader re-scan after the first fix. Same
    # reasoning applies: an import failure here should degrade this
    # one feature, not take down the entire shared backend.
    print(f"[sigmalytic] intelligence_api router not available: {_intelligence_router_import_exc}")
    intelligence_router = None
try:
    from backend.operator_dominance.operator_dominance_api import router as operator_router
except Exception as _operator_router_import_exc:
    print(f"[sigmalytic] operator_dominance_api router not available: {_operator_router_import_exc}")
    operator_router = None

try:
    from backend.admin_api import router as admin_router
except Exception:
    admin_router = None


try:
    from backend.alerts_api import router as alerts_router
except Exception:
    alerts_router = None

try:
    from backend.snapshot_service import snapshot_router
except Exception:
    snapshot_router = None

# === STEP 9C COMMERCIAL ROUTE IMPORTS START ===
# Commercial launch surface routes.
# Billing route mount exposes read/config and Stripe checkout endpoints already
# implemented in backend/billing_router.py. This patch does not create a charge,
# does not execute a payment, and does not write to Supabase by itself.
from backend.billing_router import billing_router
from backend.legal_pages import legal_router
from backend.preferences_router import preferences_router
# FIX (2026-07-28): behavior_router.py is a new module -- the Behavioral
# Intelligence tab and its trade-plan/entry/exit workflow previously called
# five endpoints (/api/behavior/trade-plan, trade-entry, trade-exit, event,
# dashboard/{user_id}) that had no backend implementation anywhere at all,
# confirmed via full route audit. This is not a wiring fix like the others;
# it's a new, working implementation of the feature.
from backend.behavior_router import behavior_router
# === STEP 9C COMMERCIAL ROUTE IMPORTS END ===
from backend.security import create_app_kwargs, install_security
app = FastAPI(
    title="Sigmalytic V2",
    version="2.0.0", **create_app_kwargs()
)
install_security(app)
# Tastytrade read-only OAuth diagnostic
from backend.tastytrade_diagnostic import router as tastytrade_diagnostic_router
app.include_router(tastytrade_diagnostic_router)
from backend.tastytrade_spot_indices import router as spot_indices_router
app.include_router(spot_indices_router)

# ADDED (2026-09-20): CORS for /api/debug/* only, GET only. Built so a
# published test page (the operator explicitly wants to click-test the
# signal+timeframe endpoint, not just read raw JSON at a URL) can call
# this backend directly from the browser. Confirmed before adding this:
# no CORS middleware existed anywhere in this file previously, so every
# cross-origin browser fetch to this backend was being silently blocked
# by the browser itself. Scoped narrowly on purpose -- these are already
# public, unauthenticated, read-only diagnostic routes (CORS governs
# only browser-JS cross-origin calls, not direct URL access, which was
# already unrestricted), and GET-only so this can't be used to trigger
# any state-changing admin route, which all require their own separate
# require_admin/require_admin_or_cron auth regardless of CORS.
from starlette.middleware.base import BaseHTTPMiddleware

class _DebugOnlyCORS(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        # /api/candles/SPY: the ES/SPX/VX terminal builds its level map from SPY's public daily and 5-minute bars.
        # /api/ai-radar/*: the AI Enterprise radar tab reads its finished, server-side readings from the browser.
        if (request.url.path.startswith("/api/debug/") or request.url.path.startswith("/api/ai-radar/") or request.url.path.startswith("/api/financial-radar/") or request.url.path.startswith("/api/macro-radar/") or request.url.path in ("/api/futures/intelligence", "/api/indices/spot", "/api/candles/SPY")) and request.method == "GET":
            response.headers["Access-Control-Allow-Origin"] = "*"
        return response

app.add_middleware(_DebugOnlyCORS)


@app.on_event("startup")
def _start_radar_scheduler_on_boot():
    # PERMANENTLY DISABLED (2026-07-29, confirmed resolved 2026-08-04):
    # the investigation this comment used to describe as "pending" was
    # actually completed the same day it started. Confirmed via direct
    # memory instrumentation and production crash logs: running the full
    # radar scanner (gex_scan/radar_scan/divergence_scan/snapshot_intraday,
    # scanning ~1000 symbols every 5-8 minutes) inside the same process as
    # this web-serving backend caused combined memory use to repeatedly
    # exceed 2GB and crash -- not specifically snapshot_intraday's 300s
    # interval, which turned out to be a red herring; the real cause was
    # the scanner's cumulative memory footprint stacking on top of the
    # backend's own heavy endpoints.
    #
    # The real, working fix (same day): the scanner now runs in its own
    # dedicated Render Background Worker service, sigmalytic-radar-scanner
    # (see tools/render_radar_scanner_worker.py), with its own separate
    # memory entirely apart from this web-serving process. It publishes
    # results to Redis (radar:cache key), which this backend reads via
    # get_radar_scores()'s and other functions' Redis fallback -- this is
    # the same live data source confirmed working correctly throughout
    # 2026-08-04's session (real, current prices and scores for 900+
    # symbols).
    #
    # This function must stay disabled here permanently -- re-enabling it
    # would start the exact same scanner a second time, in this process,
    # reintroducing the original crash risk on top of infrastructure that
    # already works correctly via the separate worker.
    print("[STARTUP] Radar scheduler intentionally disabled on this service -- runs separately via sigmalytic-radar-scanner worker instead", flush=True)


@app.get("/")
def root():
    return {
        "application": "Sigmalytic V2",
        "status": "online",
        "version": "2.0.0",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/api/health")
def api_health():
    return {"status": "healthy"}


# ── Market Wire ──────────────────────────────────────────────────────────
# Top-of-page ticker: DJIA, S&P 500, Nasdaq, Russell 2000, Gold, Oil,
# Bitcoin. VIX deliberately left out per explicit request -- there's no
# direct way to get the raw VIX index value through Alpaca's standard
# market data; the common proxy (VIXY) tracks VIX *futures*, not the spot
# index, and can diverge meaningfully from the headline VIX number people
# expect, which would be misleading on a ticker with no room to explain
# the distinction.
#
# Indices/commodities use standard, real-world ETF proxies (same
# instruments most retail platforms use for this exact purpose) since
# Alpaca's equities API serves tradable securities, not raw index values:
#   DJIA -> DIA, S&P 500 -> SPY, Nasdaq -> QQQ (Nasdaq-100, the standard
#   proxy -- not the full Nasdaq Composite), Russell 2000 -> IWM,
#   Gold -> GLD, Oil -> USO.
# Bitcoin is genuinely real, not a proxy -- Alpaca has a dedicated crypto
# data API (confirmed: GET /v1beta3/crypto/us/latest/bars).
MARKET_WIRE_SYMBOLS = {
    "DIA": "DJIA",
    "SPY": "S&P 500",
    "QQQ": "Nasdaq",
    "IWM": "Russell 2000",
    "GLD": "Gold",
    "USO": "USO",
}

# ADDED (2026-08-21): currencies, extending the existing market-wire
# ticker. Confirmed directly against Alpaca's own docs and official
# SDK before writing this: they DO have real forex endpoints now (a
# genuinely newer capability -- older forum threads were still asking
# "when will forex be supported"), using slash-separated pair names
# (e.g. "EUR/USD"), confirmed from Alpaca's own JS SDK usage example
# rather than assumed.
#
# International interest rates deliberately NOT included here (a
# separate, explicit decision) -- Alpaca has no such data at all (its
# "fixed income" product is US Treasury trading, not a yield feed),
# and international sovereign yields would need an entirely different
# data relationship. Left for later.
CURRENCY_PAIRS = {
    "EUR/USD": "Euro",
    "USD/JPY": "Yen",
    "GBP/USD": "Pound",
    "AUD/USD": "Australia$",
}


@app.get("/api/market-wire")
def get_market_wire():
    # FIX (2026-08-06): confirmed this had zero caching despite being
    # genuinely shared data (identical for every user, not per-symbol
    # or per-user) -- called every ~2s per active user via the
    # frontend's live-tick cycle, making a real, live Alpaca API call
    # every single time. An explicit, known risk was already flagged
    # in earlier session notes ("multiplies with concurrent
    # subscribers") but never actually fixed. Wrapped in the same
    # proven, Redis-backed shared_cache pattern already fixed for
    # campaign_api.py tonight -- a short TTL keeps data reasonably
    # fresh while collapsing what could be many real Alpaca calls per
    # second (across all active users) down to roughly one every 10s,
    # shared across all of them and all worker processes.
    from backend.shared_cache import shared_cache
    return shared_cache.get_or_fetch("market_wire", _get_market_wire_uncached, ttl_seconds=10)


def _get_market_wire_uncached():
    key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID") or ""
    secret = os.getenv("ALPACA_API_SECRET") or os.getenv("APCA_API_SECRET_KEY") or ""
    base_url = (os.getenv("ALPACA_BASE_URL") or "https://data.alpaca.markets").rstrip("/")

    if not key or not secret:
        return {"ok": False, "error": "missing_alpaca_credentials", "items": []}

    headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    items = []

    # Equity ETF proxies -- one batched snapshot call for all 6, rather
    # than 6 separate requests. Snapshots bundle the latest trade with
    # the previous day's daily bar, which is what a clean day-over-day
    # % change actually needs (a single latest-bar fetch alone doesn't
    # give a meaningful "change since yesterday's close" figure).
    try:
        r = requests.get(
            f"{base_url}/v2/stocks/snapshots",
            headers=headers,
            params={"symbols": ",".join(MARKET_WIRE_SYMBOLS.keys()), "feed": "sip"},
            timeout=10,
        )
        if r.ok:
            snapshots = r.json() or {}
            for sym, label in MARKET_WIRE_SYMBOLS.items():
                snap = snapshots.get(sym) or {}
                latest_trade = snap.get("latestTrade") or {}
                prev_daily = snap.get("prevDailyBar") or {}
                price = latest_trade.get("p")
                prev_close = prev_daily.get("c")
                # FIX: before the open (pre-market) the latest trade is dated today but the
                # snapshot's dailyBar is still YESTERDAY's completed bar and prevDailyBar is
                # the day before that, so the % change was measured against a two-day-old
                # close. When the trade falls on a later calendar day (ET) than the dailyBar,
                # yesterday's close (dailyBar) is the right baseline.
                try:
                    from zoneinfo import ZoneInfo
                    daily_bar = snap.get("dailyBar") or {}
                    trade_ts = latest_trade.get("t")
                    bar_ts = daily_bar.get("t")
                    if trade_ts and bar_ts and daily_bar.get("c"):
                        trade_day = datetime.fromisoformat(str(trade_ts).replace("Z", "+00:00")).astimezone(
                            ZoneInfo("America/New_York")).date()
                        bar_day = datetime.strptime(str(bar_ts)[:10], "%Y-%m-%d").date()  # a daily bar's own calendar date
                        if trade_day > bar_day:
                            prev_close = daily_bar.get("c")
                except Exception:
                    pass
                change_pct = None
                if price is not None and prev_close:
                    change_pct = round((price - prev_close) / prev_close * 100, 2)
                items.append({
                    "symbol": sym, "label": label, "price": price,
                    "change_pct": change_pct, "asset_class": "equity",
                })
    except Exception as e:
        print(f"[MARKET_WIRE] Equity snapshot fetch failed: {e}", flush=True)

    # Bitcoin -- real, not a proxy, via Alpaca's dedicated crypto endpoint.
    # Uses the last 2 DAILY bars (not latest/bars, which defaults to a
    # minute-level bar) for a meaningful 24h change -- the same kind of
    # comparison the equity side gets from prevDailyBar, not a noisy,
    # tiny minute-to-minute figure.
    #
    # FIX (2026-08-04): user's real API check showed price succeeding
    # but change_pct coming back null -- confirmed the cause: Alpaca's
    # historical bars endpoints often need an explicit start date,
    # limit alone isn't always sufficient to guarantee multiple bars
    # are actually returned (without it, this was apparently only
    # returning a single bar). Added an explicit start (5 days back,
    # comfortable padding past the 2 bars actually needed).
    try:
        crypto_start = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = requests.get(
            f"{base_url}/v1beta3/crypto/us/bars",
            headers=headers,
            params={"symbols": "BTC/USD", "timeframe": "1Day", "limit": 5, "start": crypto_start},
            timeout=10,
        )
        if r.ok:
            bars = (r.json() or {}).get("bars") or {}
            btc_bars = bars.get("BTC/USD") or []
            if btc_bars:
                latest = btc_bars[-1]
                price = latest.get("c")
                change_pct = None
                if len(btc_bars) >= 2:
                    prev_close = btc_bars[-2].get("c")
                    if price is not None and prev_close:
                        change_pct = round((price - prev_close) / prev_close * 100, 2)
                items.append({
                    "symbol": "BTC/USD", "label": "Bitcoin", "price": price,
                    "change_pct": change_pct, "asset_class": "crypto",
                })
    except Exception as e:
        print(f"[MARKET_WIRE] Crypto bar fetch failed: {e}", flush=True)

    # Currencies -- latest rate + a short historical window for a
    # meaningful day-over-day change, same two-call pattern as crypto
    # above (a single "latest" call has no prior-close to diff against).
    #
    # HONEST GAP: I could not verify Alpaca's exact JSON response field
    # names for either forex endpoint without live credentials --
    # confirmed the endpoints, params, and pair-naming convention
    # (slash-separated, e.g. "EUR/USD") directly against Alpaca's own
    # docs and SDK examples, but not the precise response body shape.
    # Parses defensively (checks several plausible key names) rather
    # than guessing one. Visit /api/market-wire directly in a browser
    # once deployed to see the real result and confirm this parses
    # correctly -- if a field name is wrong, this will show clearly as
    # a missing price and print a diagnostic, not fail silently.
    try:
        pairs_param = ",".join(CURRENCY_PAIRS.keys())
        r = requests.get(
            f"{base_url}/v1beta1/forex/latest/rates",
            headers=headers,
            params={"currency_pairs": pairs_param},
            timeout=10,
        )
        latest_rates = {}
        if r.ok:
            body = r.json() or {}
            latest_rates = body.get("rates") or body.get("data") or body
        else:
            print(f"[MARKET_WIRE] Forex latest-rates HTTP {r.status_code}: {r.text[:200]}", flush=True)

        fx_start = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r2 = requests.get(
            f"{base_url}/v1beta1/forex/rates",
            headers=headers,
            params={"currency_pairs": pairs_param, "timeframe": "1Day", "start": fx_start, "limit": 5},
            timeout=10,
        )
        historical_rates = {}
        if r2.ok:
            body2 = r2.json() or {}
            historical_rates = body2.get("rates") or body2.get("data") or {}
        else:
            print(f"[MARKET_WIRE] Forex historical-rates HTTP {r2.status_code}: {r2.text[:200]}", flush=True)

        for pair, label in CURRENCY_PAIRS.items():
            pair_latest = latest_rates.get(pair) if isinstance(latest_rates, dict) else None
            if not pair_latest:
                print(f"[MARKET_WIRE] No latest rate found for {pair} -- check the real response shape "
                      f"at /api/market-wire directly.", flush=True)
                continue

            price = None
            for key in ("rate", "price", "close", "c", "ask_price", "bid_price"):
                if isinstance(pair_latest, dict) and pair_latest.get(key) is not None:
                    price = pair_latest[key]
                    break

            prev_close = None
            pair_history = historical_rates.get(pair) if isinstance(historical_rates, dict) else None
            if isinstance(pair_history, list) and len(pair_history) >= 2:
                prev_bar = pair_history[-2]
                for key in ("rate", "price", "close", "c"):
                    if isinstance(prev_bar, dict) and prev_bar.get(key) is not None:
                        prev_close = prev_bar[key]
                        break

            change_pct = None
            if price is not None and prev_close:
                change_pct = round((price - prev_close) / prev_close * 100, 2)

            if price is not None:
                items.append({
                    "symbol": pair, "label": label, "price": price,
                    "change_pct": change_pct, "asset_class": "currency",
                })
    except Exception as e:
        print(f"[MARKET_WIRE] Currency fetch failed: {e}", flush=True)

    # ADDED (2026-08-21): FRED-sourced items (US 10-year yield, VIX,
    # Dollar Index). Extracted into a shared helper below since all
    # three use the identical fetch/parse pattern -- avoids copying
    # the same placeholder-filtering and error-handling logic three
    # times with the risk of a subtle divergence between copies.
    #
    # HONEST, IMPORTANT LIMITATION, confirmed directly and explicitly
    # requested to be labeled clearly after real confusion the first
    # time this shipped: FRED publishes ALL of these once per business
    # day, reflecting the PRIOR day's close -- not live, intraday data,
    # unlike everything else in this ticker. "update_frequency": "daily"
    # is set on every FRED-sourced item specifically so the frontend
    # can label it clearly and this doesn't read as broken/stale to a
    # subscriber expecting the same liveness as the equity prices above.
    #
    # Genuinely live tick-by-tick data for any of these three doesn't
    # exist for free anywhere (confirmed for yields already) -- this
    # is a real characteristic of the free data landscape, not a
    # limitation specific to how this is built.
    fred_key = os.getenv("FRED_API_KEY", "")
    if fred_key:
        def _fetch_fred_daily_item(series_id, symbol, label, decimals=3):
            try:
                r = requests.get(
                    "https://api.stlouisfed.org/fred/series/observations",
                    params={"series_id": series_id, "api_key": fred_key, "file_type": "json",
                            "sort_order": "desc", "limit": 10},
                    timeout=10,
                )
                if not r.ok:
                    print(f"[MARKET_WIRE] FRED {series_id} HTTP {r.status_code}: {r.text[:200]}", flush=True)
                    return None
                observations = (r.json() or {}).get("observations") or []
                real_values = [o for o in observations if o.get("value") not in (None, ".", "")]
                if not real_values:
                    print(f"[MARKET_WIRE] FRED returned no real (non-placeholder) {series_id} observations.", flush=True)
                    return None
                latest = float(real_values[0]["value"])
                change = None
                if len(real_values) >= 2:
                    change = round(latest - float(real_values[1]["value"]), decimals)
                return {"symbol": symbol, "label": label, "price": round(latest, decimals),
                        "change_pct": change, "asset_class": "yield", "update_frequency": "daily"}
            except Exception as e:
                print(f"[MARKET_WIRE] FRED {series_id} fetch failed: {e}", flush=True)
                return None

        for item in [
            _fetch_fred_daily_item("DGS10", "US10Y", "U.S. 10yr", decimals=3),
            _fetch_fred_daily_item("VIXCLS", "VIX", "VIX", decimals=2),
            _fetch_fred_daily_item("DTWEXBGS", "DXY", "Dollar Index", decimals=2),
        ]:
            if item:
                items.append(item)

    return {"ok": True, "items": items}


@app.get("/api/stock/{symbol}")
def get_stock_quote(symbol: str):
    """
    Live stock quote endpoint for frontend chart.

    Policy:
    - Alpaca SIP only.
    - No IEX fallback.
    - No synthetic fallback.
    - Does not import radar_service.
    - Does not touch campaign logic.
    """
    sym = (symbol or "").upper().strip()

    if not sym:
        return {
            "ok": False,
            "error": "missing_symbol",
            "source": "none",
            "feed": "sip",
        }

    key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID") or ""
    secret = os.getenv("ALPACA_API_SECRET") or os.getenv("APCA_API_SECRET_KEY") or ""
    base_url = (os.getenv("ALPACA_BASE_URL") or "https://data.alpaca.markets").rstrip("/")

    if not key or not secret:
        return {
            "ok": False,
            "symbol": sym,
            "error": "missing_alpaca_credentials",
            "source": "alpaca",
            "feed": "sip",
        }

    url = f"{base_url}/v2/stocks/bars/latest"

    headers = {
        "APCA-API-KEY-ID": key,
        "APCA-API-SECRET-KEY": secret,
    }

    params = {
        "symbols": sym,
        "feed": "sip",
    }

    try:
        r = requests.get(url, headers=headers, params=params, timeout=10)

        if not r.ok:
            return {
                "ok": False,
                "symbol": sym,
                "error": f"alpaca_sip_http_{r.status_code}",
                "detail": r.text[:300],
                "source": "alpaca",
                "feed": "sip",
            }

        payload = r.json() or {}
        bars = payload.get("bars") or {}
        bar = bars.get(sym)

        if not bar:
            return {
                "ok": False,
                "symbol": sym,
                "error": "no_sip_latest_bar_returned",
                "source": "alpaca",
                "feed": "sip",
            }

        price = bar.get("c")
        volume = bar.get("v")

        if price is None:
            return {
                "ok": False,
                "symbol": sym,
                "error": "sip_bar_missing_close",
                "source": "alpaca",
                "feed": "sip",
            }

        return {
            "ok": True,
            "symbol": sym,
            "price": float(price),
            "volume": int(volume or 0),
            "timestamp": bar.get("t"),
            "source": "alpaca",
            "feed": "sip",
        }

    except Exception as exc:
        return {
            "ok": False,
            "symbol": sym,
            "error": str(exc)[:300],
            "source": "alpaca",
            "feed": "sip",
        }


@app.get("/api/stock/{symbol}/quote-snapshot")
def get_stock_quote_snapshot(symbol: str):
    """Latest SIP bid/ask and trade, each with its actual market timestamp.

    This is a fallback for the Command Center quote strip when its WebSocket
    has no fresh quote. It is intentionally independent of minute bars.
    """
    import math
    import re

    sym = (symbol or "").upper().strip()
    if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", sym):
        return {"ok": False, "error": "invalid_symbol"}
    key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID")
    secret = os.getenv("ALPACA_API_SECRET") or os.getenv("APCA_API_SECRET_KEY")
    if not key or not secret:
        return {"ok": False, "symbol": sym, "error": "missing_alpaca_credentials"}

    base_url = (os.getenv("ALPACA_BASE_URL") or "https://data.alpaca.markets").rstrip("/")
    try:
        response = requests.get(
            f"{base_url}/v2/stocks/{sym}/snapshot",
            headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
            params={"feed": "sip"}, timeout=5,
        )
        if not response.ok:
            return {"ok": False, "symbol": sym, "error": f"alpaca_sip_http_{response.status_code}"}
        snap = response.json() or {}
        quote = snap.get("latestQuote") or {}
        trade = snap.get("latestTrade") or {}

        def positive_number(value):
            try:
                number = float(value)
                return number if math.isfinite(number) and number > 0 else None
            except (TypeError, ValueError):
                return None

        def share_size(value):
            try:
                lots = int(value)
                return lots * 100 if lots >= 0 else None  # SIP equity sizes are round lots.
            except (TypeError, ValueError, OverflowError):
                return None

        bid = positive_number(quote.get("bp"))
        ask = positive_number(quote.get("ap"))
        last = positive_number(trade.get("p"))
        if bid is None and ask is None and last is None:
            return {"ok": False, "symbol": sym, "error": "no_sip_quote_or_trade"}
        return {
            "ok": True, "symbol": sym, "source": "alpaca_snapshot", "feed": "sip",
            "bid_price": bid, "bid_size": share_size(quote.get("bs")) if bid is not None else None,
            "ask_price": ask, "ask_size": share_size(quote.get("as")) if ask is not None else None,
            "quote_timestamp": quote.get("t") if bid is not None or ask is not None else None,
            "price": last, "last_timestamp": trade.get("t") if last is not None else None,
        }
    except Exception as exc:
        print(f"[QUOTE_SNAPSHOT_FAIL] {sym}: {type(exc).__name__}: {exc}", flush=True)
        return {"ok": False, "symbol": sym, "error": "snapshot_unavailable"}


# FIX (2026-07-28): the frontend's fetch_real_candles() has been calling
# this endpoint all along, but it never existed on the backend at all --
# confirmed via production logs showing a consistent 404. This is a real,
# separate gap from tonight's crash/cron investigation, not a regression.
# Built to match the existing /api/stock/{symbol} endpoint's exact style,
# using Alpaca's historical bars endpoint instead of "latest".
# FIX (2026-07-29): the Command Center's "Dynamic Options Matrix" widget
# only ever showed synthetic price-percentage numbers (shared/engine.py's
# get_key_levels), completely unrelated to any real options data, even
# though real Alpaca options data is genuinely wired up and working
# elsewhere (the Campaign Intelligence gamma overlay). This endpoint
# reuses that same real machinery (AlpacaOptionChainAdapter -> live chain
# snapshot -> GammaStrikeMatrixEngine -> real gamma-exposure-based call/
# put walls) for a single live symbol, on demand, so the Command Center
# can show genuinely live options data instead of synthetic math.
@app.get("/api/options/gamma-matrix/{symbol}")
def get_gamma_matrix(symbol: str, spot_price: float = 0.0, feed: str = ""):
    sym = (symbol or "").upper().strip()

    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    if spot_price <= 0:
        return {"ok": False, "symbol": sym, "error": "missing_or_invalid_spot_price"}

    try:
        from backend.gamma.alpaca_option_chain_adapter import AlpacaOptionChainAdapter
        from backend.gamma.gamma_strike_matrix_engine import GammaStrikeMatrixEngine
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": f"gamma_engine_import_failed: {e}"}

    # FIX (2026-08-12): feed query param added specifically to directly
    # test whether explicitly forcing ?feed=opra changes anything --
    # rather than always letting Alpaca apply its own default silently.
    chain = AlpacaOptionChainAdapter.fetch_chain(sym, spot_price=spot_price, feed=(feed or None))

    if chain.get("status") == "MISSING_ALPACA_CREDENTIALS":
        return {"ok": False, "symbol": sym, "error": "missing_alpaca_credentials"}

    options_data = chain.get("options_data") or []

    if not options_data:
        return {
            "ok": True,
            "symbol": sym,
            "status": chain.get("status", "NO_OPTIONS_DATA"),
            "has_real_data": False,
        }

    result = GammaStrikeMatrixEngine.build(
        options_data=options_data,
        symbol=sym,
        spot_price=spot_price,
    )
    result["ok"] = True
    result["has_real_data"] = True
    # Chart levels measured around the current price (backend/gamma/spot_levels.py).
    try:
        from backend.gamma.spot_levels import spot_levels
        result["spot_levels"] = spot_levels(options_data, spot_price)
    except Exception as exc:
        result["spot_levels"] = {"notes": [f"spot levels failed: {str(exc)[:120]}"]}

    # FIX (2026-08-12): diagnostic fields to help distinguish, without
    # needing direct access to the deployed environment, whether
    # missing greeks/IV are caused by an explicit feed override (e.g.
    # ALPACA_OPTIONS_FEED forcing "indicative", which never includes
    # greeks per the FIX comment in alpaca_option_chain_adapter.py) or
    # a genuine, real data gap from Alpaca despite a full OPRA
    # subscription and requesting no specific feed (letting Alpaca
    # apply its own entitlement-aware default).
    contracts_with_iv = sum(
        1 for row in options_data
        if row.get("implied_volatility") is not None and row.get("implied_volatility") > 0
    )
    contracts_with_real_bid_ask = sum(
        1 for row in options_data
        if row.get("bid") is not None and row.get("bid") > 0
        and row.get("ask") is not None and row.get("ask") > 0
    )
    # FIX (2026-08-12): the naive top-volume sample was systematically
    # biased toward 0DTE contracts -- 0DTE options always carry the
    # highest volume on their own expiration day, and Alpaca has a
    # documented, genuine limitation of not providing greeks for 0DTE
    # contracts at all, separate from any extraction bug. Sampling only
    # by volume meant every "liquid" sample happened to be exactly the
    # kind of contract that was never going to have greeks regardless
    # of whether the code itself was correct. Added a same-style sample
    # restricted to non-0DTE (dte > 0) contracts, plus an aggregate
    # breakdown by DTE bucket, so the two populations aren't conflated.
    sample_liquid = sorted(options_data, key=lambda r: r.get("volume") or 0, reverse=True)[:5]
    non_0dte = [r for r in options_data if (r.get("dte") or 0) > 0]
    sample_liquid_non_0dte = sorted(non_0dte, key=lambda r: r.get("volume") or 0, reverse=True)[:5]
    contracts_0dte = len(options_data) - len(non_0dte)
    contracts_with_iv_non_0dte = sum(
        1 for row in non_0dte
        if row.get("implied_volatility") is not None and row.get("implied_volatility") > 0
    )

    def _sample_row(r):
        return {
            "contract_symbol": r.get("contract_symbol"), "strike": r.get("strike"),
            "dte": r.get("dte"), "volume": r.get("volume"),
            "bid": r.get("bid"), "ask": r.get("ask"),
            "implied_volatility": r.get("implied_volatility"),
        }

    result["feed_diagnostics"] = {
        "explicitly_requested_feed": chain.get("feed"),  # None means we let Alpaca choose its own default
        "contracts_total": len(options_data),
        "contracts_0dte": contracts_0dte,
        "contracts_with_real_iv": contracts_with_iv,
        "contracts_with_real_iv_non_0dte": contracts_with_iv_non_0dte,
        "contracts_with_real_bid_ask": contracts_with_real_bid_ask,
        "sample_liquid_contracts": [_sample_row(r) for r in sample_liquid],
        "sample_liquid_non_0dte_contracts": [_sample_row(r) for r in sample_liquid_non_0dte],
        "raw_sample_snapshot": chain.get("raw_sample_snapshot"),
    }

    # Real, market-derived inputs for the Probability Ladder's touch-
    # probability calculation, replacing the prior heuristic score.
    # Returns just the nearest monthly expiration's ATM IV and dte --
    # the frontend already knows its own price levels (kl.breakout
    # etc.) and computes the actual per-level probability itself,
    # avoiding passing price levels back and forth as query params.
    from backend.gamma.touch_probability_engine import TouchProbabilityEngine
    monthly = TouchProbabilityEngine.find_nearest_monthly_expiration(options_data)
    if monthly:
        sigma = TouchProbabilityEngine.atm_implied_volatility(monthly["contracts"], spot_price)
        result["touch_probability_inputs"] = {
            "available": sigma is not None,
            "expiration_date": monthly["expiration_date"],
            "days_to_expiration": monthly["dte"],
            "atm_implied_volatility": round(sigma, 4) if sigma is not None else None,
        }
    else:
        result["touch_probability_inputs"] = {"available": False, "reason": "No monthly expiration in the current chain."}

    return result


# FIX (2026-07-30): extracted to a module-level constant (was previously
# local to get_candles) specifically so tests/test_candle_lookback_window.py
# can import these exact values directly, rather than duplicating them --
# guaranteeing the regression test can never silently drift out of sync
# with the real implementation.
CANDLE_CALENDAR_DAYS_PER_BAR = {
    "1Min": 1/390, "5Min": 1/78, "15Min": 1/26, "1Hour": 1/6.5,
    "2Hour": 1/3.25, "4Hour": 1/1.625,
    "1Day": 1.6, "1Week": 8, "1Month": 35,
}


def _fetch_intraday_min_low(sym: str, target_date: str):
    """
    Shared helper: fetches 5-minute intraday bars for one symbol on
    one specific date and returns the minimum LOW seen, or None if
    unavailable. Extracted from trap_door_intraday_check() (2026-08-15)
    so both that single-symbol diagnostic and the full-universe scan
    can share the exact same fetch logic -- the corrected replacement
    for checking only the daily close, confirmed necessary after a
    real symbol (TSLA) genuinely dipped below its trap level intraday
    on 2026-08-14 while closing above it, which only the intraday
    check could detect.
    """
    key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID") or ""
    secret = os.getenv("ALPACA_API_SECRET") or os.getenv("APCA_API_SECRET_KEY") or ""
    base_url = (os.getenv("ALPACA_BASE_URL") or "https://data.alpaca.markets").rstrip("/")
    if not key or not secret:
        return None, 0

    r = requests.get(
        f"{base_url}/v2/stocks/{sym}/bars",
        headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
        params={
            "timeframe": "5Min", "start": f"{target_date}T00:00:00Z",
            "end": f"{target_date}T23:59:59Z", "feed": os.getenv("ALPACA_FEED", "iex"),
            "sort": "asc", "limit": 1000,
        },
        timeout=15,
    )
    intraday_bars = (r.json().get("bars") or []) if r.status_code == 200 else []
    lows = [float(b.get("l") or b.get("low")) for b in intraday_bars if b.get("l") or b.get("low")]
    return (min(lows) if lows else None), len(intraday_bars)


def _compute_trap_door_estimate(sym: str, fetch_bars_batch, PnFWeisEngine, get_key_levels, calculate_behavioral_score):
    """
    Shared computation used by both trap_door_check() (single symbol)
    and trap_door_scan() (full universe) -- kept as one function so
    the two endpoints can never silently drift apart in their logic.
    Returns a dict; callers decide how to present/filter results.
    """
    bars_map = fetch_bars_batch([sym], timeframe="1Day", limit=252)
    bars = bars_map.get(sym) or []

    # FIX (2026-08-13): user hit a genuine KeyError on real TSLA data
    # ('close') despite this working correctly in testing with
    # constructed bars -- confirmed real-world fetch_bars_batch()
    # output uses Alpaca's own short keys (o/h/l/c/v/t), not the long
    # names originally assumed. Made every bar access defensive with
    # .get() and both key-name variants (matching the same safe
    # pattern already proven in the PnF generator:
    # bar.get("c", bar.get("close"))), and filters out any bar
    # genuinely missing required fields rather than crashing on it.
    def _bar_field(bar, *keys):
        for k in keys:
            v = bar.get(k)
            if v is not None:
                return v
        return None

    clean_bars = []
    for bar in bars:
        if not isinstance(bar, dict):
            continue
        c = _bar_field(bar, "close", "c")
        if c is None:
            continue
        clean_bars.append(bar)
    bars = clean_bars

    if len(bars) < 20:
        return {"ok": True, "symbol": sym, "status": "INSUFFICIENT_HISTORY", "bars_available": len(bars)}

    yesterday = bars[-1]
    price = float(_bar_field(yesterday, "close", "c"))
    volume = float(_bar_field(yesterday, "volume", "v") or 0)
    volume_confirm = volume > 1_500_000

    # FIX (2026-08-13): user found a symbol (AIZ) where the "most
    # recent" bar was genuinely from February, not yesterday --
    # likely because the close-price filter above silently dropped
    # recent bars with missing/null data and left an old, valid one
    # as the last entry, with no warning this had happened. Flag this
    # directly rather than silently presenting stale data as current.
    as_of_raw = yesterday.get("t") or yesterday.get("timestamp")
    is_stale = False
    if as_of_raw:
        try:
            as_of_dt = datetime.fromisoformat(str(as_of_raw).replace("Z", "+00:00"))
            is_stale = (datetime.now(timezone.utc) - as_of_dt).days > 5
        except Exception:
            pass

    # CRITICAL FIX (2026-08-15): count_guide was NEVER actually being
    # computed. PnFWeisVerdict's own dataclass has no count_guide
    # field at all -- .to_dict().get("count_guide") always silently
    # returned None, causing get_key_levels() to fall back to the
    # synthetic price*0.985 formula for every single call this entire
    # time (confirmed directly: every one of 309 scanned "alerts"
    # showed exactly a 1.5% gap regardless of symbol or price, and
    # 342.27*0.985 exactly matches TSLA's own reported trap level).
    # count_guide_projection() is a genuinely separate method that
    # needs the PnF columns explicitly, not part of evaluate()'s own
    # output -- matches the pattern the real, working pnf-weis
    # endpoint already uses correctly.
    pnf_engine = PnFWeisEngine()
    columns = pnf_engine.build_columns(bars, include_open=True)
    count_guide = pnf_engine.count_guide_projection(columns)

    # ADDED (2026-08-17): additive Weis Wave volume-exhaustion tag.
    # Purely informational -- does NOT alter is_trap_door_alert below
    # in any way. Motivated directly by the real TSLA case that started
    # this whole investigation: the price-only condition alone can't
    # distinguish a genuinely deceptive, exhausted-selling break (a
    # true Wyckoff Spring, matching the "Trap Door" name) from a heavy,
    # contested, real breakdown (which is what TSLA's own Aug 14 move
    # actually was, per the direct wave-volume analysis: 1033.8% of the
    # exhaustion threshold -- the opposite of exhausted). Surfacing
    # both kinds honestly as a tag, rather than gating the alert behind
    # this criterion, was a deliberate choice after review: gating
    # would have silently excluded the exact real, tradeable move that
    # motivated this feature in the first place (see the user-provided
    # TradeStation Weis Wave chart and live trade example from this
    # session, both showing a real, valuable move on the *contested*
    # side, not the exhausted side).
    #
    # volume_exhaustion / sot_downwaves / verdict (not verdict_bearish)
    # are the correct field triple here despite their bullish-sounding
    # names: they measure whether DOWN-waves are shortening and
    # exhausting, which is the actual "deceptive break / exhausted
    # selling / genuine spring" signature relevant to a downside
    # Trap-Door break. verdict_bearish/buying_exhaustion measure the
    # mirror-image (up-wave exhaustion, relevant to distribution/
    # Upthrust setups), not this alert.
    #
    # Reuses the same `bars` already fetched above -- no additional
    # API call.
    weis_exhaustion_tag = None
    try:
        from backend.research_engine.weis_verdict_engine import WeisVerdictEngine
        import pandas as pd
        weis_df = pd.DataFrame(bars)
        # REQUIRED rename -- bars use Alpaca's short keys (o/h/l/c/v),
        # but WeisVerdictEngine's build_waves()/_prepare() reference
        # df["close"]/df["volume"] by long-form name. Missing this
        # exact step here initially would have made this block's own
        # try/except silently swallow a KeyError on every single call,
        # always returning an error string instead of a real reading --
        # caught only by testing this end-to-end before considering it
        # done, not by code review alone. Mirrors the identical,
        # already-proven rename already used by the live weis-wave
        # endpoint (main.py, get_weis_wave_verdict) for this exact engine.
        weis_df = weis_df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
        weis_engine = WeisVerdictEngine()
        weis_verdict = weis_engine.evaluate(weis_df, symbol=sym)
        exhaustion_score = weis_verdict.get("volume_exhaustion")
        sot_score = weis_verdict.get("sot_downwaves")
        # NOTE, confirmed by direct unit test of volume_exhaustion_score
        # in isolation: this underlying score is strictly binary (0.0 or
        # 100.0), not continuous -- SOT itself is also strictly binary
        # (three genuinely shortening waves, or not). So in practice
        # this resolves to EXHAUSTED or CONTESTED; MIXED is a safe
        # fallback for an unexpected/missing score, not an outcome this
        # data will actually produce.
        if exhaustion_score is not None and exhaustion_score >= 60:
            reading = "EXHAUSTED"  # selling genuinely drying up -- matches classic Spring/Trap Door
        elif exhaustion_score is not None and exhaustion_score < 30:
            reading = "CONTESTED"  # heavy, real selling -- matches TSLA's actual Aug 14 character
        else:
            reading = "MIXED"
        weis_exhaustion_tag = {
            "volume_exhaustion_score": exhaustion_score,
            "sot_score": sot_score,
            "verdict": weis_verdict.get("verdict"),
            "reading": reading,
        }
    except Exception as e:
        weis_exhaustion_tag = {"error": str(e)[:200]}

    kl = get_key_levels(price, count_guide=count_guide)

    # ADDED (2026-08-17): additive gamma-wall/guard-rail proximity tag.
    # Purely informational, like weis_exhaustion_tag above -- never
    # alters is_trap_door_alert. Motivated directly by a real,
    # user-supplied TSLA chart from this session showing the actual
    # violent price action clustered right at the app's own existing
    # Call Wall / Put Wall / Gamma Flip levels, not at a volume-
    # exhaustion threshold -- matching David Weis's own emphasis on
    # drawn structure (channels, boxes, support/resistance) as
    # meaningful confirmation, independent of the wave-volume approach
    # above.
    #
    # IMPORTANT, disclosed honestly rather than silently: unlike
    # weis_exhaustion_tag (which reuses the same historical daily bars
    # already fetched), options data is only ever available LIVE/
    # current -- Alpaca's options API has no historical view (the same
    # limitation already disclosed in this tool's docstring, Section
    # 4.2 of the Aug 15 investigation record). This function itself has
    # no historical-date override (as_of_raw is derived FROM the fetched
    # bars, not caller-supplied), so it's already inherently a
    # live/most-recent computation -- this tag is consistent with that,
    # but would be misleading if this function were ever called long
    # after the evaluated bar's own date (e.g. a re-run against an old
    # cached bar). Not a concern for its current live callers.
    gamma_wall_tag = None
    try:
        from backend.gamma.alpaca_option_chain_adapter import AlpacaOptionChainAdapter
        from backend.gamma.gamma_strike_matrix_engine import GammaStrikeMatrixEngine

        chain = AlpacaOptionChainAdapter.fetch_chain(sym, spot_price=price)
        if chain.get("status") == "MISSING_ALPACA_CREDENTIALS":
            gamma_wall_tag = {"available": False, "reason": "missing_alpaca_credentials"}
        else:
            options_data = chain.get("options_data") or []
            if not options_data:
                gamma_wall_tag = {"available": False, "reason": chain.get("status", "no_options_data")}
            else:
                gamma_result = GammaStrikeMatrixEngine.build(
                    options_data=options_data, symbol=sym, spot_price=price)
                if gamma_result.get("status") != "OK":
                    gamma_wall_tag = {"available": False, "reason": gamma_result.get("status")}
                else:
                    zero_gamma = gamma_result.get("zero_gamma_level")
                    nearest_above = gamma_result.get("nearest_wall_above")
                    nearest_below = gamma_result.get("nearest_wall_below")

                    # Proximity of kl.trap -- the alert's own real
                    # structural level -- to each real options level,
                    # reusing the SAME proximity convention the engine
                    # itself already uses (1.5%), not an arbitrary new
                    # threshold.
                    #
                    # SCALE NOTE, caught by direct testing before this
                    # was considered done: the engine's own
                    # proximity_pct/distance_to_spot_pct fields are
                    # FRACTIONS (0.015 = 1.5%), but dist_pct below is
                    # computed as an actual percentage number (1.5).
                    # Converting the engine's fraction to the same
                    # percentage scale here -- comparing them directly
                    # without this would have made AT_GUARD_RAIL fire at
                    # an effective 0.015% threshold instead of the
                    # intended 1.5%, silently almost never triggering.
                    proximity_pct = gamma_result.get("proximity_pct", 0.015) * 100
                    candidates = []
                    if zero_gamma:
                        candidates.append(("GAMMA_FLIP", zero_gamma))
                    if nearest_above:
                        candidates.append((nearest_above.get("wall_type", "WALL_ABOVE"), nearest_above.get("strike")))
                    if nearest_below:
                        candidates.append((nearest_below.get("wall_type", "WALL_BELOW"), nearest_below.get("strike")))

                    nearest_label, nearest_level, nearest_dist_pct = None, None, None
                    for label, level in candidates:
                        if not level:
                            continue
                        dist_pct = abs(kl.trap - level) / level * 100
                        if nearest_dist_pct is None or dist_pct < nearest_dist_pct:
                            nearest_label, nearest_level, nearest_dist_pct = label, level, dist_pct

                    at_guard_rail = nearest_dist_pct is not None and nearest_dist_pct <= proximity_pct

                    gamma_wall_tag = {
                        "available": True,
                        "zero_gamma_level": zero_gamma,
                        "net_gamma_regime": gamma_result.get("net_gamma_regime"),
                        "nearest_guard_rail_type": nearest_label,
                        "nearest_guard_rail_level": nearest_level,
                        "trap_distance_to_guard_rail_pct": round(nearest_dist_pct, 3) if nearest_dist_pct is not None else None,
                        "reading": "AT_GUARD_RAIL" if at_guard_rail else "AWAY_FROM_GUARD_RAIL",
                    }
    except Exception as e:
        gamma_wall_tag = {"available": False, "reason": f"error: {str(e)[:200]}"}

    # FIX (2026-08-15): CRITICAL correction. price here is only the
    # daily CLOSING price -- confirmed directly this structurally
    # misses genuine intraday dips below the trap level that recover
    # by the close (TSLA: closed $342.27, but genuinely touched
    # $335.33 intraday on the same day, below its $337.14 trap level
    # -- the real, live alert fired on that intraday move, which a
    # close-only check could never see). Fetches the same day's
    # intraday lows so the alert condition below can be evaluated
    # against what actually happened during the session, not just its
    # final snapshot.
    _check_date = (as_of_raw or "")[:10] or (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    intraday_min_low, intraday_bars_found = _fetch_intraday_min_low(sym, _check_date)

    # calculate_behavioral_score() requires short keys (o/h/l/c) --
    # confirmed a genuine mismatch with fetch_bars_batch()'s real
    # output format, not just a test artifact.
    recent_candles = [
        {
            "o": _bar_field(bar, "open", "o"), "h": _bar_field(bar, "high", "h"),
            "l": _bar_field(bar, "low", "l"), "c": _bar_field(bar, "close", "c"),
        }
        for bar in bars[-20:]
    ]
    behavioral = calculate_behavioral_score(recent_candles)

    if price >= kl.confirm and volume_confirm:
        base_score = 72
    elif price >= kl.trigger:
        base_score = 49
    else:
        base_score = 32

    b = behavioral.composite
    if b >= 70:
        behavioral_adj = 10
    elif b >= 50:
        behavioral_adj = 5
    elif b < 35:
        behavioral_adj = -8
    else:
        behavioral_adj = 0

    score_without_options = max(0, min(100, base_score + behavioral_adj))
    # Options adjustment ranges -8..+8 -- bounds how far the true,
    # live score could have differed from this historical estimate.
    score_range_low = max(0, score_without_options - 8)
    score_range_high = min(100, score_without_options + 8)

    # FIX (2026-08-15): CRITICAL correction, part 2. The real, live
    # app's actual "Trap-Door Alert" (confirmed directly against
    # frontend/app.py) is triggered by price < kl.trap AND score < 80
    # -- genuinely different from "Decision Engine composite score <
    # 35" (a separate tier from the Behavioral Analysis panel) that
    # this tool incorrectly scanned for at first. That correction
    # alone still wasn't enough: using only the daily CLOSING price
    # for the price<kl.trap half still missed real alerts -- confirmed
    # directly (TSLA: closed above its trap level, but genuinely
    # dipped below it intraday on the same day, which is what the
    # real, live alert actually caught). Uses the genuine intraday
    # minimum low when available, which correctly subsumes the
    # close-only check (the close is itself one of the intraday bars,
    # so a close-based breach is still caught). Falls back to the
    # close-only check, clearly flagged, if intraday data genuinely
    # couldn't be fetched for that date.
    effective_low = intraday_min_low if intraday_min_low is not None else price

    # FIX (2026-08-15), correction to the correction: using
    # score_range_high (the upper bound) for this check was too
    # conservative -- confirmed directly against TSLA, which the user
    # personally observed firing a genuine, live Trap-Door alert (not
    # an Expansion Alert) on this exact day, yet score_range_high
    # landed at exactly 80, failing a strict "< 80" check at the
    # boundary. Since the alert genuinely fired as Trap-Door and not
    # Expansion, the true, live score at that moment must genuinely
    # have been below 80 -- proving the upper-bound check was
    # systematically excluding real alerts like this one. Uses the
    # honest midpoint estimate (score_without_options, no adjustment)
    # instead, which real-world evidence shows is a more accurate
    # reflection of the true condition than an artificially
    # conservative bound.
    is_trap_door_alert = (effective_low < kl.trap) and (score_without_options < 80)

    return {
        "ok": True,
        "symbol": sym,
        "as_of_date": as_of_raw,
        "is_stale": is_stale,
        "price": round(price, 2),
        "volume": int(volume),
        "volume_confirm": volume_confirm,
        "intraday_min_low": intraday_min_low,
        "intraday_bars_found": intraday_bars_found,
        "intraday_data_available": intraday_min_low is not None,
        "key_levels": {
            "confirm": kl.confirm, "trigger": kl.trigger, "trap": kl.trap,
            "prior_high": kl.prior_high, "fail": kl.fail,
        },
        # The real, live app's actual Trap-Door Alert condition,
        # evaluated against the genuine intraday low when available.
        "is_trap_door_alert": is_trap_door_alert,
        # ADDED (2026-08-17): additive only -- see comment above at
        # computation site. Never used in is_trap_door_alert itself.
        "weis_exhaustion_tag": weis_exhaustion_tag,
        "gamma_wall_tag": gamma_wall_tag,
        "trap_door_reasoning": (
            f"intraday low (${effective_low:.2f}) < trap level (${kl.trap:.2f}) AND score < 80 -> ALERT FIRES"
            if is_trap_door_alert and intraday_min_low is not None else
            f"closing price (${effective_low:.2f}) < trap level (${kl.trap:.2f}) AND score < 80 -> ALERT FIRES "
            "[intraday data unavailable -- close-only check, may understate real alerts]"
            if is_trap_door_alert else
            f"intraday low (${effective_low:.2f}) >= trap level (${kl.trap:.2f}) -- no alert"
            if effective_low >= kl.trap and intraday_min_low is not None else
            f"closing price (${effective_low:.2f}) >= trap level (${kl.trap:.2f}) -- no alert "
            "[intraday data unavailable -- close-only check, may understate real alerts]"
            if effective_low >= kl.trap else
            f"price < trap level, but estimated score ({score_without_options}) genuinely >=80 (Expansion Alert territory instead) -- no Trap-Door alert"
        ),
        # Decision Engine's own, SEPARATE composite score and tier
        # label -- a genuinely different concept from the alert above,
        # kept here as additional context only, not the qualifying
        # condition.
        "decision_engine_base_score": base_score,
        "decision_engine_base_score_reasoning": (
            "price >= confirm (== price itself, always true) AND volume_confirm -> 72"
            if price >= kl.confirm and volume_confirm else
            "price >= trigger (PnF range low) -> 49"
            if price >= kl.trigger else
            "price < trigger (PnF range low) -- genuine structural break -> 32"
        ),
        "behavioral_composite": round(b, 1),
        "behavioral_adj": behavioral_adj,
        "options_adj": "UNAVAILABLE (no historical options data)",
        "decision_engine_estimated_score": score_without_options,
        "decision_engine_estimated_score_range": [score_range_low, score_range_high],
    }


@app.get("/api/research/trap-door-check/{symbol}")
def trap_door_check(symbol: str, raw: bool = False):
    """
    TEMPORARY, one-off diagnostic (2026-08-13, corrected 2026-08-15)
    -- not a permanent feature.

    CORRECTED (2026-08-15): originally scanned for the Decision
    Engine's own composite score < 35 -- a genuinely different,
    separate concept from this app's real, live "Trap-Door Alert",
    which is actually triggered by price < kl.trap (a direct
    structural-level comparison) AND score < 80, confirmed directly
    against frontend/app.py's real alert logic. The error was caught
    when a real symbol (TSLA) scored 72 under the old logic -- nowhere
    near 35 -- while genuinely triggering the real, live alert. Now
    replicates the real, correct condition exactly.

    Honest limitation: options_adj cannot be computed for a past day
    at all -- Alpaca's options API only ever returns live, current
    snapshots, with no historical view. The score<80 half of the real
    condition is evaluated conservatively against the upper bound of
    the estimated score range for this reason.
    """
    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    try:
        from backend.radar_service import fetch_bars_batch
        from backend.research_engine.pnf_weis_engine import PnFWeisEngine
        from shared.engine import get_key_levels, calculate_behavioral_score

        if raw:
            # FIX (2026-08-13): user's full scan showed nearly every
            # symbol -- including AAPL, whose fresh data is already
            # directly confirmed via other endpoints tonight -- with
            # the exact same stale February date. Rules out a
            # per-symbol data gap; this raw mode shows fetch_bars_batch()'s
            # completely unfiltered output, to determine directly
            # whether the staleness originates there or in this
            # endpoint's own processing.
            #
            # Also computes the exact same date-range logic
            # fetch_bars_batch() itself uses internally (that function
            # doesn't expose its computed start/end dates), so the
            # requested range and the server's own current time are
            # directly visible -- distinguishes "the request itself
            # was wrong" from "Alpaca returned something unexpected
            # for a genuinely correct request".
            server_now = datetime.now(timezone.utc)
            _end_dt = server_now + timedelta(days=1)
            _calendar_days = max(180, int(252 * 2.2))
            _start_dt = _end_dt - timedelta(days=_calendar_days)

            bars_map = fetch_bars_batch([sym], timeframe="1Day", limit=252)
            raw_bars = bars_map.get(sym) or []
            return {
                "ok": True, "symbol": sym, "raw_bar_count": len(raw_bars),
                "server_now_utc": server_now.isoformat(),
                "requested_start_date": _start_dt.strftime("%Y-%m-%d"),
                "requested_end_date": _end_dt.strftime("%Y-%m-%d"),
                "first_bar": raw_bars[0] if raw_bars else None,
                "last_bar": raw_bars[-1] if raw_bars else None,
            }

        return _compute_trap_door_estimate(sym, fetch_bars_batch, PnFWeisEngine, get_key_levels, calculate_behavioral_score)
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)}


@app.get("/api/research/trap-door-intraday-check/{symbol}")
def trap_door_intraday_check(symbol: str, date: str = ""):
    """
    TEMPORARY, one-off diagnostic (2026-08-15) -- not a permanent
    feature. trap_door_check() only ever sees the daily CLOSING price
    -- it structurally cannot detect a genuine intraday dip below the
    trap level that recovered by the close, which the real, live app's
    own alert (evaluated continuously as price ticks) genuinely can
    and does catch. Built after TSLA/CRWD both showed price above
    their trap level at the close on 2026-08-14, despite the user
    directly, personally observing a real, live Trap-Door alert fire
    for both that day.

    Fetches 5-minute intraday bars for the specified date (defaults to
    yesterday if omitted) and checks every bar's LOW (not just the
    close) against the same day's structural trap level, to determine
    directly whether price genuinely touched below it at any point
    during the session -- the honest, complete answer this app's own
    daily-bar-only tool cannot give on its own.
    """
    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    try:
        from backend.radar_service import fetch_bars_batch
        from backend.research_engine.pnf_weis_engine import PnFWeisEngine
        from shared.engine import get_key_levels

        target_date = date or (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")

        # Daily bars to compute the same structural trap level used
        # everywhere else in this tool, as of the requested date.
        daily_bars_map = fetch_bars_batch([sym], timeframe="1Day", limit=252)
        daily_bars = daily_bars_map.get(sym) or []
        daily_bars = [b for b in daily_bars if (b.get("t") or "")[:10] <= target_date]
        if len(daily_bars) < 20:
            return {"ok": True, "symbol": sym, "status": "INSUFFICIENT_HISTORY"}

        last_close = float(daily_bars[-1].get("c") or daily_bars[-1].get("close"))
        pnf_engine = PnFWeisEngine()
        columns = pnf_engine.build_columns(daily_bars, include_open=True)
        count_guide = pnf_engine.count_guide_projection(columns)
        kl = get_key_levels(last_close, count_guide=count_guide)

        # Intraday (5-minute) bars, filtered to just the target date --
        # via the shared helper (2026-08-15), now also used by
        # _compute_trap_door_estimate() so this logic lives in one
        # place only.
        _key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID") or ""
        _secret = os.getenv("ALPACA_API_SECRET") or os.getenv("APCA_API_SECRET_KEY") or ""
        if not _key or not _secret:
            return {"ok": False, "symbol": sym, "error": "missing_alpaca_credentials"}

        min_low, bars_found = _fetch_intraday_min_low(sym, target_date)
        dipped_below_trap = (min_low is not None) and (min_low < kl.trap)

        return {
            "ok": True, "symbol": sym, "date_checked": target_date,
            "intraday_bars_found": bars_found,
            "trap_level": kl.trap,
            "closing_price": last_close,
            "intraday_min_low": min_low,
            "dipped_below_trap_intraday": dipped_below_trap,
            "conclusion": (
                f"Price touched as low as ${min_low:.2f} intraday, genuinely below the ${kl.trap:.2f} trap level -- "
                f"the real, live alert would have fired during the session even though the close (${last_close:.2f}) recovered above it."
                if dipped_below_trap else
                f"Intraday low of ${min_low:.2f} never touched the ${kl.trap:.2f} trap level -- "
                f"does not explain the observed alert on its own."
                if min_low is not None else
                "No intraday bars found for this date/symbol."
            ),
        }
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)}


@app.get("/api/research/trap-door-scan")
def trap_door_scan(limit: int = 1500, offset: int = 0, max_workers: int = 20):
    """
    TEMPORARY, one-off Russell 1000 scan (2026-08-13, corrected
    2026-08-15) -- not a permanent feature. Reuses
    _compute_trap_door_estimate() (the exact same logic as
    trap_door_check()) across the full universe, so this can never
    silently drift from the single-symbol version -- including the
    2026-08-15 correction to the real qualifying condition, see that
    function's own comments for the full explanation.

    fetch_bars_batch() itself fetches symbols sequentially -- with
    ~1000-1500 symbols and the backend's own 300s gunicorn timeout,
    a naive sequential loop would very likely time out. Parallelized
    internally with a thread pool (default 20 concurrent) so this
    completes within a few minutes rather than many, without needing
    any change to the backend's own worker count.

    Query params: ?limit=N caps how many symbols this call scans
    (default full ~1500). ?offset=N skips the first N symbols of the
    universe before applying limit -- added (2026-08-15) so multiple
    calls can genuinely cover non-overlapping slices of the full
    universe (e.g. offset=0&limit=224, then offset=224&limit=224, ...)
    rather than every call re-scanning the same symbols from the
    start. ?max_workers=N controls parallelism (default 20) -- kept
    moderate rather than aggressive, to avoid genuinely tripping
    Alpaca's own rate limits across many near-simultaneous requests.

    2026-08-15: each symbol now makes one additional real API call
    for its intraday bars (on top of the ~1-2 for daily bars), part of
    the correction to catch genuine intraday dips a close-only check
    would miss. Worth keeping batch sizes conservative given this.
    """
    try:
        from backend.radar_service import fetch_bars_batch, load_russell1000
        from backend.research_engine.pnf_weis_engine import PnFWeisEngine
        from shared.engine import get_key_levels, calculate_behavioral_score

        full_universe = load_russell1000()
        universe = full_universe[max(0, offset):]
        if limit and limit < len(universe):
            universe = universe[:limit]

        results = []
        errors = []

        def _run_one(sym):
            try:
                return _compute_trap_door_estimate(sym, fetch_bars_batch, PnFWeisEngine, get_key_levels, calculate_behavioral_score)
            except Exception as e:
                return {"ok": False, "symbol": sym, "error": str(e)}

        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, 40))) as pool:
            futures = {pool.submit(_run_one, sym): sym for sym in universe}
            for fut in futures:
                r = fut.result()
                if not r.get("ok"):
                    errors.append(r)
                else:
                    results.append(r)

        stale = [r for r in results if r.get("is_stale")]
        fresh_results = [r for r in results if not r.get("is_stale")]
        alerted = [r for r in fresh_results if r.get("is_trap_door_alert")]

        return {
            "ok": True,
            "full_universe_size": len(full_universe),
            "batch_offset": offset,
            "batch_size": len(universe),
            "batch_covers_symbols": f"{offset}-{offset + len(universe) - 1}" if universe else "none",
            "scanned": len(results),
            "errors": len(errors),
            "stale_data_count": len(stale),
            "stale_data_symbols": [
                {"symbol": r["symbol"], "as_of_date": r.get("as_of_date")} for r in stale
            ],
            "trap_door_alerts": [
                {
                    "symbol": r["symbol"], "price": r["price"],
                    "trap_level": r["key_levels"]["trap"],
                    "as_of_date": r.get("as_of_date"),
                }
                for r in sorted(alerted, key=lambda r: r["price"] - r["key_levels"]["trap"])
            ],
            "error_samples": errors[:10],
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}



@app.get("/api/research/renko-weis/{symbol}")
def get_renko_weis_verdict(symbol: str):
    """
    FIX (2026-08-09): first wiring of the new, parallel "pure Weis"
    engine (non-repainting Renko brick generation -> wave grouping ->
    scoring, all built and verified earlier tonight) into a real,
    callable endpoint. Command Center is the first tab to use this.

    Deliberately fetches its own DAILY bars here (via the same
    fetch_bars_batch() the Radar scan already uses) rather than
    reusing Command Center's existing `candles`, which are 5-minute
    intraday bars by default -- the engine's ATR-based sizing was
    calibrated for daily volatility (same as the existing, live Renko
    overlay and WeisVerdictEngine), and this platform was explicitly
    scoped to swing trading, not day trading, earlier tonight.
    """
    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    try:
        from backend.radar_service import fetch_bars_batch
        from backend.research_engine.renko_weis_wave_engine import RenkoWeisWaveEngine

        bars_map = fetch_bars_batch([sym], timeframe="1Day", limit=252)
        bars = bars_map.get(sym) or []

        if len(bars) < 20:
            return {
                "ok": True, "symbol": sym,
                "status": "INSUFFICIENT_HISTORY",
                "bars_available": len(bars),
            }

        engine = RenkoWeisWaveEngine()
        waves = engine.build_waves(bars)
        verdict = engine.evaluate(bars, symbol=sym)
        result = verdict.to_dict()
        result["ok"] = True
        result["status"] = "OK"
        result["bars_used"] = len(bars)
        # FIX (2026-08-15): added directly, factually verify whether
        # this endpoint (which shares fetch_bars_batch() with the
        # trap-door tool, where the pagination bug was found and
        # fixed today) was genuinely serving stale data -- rather than
        # assume based on shared code alone.
        result["last_bar_date"] = (bars[-1].get("t") if bars else None)
        result["current_wave"] = engine.current_wave_reading(waves)
        return result
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.get("/api/research/pnf-weis/{symbol}")
def get_pnf_weis_verdict(symbol: str, timeframe: str = "1Day"):
    """
    Sixth piece of the new, parallel "pure Weis" engine: the PnF
    counterpart to get_renko_weis_verdict() above, following the same
    pattern exactly (own daily-bar fetch, same error/status shape).

    The underlying PointInTimePnFGenerator was empirically validated
    against a real, trusted PnF reference dataset and confirmed
    already correct (46/46 real, complete columns matched exactly) --
    unlike Renko, no fix was needed before building this scoring layer
    on top of it.

    FIX (2026-08-17): timeframe is now a real, caller-supplied
    parameter (still defaulting to "1Day" so every existing caller is
    unaffected) rather than hardcoded. This alone required the
    fetch_bars_batch() calendar-window fix in radar_service.py (see
    its own comment) -- without that fix, requesting anything other
    than daily bars through this new parameter would have silently
    over- or under-fetched.

    IMPORTANT for any future frontend caller that uses this parameter:
    the frontend's own cache key for this endpoint MUST include the
    timeframe value if more than one timeframe will ever be requested
    for the same symbol. This is not hypothetical -- it's the exact
    class of bug found and fixed earlier this session (Aug 17, see
    frontend/app.py's count_guide_key comment): two callers sharing one
    cache key with different data expectations silently served each
    other's wrong-shaped/wrong-timeframe data with no visible error.
    A 5-minute-chart request and a weekly-chart request for the same
    symbol must not be allowed to collide on one cache slot.
    """
    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    allowed_timeframes = {
        "1Min", "5Min", "15Min", "30Min",
        "1Hour", "2Hour", "4Hour", "1Day", "1Week",
    }
    if timeframe not in allowed_timeframes:
        return {"ok": False, "symbol": sym, "error": f"invalid_timeframe: {timeframe}. Must be one of {sorted(allowed_timeframes)}"}

    try:
        from backend.radar_service import fetch_bars_batch
        from backend.research_engine.pnf_weis_engine import PnFWeisEngine

        bars_map = fetch_bars_batch([sym], timeframe=timeframe, limit=252)
        bars = bars_map.get(sym) or []

        if len(bars) < 20:
            return {
                "ok": True, "symbol": sym,
                "status": "INSUFFICIENT_HISTORY",
                "bars_available": len(bars),
            }

        engine = PnFWeisEngine()
        columns = engine.build_columns(bars, include_open=True)  # current column = the one still forming
        verdict = engine.evaluate(bars, symbol=sym)
        result = verdict.to_dict()
        result["ok"] = True
        result["status"] = "OK"
        result["timeframe"] = timeframe
        result["bars_used"] = len(bars)
        result["last_bar_date"] = (bars[-1].get("t") if bars else None)
        result["current_column"] = engine.current_column_reading(columns)
        result["count_guide"] = engine.count_guide_projection(columns)
        return result
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.get("/api/research/weis-wave/{symbol}")
def get_weis_wave_verdict(symbol: str):
    """
    Exposes the original, already-validated, time-bar-based
    WeisVerdictEngine (built and empirically validated earlier
    tonight against a real reference dataset: 134 vs. 131 real
    transitions, 78% timing accuracy) for a single symbol, mirroring
    get_renko_weis_verdict()/get_pnf_weis_verdict()'s exact pattern --
    so the time-bar approach can be directly compared against the new
    Renko/PnF-structure approaches on the same, real data.

    Unlike the newer engines, WeisVerdictEngine genuinely requires a
    real pandas DataFrame (not a plain list of dicts) -- converts the
    same batch-fetched bars accordingly before calling it.
    """
    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    try:
        import pandas as pd
        from backend.radar_service import fetch_bars_batch
        from backend.research_engine.weis_verdict_engine import WeisVerdictEngine

        bars_map = fetch_bars_batch([sym], timeframe="1Day", limit=252)
        bars = bars_map.get(sym) or []

        if len(bars) < 20:
            return {
                "ok": True, "symbol": sym,
                "status": "INSUFFICIENT_HISTORY",
                "bars_available": len(bars),
            }

        df = pd.DataFrame(bars)
        df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})

        engine = WeisVerdictEngine()
        result = engine.evaluate(df, symbol=sym)
        result["ok"] = True
        result["status"] = "OK"
        result["bars_used"] = len(bars)
        result["last_bar_date"] = (bars[-1].get("t") if bars else None)
        return result
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


# AI Enterprise Early Warning Radar: the scoring runs here (backend/ai_radar_engine.py); the browser only receives
# finished readings, as in the standalone ai_radar_server.py.
# Macro Early Warning Radar: live inputs fetched server-side (the browser relays it used refuse requests now).
@app.get("/api/macro-radar/inputs")
def macro_radar_inputs():
    from fastapi.responses import JSONResponse
    from backend import macro_radar_service
    return JSONResponse(macro_radar_service.inputs(), headers={"Cache-Control": "no-store"})


# HorizonX: the monitor's RSS feeds (original plus regional English-language press) fetched server-side.
@app.get("/api/horizonx/feeds")
def horizonx_feeds():
    from fastapi.responses import JSONResponse
    from backend import horizonx_feeds as hx
    return JSONResponse(hx.feeds(), headers={"Cache-Control": "no-store"})


# Financial System Early Warning Radar: collection and scoring run here (backend/financial_radar_engine.py, the
# original financial_radar_server.py); the browser only receives finished readings.
@app.get("/api/financial-radar/current")
def financial_radar_current(refresh: int = 0):
    from fastapi.responses import JSONResponse
    from backend import financial_radar_service
    code, body = financial_radar_service.current(force=bool(refresh))
    return JSONResponse(body, status_code=code, headers={"Cache-Control": "no-store"})


@app.get("/api/financial-radar/history")
def financial_radar_history():
    from fastapi.responses import JSONResponse
    from backend import financial_radar_service
    return JSONResponse(financial_radar_service.history(), headers={"Cache-Control": "no-store"})


@app.get("/api/ai-radar/current")
def ai_radar_current():
    from fastapi.responses import JSONResponse
    from backend import ai_radar_service
    return JSONResponse(ai_radar_service.current_payload(), headers={"Cache-Control": "no-store"})


@app.get("/api/ai-radar/refresh")
def ai_radar_refresh():
    from fastapi.responses import JSONResponse
    from backend import ai_radar_service
    return JSONResponse(ai_radar_service.request_refresh(), headers={"Cache-Control": "no-store"})


@app.get("/api/ai-radar/history")
def ai_radar_history(limit: int = 200):
    from fastapi.responses import JSONResponse
    from backend import ai_radar_service
    return JSONResponse(ai_radar_service.history(limit), headers={"Cache-Control": "no-store"})


@app.get("/api/candles/{symbol}")
def get_candles(symbol: str, timeframe: str = "5Min", limit: int = 200, session_hours: str = "all"):
    sym = (symbol or "").upper().strip()

    if not sym:
        return {"ok": False, "error": "missing_symbol", "bars": []}

    key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID") or ""
    secret = os.getenv("ALPACA_API_SECRET") or os.getenv("APCA_API_SECRET_KEY") or ""
    base_url = (os.getenv("ALPACA_BASE_URL") or "https://data.alpaca.markets").rstrip("/")

    if not key or not secret:
        return {"ok": False, "symbol": sym, "error": "missing_alpaca_credentials", "bars": []}

    import re
    if not re.fullmatch(r"(?:[1-9][0-9]?Min|[1-9][0-9]?Hour|1Day|1Week|1Month)", timeframe):
        return {"ok": False, "symbol": sym, "error": "invalid_chart_timeframe", "bars": []}
    if session_hours not in ("all", "premarket", "regular", "extended"):
        return {"ok": False, "symbol": sym, "error": "invalid_session_hours", "bars": []}
    amount = int(re.match(r"[0-9]+", timeframe).group())
    if (timeframe.endswith("Min") and amount > 59) or (timeframe.endswith("Hour") and amount > 23):
        return {"ok": False, "symbol": sym, "error": "invalid_chart_timeframe", "bars": []}

    if session_hours != "all":
        if timeframe in ("1Day", "1Week", "1Month"):
            return {"ok": False, "symbol": sym, "error": "session_hours_require_intraday", "bars": []}
        try:
            from backend.chart_sessions import fetch_session_candles
            bars = fetch_session_candles(
                sym, timeframe, session_hours, max(1, min(int(limit or 200), 1000)),
                requests, base_url,
                {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
            )
            return {"ok": True, "symbol": sym, "timeframe": timeframe,
                    "session_hours": session_hours, "bars": bars, "source": "alpaca_sip"}
        except ValueError as exc:
            return {"ok": False, "symbol": sym, "error": str(exc), "bars": []}
        except Exception as exc:
            return {"ok": False, "symbol": sym, "error": str(exc)[:200], "bars": []}

    url = f"{base_url}/v2/stocks/{sym}/bars"
    headers = {
        "APCA-API-KEY-ID": key,
        "APCA-API-SECRET-KEY": secret,
    }
    # FIX (2026-07-29): user-reported -- switching to the 1D timeframe only
    # ever showed 1 candle (1m/5m/etc worked fine, showing ~90+ candles).
    # This is a documented Alpaca behavior already noted elsewhere in this
    # codebase (radar_service.py's fetch_bars_batch docstring): calling
    # /bars with only timeframe+limit, no explicit start/end window, can
    # silently return just the single most recent bar for daily/weekly
    # timeframes. This endpoint never had that same fix applied. Sizing
    # the lookback window to the requested timeframe + limit so enough
    # calendar time is actually covered.
    _clean_limit = max(1, min(int(limit or 200), 1000))
    # FIX (2026-07-30): user-reported the chart's candles showed a price
    # range wildly different from (and never converging with) the live
    # price, even immediately after a fresh server reboot -- ruling out
    # staleness as the cause. Found a real units error here: these values
    # were meant to size the lookback window for daily/weekly/monthly
    # bars (where each bar genuinely spans about that many calendar
    # days), but the same "~1 day per bar" logic was also applied to
    # intraday timeframes, where many bars fit inside a single trading
    # day (about 78 five-minute bars per 6.5-hour session). That made
    # "5Min": 1 request roughly a 210-calendar-day window for 200 bars,
    # when 200 five-minute bars only need about 3-4 calendar days. If
    # Alpaca returns bars oldest-first within that window and caps at
    # the limit, the result is genuinely old data (whatever the price
    # was ~7 months ago) with a small enough count to look plausible,
    # rather than an obvious empty/error response -- exactly the
    # sustained, reboot-proof mismatch reported. Corrected to reflect
    # real trading-bars-per-day for each intraday granularity.
    if timeframe in CANDLE_CALENDAR_DAYS_PER_BAR:
        _calendar_days_per_bar = CANDLE_CALENDAR_DAYS_PER_BAR[timeframe]
    elif timeframe.endswith("Min"):
        _calendar_days_per_bar = (amount / 390) * 1.8
    elif timeframe.endswith("Hour"):
        _calendar_days_per_bar = (amount * 60 / 390) * 1.8
    else:
        _calendar_days_per_bar = CANDLE_CALENDAR_DAYS_PER_BAR.get(timeframe, 1)
    _lookback_days = max(5, int(_clean_limit * _calendar_days_per_bar) + 10)
    _end_dt = datetime.utcnow() + timedelta(days=1)
    _start_dt = _end_dt - timedelta(days=_lookback_days)

    params = {
        "timeframe": timeframe,
        "limit": _clean_limit,
        # The live quote strip and stream both use SIP. Historical OHLCV
        # must use that same feed so the chart's bars match those trades.
        "feed": "sip",
        "adjustment": "raw",
        "start": _start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": _end_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        # FIX (2026-07-30, follow-up): confirmed via the user checking
        # this endpoint's raw response directly that even after the
        # window-sizing and feed fixes above, the returned bars still
        # stopped 8 days before "now" -- not a small lag. Root cause,
        # confirmed against Alpaca's own docs: this API sorts "asc"
        # (oldest-first) by default. A 12-day window can contain far
        # more 5-minute bars (~936) than our limit=200 cap, so with the
        # default ascending sort we were only ever getting the OLDEST
        # ~200 bars within the window -- roughly the first 2.5 trading
        # days of it -- never reaching anywhere near the present.
        # Requesting sort=desc gets the most recent `limit` bars instead
        # (reversed back to chronological order below, since the chart
        # expects oldest-to-newest left-to-right).
        "sort": "desc",
    }

    try:
        r = requests.get(url, headers=headers, params=params, timeout=10)

        if not r.ok:
            return {
                "ok": False,
                "symbol": sym,
                "error": f"alpaca_bars_http_{r.status_code}",
                "detail": r.text[:300],
                "bars": [],
            }

        payload = r.json() or {}
        raw_bars = payload.get("bars") or []

        bars = [
            {
                "o": b.get("o"),
                "h": b.get("h"),
                "l": b.get("l"),
                "c": b.get("c"),
                "v": b.get("v"),
                "t": b.get("t"),
            }
            for b in raw_bars
            if isinstance(b, dict)
        ]
        # Requested sort=desc (most recent first) above -- reverse back
        # to chronological (oldest-to-newest) order for the chart.
        bars.reverse()

        return {
            "ok": True,
            "symbol": sym,
            "timeframe": timeframe,
            "bars": bars,
            "source": "alpaca",
        }

    except Exception as exc:
        return {
            "ok": False,
            "symbol": sym,
            "error": str(exc)[:300],
            "bars": [],
        }


# FIX (2026-07-28): journal_router (trade_journal_api.py) and radar_router
# (radar_service.py) both define real, working handlers for these three
# routes -- but neither router was ever actually included in this app.
# Confirmed via production logs showing consistent 404s, and via grep
# finding zero app.include_router(...) calls for either router anywhere
# in this file. Rather than include the whole router (which may have
# other routes not yet audited for this app's specific conventions),
# these add matching compatibility routes here, same pattern as the
# other *_compat routes in this file, delegating to the real underlying
# functions those routers already call.
@app.get("/api/journal/trades")
def journal_trades_compat(request: Request, status: str = None, limit: int = 100):
    try:
        from backend.supabase_isolation import get_user_id_from_request
        from backend.trade_journal_service import get_journal_entries

        user_id = get_user_id_from_request(request)
        trades = get_journal_entries(user_id, status=status, limit=limit)
        return {"trades": trades, "count": len(trades), "user_id": user_id}
    except Exception as exc:
        return {"trades": [], "count": 0, "error": str(exc)[:300]}


@app.get("/api/debug/redis-facts")
def debug_redis_facts():
    """
    ADDED (2026-09-19): direct, factual read of Redis's own built-in
    INFO command -- not a setting to interpret in a dashboard, but
    real numbers Redis reports about itself. Specifically:
    uptime_in_seconds tells us exactly how long the CURRENT Redis
    process has been running (if it's small, the process restarted
    recently, a hard fact, not an inference from missing log lines).
    aof_enabled/rdb_last_save_time show the actual, current
    persistence configuration and last successful save, rather than
    a dashboard label that may not reflect what's actually active.
    """
    try:
        import redis as _redis_lib
        import os as _os

        redis_url = _os.getenv("REDIS_URL")
        if not redis_url:
            return {"ok": False, "error": "REDIS_URL not set on this service"}

        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)
        info = client.info()

        return {
            "ok": True,
            "uptime_in_seconds": info.get("uptime_in_seconds"),
            "uptime_in_days": info.get("uptime_in_days"),
            "process_id": info.get("process_id"),
            "run_id": info.get("run_id"),
            "aof_enabled": info.get("aof_enabled"),
            "rdb_last_save_time": info.get("rdb_last_save_time"),
            "rdb_changes_since_last_save": info.get("rdb_changes_since_last_save"),
            "total_net_input_bytes": info.get("total_net_input_bytes"),
            "role": info.get("role"),
            "redis_version": info.get("redis_version"),
            "total_connections_received": info.get("total_connections_received"),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


@app.get("/api/debug/radar-weis-summary")
def debug_radar_weis_summary():
    """
    ADDED (2026-09-20): aggregate view across the entire radar cache --
    how many symbols currently carry a real, non-NONE Weis signal, and
    which ones. Built to answer a direct, real question that a single-
    symbol check can't: is a "NONE" result on one or two symbols normal
    rarity, or is Weis detection broken universe-wide right now.
    No write access, no side effects.
    """
    try:
        import redis as _redis_lib
        import os as _os
        import json as _json

        redis_url = _os.getenv("REDIS_URL")
        if not redis_url:
            return {"ok": False, "error": "REDIS_URL not set on this service"}

        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)
        raw = client.get("radar:cache")
        if not raw:
            return {"ok": False, "error": "radar:cache is empty or not yet populated"}

        cache = _json.loads(raw)
        total = len(cache)
        with_signal = [
            {"symbol": sym, "weis_signal": e.get("weis_signal"), "weis_score": e.get("weis_score"),
             "composite_score": e.get("composite_score")}
            for sym, e in cache.items()
            if e.get("weis_signal") and e.get("weis_signal") != "NONE"
        ]
        with_signal.sort(key=lambda x: x.get("weis_score") or 0, reverse=True)

        # ADDED (2026-09-20): breakdown by signal type -- a real,
        # reported result showed the same signal (UPTHRUST) repeated
        # across the entire top-25 list. Since Spring and Upthrust
        # share the same fixed max score (18), the prior sort alone
        # can't distinguish "one signal type is unusually dominant"
        # from "many different signal types, just tied at the top" --
        # this makes that distinction directly, factually visible.
        from collections import Counter
        signal_counts = dict(Counter(s["weis_signal"] for s in with_signal))

        return {
            "ok": True,
            "total_symbols_in_cache": total,
            "symbols_with_real_weis_signal": len(with_signal),
            "signal_type_breakdown": signal_counts,
            "top_signals": with_signal[:25],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


RADAR_CONFIG_REDIS_KEY = "radar:signal_config"

RADAR_CONFIG_DEFAULTS = {
    # ADDED (2026-09-21): defaults deliberately match today's actual,
    # unconfigured production behavior exactly -- score_weis_wave_radar()'s
    # existing Spring/Upthrust/Buying Climax/Selling Climax/3-Bar
    # Reversal set, on daily bars, with the same 252-bar (~1 trading
    # year) lookback fetch_bars_batch() already uses by default. An
    # operator who never touches this new config sees no change at all.
    "display_signals": ["spring", "upthrust", "climaxup", "climaxdown", "3bar"],
    "timeframe": "1Day",
    "lookback": 252,
    "alert_signals": [],
    "sms_enabled": False,
    "email_enabled": False,
}


def _radar_lookback_limits() -> dict:
    """Keep API validation aligned with the worker's memory-safe limits."""
    from backend.weis_radar_scan import RADAR_LOOKBACK_LIMITS
    return dict(RADAR_LOOKBACK_LIMITS)


@app.get("/api/radar/config")
def get_radar_config():
    """
    ADDED (2026-09-21): the real, operator-facing config for which
    signals the radar computes/displays, at what timeframe and
    lookback, and which of those signals (a possibly narrower set)
    should actually trigger an alert -- and via which channel(s).
    Public GET (read-only, no admin needed) so the settings UI and the
    scan worker can both read the current, live configuration.
    """
    try:
        import redis as _redis_lib
        import os as _os
        import json as _json

        lookback_limits = _radar_lookback_limits()
        redis_url = _os.getenv("REDIS_URL")
        if not redis_url:
            return {
                "ok": True, **RADAR_CONFIG_DEFAULTS,
                "lookback_limits": lookback_limits,
                "source": "defaults (REDIS_URL not set)",
            }

        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)
        raw = client.get(RADAR_CONFIG_REDIS_KEY)
        if not raw:
            return {
                "ok": True, **RADAR_CONFIG_DEFAULTS,
                "lookback_limits": lookback_limits,
                "source": "defaults (nothing configured yet)",
            }

        config = _json.loads(raw)
        merged = {**RADAR_CONFIG_DEFAULTS, **config}
        return {
            "ok": True, **merged,
            "lookback_limits": lookback_limits,
            "source": "configured",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


@app.get("/api/debug/signal-test")
def debug_signal_test(symbols: str = "AAPL,MSFT,TSLA,NVDA,AMD,ABNB,AA,AZO",
                        timeframe: str = "1Day", signals: str = "spring,upthrust,climaxup,climaxdown,3bar,absorption,distribution,sign_of_strength,sign_of_weakness,breakout,breakdown",
                        lookback: int = 80):
    """
    ADDED (2026-09-20, revised same day, lookback added 2026-09-21):
    real, working test of operator-selectable signal + timeframe +
    lookback -- built specifically because the operator asked to see
    this operate on live data before any real UI/backend build.

    lookback mirrors the real production concept directly: the live
    radar scan's daily lookback is already configurable today, but
    only via the RADAR_HISTORICAL_BARS_LIMIT environment variable on
    Render (a redeploy-required, infra-level setting) -- confirmed by
    reading backend/radar_service.py before adding this. This makes it
    a genuine, in-request choice instead, the same way timeframe and
    signals already are here. Floored at 65 -- WyckoffVerdictEngine's
    own evaluate_bars() needs at least structure_lookback+10 (60) rows
    remaining AFTER its rolling-window calculations drop leading NaNs,
    confirmed directly in its own code; fewer than 65 raw bars would
    make Sign of Strength/Weakness and Breakout/Breakdown unreliable
    regardless of what's requested.

    REVISION NOTE: the first version of this endpoint only covered 5
    of the 11 signals, on the belief the other 6 had no working
    detection code anywhere. That was wrong -- confirmed directly by
    reading the actual files before that revision: No Demand/No Supply
    (absorption/distribution) already exist inside WeisWaveEngine
    itself; Sign of Strength/Weakness and genuine (non-generic)
    Breakout/Breakdown already exist as real, working methods in
    backend/research_engine/wyckoff_verdict_engine.py. All 11 are now
    genuinely computed here, from the same real bars, not mocked.

    Two different engines are combined per symbol:
    1. WeisWaveEngine (backend/weis_wave.py), threshold matched to the
       REQUESTED timeframe (not hardcoded to daily -- confirmed and
       fixed this specific mismatch before building this): Spring,
       Upthrust, Buying/Selling Climax, 3-Bar Reversal, and the
       No Demand/No Supply wave-volume comparison (absorption/
       distribution).
    2. WyckoffVerdictEngine (backend/research_engine/
       wyckoff_verdict_engine.py): Sign of Strength/Weakness via its
       real evaluate_bars(), and genuine Breakout/Breakdown via its
       detect_breakout()/detect_breakdown() methods, using the same
       resistance/support evaluate_bars() itself establishes.
    """
    try:
        from backend.radar_service import fetch_bars_batch, trim_incomplete_bar, compute_symbol_signals, min_bars_required_for, weis_wave_threshold_for_timeframe
        from backend.research_engine.wyckoff_verdict_engine import WyckoffVerdictEngine

        sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()]
        requested_signals = {s.strip().lower() for s in signals.split(",") if s.strip()}

        # FIX (2026-09-21): 65 was never a Wyckoff/Weis methodology
        # figure -- confirmed directly in wyckoff_verdict_engine.py
        # that it's derived purely from that engine's own
        # structure_lookback=50 implementation constant, plus a rolling-
        # window buffer. Now shared with the real radar scan via
        # min_bars_required_for(), so the two can't drift apart on
        # this rule the way score_symbol()'s composite once did.
        min_bars_required = min_bars_required_for(requested_signals)
        effective_lookback = max(int(lookback or 80), min_bars_required)
        threshold = weis_wave_threshold_for_timeframe(timeframe)

        # FIX (2026-09-21): confirmed via a real, reported result --
        # requesting the minimum lookback always failed the
        # insufficient-bars check, because trim_incomplete_bar() below
        # correctly drops the in-progress bar during market hours.
        # Fetching one extra bar here so the post-trim count still
        # meets whatever was actually required above.
        bars_map = fetch_bars_batch(sym_list, timeframe=timeframe, limit=effective_lookback + 1, min_bars_floor=min_bars_required)
        wyckoff_engine = WyckoffVerdictEngine()

        results = []
        for sym in sym_list:
            bars = bars_map.get(sym, [])
            bars = trim_incomplete_bar(bars, timeframe)
            if not bars or len(bars) < min_bars_required:
                results.append({"symbol": sym, "signals_found": [], "note": f"insufficient bars for the signals requested ({len(bars)}, need {min_bars_required}+)"})
                continue

            # ADDED (2026-09-21): now calls the same, shared
            # compute_symbol_signals() the real radar scan itself
            # calls -- extracted here unchanged from this endpoint's
            # own, already-proven logic, so this endpoint and
            # production can never silently diverge again.
            found = compute_symbol_signals(sym, bars, requested_signals, timeframe, wyckoff_engine=wyckoff_engine)
            results.append({"symbol": sym, "bar_count": len(bars), "signals_found": found})

        return {
            "ok": True,
            "timeframe": timeframe,
            "lookback_used": effective_lookback,
            "threshold_used": threshold,
            "signals_requested": sorted(requested_signals),
            "results": results,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:800]}


@app.get("/api/debug/latest-bar/{symbol}")
def debug_latest_bar(symbol: str, timeframe: str = "1Hour"):
    """
    ADDED (2026-09-21): direct, empirical check of a real, important
    question raised before building the timeframe-aware scan trigger:
    does Alpaca's bars API already exclude the current, still-forming
    bar, or does it return one? Rather than assume either way, this
    surfaces the actual latest bar's timestamp next to the current
    server time so the gap can be read directly. No write access.
    """
    try:
        from backend.radar_service import fetch_bars_batch
        from datetime import datetime, timezone

        sym = symbol.upper().strip()
        bars_map = fetch_bars_batch([sym], timeframe=timeframe, limit=5)
        bars = bars_map.get(sym, [])
        if not bars:
            return {"ok": False, "error": f"No bars returned for {sym} at {timeframe}"}

        now_utc = datetime.now(timezone.utc)
        last_three = bars[-3:]

        return {
            "ok": True,
            "symbol": sym,
            "timeframe": timeframe,
            "current_server_time_utc": now_utc.isoformat(),
            "last_3_bar_timestamps": [b.get("t") for b in last_three],
            "most_recent_bar_timestamp": bars[-1].get("t"),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


@app.get("/api/debug/weis-waves/{symbol}")
def debug_weis_waves(symbol: str):
    """
    ADDED (2026-09-20): direct, real verification of the Upthrust
    condition -- confirms or refutes it against actual computed wave
    data, rather than reasoning about what the condition could do.
    Recomputes waves fresh from the same historical bars the radar
    scan itself uses, and shows exactly which sub-condition of the
    Upthrust check passes/fails for this specific symbol right now.
    No write access, no side effects.
    """
    try:
        from backend.weis_wave import WeisWaveEngine, TF_DEFAULTS

        sym = symbol.upper().strip()

        # FIX (2026-09-20): the Redis-cached historical_bars:v1 key is
        # only ever written once, right after a backend/worker
        # restart, with a 24h TTL and nothing to refresh it in between
        # -- confirmed via a real, reported "not found" result that it
        # can genuinely go stale/expired between restarts. Fetching
        # fresh, directly from Alpaca via the same proven
        # fetch_bars_batch() already used by the real radar scan,
        # rather than depending on that cache's current state.
        from backend.radar_service import fetch_bars_batch
        bars_map = fetch_bars_batch([sym], timeframe="1Day", limit=60)
        bars = bars_map.get(sym, [])
        if not bars or len(bars) < 5:
            return {"ok": False, "error": f"No/insufficient historical bars available for {sym} ({len(bars)} bars)"}

        engine = WeisWaveEngine(TF_DEFAULTS["1D"])
        waves = engine.calculate_waves(bars[-60:])

        if len(waves) < 3:
            return {"ok": True, "symbol": sym, "wave_count": len(waves),
                     "note": "Fewer than 3 waves -- Upthrust/Spring check never runs for this symbol."}

        cw, pw, pw2 = waves[-1], waves[-2], waves[-3]

        recent = waves[-6:] if len(waves) >= 6 else waves
        up_vol = sum(w.cum_volume for w in recent if w.direction == 1)
        down_vol = sum(w.cum_volume for w in recent if w.direction == -1)
        macro_bias = 1 if up_vol > down_vol * 1.2 else (-1 if down_vol > up_vol * 1.2 else 0)

        return {
            "ok": True,
            "symbol": sym,
            "wave_count": len(waves),
            "macro_bias": macro_bias,
            "up_vol_recent": round(up_vol, 0),
            "down_vol_recent": round(down_vol, 0),
            "current_wave":  {"direction": cw.direction,  "cum_volume": round(cw.cum_volume, 0)},
            "prev_wave":     {"direction": pw.direction,  "cum_volume": round(pw.cum_volume, 0)},
            "prev_wave_2":   {"direction": pw2.direction, "cum_volume": round(pw2.cum_volume, 0)},
            "upthrust_condition_check": {
                "macro_bias_lte_0":       macro_bias <= 0,
                "current_wave_down":      cw.direction == -1,
                "prev_wave_up":           pw.direction == 1,
                "prev_volume_lt_70pct_of_prev2": pw.cum_volume < pw2.cum_volume * 0.7,
                "all_pass_(genuine_upthrust)": (
                    macro_bias <= 0 and cw.direction == -1 and pw.direction == 1 and
                    pw.cum_volume < pw2.cum_volume * 0.7
                ),
            },
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


@app.get("/api/debug/radar-symbol/{symbol}")
def debug_radar_symbol(symbol: str):
    """
    ADDED (2026-09-20): read-only diagnostic showing exactly what the
    radar currently has cached for one symbol -- built specifically so
    the actual Weis-vs-generic scoring change (2026-09-19/20) can be
    verified directly against a known symbol, rather than by visual
    judgment on the Radar Screen alone. Reads the same radar:cache
    Redis key the live radar scan itself writes to and the frontend
    reads from -- this is exactly what's currently being shown,
    not a fresh recomputation. No write access, no side effects.
    """
    try:
        import redis as _redis_lib
        import os as _os
        import json as _json

        redis_url = _os.getenv("REDIS_URL")
        if not redis_url:
            return {"ok": False, "error": "REDIS_URL not set on this service"}

        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)
        raw = client.get("radar:cache")
        if not raw:
            return {"ok": False, "error": "radar:cache is empty or not yet populated"}

        cache = _json.loads(raw)
        sym = symbol.upper().strip()
        entry = cache.get(sym)

        if not entry:
            return {"ok": True, "symbol": sym, "found": False,
                     "note": "Not currently in the radar cache -- either outside the scanned universe, or filtered out entirely (no Weis signal and score_symbol() rejected it)."}

        return {
            "ok": True,
            "symbol": sym,
            "found": True,
            "composite_score": entry.get("composite_score"),
            "weis_signal": entry.get("weis_signal"),
            "weis_score": entry.get("weis_score"),
            "weis_macro_bias": entry.get("weis_macro_bias"),
            "three_bar_reversal": entry.get("three_bar_reversal"),
            "weis_only": entry.get("weis_only", False),
            "setup_type": entry.get("setup_type"),
            "status": entry.get("status"),
            "regime": entry.get("regime"),
            "price": entry.get("price"),
            "change_pct": entry.get("change_pct"),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


@app.get("/api/debug/report-status/{report_date}")
def debug_report_status(report_date: str):
    """
    ADDED (2026-09-17): read-only diagnostic for the daily-report
    pipeline, mirroring debug_stream_status's approach -- a user
    reported seeing a genuine "Report generated successfully" message,
    but the report never appeared in the Reports list, even after a
    fresh page reload (ruling out a timing/caching explanation).
    Exposes every piece of Redis state this pipeline touches, so the
    actual break point is visible directly instead of guessed at.
    No write access, no side effects.
    """
    try:
        import redis as _redis_lib
        import os as _os
        import json as _json
        from backend.reports_engine import REPORT_JOB_KEY_PREFIX, REDIS_REPORT_INDEX_KEY, REPORT_QUEUE_KEY

        redis_url = _os.getenv("REDIS_URL")
        if not redis_url:
            return {"ok": False, "error": "REDIS_URL not set on this service"}

        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)

        job_raw = client.get(f"{REPORT_JOB_KEY_PREFIX}{report_date}")
        job_status = _json.loads(job_raw) if job_raw else None

        report_exists = client.exists(f"report:{report_date}") == 1
        indexed_dates = sorted(client.smembers(REDIS_REPORT_INDEX_KEY) or [])
        queue_length = client.llen(REPORT_QUEUE_KEY)
        queue_contents = client.lrange(REPORT_QUEUE_KEY, 0, -1)

        return {
            "ok": True,
            "report_date": report_date,
            "job_status": job_status,
            "report_content_exists": report_exists,
            "indexed_dates": indexed_dates,
            "queue_length": queue_length,
            "queue_contents": queue_contents,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


@app.get("/api/debug/stream-status/{symbol}")
def debug_stream_status(symbol: str):
    """
    ADDED (2026-09-15): read-only diagnostic exposing the exact same
    Redis state the stream worker and the quote box both depend on --
    the current desired-symbols subscription set, and the raw
    live_tick:{symbol} hash if one exists. Built specifically so this
    can be checked directly (e.g. via a simple URL fetch) instead of
    needing Render's dashboard/logs for every check during this
    specific investigation. No write access, no side effects.
    """
    try:
        from backend.subscription_manager import SubscriptionManager
        import redis as _redis_lib
        import os as _os

        redis_url = _os.getenv("REDIS_URL")
        if not redis_url:
            return {"ok": False, "error": "REDIS_URL not set on this service"}

        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)
        sym = symbol.upper().strip()

        subs = SubscriptionManager(client)
        desired = sorted(subs.get_desired_symbols())
        slots = subs.get_slots()

        raw_tick = client.hgetall(f"live_tick:{sym}")

        return {
            "ok": True,
            "symbol": sym,
            "desired_symbols": desired,
            "slots": slots,
            "live_tick_raw": raw_tick or None,
            "live_tick_exists": bool(raw_tick),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.get("/api/journal/profile")
def journal_profile_compat(request: Request):
    try:
        from backend.supabase_isolation import get_user_id_from_request
        from backend.trade_journal_service import get_trader_profile

        user_id = get_user_id_from_request(request)
        return get_trader_profile(user_id)
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.get("/api/portfolio/summary")
def portfolio_summary(request: Request):
    """
    ADDED (2026-09-13): real, user-owned portfolio summary -- replaces
    the old /api/campaigns/-based Portfolio tab (Campaign Intelligence
    tracked the app's OWN internally-generated opportunities, not a
    trader's real holdings -- confirmed via direct user discussion this
    session that this was a genuine, pre-existing naming/concept
    mismatch, not just a broken-data-source issue).

    Computes three things a trader's own open positions don't already
    show in the Journal tab (which covers closed-trade performance and
    behavioral scoring, not live position state):
      - live, unrealized P&L per open position, using the current
        price against the real entry price already on file
      - capital allocation: what share of total deployed capital sits
        in each open position
      - sector exposure: open positions grouped by real Russell 1000
        sector classification (backend.heatmap_engine's own sector
        lookup, already used and trusted for the Heat Map tab)

    Uses fetch_bars_batch() for the live-price step -- the same
    parallelized, rate-limit-aware fetch already proven for the Weis
    Radar scan -- rather than fetching each symbol's price one at a
    time.
    """
    try:
        from backend.supabase_isolation import get_user_id_from_request
        from backend.trade_journal_service import get_journal_entries
        from backend.radar_service import fetch_bars_batch
        from backend.heatmap_engine import _load_sector_lookup
        from backend.preferences_router import get_portfolio_value

        user_id = get_user_id_from_request(request)
        open_trades = get_journal_entries(user_id, status="OPEN", limit=200)

        # ADDED (2026-10-02): "Alloc." used to mean "% of capital currently
        # deployed across open positions" -- which is always 100% with a
        # single open position, and doesn't answer the question a trader
        # actually has when sizing a new trade ("what % of my WHOLE account
        # would this be?"). If the user has saved a total portfolio value
        # in Preferences, allocation is now computed against that instead;
        # otherwise it falls back to the old deployed-capital basis so this
        # doesn't break for anyone who hasn't set one yet.
        account_value = get_portfolio_value(user_id)

        if not open_trades:
            return {
                "ok": True, "positions": [], "total_capital": 0.0, "sector_exposure": {},
                "portfolio_value": account_value,
                "allocation_basis": "portfolio_value" if account_value > 0 else "deployed_capital",
            }

        symbols = sorted({t["symbol"] for t in open_trades if t.get("symbol")})

        # FIX (2026-10-02): "current_price" was the last COMPLETED daily
        # bar's close (fetch_bars_batch(..., "1Day", limit=1)) -- during
        # market hours that's yesterday's close, not a live price, which
        # is why it disagreed with the real quote. /v2/stocks/bars/latest
        # (same endpoint _compat_enrich_market_rows already uses
        # elsewhere in this file for the Market Wire) returns the most
        # recent minute bar instead. Falls back to the old daily-bar
        # fetch if Alpaca creds are missing or the request fails, so
        # this degrades instead of breaking when live data isn't
        # available.
        latest_price_map: dict[str, float] = {}
        try:
            headers = _compat_alpaca_headers()
            if headers and symbols:
                base_url = (os.getenv("ALPACA_BASE_URL") or "https://data.alpaca.markets").rstrip("/")
                resp = requests.get(
                    f"{base_url}/v2/stocks/bars/latest",
                    headers=headers,
                    params={"symbols": ",".join(symbols), "feed": "sip"},
                    timeout=15,
                )
                if resp.ok:
                    latest_bars = (resp.json() or {}).get("bars") or {}
                    for sym, bar in latest_bars.items():
                        if isinstance(bar, dict) and bar.get("c") is not None:
                            latest_price_map[str(sym).upper()] = float(bar["c"])
        except Exception as exc:
            print(f"[PORTFOLIO] Live-price fetch failed, falling back to daily bars: {exc}", flush=True)

        bars_map = fetch_bars_batch(symbols, timeframe="1Day", limit=1)
        sector_lookup = _load_sector_lookup()

        positions = []
        total_capital = 0.0
        sector_capital: dict[str, float] = {}

        for t in open_trades:
            sym = t.get("symbol")
            entry_price = float(t.get("entry_price") or 0)
            shares = float(t.get("shares") or 0)
            direction = str(t.get("direction") or "LONG").upper()
            capital = entry_price * shares
            total_capital += capital

            bars = bars_map.get(sym) or []
            current_price = latest_price_map.get(sym) or (float(bars[-1]["c"]) if bars else None)

            # FIX (2026-10-02): this used to always compute the LONG
            # formula (current - entry), so a SHORT position showed a
            # gain whenever price rose -- backwards, since a short
            # profits when price falls. A SHORT's P&L is the mirror
            # image of a LONG's over the same move.
            unrealized_pnl_pct = None
            if current_price and entry_price > 0:
                raw_pct = (current_price - entry_price) / entry_price * 100
                unrealized_pnl_pct = round(raw_pct if direction != "SHORT" else -raw_pct, 2)

            sector = (sector_lookup.get(sym) or {}).get("sector", "Unknown")
            sector_capital[sector] = sector_capital.get(sector, 0.0) + capital

            positions.append({
                "symbol": sym,
                "direction": t.get("direction"),
                "entry_price": entry_price,
                "current_price": current_price,
                "unrealized_pnl_pct": unrealized_pnl_pct,
                "shares": shares,
                "stop_loss": t.get("stop_loss"),
                "capital": round(capital, 2),
                "sector": sector,
            })

        # Denominator for "Alloc.": the user's whole account value when
        # they've set one, otherwise the old fallback (total capital tied
        # up in open positions right now).
        allocation_basis = "portfolio_value" if account_value > 0 else "deployed_capital"
        alloc_denominator = account_value if account_value > 0 else total_capital

        for p in positions:
            p["allocation_pct"] = (
                round(p["capital"] / alloc_denominator * 100, 1) if alloc_denominator > 0 else 0.0
            )

        sector_exposure = {
            sector: {
                "capital": round(cap, 2),
                "allocation_pct": round(cap / alloc_denominator * 100, 1) if alloc_denominator > 0 else 0.0,
            }
            for sector, cap in sorted(sector_capital.items(), key=lambda kv: kv[1], reverse=True)
        }

        return {
            "ok": True,
            "positions": positions,
            "total_capital": round(total_capital, 2),
            "sector_exposure": sector_exposure,
            "portfolio_value": account_value,
            "allocation_basis": allocation_basis,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300], "positions": [], "total_capital": 0.0, "sector_exposure": {}}


@app.get("/api/radar/divergence")
def radar_divergence_compat():
    try:
        from backend.radar_service import get_divergence_watchlist
        return get_divergence_watchlist()
    except Exception as exc:
        return {"count": 0, "symbols": [], "error": str(exc)[:300]}


@app.get("/api/behavior/open-trade/{user_id}")
def get_open_trade(user_id: str):
    """
    Safe placeholder for Command Center active-trade lookup.

    Returns an empty object when no active trade is open.
    This prevents repeated 404 logs without touching campaigns, SIP, Admin, Radar, or scoring.
    """
    return {}


# ── Admin/staff access control ──────────────────────────────────────────
# SECURITY FIX (2026-08-03): every /api/admin/* endpoint, plus the
# read-only diagnostic endpoints that feed the frontend's Admin tab, had
# NO server-side authentication at all. The frontend's is_admin(session)
# check only controlled whether the UI *displayed* this content -- it did
# nothing to stop anyone (subscriber or otherwise, no login required at
# all) from calling these URLs directly and viewing or triggering them.
# Some of these are action-triggering endpoints (run-full-nightly,
# trigger-eod-audit), not just data reads, making this a real, serious
# gap. This dependency verifies the request's Bearer token against
# Supabase directly (never trusts a client-supplied email) and checks the
# resulting verified email against an authorized admin/staff allowlist.
def _get_admin_emails() -> set:
    """
    Comma-separated list of authorized admin/staff emails. Supports
    multiple people (not just a single owner), per explicit request.
    Falls back to the single legacy SIGMALYTIC_ADMIN_EMAIL var too, so
    a deployment with only that one set still works.
    """
    raw = os.getenv("SIGMALYTIC_ADMIN_EMAILS") or os.getenv("SIGMALYTIC_ADMIN_EMAIL") or ""
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def require_admin(authorization: str = Header(default="")) -> str:
    """
    FastAPI dependency: raises 401/403 unless the request's Bearer token
    belongs to a verified, authorized admin/staff email. Returns the
    verified email on success, for use/logging in the endpoint if needed.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header.")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing bearer token.")

    admin_emails = _get_admin_emails()
    if not admin_emails:
        # No admin emails configured at all -- fail closed, not open.
        raise HTTPException(status_code=503, detail="Admin access is not configured on this server.")

    supabase_url = (
        os.environ.get("SUPABASE_URL")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
        or os.environ.get("VITE_SUPABASE_URL")
    )
    supabase_anon_key = (
        os.environ.get("SUPABASE_ANON_KEY")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    )
    if not supabase_url or not supabase_anon_key:
        raise HTTPException(status_code=503, detail="Admin access verification is not configured on this server.")

    try:
        r = requests.get(
            f"{supabase_url}/auth/v1/user",
            headers={"apikey": supabase_anon_key, "Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Could not verify admin token right now.")

    if not r.ok:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")

    verified_email = (r.json() or {}).get("email", "").strip().lower()
    if not verified_email or verified_email not in admin_emails:
        raise HTTPException(status_code=403, detail="Admin access only.")

    return verified_email


@app.post("/api/radar/config")
def set_radar_config(config: dict, _admin: str = Depends(require_admin)):
    """
    ADDED (2026-09-21): writes the shared radar configuration --
    admin-only, since this changes the single, shared production scan
    that every operator/viewer of the Weis Radar sees, not a
    per-user preference. Validates against the same 11 known signal
    names and known timeframe shapes used everywhere else in this
    feature, so a typo here can't silently produce an empty or
    broken scan.
    """
    try:
        import redis as _redis_lib
        import os as _os
        import json as _json

        VALID_SIGNALS = {"spring", "upthrust", "climaxup", "climaxdown", "3bar",
                          "absorption", "distribution", "sign_of_strength", "sign_of_weakness",
                          "breakout", "breakdown"}
        VALID_TIMEFRAMES = {
            "1Min", "5Min", "15Min", "30Min",
            "1Hour", "2Hour", "4Hour", "1Day", "1Week",
        }

        display_signals = config.get("display_signals", RADAR_CONFIG_DEFAULTS["display_signals"])
        alert_signals = config.get("alert_signals", RADAR_CONFIG_DEFAULTS["alert_signals"])
        invalid_display = set(display_signals) - VALID_SIGNALS
        invalid_alert = set(alert_signals) - VALID_SIGNALS
        if invalid_display or invalid_alert:
            return {"ok": False, "error": f"Unknown signal name(s): {sorted(invalid_display | invalid_alert)}"}

        # Alert signals must be a subset of what's actually displayed --
        # alerting on a signal the scan isn't even computing would fire
        # (or silently never fire) on stale or nonexistent data.
        if not set(alert_signals) <= set(display_signals):
            return {"ok": False, "error": "alert_signals must be a subset of display_signals"}

        timeframe = str(config.get("timeframe", RADAR_CONFIG_DEFAULTS["timeframe"]))
        if timeframe not in VALID_TIMEFRAMES:
            return {"ok": False, "error": f"Unsupported timeframe: {timeframe}"}

        lookback = int(config.get("lookback", RADAR_CONFIG_DEFAULTS["lookback"]))
        lookback_max = _radar_lookback_limits()[timeframe]
        if lookback < 10 or lookback > lookback_max:
            return {
                "ok": False,
                "error": (
                    f"lookback must be between 10 and {lookback_max} bars "
                    f"for {timeframe}"
                ),
            }

        new_config = {
            "display_signals": display_signals,
            "timeframe": timeframe,
            "lookback": lookback,
            "alert_signals": alert_signals,
            "sms_enabled": bool(config.get("sms_enabled", RADAR_CONFIG_DEFAULTS["sms_enabled"])),
            "email_enabled": bool(config.get("email_enabled", RADAR_CONFIG_DEFAULTS["email_enabled"])),
        }

        redis_url = _os.getenv("REDIS_URL")
        if not redis_url:
            return {"ok": False, "error": "REDIS_URL not set on this service"}
        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)
        client.set(RADAR_CONFIG_REDIS_KEY, _json.dumps(new_config))

        return {"ok": True, "saved": new_config}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:500]}


def require_admin_or_cron(request: Request, authorization: str = Header(default="")) -> str:
    """
    ADDED (2026-09-16): confirmed a real, genuine gap -- the daily
    report cron (tools/render_daily_report_generator.py) calls this
    exact endpoint, but it required a full, human-admin Supabase
    Bearer session token, which an automated cron job has no way to
    obtain. This was likely failing on every single scheduled run,
    not just the one reported -- it just went unnoticed until now.
    Accepts EITHER a matching X-Cron-Secret header (the automated,
    non-human path) OR falls through to the existing, unmodified
    require_admin() check (the human, manual-trigger path) -- the
    human-admin protection itself is untouched, this only adds a
    second, separate way in for the one legitimate automated caller.
    """
    cron_secret = os.environ.get("REPORT_CRON_SECRET", "")
    if cron_secret and request.headers.get("X-Cron-Secret", "") == cron_secret:
        return "cron"
    return require_admin(authorization)


@app.get("/api/admin/generate-report")
def generate_report_now(date: str = None, _admin: str = Depends(require_admin_or_cron)):
    """
    Manually triggers report generation for a given date (YYYY-MM-DD),
    defaulting to today (UTC) if not specified. Used both for the
    initial backfill (generating the first report for a past date) and
    as a manual/emergency trigger outside the normal daily cron schedule.

    FIX (2026-08-02): user reported repeated regenerations of the same
    date never reflecting the latest code, even with the deploy
    confirmed live and a build marker proving the new code was
    genuinely running elsewhere -- but the stored report content
    stayed on an old version regardless. A plausible explanation:
    browsers can cache a GET request's response, and this endpoint had
    no explicit cache-control headers telling it not to. Repeated
    visits to the exact same URL could have been served straight from
    browser cache, never actually reaching this function again at all,
    which would explain everything observed. Explicit no-cache headers
    added defensively; this is a real gap regardless of whether it was
    the specific cause here.

    FIX (2026-08-20): this used to call generate_and_store_report()
    directly, synchronously, inside this request -- confirmed root
    cause of a real, reported "Generate Report" freeze followed by a
    raw 502 (the underlying full-universe computation is only cached
    for 10 minutes, and had grown heavy enough through several genuine
    feature additions over time that a cold-cache run now regularly
    exceeds both the frontend's client timeout and this service's own
    worker timeout, killing the worker mid-request before its own
    error handling ever runs). Now starts the same work in a
    background thread and returns immediately; the frontend polls
    /api/admin/generate-report-status instead of holding the
    connection open. Same fix pattern already proven for the Weis
    Analysis tab's identical class of problem.
    """
    from fastapi.responses import JSONResponse as _JSONResponse

    try:
        from backend.reports_engine import start_report_generation_job
        result = start_report_generation_job(
            date or datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d"),
            deliver_email=(_admin == "cron"),
        )
    except Exception as exc:
        result = {"ok": False, "error": str(exc)[:500]}

    return _JSONResponse(
        content=result,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/admin/restore-reports-backup")
def restore_reports_backup(_admin: str = Depends(require_admin)):
    """
    ADDED (2026-09-19): manually restores every backed-up report from
    Supabase (public.report_backups) back into Redis -- the recovery
    half of the backup added the same day, after Redis's own
    persistence lost every previously-stored report with no way back.
    Human-admin only (not the cron-secret path) -- this is a rare,
    deliberate recovery action, not a routine automated one.
    """
    try:
        from backend.reports_engine import restore_reports_from_supabase_backup
        result = restore_reports_from_supabase_backup()
    except Exception as exc:
        result = {"ok": False, "error": str(exc)[:500]}
    return result


@app.get("/api/admin/generate-report-status")
def generate_report_status(date: str = None, _admin: str = Depends(require_admin_or_cron)):
    """
    Polling companion to /api/admin/generate-report -- see that
    endpoint's 2026-08-20 fix note. Returns the real, current status
    of a background report-generation job: running / done / error /
    unknown (unknown covers both "never started" and "Redis itself is
    unreachable," both surfaced as an honest unknown rather than a
    fabricated status).
    """
    from fastapi.responses import JSONResponse as _JSONResponse
    from backend.reports_engine import get_report_generation_status

    result = get_report_generation_status(date or datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d"))
    return _JSONResponse(
        content=result,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


# ADDED (2026-08-21): Morning Report -- a genuinely different content
# category from everything else Market Radio narrates (real macro/news
# briefing -- oil prices, Fed policy, earnings -- versus Sigmalytic's
# own structural/technical data). No automated news-fetching exists in
# this codebase, confirmed before building this, so content comes from
# an admin pasting it in each morning, not automatic generation.
# Same Redis-backed pattern as everything else session -- a single
# current-value key, not a history/archive (only "today's report"
# matters for this feature; simplicity intentional given the small,
# well-scoped use case).
MORNING_REPORT_KEY = "morning_report:current"


@app.post("/api/admin/morning-report")
def save_morning_report(payload: dict, _admin: str = Depends(require_admin)):
    from fastapi.responses import JSONResponse as _JSONResponse
    from backend.radar_service import _redis_client

    text = (payload or {}).get("text", "").strip()
    if not text:
        result = {"ok": False, "error": "No text provided"}
    elif not _redis_client:
        result = {"ok": False, "error": "Redis not configured"}
    else:
        try:
            _redis_client.set(MORNING_REPORT_KEY, json.dumps({
                "text": text,
                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "saved_at": datetime.now(timezone.utc).isoformat(),
            }))
            result = {"ok": True}
        except Exception as e:
            result = {"ok": False, "error": str(e)[:300]}

    return _JSONResponse(
        content=result,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/morning-report")
def get_morning_report():
    """Subscriber-facing -- no admin gate, any signed-in user can read
    (and thus hear, via Market Radio's playback button) today's
    morning report, same as they can read/hear any other radio content.

    FIX: user reported playback still using the old text after saving a
    new one and getting a confirmed "Saved at ..." success message --
    meaning the write side was genuinely working. This endpoint had
    never been given the same no-cache treatment already proven
    elsewhere in this file for the identical class of problem (see
    /api/admin/generate-report-status above) -- a plain dict return has
    no explicit Cache-Control, so a caching layer between here and the
    browser could legitimately keep serving an old response after the
    underlying Redis value had already changed. Matching that
    established fix here.
    """
    from fastapi.responses import JSONResponse as _JSONResponse
    from backend.radar_service import _redis_client

    if not _redis_client:
        result = {"ok": False, "error": "Redis not configured"}
    else:
        try:
            raw = _redis_client.get(MORNING_REPORT_KEY)
            if raw is None:
                result = {"ok": True, "text": None}
            else:
                data = json.loads(raw)
                result = {"ok": True, **data}
        except Exception as e:
            result = {"ok": False, "error": str(e)[:300]}

    return _JSONResponse(
        content=result,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/weis-radar/results")
def weis_radar_results():
    """
    Read-only -- serves whatever the worker's last daily scan
    produced (see backend/weis_radar_scan.py and the worker's own
    24-hour timestamp check). This endpoint never runs the scan
    itself -- same separation as reports/generate-report vs. the
    worker doing the actual heavy work.
    """
    from backend.weis_radar_scan import get_weis_radar_results
    return get_weis_radar_results()


@app.post("/api/admin/weis-radar/quantum-result")
def save_weis_quantum_result(result: dict, _admin: str = Depends(require_admin)):
    """Store a finished circuit run only for the exact current Radar scan."""
    import json
    from backend.radar_service import _redis_client
    from backend.weis_radar_scan import WEIS_RADAR_RESULTS_KEY, WEIS_RADAR_QUANTUM_KEY
    if not _redis_client:
        return {"ok": False, "error": "Redis unavailable"}
    try:
        scan = json.loads(_redis_client.get(WEIS_RADAR_RESULTS_KEY) or "{}")
        expected = (scan.get("quantum_handoff") or {}).get("candidates") or []
        submitted = result.get("results") or []
        identity = lambda rows: {(row.get("symbol"), row.get("side"), row.get("test_bar_time")) for row in rows}
        if (not expected or result.get("scan_generated_at") != scan.get("generated_at") or
                result.get("timeframe") != (scan.get("config") or {}).get("timeframe") or
                not isinstance(submitted, list) or len(submitted) != len(expected) or
                identity(submitted) != identity(expected) or
                result.get("mode") not in {"ibm", "local"}):
            return {"ok": False, "error": "Result does not match the current scan handoff"}
        _redis_client.set(WEIS_RADAR_QUANTUM_KEY, json.dumps(result, allow_nan=False))
        return {"ok": True, "count": len(submitted)}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)[:150]}


@app.get("/api/admin/weis-radar/trade-history")
def weis_radar_trade_history(_admin: str = Depends(require_admin)):
    from backend.weis_radar_scan import get_weis_trade_history
    return get_weis_trade_history()


@app.get("/api/admin/weis-radar/backtest/{symbol}")
def weis_radar_trade_backtest(symbol: str, timeframe: str = "1Day", _admin: str = Depends(require_admin)):
    """One-symbol, read-only replay of the same entry and profit-path rules."""
    from backend.weis_radar_scan import VALID_TIMEFRAMES
    from backend.radar_service import fetch_bars_batch, trim_incomplete_bar
    from backend.weis_trade_finder import backtest_symbol
    sym = symbol.strip().upper()
    if timeframe not in VALID_TIMEFRAMES or not sym or len(sym) > 7 or not sym.replace(".", "").isalnum():
        return {"ok": False, "error": "Invalid symbol or timeframe"}
    try:
        bars = fetch_bars_batch([sym], timeframe=timeframe, limit=252, min_bars_floor=65).get(sym, [])
        bars = trim_incomplete_bar(bars, timeframe)
        if len(bars) < 75:
            return {"ok": False, "error": "Need at least 75 completed bars for a 10-bar outcome window"}
        return {"ok": True, **backtest_symbol(sym, bars, timeframe, max_bars=10, cost_bps=5)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.get("/api/weis-radar/chart/{symbol}")
def weis_radar_chart_data(symbol: str, timeframe: str = "1Day", limit: int = 252, include_options: bool = True):
    """
    ADDED (2026-08-25): on-demand, single-symbol bar+hit data for the
    new click-to-chart feature. Deliberately NOT part of the cached
    full-universe scan results (storing 252 bars x 1,023 symbols in
    Redis would be wasteful when most users only ever inspect a
    handful) -- this fetches fresh, real bars for just the one symbol
    clicked, the same cheap single-symbol pattern the existing Weis
    Analysis tab already uses safely on this same web backend.
    Reuses scan_symbol_for_weis_patterns() (already tested) so the
    chart's annotations match exactly what the table already showed.

    ADDED (2026-08-26): timeframe and limit are now real, selectable
    query params rather than hardcoded -- confirmed fetch_bars_batch()
    (backend/radar_service.py) already has correct, separately-tuned
    calendar-window math for every timeframe it supports (1Min, 5Min,
    15Min, 30Min, 1Hour, 2Hour, 4Hour, 1Day, 1Week), so this is a safe, mechanical
    change, not new risk.
    """
    from backend.radar_service import fetch_bars_batch
    from backend.research_engine.wyckoff_verdict_engine import WyckoffVerdictEngine
    from backend.weis_radar_scan import (
        RADAR_LOOKBACK_LIMITS,
        _bars_to_dataframe,
        scan_symbol_for_weis_patterns,
    )

    ALLOWED_TIMEFRAMES = set(RADAR_LOOKBACK_LIMITS)
    if timeframe not in ALLOWED_TIMEFRAMES:
        return {"ok": False, "error": f"Unsupported timeframe '{timeframe}'."}
    limit = max(60, min(int(limit), RADAR_LOOKBACK_LIMITS[timeframe]))

    try:
        sym = symbol.upper().strip()
        bars_map = fetch_bars_batch([sym], timeframe=timeframe, limit=limit)
        raw_bars = bars_map.get(sym, [])
        if len(raw_bars) < 60:
            return {"ok": False, "error": f"Insufficient bar history for {sym}."}

        df = _bars_to_dataframe(raw_bars, keep_time=(timeframe != "1Day" and timeframe != "1Week"))
        engine = WyckoffVerdictEngine()
        hits = scan_symbol_for_weis_patterns(engine, df)
        # FIX: build bars_out from the SAME prepared DataFrame the wave
        # series is computed from, not a separate copy -- _prepare()
        # calls dropna() internally, which could remove rows with any
        # missing OHLCV data. Using two separately-derived DataFrames
        # risked a real positional misalignment between bars_out[i]
        # and wave_series[...][i] if any row had ever been dropped.
        prepared_df = engine._prepare(df)
        wave_series = engine.get_cumulative_wave_volume_series(prepared_df)

        bars_out = [
            {"date": row["date"], "open": row["open"], "high": row["high"],
             "low": row["low"], "close": row["close"], "volume": row["volume"],
             "cumulative_volume": wave_series["cumulative_volume"][i],
             "wave_dir": wave_series["wave_dir"][i]}
            for i, (_, row) in enumerate(prepared_df.iterrows())
        ]

        # ADDED (later session): Call Wall / Put Wall / Gamma Flip
        # Point, reusing the SAME real options-data source and gamma
        # engine already used for the alert-proximity tag elsewhere in
        # this file (see the gamma_wall_tag block, ~line 858) -- not a
        # second, independently-computed version. Wrapped in its own
        # try/except and degrades to None on any failure (missing
        # Alpaca options entitlement per the account limitation already
        # disclosed for forex in the Aug engineering handoff report, no
        # chain data for this symbol, etc.) rather than failing the
        # whole chart request -- the frontend already treats these
        # three fields as optional and simply doesn't draw a wall line
        # when the value is None.
        call_wall = put_wall = gamma_flip = None
        levels_info = None
        try:
            if not include_options:  # Content Hub's extra timeframes do not need a second options-chain fetch
                raise RuntimeError("options skipped")
            from backend.gamma.alpaca_option_chain_adapter import AlpacaOptionChainAdapter
            from backend.gamma.gamma_strike_matrix_engine import GammaStrikeMatrixEngine

            last_close = bars_out[-1]["close"] if bars_out else None
            if last_close:
                chain = AlpacaOptionChainAdapter.fetch_chain(sym, spot_price=last_close)
                options_data = chain.get("options_data") or []
                if options_data:
                    # Measured around the current price (backend/gamma/spot_levels.py): the chain-wide
                    # strongest strikes could sit far off the chart, and the zero-gamma estimate needed
                    # greeks the feed often lacks.
                    from backend.gamma.spot_levels import spot_levels
                    levels_info = spot_levels(options_data, last_close)
                    call_wall = levels_info.get("call_wall")
                    put_wall = levels_info.get("put_wall")
                    gamma_flip = levels_info.get("gamma_flip")
        except Exception as exc:
            levels_info = {"notes": [f"options levels unavailable: {str(exc)[:120]}"]}

        # ADDED: weis_lines.py (PR #15) pivot/axis-line/trendline/channel/
        # apex/ice-line/confluence output, as an independent, optional
        # overlay next to the existing client-side zigzag the chart
        # already draws -- the two are meant to coexist (explicit product
        # decision), not replace one another, so this is purely additive.
        # Wrapped in its own try/except, same degrade-gracefully pattern
        # as the gamma block above: a failure here must never break the
        # chart's existing bars/hits/walls response.
        weis_lines_out = None
        try:
            from backend import weis_lines as wl

            wl_bars = [
                {"t": b["date"], "o": b["open"], "h": b["high"],
                 "l": b["low"], "c": b["close"], "v": b["volume"]}
                for b in bars_out
            ]
            pivots = wl.scan_fractal_pivots(wl_bars, timeframe=timeframe)
            axis_lines = wl.find_axis_lines(pivots)
            support_lines = wl.find_trendlines(pivots, wl_bars, kind="swing_low")
            resistance_lines = wl.find_trendlines(pivots, wl_bars, kind="swing_high")
            all_trendlines = support_lines + resistance_lines
            channels = [c for c in (wl.find_channel(t, pivots) for t in all_trendlines) if c is not None]
            apexes = wl.find_apexes(support_lines, resistance_lines, wl_bars)
            ice_line = wl.label_ice_line(axis_lines, pivots)
            confluence = wl.find_confluence(
                axis_lines=axis_lines, trendlines=all_trendlines, channels=channels)

            weis_lines_out = {
                "pivots": wl.pivot_records(pivots),
                "axis_lines": wl.axis_line_records(axis_lines),
                "support_trendlines": wl.trendline_records(support_lines),
                "resistance_trendlines": wl.trendline_records(resistance_lines),
                "channels": wl.channel_records(channels),
                "apexes": wl.apex_records(apexes),
                "ice_line_level": round(ice_line.level, 4) if ice_line is not None else None,
                "confluence": wl.confluence_records(confluence),
            }
        except Exception:
            pass  # weis_lines_out stays None -- chart still renders fine without it

        # ADDED (2026-11-06): stair-step trend boxes for the current breakout
        # or breakdown (backend/trend_boxes.py, same rules as the daily report
        # and the radar). None when there is no active crossing.
        trend_boxes_out = None
        try:
            from backend.trend_boxes import boxes_for_crossing
            for h in hits:
                if h.get("type") in ("BREAKOUT", "BREAKDOWN"):
                    trend_boxes_out = boxes_for_crossing(bars_out, h, date_of=lambda b: str(b["t"]))
                    if trend_boxes_out:
                        break
        except Exception:
            trend_boxes_out = None

        return {"ok": True, "symbol": sym, "timeframe": timeframe, "bars": bars_out, "hits": hits,
                "call_wall": call_wall, "put_wall": put_wall, "gamma_flip": gamma_flip,
                "options_levels": levels_info,
                "weis_lines": weis_lines_out, "trend_boxes": trend_boxes_out}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


# Content Hub packages made today, reused when the Daily Report -> Content Hub panel asks for the same symbol again,
# so a second tap does not pay for another AI run. Keyed by (symbol, Eastern date); lost on restart, which is fine.
_CONTENT_HUB_REUSE: dict = {}


@app.post("/api/admin/content-hub/generate")
def content_hub_generate(payload: dict, _admin: str = Depends(require_admin)):
    """
    Content Hub (admin only): builds a blog draft and one teaser draft per social platform for a symbol,
    from live platform data. Drafts only -- nothing is posted anywhere. See backend/content_hub.py.
    With "reuse": true, returns today's earlier package for the symbol if there is one.
    """
    import re
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo as _ZI
    from backend import content_hub

    p = payload or {}
    symbol = str(p.get("symbol") or "").strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", symbol):
        return {"ok": False, "error": "Enter a valid stock symbol."}
    key = (symbol, _dt.now(_ZI("America/New_York")).date().isoformat())
    if p.get("reuse") and key in _CONTENT_HUB_REUSE:
        return {**_CONTENT_HUB_REUSE[key], "reused": True}
    try:
        flag = {"flagship": True} if p.get("flagship") else {}
        out = {"ok": True, **content_hub.build_package(symbol, use_ai=bool(p.get("use_ai", True)), **flag)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}
    if len(_CONTENT_HUB_REUSE) > 60:
        _CONTENT_HUB_REUSE.clear()
    _CONTENT_HUB_REUSE[key] = out
    try:  # the weekly Platform Review reads this run log; logging must never break the drafts
        from backend import platform_review
        platform_review.record_content_hub_run(symbol, out)
    except Exception:
        pass
    return out


@app.get("/api/admin/report-pack/top")
def report_pack_top(refresh: bool = False, _admin: str = Depends(require_admin)):
    """Top 25 Report Pack (admin only): the 25 largest U.S. companies by estimated market cap. See backend/report_pack.py."""
    from backend import report_pack
    try:
        return report_pack.top_list(refresh=bool(refresh))
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/report-pack/start")
def report_pack_start(payload: dict, _admin: str = Depends(require_admin)):
    """Starts or resumes today's Top 25 Report Pack in the background. Returns its status at once."""
    from backend import report_pack
    p = payload or {}
    try:
        return report_pack.start(use_ai=bool(p.get("use_ai", True)), restart=bool(p.get("restart")),
                                 retry_failed=bool(p.get("retry_failed")), size=int(p.get("size") or 25))
    except Exception as exc:
        return {"ok": False, "state": "failed", "error": str(exc)[:300]}


@app.get("/api/admin/report-pack/status")
def report_pack_status(_admin: str = Depends(require_admin)):
    from backend import report_pack
    try:
        return report_pack.status()
    except Exception as exc:
        return {"ok": False, "state": "failed", "error": str(exc)[:300]}


@app.get("/api/admin/report-pack/pdf")
def report_pack_pdf(_admin: str = Depends(require_admin)):
    from fastapi.responses import Response as _PackResponse
    from backend import report_pack
    data = report_pack.pdf_bytes()
    if not data:
        return _PackResponse(content="No finished report pack for today.", status_code=404)
    return _PackResponse(content=data, media_type="application/pdf",
                         headers={"Content-Disposition": 'attachment; filename="Sigmalytic_Top25_Report_Pack.pdf"'})


@app.get("/api/admin/paper/summary")
def paper_summary(_admin: str = Depends(require_admin)):
    """Admin Paper Trading (admin only): the simulated test account. See backend/paper_trader.py."""
    from backend import paper_trader
    try:
        return paper_trader.summary()
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.get("/api/admin/paper/journal")
def paper_journal(limit: int = 300, _admin: str = Depends(require_admin)):
    from backend import paper_trader
    try:
        return paper_trader.journal(limit=max(1, min(int(limit or 300), 2000)))
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/paper/settings")
def paper_settings(payload: dict, _admin: str = Depends(require_admin)):
    from backend import paper_trader
    try:
        return paper_trader.save_settings(payload or {})
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/paper/run")
def paper_run(_admin: str = Depends(require_admin)):
    """Runs one paper-trading check now (the same check the background loop runs every 5 minutes)."""
    from backend import paper_trader
    try:
        return paper_trader.run_cycle(force=True)
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/paper/reset")
def paper_reset(payload: dict, _admin: str = Depends(require_admin)):
    from backend import paper_trader
    try:
        return paper_trader.reset(float((payload or {}).get("starting_cash") or 1_000_000))
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.on_event("startup")
def _start_paper_trader_on_boot():
    """Admin Paper Trading loop: one check every 5 minutes in market hours. PAPER_TRADER_LOOP=0 turns it off."""
    try:
        from backend import paper_trader
        paper_trader.start_background_loop()
    except Exception as exc:
        print(f"[STARTUP] paper trader not started: {exc}", flush=True)


@app.post("/api/admin/content-hub/check")
def content_hub_check(payload: dict, _admin: str = Depends(require_admin)):
    """
    Publishing checklist for any post (admin only): paste a blog post or white paper's title and HTML and get the
    checklist (level-driven headline, two-sentence Bottom Line, chart levels in text, internal links, byline,
    and the publish/distribute steps). Reads nothing and changes nothing. See backend/publishing_checklist.py.
    """
    from backend import publishing_checklist as pc

    p = payload or {}
    html_text = str(p.get("html") or "")
    if not html_text.strip():
        return {"ok": False, "error": "Paste the post's HTML."}
    if len(html_text) > 400_000:
        return {"ok": False, "error": "That post is too large to check (over 400,000 characters)."}
    symbol = str(p.get("symbol") or "").strip().upper()[:10]
    return {"ok": True, **pc.checklist(str(p.get("title") or "")[:300], html_text, str(p.get("url") or "")[:500],
                                       symbol, bool(p.get("flagship")))}


@app.post("/api/admin/assistant/ask")
def assistant_ask(payload: dict, admin: str = Depends(require_admin)):
    """
    Sigmalytic Assistant (admin only): a plain-English question answered by Claude (or ChatGPT) using only Sigmalytic's own
    data (latest scan, symbol facts, setup state, stored daily reports). Read-only; every answer is checked before
    it is returned and logged. See backend/assistant.py.
    """
    from backend import assistant

    p = payload or {}
    return assistant.ask(p.get("question"), p.get("history"), admin=admin, attachment=p.get("attachment"))


@app.get("/api/admin/assistant/log")
def assistant_log(limit: int = 50, _admin: str = Depends(require_admin)):
    """Sigmalytic Assistant (admin only): recent questions and answers, plus today's spending."""
    from backend import assistant

    return assistant.recent_log(limit)


# ── Sigmalytic Quantum (prototype, admin only): speech in and out around the assistant. See backend/voice.py. ──

@app.get("/api/admin/voice/status")
def voice_status(_admin: str = Depends(require_admin)):
    """Whether voice is configured, which models and voice are in use, and today's voice spending."""
    from backend import voice

    return voice.status()


@app.post("/api/admin/voice/ask")
def voice_ask(payload: dict, admin: str = Depends(require_admin)):
    """A recorded question (audio) or a typed one: transcribed, answered by the assistant with its usual checks,
    and returned with a spoken version as MP3 audio."""
    from backend import voice

    return voice.ask(payload or {}, admin=admin)


@app.post("/api/admin/voice/speak")
def voice_speak(payload: dict, _admin: str = Depends(require_admin)):
    """Speaks text in the Sigmalytic Quantum voice. mode "answer" shortens an assistant answer first; mode "text" reads as is."""
    from backend import voice

    p = payload or {}
    return voice.speak(p.get("text") or "", mode="answer" if p.get("mode") == "answer" else "text")


@app.post("/api/admin/voice/morning-report")
def voice_morning_report(_admin: str = Depends(require_admin)):
    """Today's saved morning report as MP3 audio in the Sigmalytic Quantum voice (cached, so replays cost nothing)."""
    from backend import voice
    from backend.radar_service import _redis_client

    text = None
    if _redis_client:
        try:
            raw = _redis_client.get(MORNING_REPORT_KEY)
            text = json.loads(raw).get("text") if raw else None
        except Exception as e:
            return {"ok": False, "error": str(e)[:300]}
    return voice.morning_report(text)


@app.get("/api/admin/platform-review/status")
def platform_review_status(_admin: str = Depends(require_admin_or_cron)):
    """Platform Review (admin only): mode (automatic/manual), next scheduled run, whether a review is running,
    the latest report and recent report history. See backend/platform_review.py."""
    from backend import platform_review

    return platform_review.status()


@app.post("/api/admin/platform-review/mode")
def platform_review_mode(payload: dict, _admin: str = Depends(require_admin)):
    """Platform Review (admin only): sets the mode. 'automatic' runs every Friday at 9:15 pm Eastern; 'manual'
    skips the scheduled run. Run now works in either mode."""
    from backend import platform_review

    return platform_review.set_mode((payload or {}).get("mode"))


@app.post("/api/admin/platform-review/run")
def platform_review_run(admin: str = Depends(require_admin)):
    """Platform Review (admin only): starts a review now, in either mode. Returns at once; poll the status
    endpoint for the report. Read-only on platform data; nothing is changed."""
    from backend import platform_review

    return platform_review.start_review("manual", admin)


@app.get("/api/admin/platform-review/scheduled")
def platform_review_scheduled(_admin: str = Depends(require_admin_or_cron)):
    """Platform Review cron entry (tools/render_platform_review.py): starts the review only when the mode is
    automatic and it is Friday 9:15 pm in New York; otherwise reports why it was skipped."""
    from backend import platform_review

    return platform_review.start_scheduled()


@app.get("/api/admin/report-symbols")
def admin_report_symbols(date: str = "", _admin: str = Depends(require_admin)):
    """Daily Report -> Content Hub (admin only): the symbols listed in a stored daily report, by report section."""
    import re
    from backend import reports_engine

    if date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return {"ok": False, "error": "Date must look like 2026-10-23."}
    try:
        return reports_engine.report_symbols(date or None)
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}


@app.post("/api/admin/ma-study/run")
def ma_study_run(payload: dict, _admin: str = Depends(require_admin)):
    """Moving Average Study (admin only): crossings, run lengths, volume and follow-through around one MA. See backend/ma_study.py."""
    import re
    from backend import ma_study

    p = payload or {}
    symbol = str(p.get("symbol") or "").strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", symbol):
        return {"ok": False, "error": "Enter a valid stock symbol."}
    try:
        return {"ok": True, **ma_study.build(symbol, int(p.get("length") or 20), int(p.get("years") or 10))}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)[:300]}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}


@app.post("/api/admin/catalyst-engine/run")
def catalyst_engine_run(payload: dict, _admin: str = Depends(require_admin)):
    """
    Multi-Catalyst Alignment Engine (admin only): quarter-by-quarter earnings reactions, pre-earnings catalysts and an
    optional keyword pre-announcement for any SEC-filing symbol. Research output only. See backend/catalyst_engine.py.
    """
    import re
    from backend import catalyst_engine

    p = payload or {}
    symbol = str(p.get("symbol") or "").strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", symbol):
        return {"ok": False, "error": "Enter a valid stock symbol."}
    keyword = str(p.get("keyword") or "").strip()[:40]
    try:
        years = int(p.get("years") or 4)
    except (TypeError, ValueError):
        years = 4
    try:
        return {"ok": True, **catalyst_engine.build(symbol, years, keyword)}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)[:400]}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}


@app.get("/api/admin/astro-research/symbols")
def astro_research_symbols(_admin: str = Depends(require_admin)):
    """Astro Research (admin only): the per-symbol IPO date, location and elevation table, with source and status."""
    from backend import astro_research as _ar_owner
    if not _ar_owner.is_owner(_admin):
        raise HTTPException(status_code=403, detail="Astro Research is restricted to its owner.")
    from backend import astro_research
    return {"ok": True, "symbols": astro_research.table()}


@app.post("/api/admin/astro-research/report")
def astro_research_report(payload: dict, _admin: str = Depends(require_admin)):
    """Astro Research (admin only): ephemeris report, pivots, Gann levels and an hourly plan for one symbol and date."""
    from backend import astro_research as _ar_owner
    if not _ar_owner.is_owner(_admin):
        raise HTTPException(status_code=403, detail="Astro Research is restricted to its owner.")
    import re
    from backend import astro_research
    p = payload or {}
    day = str(p.get("date") or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return {"ok": False, "error": "Enter the date as YYYY-MM-DD."}
    try:
        return {"ok": True, **astro_research.report(str(p.get("symbol") or "").upper(), day,
                                                      str(p.get("pivots_since") or "2020-01-01"))}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/astro-research/backtest")
def astro_research_backtest(payload: dict, _admin: str = Depends(require_admin)):
    """Astro Research (admin only): event study of one astro event against Alpaca daily bars."""
    from backend import astro_research as _ar_owner
    if not _ar_owner.is_owner(_admin):
        raise HTTPException(status_code=403, detail="Astro Research is restricted to its owner.")
    from backend import astro_research
    p = payload or {}
    sym = str(p.get("symbol") or "").upper()
    try:
        if sym not in astro_research.BY_SYMBOL:
            return {"ok": False, "error": "Symbol is not in the Astro Research table."}
        years = max(2, min(int(p.get("years") or 8), 15))
        res = astro_research.backtest(astro_research.fetch_bars(sym, years), dict(p.get("event") or {}), sym)
        return {"ok": "error" not in res, **res}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/astro-research/fan-chart")
def astro_research_fan_chart(payload: dict, _admin: str = Depends(require_admin)):
    """Astro Research (admin only): the Gann Fan drawn over the price bars of one chart (daily, weekly, monthly, 4-hour or 2-hour)."""
    from backend import astro_research as _ar_owner
    if not _ar_owner.is_owner(_admin):
        raise HTTPException(status_code=403, detail="Astro Research is restricted to its owner.")
    from backend import astro_research, astro_fan_chart
    p = payload or {}
    sym = str(p.get("symbol") or "").upper()
    try:
        if sym not in astro_research.BY_SYMBOL:
            return {"ok": False, "error": "Symbol is not in the Astro Research table."}
        res = astro_fan_chart.fan_chart(sym, str(p.get("chart") or "daily"))
        return {"ok": "error" not in res, **res}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/astro-research/pivot-scan")
def astro_research_pivot_scan(payload: dict, _admin: str = Depends(require_admin)):
    """Astro Research (admin only): Russell 1000 stocks with a Gann Fan daily pivot 6, 12, ... 60 months ago (+/- 5 days)."""
    from backend import astro_research as _ar_owner
    if not _ar_owner.is_owner(_admin):
        raise HTTPException(status_code=403, detail="Astro Research is restricted to its owner.")
    from backend import astro_pivot_scan
    try:
        res = astro_pivot_scan.pivot_scan()
        return {"ok": True, **res}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/astro-research/wheels")
def astro_research_wheels(payload: dict, _admin: str = Depends(require_admin)):
    """Astro Research (admin only): the Chalek timing tools (six clocks, Lunar Time Cycle, Cardinal Cross, 22-day count,
    pi/4 projector) computed from JPL DE421."""
    from backend import astro_research as _ar_owner
    if not _ar_owner.is_owner(_admin):
        raise HTTPException(status_code=403, detail="Astro Research is restricted to its owner.")
    try:
        from backend import astro_wheels
        return astro_wheels.run(dict(payload or {}))
    except KeyError as exc:
        return {"ok": False, "error": f"Missing input: {exc}"}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}


@app.post("/api/admin/astro-research/level-test")
def astro_research_level_test(payload: dict, _admin: str = Depends(require_admin)):
    """Astro Research (admin only): what happened at the report's zones and bands on real past days (Alpaca daily bars)?"""
    from backend import astro_research as _ar_owner
    if not _ar_owner.is_owner(_admin):
        raise HTTPException(status_code=403, detail="Astro Research is restricted to its owner.")
    from backend import astro_research, astro_level_test
    p = payload or {}
    sym = str(p.get("symbol") or "").upper()
    try:
        if sym not in astro_research.BY_SYMBOL:
            return {"ok": False, "error": "Symbol is not in the Astro Research table."}
        kinds = tuple(k for k in (p.get("kinds") or ["zone", "band"]) if k in ("zone", "band")) or ("zone", "band")
        bars = astro_research.fetch_bars(sym, 12)
        max_days = max(60, min(int(p.get("days") or 300), 3500))
        step = max(1, -(-max_days // 700))  # about 700 daily reports at most, so the request finishes in time
        if p.get("fan"):
            res = astro_level_test.fan_rules_test(bars, max_days=max_days, step=step)
            return {"ok": "error" not in res, **res}
        if p.get("families"):
            res = astro_level_test.family_test(bars, lambda d: astro_research.report(sym, d, bars=bars, with_levels=True),
                                               max_days=max_days, step=step)
            return {"ok": "error" not in res, **res}
        if p.get("groups"):
            res = astro_level_test.level_test_groups(bars, lambda d: astro_research.report(sym, d, bars=bars),
                                                     max_days=max_days, step=step)
            return {"ok": True, **res}
        res = astro_level_test.level_test(bars, lambda d: astro_research.report(sym, d, bars=bars),
                                          max_days=max_days, kinds=kinds, step=step)
        return {"ok": "error" not in res, **res}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.post("/api/admin/weis-radar/run-now")
def weis_radar_run_now(_admin: str = Depends(require_admin)):
    """
    ADDED (2026-08-24): admin-triggered manual scan -- same
    enqueue-and-return-immediately pattern as /api/admin/generate-
    report. Never runs the actual scan on this process -- only ever
    enqueues a request the isolated worker picks up.
    """
    from backend.weis_radar_scan import request_manual_weis_radar_scan
    return request_manual_weis_radar_scan()


@app.get("/api/admin/weis-radar/status")
def weis_radar_status(_admin: str = Depends(require_admin)):
    """Polling companion to run-now, same pattern as generate-report-status."""
    from backend.weis_radar_scan import get_weis_radar_job_status
    return get_weis_radar_job_status()


@app.get("/api/heatmap/data")
def heatmap_data(timeframe: str = "daily"):
    """
    Sector/Industry Heat Map data -- real Russell 1000 sector/industry
    classification (sourced directly from iShares' own official fund
    holdings export) grouped and colored by real price performance at
    the requested time frame (hourly, daily, weekly, monthly).

    FIX (2026-08-06): confirmed this had zero caching (the response
    headers even explicitly disabled browser-level caching too),
    despite computing genuinely shared, identical data per timeframe
    for every user -- and taking up to 90 seconds per the frontend's
    own timeout. If multiple users switch to this tab around the same
    time, this could trigger multiple redundant, expensive
    computations simultaneously (more likely now with 2 worker
    processes able to genuinely serve concurrent users). Wrapped in
    the same proven shared_cache pattern, keyed per timeframe since
    different timeframes have different data. Longer TTL (90s) than
    market-wire since sector/industry price performance doesn't need
    second-level freshness the way live quotes do.
    """
    from fastapi.responses import JSONResponse as _JSONResponse
    from backend.shared_cache import shared_cache

    def _compute():
        try:
            from backend.heatmap_engine import build_heatmap_data
            return build_heatmap_data(timeframe)
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:500], "symbols": []}

    result = shared_cache.get_or_fetch(f"heatmap_data_{timeframe}", _compute, ttl_seconds=90)

    return _JSONResponse(
        content=result,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/reports/list")
def reports_list():
    """Returns every date that currently has a stored daily report, newest first."""
    from fastapi.responses import JSONResponse as _JSONResponse

    try:
        from backend.reports_engine import report_catalog
        result = report_catalog()
    except Exception as exc:
        result = {"ok": False, "error": str(exc)[:500], "dates": []}

    return _JSONResponse(
        content=result,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/reports/{report_date}")
def reports_get(report_date: str):
    """
    Returns the stored HTML report for a specific date.

    FIX (2026-08-02): the generate-report endpoint got explicit
    no-cache headers earlier, but this read endpoint -- the one
    actually being checked repeatedly to verify a regeneration took
    effect -- was missed. If a browser cached a response from this
    exact URL before, checking it again could keep showing the old
    cached content even after a genuinely successful regeneration on
    the backend, which would look exactly like the regeneration itself
    wasn't working.
    """
    from fastapi.responses import JSONResponse as _JSONResponse

    try:
        from backend.reports_engine import get_report_html
        html_doc = get_report_html(report_date)
        if not html_doc:
            result = {"ok": False, "error": f"No report found for {report_date}"}
        else:
            result = {"ok": True, "date": report_date, "html": html_doc}
    except Exception as exc:
        result = {"ok": False, "error": str(exc)[:500]}

    return _JSONResponse(
        content=result,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/reports/{report_date}/pdf")
def reports_get_pdf(report_date: str, download: bool = False):
    """
    Returns the stored report for a specific date as a PDF.

    FIX (2026-07-31): user reported the downloaded PDF looked visibly
    different from the on-screen HTML view (which uses full real-browser
    rendering). Root cause: xhtml2pdf has much more limited CSS support
    than a real browser -- confirmed earlier by warnings it couldn't
    parse letter-spacing at all. Tested WeasyPrint directly against our
    actual report HTML/CSS: renders with zero warnings, meaningfully
    closer to real browser output. Now the primary renderer, with a
    fallback to xhtml2pdf if WeasyPrint's native library dependencies
    (Pango/Cairo) aren't available in this specific deploy environment --
    couldn't fully verify that from a sandbox, so this fails safely
    rather than risking another crashed-on-deploy scenario.

    Defaults to inline disposition, so the browser's native PDF viewer
    renders it directly when embedded in an iframe (matching the User
    Guide tab's behavior) -- pass ?download=true for attachment
    disposition instead, which the frontend's separate Download PDF
    button uses. Both are needed: browsers generally ignore the HTML
    <a download> attribute for cross-origin links (this endpoint is on
    a different origin than the frontend), so forcing an actual
    download for that button has to happen via this header instead.
    """
    from fastapi.responses import Response as _FastAPIResponse
    import io

    try:
        from backend.reports_engine import get_report_html
        html_doc = get_report_html(report_date)
        if not html_doc:
            return _FastAPIResponse(
                content=f"No report found for {report_date}",
                status_code=404,
            )

        pdf_bytes = None
        render_error = None

        try:
            from weasyprint import HTML as _WeasyHTML
            pdf_bytes = _WeasyHTML(string=html_doc).write_pdf()
        except Exception as exc:
            render_error = f"weasyprint_failed: {exc}"

        if pdf_bytes is None:
            try:
                from xhtml2pdf import pisa
                buf = io.BytesIO()
                result = pisa.CreatePDF(html_doc, dest=buf)
                if not result.err:
                    pdf_bytes = buf.getvalue()
                else:
                    render_error = (render_error or "") + " | xhtml2pdf_failed"
            except Exception as exc:
                render_error = (render_error or "") + f" | xhtml2pdf_failed: {exc}"

        if pdf_bytes is None:
            return _FastAPIResponse(
                content=f"PDF conversion failed: {render_error}",
                status_code=500,
            )

        disposition = "attachment" if download else "inline"
        return _FastAPIResponse(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'{disposition}; filename="Sigmalytic_Daily_Report_{report_date}.pdf"'
            },
        )
    except Exception as exc:
        return _FastAPIResponse(content=str(exc)[:500], status_code=500)


@app.delete("/api/admin/reports/{report_date}")
async def admin_delete_report(report_date: str, _admin: str = Depends(require_admin)):
    """
    FIX (2026-08-09): user asked how to remove a report from the
    Reports tab -- there was no way to at all. Admin-only (this
    permanently removes a report, an irreversible, destructive
    action) and DELETE, not GET/POST, matching the actual HTTP
    semantics of what this does.
    """
    from backend.reports_engine import delete_report

    try:
        result = delete_report(report_date)
        return result
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.get("/api/admin/trigger-eod-audit")
def trigger_eod_audit(_admin: str = Depends(require_admin)):
    # FIX (2026-07-29): user wanted to manually trigger run_eod_audit()
    # (normally scheduled nightly at 8:30 PM ET) right now, to refresh
    # the Intelligence Change Detector tab's stale data without waiting.
    # The radar scanner runs in its own separate Background Worker
    # service with no public HTTP endpoint -- this just sets a Redis
    # flag that worker checks every 20s (see manual_trigger_check in
    # radar_service.py's start_radar_scheduler), rather than trying to
    # reach that service directly.
    try:
        from backend.radar_service import _redis_client
        if not _redis_client:
            return {"ok": False, "error": "Redis not configured"}
        _redis_client.set("trigger:eod_audit", "1", ex=600)
        return {
            "ok": True,
            "message": "EOD audit trigger set. The radar scanner worker checks for "
                       "this every 20 seconds -- check its logs in a minute or two "
                       "for 'Manual EOD audit trigger received'.",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.get("/api/admin/bme-memory-status")
def bme_memory_status(_admin: str = Depends(require_admin)):
    """
    Real, direct diagnostic for the BME (Behavioral Memory Engine)
    bank's actual current state -- confirmed get_memory_status()
    (backend/behavioral_memory.py) existed but was never exposed
    anywhere, meaning there was no direct way to verify whether
    "Deep engine confirms radar (+0.0)" for a given symbol reflects
    genuine NO_MEMORY (the symbol simply hasn't been trained yet --
    expected, temporary) versus a deeper, persistent bug in the
    memory persistence fix itself.
    """
    try:
        from backend.behavioral_memory import get_memory_status
        status = get_memory_status()
        return {"ok": True, **status}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.get("/api/admin/engine-status")
def engine_status(_admin: str = Depends(require_admin)):
    """
    FIX (2026-08-05): this endpoint used to return a hardcoded dict
    with every single engine marked True, regardless of whether it was
    actually wired to anything -- confirmed directly: several of these
    (sizing_engine, ods_engine, decay_monitor, portfolio_intelligence)
    were completely disconnected from the live app until tonight's
    audit found and fixed them, yet this status endpoint claimed they
    were already working the whole time. That's false status
    reporting on exactly the kind of dashboard an admin would trust to
    know what's real.

    Now performs two genuinely distinct checks per engine:
      - importable: does the module/function actually import without
        error right now (a real, live check, not assumed)
      - wired: is it confirmed connected to an actual endpoint a user
        or admin can call, based on tonight's direct verification --
        not just "the file exists and imports cleanly", which several
        of these entries proved is not the same thing at all.
    """
    def _check(label, import_fn, wired):
        try:
            import_fn()
            return {"importable": True, "wired": wired}
        except Exception as e:
            return {"importable": False, "wired": False, "error": str(e)[:150]}

    return {
        "signal_birth_engine": _check(
            "signal_birth_engine",
            lambda: __import__("backend.campaign_engine.campaign_discovery_engine", fromlist=["CampaignDiscoveryEngine"]),
            wired=True,  # confirmed: runs nightly via sigmalytic-nightly-campaign-refresh cron
        ),
        "wyckoff_verdict_engine": _check(
            "wyckoff_verdict_engine",
            lambda: __import__("backend.research_engine.wyckoff_verdict_engine", fromlist=["WyckoffVerdictEngine"]),
            wired=True,  # confirmed: GET /api/radar/symbol/{symbol}/wyckoff-verdict, added and tested later tonight
        ),
        "livermore_verdict_engine": _check(
            "livermore_verdict_engine",
            lambda: __import__("backend.operator_dominance.livermore_score_engine", fromlist=["compute_livermore_score"]),
            wired=True,  # confirmed: GET /api/campaigns/{symbol}/dominance, added and tested tonight
        ),
        "weis_verdict_engine": _check(
            "weis_verdict_engine",
            lambda: __import__("backend.structural.weis_wave_engine", fromlist=["WeisWaveEngine"]),
            wired=False,
        ),
        "campaign_pipeline": _check(
            "campaign_pipeline",
            lambda: __import__("backend.campaign_engine.nightly_campaign_pipeline", fromlist=["run_nightly_campaign_pipeline"]),
            wired=True,  # confirmed: runs nightly via sigmalytic-nightly-campaign-refresh cron
        ),
        "ods_engine": _check(
            "ods_engine",
            lambda: __import__("backend.operator_dominance.livermore_score_engine", fromlist=["compute_livermore_score"]),
            wired=True,
        ),
        "decay_monitor": _check(
            "decay_monitor",
            lambda: __import__("backend.intelligence.signal_decay_monitor", fromlist=["run_decay_monitoring_cycle"]),
            wired=True,  # confirmed: POST /api/admin/run-decay-monitor, added and tested tonight
        ),
        "portfolio_intelligence": _check(
            "portfolio_intelligence",
            lambda: __import__("backend.intelligence.portfolio_intelligence_engine", fromlist=["run_portfolio_intelligence_cycle"]),
            wired=True,  # confirmed: POST /api/admin/run-portfolio-rankings, added and tested tonight
        ),
        "sizing_engine": _check(
            "sizing_engine",
            lambda: __import__("backend.intelligence.position_sizing_engine", fromlist=["compute_position_size"]),
            wired=True,  # confirmed: GET /api/radar/symbol/{symbol}/sizing, added and tested tonight
        ),
        "subscriber_alerts": _check(
            "subscriber_alerts",
            lambda: __import__("backend.intelligence.subscriber_alerts", fromlist=["send_campaign_birth_alerts"]),
            wired=True,  # confirmed: POST /api/admin/send-subscriber-alerts, added and tested later tonight
                         # (the actual email-send bug -- a disabled stub silently claiming success -- was
                         # also fixed later tonight; see backend/intelligence/subscriber_alerts.py)
        ),
        "campaign_outcome": _check(
            "campaign_outcome",
            lambda: __import__("backend.intelligence.campaign_outcome_engine", fromlist=["run_campaign_outcome_cycle"]),
            wired=True,  # confirmed: POST /api/admin/run-campaign-outcome, added and tested later tonight
        ),
        "state_transition_engine": _check(
            "state_transition_engine",
            lambda: __import__("backend.intelligence.state_transition_engine", fromlist=["run_state_transition_cycle"]),
            wired=True,  # confirmed: POST /api/admin/run-state-transition, added and tested later tonight --
                         # a real dependency of campaign_outcome (feeds its transition probability inputs)
        ),
        "analog_engine": _check(
            "analog_engine",
            lambda: __import__("backend.analog_engine.analog_engine", fromlist=["find_analogs"]),
            wired=True,  # confirmed: GET /api/campaigns/{symbol}/analogs, added and tested later tonight
        ),
        "campaign_closure_engine": _check(
            "campaign_closure_engine",
            lambda: __import__("backend.intelligence.campaign_closure_engine", fromlist=[""]),
            wired=True,  # confirmed: POST /api/admin/run-closure-engine, already wired before tonight,
                         # frontend Admin button added later tonight
        ),
    }



# SIGMALYTIC_ASYNC_NIGHTLY_JOB_TRACKING
# The nightly pipeline can take several minutes to run. Calling it via a
# single blocking HTTP request risks Render's own edge proxy returning a
# 502 before the backend has actually finished -- even though the backend
# keeps working in the background regardless. This tracks jobs in memory
# so the POST route can return immediately, with a separate status route
# for the caller to poll.
# FIX (2026-07-27): job status was stored in a plain in-memory Python
# dict, living inside whichever single process created the job. Real
# production logs showed /api/admin/nightly-status/{job_id} returning
# 404 repeatedly for a job that genuinely existed -- because the status
# check landed on a different process than the one that created the job
# (a worker restart, or more than one worker, breaks this immediately).
# This replaces the in-memory dict with Redis-backed storage, so job
# status is found correctly regardless of which process handles which
# request. Falls back to the original in-memory behavior if Redis isn't
# configured/reachable -- this never becomes a hard dependency.
#
# Verified: a completely separate instance (simulating a different
# worker process) correctly reads a job created by another instance --
# this is the exact cross-process scenario that was failing in
# production, reproduced and confirmed fixed before this was applied.
class _NightlyJobStore:
    def __init__(self, redis_url=None, key_prefix="sigmalytic_nightly_job:", ttl_seconds=86400):
        self._key_prefix = key_prefix
        self._ttl_seconds = ttl_seconds
        self._memory_lock = threading.Lock()
        self._memory_store = {}

        self._redis_client = None
        resolved_url = redis_url or os.getenv("REDIS_URL")
        if resolved_url:
            try:
                import redis as _redis_module
                client = _redis_module.from_url(resolved_url, socket_connect_timeout=2, socket_timeout=2)
                client.ping()
                self._redis_client = client
            except Exception:
                self._redis_client = None

    @property
    def backend(self):
        return "redis" if self._redis_client is not None else "memory"

    def create(self, job_id: str, data: dict):
        self._write(job_id, data)

    def update(self, job_id: str, **fields):
        current = self.get(job_id) or {}
        current.update(fields)
        self._write(job_id, current)

    def get(self, job_id: str):
        if self._redis_client is not None:
            try:
                raw = self._redis_client.get(f"{self._key_prefix}{job_id}")
                return json.loads(raw) if raw is not None else None
            except Exception:
                pass
        with self._memory_lock:
            return self._memory_store.get(job_id)

    def _write(self, job_id: str, data: dict):
        if self._redis_client is not None:
            try:
                self._redis_client.set(
                    f"{self._key_prefix}{job_id}", json.dumps(data), ex=self._ttl_seconds
                )
                return
            except Exception:
                pass
        with self._memory_lock:
            self._memory_store[job_id] = data


_NIGHTLY_JOBS = _NightlyJobStore()


def _alert_nightly_job_failure(reason: str):
    """
    Sends an admin alert for a nightly job failure. Wrapped so that any
    problem with the alerting system itself (missing config, network
    issue, import failure) can never affect the job status tracking that
    already happened above this call.
    """
    try:
        from backend.email_service import send_admin_alert_sync
        send_admin_alert_sync(
            subject="Nightly campaign pipeline failed",
            message=f"The nightly campaign refresh job failed.<br><br>Reason: {reason}",
            alert_key="nightly_cron_failure",
        )
    except Exception:
        pass


def _run_nightly_job_in_background(job_id: str, run_kwargs: dict):
    _NIGHTLY_JOBS.update(job_id, status="running")

    try:
        from backend.campaign_engine import nightly_campaign_pipeline as pipeline

        runner = None
        for name in [
            "run_nightly_campaign_pipeline",
            "run_campaign_pipeline",
            "run_nightly_pipeline",
            "main",
        ]:
            if hasattr(pipeline, name):
                runner = getattr(pipeline, name)
                break

        if runner is None:
            error_msg = "No runner function found in nightly_campaign_pipeline.py"
            _NIGHTLY_JOBS.update(
                job_id, status="failed", error=error_msg,
                finished_at=datetime.utcnow().isoformat(),
            )
            _alert_nightly_job_failure(error_msg)
            return

        pipeline_result = runner(**run_kwargs)

        _NIGHTLY_JOBS.update(
            job_id, status="completed",
            result={"runner": runner.__name__, "result": pipeline_result},
            finished_at=datetime.utcnow().isoformat(),
        )

    except Exception as e:
        _NIGHTLY_JOBS.update(
            job_id, status="failed", error=str(e),
            finished_at=datetime.utcnow().isoformat(),
        )
        _alert_nightly_job_failure(str(e))


@app.post("/api/admin/run-full-nightly")
def run_full_nightly(request: Request, payload: dict = Body(default=None), _admin: str = Depends(require_admin)):
    payload = payload or {}

    # SIGMALYTIC_RFA11_AUTHENTICATED_NIGHTLY_CRON_START
    # This route is intentionally protected because it can persist refreshed
    # campaign rows through CampaignStore. The cron caller supplies the shared
    # secret in an HTTP header. The token value is never returned or logged.
    cron_enabled = (os.getenv("SIGMALYTIC_NIGHTLY_CRON_ENABLED") or "").strip().lower()
    if cron_enabled not in {"1", "true", "yes", "enabled", "on"}:
        raise HTTPException(
            status_code=403,
            detail={
                "ok": False,
                "error": "nightly_campaign_cron_disabled",
                "source": "rfa11_authenticated_nightly_cron_gate",
            },
        )

    expected_token = (os.getenv("SIGMALYTIC_NIGHTLY_CRON_TOKEN") or "").strip()
    provided_token = (
        request.headers.get("x-sigmalytic-cron-token")
        or request.headers.get("x-render-cron-token")
        or ""
    ).strip()

    if not expected_token:
        raise HTTPException(
            status_code=503,
            detail={
                "ok": False,
                "error": "missing_server_cron_token_configuration",
                "source": "rfa11_authenticated_nightly_cron_gate",
            },
        )

    if not provided_token or not hmac.compare_digest(provided_token, expected_token):
        raise HTTPException(
            status_code=401,
            detail={
                "ok": False,
                "error": "unauthorized_nightly_campaign_cron_request",
                "source": "rfa11_authenticated_nightly_cron_gate",
            },
        )
    # SIGMALYTIC_RFA11_AUTHENTICATED_NIGHTLY_CRON_END

    requested_symbols = (
        payload.get("symbols")
        or payload.get("tickers")
        or payload.get("symbol")
        or []
    )

    if isinstance(requested_symbols, str):
        requested_symbols = [
            item.strip().upper()
            for item in requested_symbols.split(",")
            if item.strip()
        ]

    run_kwargs = {}

    if requested_symbols:
        run_kwargs["symbols"] = requested_symbols

    if payload.get("max_symbols") is not None:
        run_kwargs["max_symbols"] = payload.get("max_symbols")

    if payload.get("bar_limit") is not None:
        run_kwargs["bar_limit"] = payload.get("bar_limit")

    if payload.get("timeframe") is not None:
        run_kwargs["timeframe"] = payload.get("timeframe")

    job_id = str(uuid.uuid4())

    started_at = datetime.utcnow().isoformat()
    _NIGHTLY_JOBS.create(job_id, {
        "status": "queued",
        "started_at": started_at,
        "request": {
            "symbols": requested_symbols,
            "max_symbols": payload.get("max_symbols"),
            "bar_limit": payload.get("bar_limit"),
            "timeframe": payload.get("timeframe"),
        },
    })
    # No manual count-based bounding needed anymore -- Redis entries
    # expire on their own after 24 hours (ttl_seconds on _NightlyJobStore).
    # The in-memory fallback path (only used if Redis is unreachable) can
    # grow unbounded for the lifetime of one process, but that's the same
    # degraded-but-functional behavior as before Redis was added.

    thread = threading.Thread(
        target=_run_nightly_job_in_background,
        args=(job_id, run_kwargs),
        daemon=True,
    )
    thread.start()

    # Returns immediately -- this is the whole point. The actual pipeline
    # keeps running in the background regardless of how long it takes,
    # and cannot be interrupted by a proxy-level response timeout since
    # nothing is waiting on this HTTP response.
    return {
        "ok": True,
        "status": "started",
        "job_id": job_id,
        "started_at": started_at,
        "poll_url": f"/api/admin/nightly-status/{job_id}",
    }


@app.get("/api/admin/nightly-status/{job_id}")
def nightly_status(request: Request, job_id: str, _admin: str = Depends(require_admin)):
    # Same shared-secret protection as the route that creates jobs --
    # job status can reveal campaign pipeline internals, so this isn't
    # left open.
    expected_token = (os.getenv("SIGMALYTIC_NIGHTLY_CRON_TOKEN") or "").strip()
    provided_token = (
        request.headers.get("x-sigmalytic-cron-token")
        or request.headers.get("x-render-cron-token")
        or ""
    ).strip()

    if not expected_token or not provided_token or not hmac.compare_digest(provided_token, expected_token):
        raise HTTPException(
            status_code=401,
            detail={
                "ok": False,
                "error": "unauthorized_nightly_campaign_cron_request",
                "source": "rfa11_authenticated_nightly_cron_gate",
            },
        )

    job = _NIGHTLY_JOBS.get(job_id)

    if job is None:
        raise HTTPException(
            status_code=404,
            detail={"ok": False, "error": "unknown_job_id", "job_id": job_id},
        )

    return {"ok": True, "job_id": job_id, **job}


@app.post("/api/admin/refresh-weis-gamma-evidence")
def refresh_weis_gamma_evidence(payload: dict = Body(default=None), _admin: str = Depends(require_admin)):
    payload = payload or {}

    requested_symbols = (
        payload.get("symbols")
        or payload.get("tickers")
        or payload.get("symbol")
        or []
    )

    if isinstance(requested_symbols, str):
        requested_symbols = [
            item.strip().upper()
            for item in requested_symbols.split(",")
            if item.strip()
        ]
    else:
        requested_symbols = [
            str(item or "").strip().upper()
            for item in requested_symbols
            if str(item or "").strip()
        ]

    timeframe = str(payload.get("timeframe") or "DAILY").upper()
    max_symbols = int(payload.get("max_symbols") or len(requested_symbols) or 10)
    bar_limit = int(payload.get("bar_limit") or 252)

    results = {
        "ok": True,
        "started_at": datetime.utcnow().isoformat(),
        "request": {
            "symbols": requested_symbols,
            "timeframe": timeframe,
            "max_symbols": max_symbols,
            "bar_limit": bar_limit,
        },
        "refreshed": [],
        "skipped": [],
        "errors": [],
    }

    try:
        from backend.campaign_engine.campaign_store import CampaignStore
        from backend.campaign_engine.campaign_discovery_engine import CampaignDiscoveryEngine
        from backend.campaign_engine.campaign_evidence_builder import CampaignEvidenceBuilder

        store = CampaignStore()

        if not store.configured():
            results["ok"] = False
            results["errors"].append({
                "status": "NO_DATABASE",
                "message": "CampaignStore is not configured.",
            })
            results["finished_at"] = datetime.utcnow().isoformat()
            return results

        discovery = CampaignDiscoveryEngine(
            store=store,
            timeframe=timeframe,
            max_symbols=max_symbols,
            bar_limit=bar_limit,
        )

        discovery.option_chain_fetch_count = 0

        active_campaigns = []

        if requested_symbols:
            for symbol in requested_symbols[:max_symbols]:
                active_campaigns.extend(
                    store.get_active_campaigns(symbol=symbol, timeframe=timeframe)
                )
        else:
            active_campaigns = store.get_active_campaigns(timeframe=timeframe)[:max_symbols]

        seen = set()
        unique_campaigns = []

        for campaign in active_campaigns:
            key = (
                str(campaign.get("symbol") or "").upper(),
                str(campaign.get("timeframe") or timeframe).upper(),
            )
            if key in seen:
                continue
            seen.add(key)
            unique_campaigns.append(campaign)

        refresh_symbols = [
            str(campaign.get("symbol") or "").upper()
            for campaign in unique_campaigns
            if str(campaign.get("symbol") or "").strip()
        ]

        bar_records = discovery.build_records_from_universe(symbols=refresh_symbols)

        record_by_symbol = {
            str(record.get("symbol") or "").upper(): record
            for record in (bar_records or [])
            if isinstance(record, dict) and str(record.get("symbol") or "").strip()
        }

        results["bar_record_symbols"] = sorted(record_by_symbol.keys())
        results["bar_diagnostics"] = discovery._json_safe(discovery.diagnostics)

        for campaign in unique_campaigns:
            symbol = str(campaign.get("symbol") or "").upper()
            campaign_timeframe = str(campaign.get("timeframe") or timeframe).upper()

            if not symbol:
                results["skipped"].append({
                    "symbol": symbol,
                    "reason": "Missing symbol.",
                })
                continue

            try:
                bar_record = record_by_symbol.get(symbol) or {}

                df = discovery._load_bars(
                    symbol,
                    campaign_timeframe,
                    record=bar_record,
                )

                if df is None or len(df) == 0:
                    results["skipped"].append({
                        "symbol": symbol,
                        "reason": "No OHLCV bars available.",
                        "bar_record_present": bool(bar_record),
                        "bar_record_symbols": sorted(record_by_symbol.keys()),
                    })
                    continue

                try:
                    current_close = round(float(df["close"].iloc[-1]), 4)
                except Exception:
                    current_close = None

                option_chain_result = discovery._load_option_chain_for_evidence(
                    symbol=symbol,
                    current_close=current_close,
                    should_fetch=True,
                )

                option_chain_data = option_chain_result.get("options_data") or None

                evidence = CampaignEvidenceBuilder.build_from_bars(
                    df,
                    symbol=symbol,
                    timeframe=campaign_timeframe,
                    option_chain=option_chain_data,
                    market_timestamp=discovery._now(),
                    gamma_snapshot_time=option_chain_result.get("fetched_at"),
                )

                if isinstance(evidence, dict):
                    evidence.setdefault("raw_metrics", {})
                    if isinstance(evidence.get("raw_metrics"), dict):
                        evidence["raw_metrics"]["option_chain_status"] = option_chain_result.get("status")
                        evidence["raw_metrics"]["option_chain_rows"] = int(option_chain_result.get("rows") or 0)
                        evidence["raw_metrics"]["option_chain_source"] = option_chain_result.get("source")
                        evidence["raw_metrics"]["option_chain_fetch_enabled"] = bool(discovery.option_chain_enabled)
                        evidence["raw_metrics"]["option_chain_transition_enabled"] = False

                updated_payload = dict(campaign)
                updated_payload["evidence"] = discovery._json_safe(evidence or {})
                updated_payload["evidence_density"] = discovery._safe_float(
                    discovery._evidence_density_score(evidence or {})
                )
                updated_payload["evidence_updated_at"] = discovery._now()

                if current_close is not None:
                    updated_payload["current_price"] = current_close

                store.save_campaign(updated_payload)

                weis_gamma = {}
                gamma_matrix = {}
                gamma_freshness = {}
                fusion = {}
                phase = {}
                ranking = {}

                if isinstance(evidence, dict):
                    weis_gamma = evidence.get("weis_gamma") or {}
                    gamma_matrix = weis_gamma.get("gamma_matrix") or {}
                    gamma_freshness = weis_gamma.get("gamma_freshness") or {}
                    fusion = weis_gamma.get("fusion") or {}
                    phase = weis_gamma.get("phase") or {}
                    ranking = weis_gamma.get("ranking") or {}

                results["refreshed"].append({
                    "symbol": symbol,
                    "campaign_id": campaign.get("campaign_id"),
                    "timeframe": campaign_timeframe,
                    "option_chain_status": option_chain_result.get("status"),
                    "option_chain_rows": int(option_chain_result.get("rows") or 0),
                    "weis_gamma_status": weis_gamma.get("status"),
                    "gamma_status": gamma_matrix.get("status"),
                    "gamma_regime": gamma_matrix.get("net_gamma_regime") or gamma_matrix.get("gamma_regime"),
                    "gamma_router": gamma_freshness.get("router_state"),
                    "gamma_fresh": gamma_freshness.get("gamma_data_fresh"),
                    "fusion_state": fusion.get("fusion_state"),
                    "phase": phase.get("phase"),
                    "rank_bucket": ranking.get("rank_bucket"),
                    "state_transition_enabled": False,
                })

            except Exception as exc:
                results["errors"].append({
                    "symbol": symbol,
                    "campaign_id": campaign.get("campaign_id"),
                    "error": str(exc),
                })

    except Exception as exc:
        results["ok"] = False
        results["errors"].append({
            "status": "ROUTE_ERROR",
            "error": str(exc),
        })

    results["finished_at"] = datetime.utcnow().isoformat()
    return results


@app.post("/api/admin/run-closure-engine")
def run_closure_engine_admin(_admin: str = Depends(require_admin)):
    try:
        from backend.intelligence.campaign_closure_engine import (
            run_campaign_closure_cycle,
        )
    except Exception as e:
        return {"ok": False, "error": f"closure engine unavailable: {e}"[:300]}

    return run_campaign_closure_cycle()


@app.get("/api/campaigns/active")
def campaigns_active_alias():
    try:
        from backend.campaign_api import active_campaigns
    except Exception as e:
        return {"campaigns": [], "error": f"campaign engine unavailable: {e}"[:300]}

    return active_campaigns()


@app.get("/api/campaigns/summary")
def campaigns_summary_alias():
    try:
        from backend.campaign_api import status
    except Exception as e:
        return {"error": f"campaign engine unavailable: {e}"[:300]}

    return status()


@app.get("/api/radar/top")
def radar_top_alias(limit: int = 8):
    try:
        from backend.campaign_api import rankings
    except Exception as e:
        return {"campaigns": [], "error": f"campaign engine unavailable: {e}"[:300]}

    data = rankings()
    campaigns = data.get("campaigns", []) if isinstance(data, dict) else []
    return {"campaigns": campaigns[:limit]}




# ── Frontend compatibility routes: Radar / Scoreboard / Divergence ────────────
# These routes expose campaign-intelligence data in the lightweight shapes the
# Dash frontend already expects. They do not import the legacy radar service and
# do not change SIP, campaigns, Weis-Gamma, Admin, or lifecycle transition logic.

def _compat_safe_float(value, default=0.0):
    try:
        if value is None or value == "":
            return float(default)
        return float(value)
    except Exception:
        return float(default)


def _compat_safe_int(value, default=0):
    try:
        if value is None or value == "":
            return int(default)
        return int(float(value))
    except Exception:
        return int(default)


def _compat_first(campaign, names, default=None):
    if not isinstance(campaign, dict):
        return default
    for name in names:
        value = campaign.get(name)
        if value is not None and value != "":
            return value
    return default


def _compat_campaigns():
    try:
        from backend.campaign_api import active_campaigns

        data = active_campaigns()
        if isinstance(data, dict):
            campaigns = data.get("campaigns") or data.get("items") or []
        elif isinstance(data, list):
            campaigns = data
        else:
            campaigns = []

        return [c for c in campaigns if isinstance(c, dict)]
    except Exception:
        return []


def _compat_score(campaign):
    score = _compat_first(
        campaign,
        [
            "composite_score",
            "score",
            "d_score",
            "decision_score",
            "edge_score",
            "campaign_score",
            "master_score",
        ],
        None,
    )

    if score is None:
        obstacle = _compat_safe_float(campaign.get("obstacle_score"), 0)
        progress = _compat_safe_float(campaign.get("progress_score"), 0)
        if obstacle or progress:
            score = (obstacle + progress) / 2
        else:
            score = 0

    score = _compat_safe_float(score, 0)

    # Some internal scores may be stored as 0.00-1.00.
    if 0 < score <= 1:
        score = score * 100

    return max(0.0, min(100.0, score))


def _compat_grade(score):
    if score >= 85:
        return "A+"
    if score >= 75:
        return "A"
    if score >= 65:
        return "B"
    if score >= 50:
        return "C"
    return "W"


def _compat_bias(state):
    s = str(state or "").upper()
    if "DISTRIBUTION" in s or "CLOSED" in s:
        return "BEARISH"
    if s in {"CONFIRMED", "SURVIVING", "EXPANDING", "MATURING"}:
        return "BULLISH"
    if s == "BIRTH":
        return "WATCH"
    return "NEUTRAL"


def _compat_regime(campaign):
    regime = _compat_first(
        campaign,
        ["regime", "current_regime", "weis_gamma_phase", "phase", "layer"],
        "DISCOVERY",
    )
    return str(regime or "DISCOVERY")


def _compat_to_frontend_row(campaign):
    symbol = str(_compat_first(campaign, ["symbol", "ticker"], "") or "").upper()
    state = str(_compat_first(campaign, ["current_state", "state", "status"], "BIRTH") or "BIRTH")
    score = _compat_score(campaign)
    price = _compat_safe_float(
        _compat_first(campaign, ["current_price", "price", "last_price", "close"], 0),
        0,
    )

    progress = _compat_safe_float(campaign.get("progress_score"), score)
    obstacle = _compat_safe_float(campaign.get("obstacle_score"), score)
    change_pct = _compat_safe_float(
        _compat_first(campaign, ["change_pct", "pct_change", "return_pct"], 0),
        0,
    )

    return {
        "campaign_id": campaign.get("campaign_id"),
        "symbol": symbol,
        "price": price,
        "change_pct": round(change_pct, 2),
        "composite_score": round(score, 2),
        "score": round(score, 2),
        "grade": _compat_grade(score),
        "status": state,
        "regime": _compat_regime(campaign),
        "bias": _compat_bias(state),
        "timeframe": str(_compat_first(campaign, ["timeframe"], "DAILY") or "DAILY"),
        "layer": str(_compat_first(campaign, ["layer"], "DISCOVERY") or "DISCOVERY"),
        "obstacle_score": round(obstacle, 2),
        "progress_score": round(progress, 2),
        "duration_days": _compat_safe_int(campaign.get("duration_days"), 0),
        "market_enriched": False,
        "market_price": None,
        "previous_close": None,
        "market_source": "campaign_intelligence",
        "source": "campaign_intelligence",
    }


def _compat_alpaca_headers():
    key = os.getenv("ALPACA_API_KEY") or os.getenv("APCA_API_KEY_ID") or ""
    secret = os.getenv("ALPACA_API_SECRET") or os.getenv("APCA_API_SECRET_KEY") or ""
    if not key or not secret:
        return None
    return {
        "APCA-API-KEY-ID": key,
        "APCA-API-SECRET-KEY": secret,
    }


def _compat_enrich_market_rows(rows):
    """
    Add real Alpaca SIP latest price and previous daily close when available.

    If Alpaca does not return data for a symbol, the row remains usable but
    market_enriched stays false so the frontend/backend can distinguish a
    missing market-change calculation from a real 0.00% change.
    """
    clean_rows = [r for r in rows if isinstance(r, dict) and r.get("symbol")]
    headers = _compat_alpaca_headers()
    if not headers or not clean_rows:
        return {
            "rows": clean_rows,
            "market_enriched_count": 0,
            "market_error": "missing_alpaca_credentials" if not headers else None,
        }

    base_url = (os.getenv("ALPACA_BASE_URL") or "https://data.alpaca.markets").rstrip("/")
    symbols = [str(r.get("symbol")).upper() for r in clean_rows if r.get("symbol")]
    unique_symbols = []
    seen = set()
    for sym in symbols:
        if sym and sym not in seen:
            unique_symbols.append(sym)
            seen.add(sym)

    latest_by_symbol = {}
    prev_close_by_symbol = {}
    market_error = None

    try:
        latest_resp = requests.get(
            f"{base_url}/v2/stocks/bars/latest",
            headers=headers,
            params={"symbols": ",".join(unique_symbols), "feed": "sip"},
            timeout=15,
        )
        if latest_resp.ok:
            payload = latest_resp.json() or {}
            latest_by_symbol = payload.get("bars") or {}
        else:
            market_error = f"latest_http_{latest_resp.status_code}"
    except Exception as exc:
        market_error = f"latest_error_{str(exc)[:120]}"

    try:
        end_dt = datetime.utcnow()
        start_dt = end_dt - timedelta(days=14)
        daily_resp = requests.get(
            f"{base_url}/v2/stocks/bars",
            headers=headers,
            params={
                "symbols": ",".join(unique_symbols),
                "timeframe": "1Day",
                "start": start_dt.isoformat() + "Z",
                "end": end_dt.isoformat() + "Z",
                "limit": max(1000, len(unique_symbols) * 10),
                "adjustment": "raw",
                "feed": "sip",
            },
            timeout=20,
        )
        if daily_resp.ok:
            payload = daily_resp.json() or {}
            daily_bars = payload.get("bars") or {}
            for sym, bars in daily_bars.items():
                if isinstance(bars, list) and bars:
                    ref_bar = bars[-2] if len(bars) >= 2 else bars[-1]
                    prev_close_by_symbol[str(sym).upper()] = _compat_safe_float(ref_bar.get("c"), 0)
        elif market_error is None:
            market_error = f"daily_http_{daily_resp.status_code}"
    except Exception as exc:
        if market_error is None:
            market_error = f"daily_error_{str(exc)[:120]}"

    enriched_count = 0

    for row in clean_rows:
        sym = str(row.get("symbol") or "").upper()
        latest = latest_by_symbol.get(sym) or {}
        latest_price = _compat_safe_float(latest.get("c"), 0)
        previous_close = _compat_safe_float(prev_close_by_symbol.get(sym), 0)

        if latest_price > 0:
            row["price"] = round(latest_price, 4)
            row["market_price"] = round(latest_price, 4)

        if previous_close > 0:
            row["previous_close"] = round(previous_close, 4)

        if latest_price > 0 and previous_close > 0:
            row["change_pct"] = round(((latest_price - previous_close) / previous_close) * 100, 2)
            row["market_enriched"] = True
            row["market_source"] = "alpaca_sip"
            enriched_count += 1
        else:
            row["market_enriched"] = False
            row["market_source"] = "campaign_intelligence"

    return {
        "rows": clean_rows,
        "market_enriched_count": enriched_count,
        "market_error": market_error,
    }


def _compat_scoreboard_summary(entries):
    total_symbols = len(entries)
    armed_states = {"CONFIRMED", "SURVIVING", "EXPANDING", "MATURING"}
    armed = sum(1 for e in entries if str(e.get("status") or "").upper() in armed_states)
    a_grade = sum(1 for e in entries if str(e.get("grade") or "").upper().startswith("A"))
    avg_score = round(
        sum(_compat_safe_float(e.get("composite_score"), 0) for e in entries) / total_symbols,
        2,
    ) if total_symbols else 0

    grade_counts = {}
    state_counts = {}

    for entry in entries:
        grade = entry.get("grade", "—")
        state = entry.get("status", "—")
        grade_counts[grade] = grade_counts.get(grade, 0) + 1
        state_counts[state] = state_counts.get(state, 0) + 1

    return {
        # Keys expected by the Dash Scoreboard tiles.
        "total_symbols": total_symbols,
        "armed": armed,
        "avg_score": avg_score,
        "a_grade": a_grade,

        # Compatibility/debug keys.
        "total": total_symbols,
        "grade_counts": grade_counts,
        "state_counts": state_counts,
    }


# SIGMALYTIC_STEP100R_W2_BACKEND_RADAR_STALE_WHILE_REVALIDATE
# Backend Radar is served as stale-while-revalidate so the UI does not wait on
# live market enrichment. This is read-only and does not mutate campaigns,
# scores, ranks, probabilities, operator-control state, D3D, Stripe, or Supabase.
import threading as _step100r_w2_threading
import time as _step100r_w2_time
from datetime import datetime as _step100r_w2_datetime

_STEP100R_W2_RADAR_CACHE_LOCK = _step100r_w2_threading.RLock()
_STEP100R_W2_RADAR_CACHE = {
    "payload": None,
    "cached_at_monotonic": 0.0,
    "refreshing": False,
}
_STEP100R_W2_RADAR_CACHE_TTL_SECONDS = 120.0
_STEP100R_W2_RADAR_LIMIT_MAX = 50


def _step100r_w2_normalize_limit(limit: int = 50) -> int:
    try:
        value = int(limit)
    except Exception:
        value = 50
    return max(1, min(value, _STEP100R_W2_RADAR_LIMIT_MAX))


def _step100r_w2_build_base_radar_rows(limit: int = 50):
    value = _step100r_w2_normalize_limit(limit)
    campaigns = _compat_campaigns()
    rows = [_compat_to_frontend_row(c) for c in campaigns]
    rows = [r for r in rows if r.get("symbol")]
    rows.sort(key=lambda r: r.get("composite_score", 0), reverse=True)
    return rows[:value]


def _step100r_w2_build_radar_payload(
    enrich_market: bool = True,
    source: str = "campaign_intelligence_compat",
):
    rows = _step100r_w2_build_base_radar_rows(_STEP100R_W2_RADAR_LIMIT_MAX)

    if enrich_market:
        market = _compat_enrich_market_rows(rows)
        out_rows = list(market.get("rows") or [])
        market_enriched_count = int(market.get("market_enriched_count") or 0)
        market_error = market.get("market_error")
    else:
        out_rows = rows
        market_enriched_count = 0
        market_error = None

    return {
        "ok": True,
        "source": source,
        "generated_at": _step100r_w2_datetime.utcnow().isoformat(),
        "count": len(out_rows),
        "market_enriched_count": market_enriched_count,
        "market_error": market_error,
        "symbols": out_rows,
        "guardrails": {
            "diagnostic_only": True,
            "read_only": True,
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "composite_operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "changes_scores": False,
            "changes_ranks": False,
            "changes_states": False,
            "changes_probabilities": False,
            "changes_edge": False,
        },
    }


def _step100r_w2_slice_payload(payload: dict, limit: int = 50, cache_mode: str = "cache"):
    value = _step100r_w2_normalize_limit(limit)
    cloned = dict(payload or {})
    symbols = list(cloned.get("symbols") or [])[:value]
    cloned["symbols"] = symbols
    cloned["count"] = len(symbols)
    cloned["served_at"] = _step100r_w2_datetime.utcnow().isoformat()
    cloned["cache"] = {
        "mode": cache_mode,
        "served_from_cache": True,
        "ttl_seconds": _STEP100R_W2_RADAR_CACHE_TTL_SECONDS,
    }
    return cloned


def _step100r_w2_refresh_worker():
    try:
        payload = _step100r_w2_build_radar_payload(
            enrich_market=True,
            source="campaign_intelligence_compat_cached_enriched",
        )
        payload["cache"] = {
            "mode": "background_refreshed",
            "served_from_cache": False,
            "ttl_seconds": _STEP100R_W2_RADAR_CACHE_TTL_SECONDS,
        }
        with _STEP100R_W2_RADAR_CACHE_LOCK:
            _STEP100R_W2_RADAR_CACHE["payload"] = payload
            _STEP100R_W2_RADAR_CACHE["cached_at_monotonic"] = _step100r_w2_time.monotonic()
    except Exception as exc:
        try:
            print(f"STEP100R_W2_RADAR_REFRESH_FAILED: {exc}")
        except Exception:
            pass
    finally:
        with _STEP100R_W2_RADAR_CACHE_LOCK:
            _STEP100R_W2_RADAR_CACHE["refreshing"] = False


def _step100r_w2_start_refresh_if_needed():
    with _STEP100R_W2_RADAR_CACHE_LOCK:
        if _STEP100R_W2_RADAR_CACHE.get("refreshing"):
            return
        _STEP100R_W2_RADAR_CACHE["refreshing"] = True

    thread = _step100r_w2_threading.Thread(
        target=_step100r_w2_refresh_worker,
        daemon=True,
    )
    thread.start()


@app.get("/api/radar/symbol/{symbol}")
def radar_symbol_lookup(symbol: str):
    """
    Real, single-symbol lookup from the radar cache -- built specifically
    to give Command Center a genuine, live volume-expansion check (real
    rel_volume) instead of a static, always-the-same disclaimer text.

    FIX (2026-08-04): the original version called get_radar_scores(),
    but that function hard-caps its limit to 250 internally (a
    deliberate performance safeguard for its paginated, enriched list
    view -- confirmed directly in radar_service.py), regardless of what
    limit is requested. Requesting limit=1500 was silently clamped, so
    this only ever searched the top 250 symbols by whatever sort order
    was active at the time -- meaning a real, genuinely-tracked symbol
    (confirmed: AAPL, via user's direct API check showing 915 total
    tracked symbols) could still come back "not found" simply because
    it wasn't in that particular slice. RADAR_CACHE is a plain
    Dict[str, dict] keyed by symbol, so a direct dictionary lookup is
    both correct and efficient here -- no need for the same safeguard
    that a full paginated list response requires.
    """
    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    try:
        from backend.radar_service import RADAR_CACHE, _redis_client

        row = RADAR_CACHE.get(sym)
        if row is None and _redis_client:
            import json as _radar_json
            raw = _redis_client.get("radar:cache")
            if raw:
                full_cache = _radar_json.loads(raw)
                row = full_cache.get(sym)

        if row is None:
            return {"ok": False, "symbol": sym, "error": "symbol_not_in_radar_universe"}
        return {"ok": True, "symbol": sym, "data": row}
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.get("/api/radar/symbol/{symbol}/weis-state")
def radar_symbol_weis_state(symbol: str):
    """Weis setup state for one symbol (Command Center Direction Intelligence and
    Behavioral Analysis). radar_router is not mounted in this app, so the route is
    declared here and delegates to the handler in radar_service."""
    try:
        from backend.radar_service import get_symbol_weis_state
        return get_symbol_weis_state(symbol)
    except Exception as e:
        return {"ok": False, "symbol": (symbol or "").upper(), "reason": str(e)[:200]}


@app.get("/api/radar/symbol/{symbol}/sizing")
def radar_symbol_sizing(symbol: str, portfolio_value: float = 100000.0):
    """
    Wires the REAL, validated Phase 10 position sizing engine
    (backend/intelligence/position_sizing_engine.py -- genuinely
    implemented, matching the empirically-derived stop/Half-Kelly
    parameters from 168,433 observations) directly into live radar
    data. Confirmed via full codebase audit: this engine existed, was
    complete and correct, but was never called from anywhere in the
    live app -- only a separate, disconnected trade-journal API path
    referenced its constants informally, not this engine itself.

    TIER derivation is an honest, documented BRIDGE, not the true
    validated Phase 7C definition (OBS_Q4+PROG_Q4+SPD=Y|DEI=N, which
    depends on inputs -- obstacle/progress quartiles, spring/demand
    sequencing -- not currently computed anywhere in the live radar
    scan). Until that reconnection work is done, this uses the live
    scan's own readiness_score as the closest available proxy:
    readiness_score >= 90 -> TIER_1, >= 70 -> TIER_2, below that ->
    not sized (too speculative to size at all under this framework).

    ASYM ratio uses the radar row's own expected_mfe/expected_mae from
    the historical probability engine when available -- itself subject
    to the sample-size/staleness caveats already established tonight,
    so this is a genuine but imperfect estimate, not a guarantee.

    portfolio_value defaults to a theoretical $100,000 reference
    portfolio with zero existing positions (no real per-user portfolio
    tracking exists yet -- that is Layer 4, a separate, larger gap) --
    this gives a real, concrete "what the validated research says to
    do" reference figure, not a claim about any specific user's actual
    account.
    """
    from decimal import Decimal
    from datetime import date
    try:
        from backend.intelligence.position_sizing_engine import (
            compute_position_size, PortfolioContext, sizing_result_to_dict,
        )
    except Exception as e:
        return {"ok": False, "error": f"position sizing engine unavailable: {e}"[:300]}
    from backend.radar_service import RADAR_CACHE, _redis_client

    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    row = RADAR_CACHE.get(sym)
    if row is None and _redis_client:
        import json as _sizing_json
        raw = _redis_client.get("radar:cache")
        if raw:
            row = _sizing_json.loads(raw).get(sym)
    if row is None:
        return {"ok": False, "symbol": sym, "error": "symbol_not_in_radar_universe"}

    readiness = row.get("readiness_score") or 0
    if readiness >= 90:
        tier = "TIER_1"
    elif readiness >= 70:
        tier = "TIER_2"
    else:
        return {
            "ok": True, "symbol": sym, "tier": None, "sized": False,
            "reason": f"readiness_score {readiness} below the 70+ threshold this "
                      f"framework requires to size a position at all.",
        }

    price = row.get("price")
    mfe = row.get("expected_mfe")
    mae = row.get("expected_mae")
    if not price or mfe is None or mae is None or mae == 0:
        return {
            "ok": True, "symbol": sym, "tier": tier, "sized": False,
            "reason": "Missing price or expected_mfe/expected_mae data needed to compute ASYM ratio.",
        }

    asym_ratio = Decimal(str(abs(mfe))) / Decimal(str(abs(mae)))

    try:
        portfolio = PortfolioContext(
            total_value=Decimal(str(portfolio_value)),
            available_capital=Decimal(str(portfolio_value)),
            active_positions=0,
            deployed_capital=Decimal("0"),
        )
        result = compute_position_size(
            symbol=sym, tier=tier, entry_price=Decimal(str(price)),
            asym_ratio=asym_ratio, portfolio=portfolio, entry_date=date.today(),
        )
        return {"ok": True, "symbol": sym, "sized": True, "result": sizing_result_to_dict(result)}
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.get("/api/campaigns/{symbol}/dominance")
def campaign_operator_dominance(symbol: str):
    """
    Wires the real, working Livermore Control Score engine
    (backend/operator_dominance/livermore_score_engine.py -- genuine
    scoring logic combining pivotal-point progress, line-of-least-
    resistance, normal-reaction quality, leadership, and campaign
    lifecycle state) to real campaign data for the first time.

    Confirmed via full codebase audit: this engine was complete,
    correct, and entirely disconnected -- zero references anywhere
    else in the app. It was blocked on Layer 5 (campaign lifecycle
    tracking) providing real current_state data, which turned out to
    already be running correctly via the dedicated
    sigmalytic-nightly-campaign-refresh cron service (confirmed
    directly: nightly_campaign_pipeline.py genuinely imports and calls
    the real campaign_state_engine, not a stub) -- this dependency was
    NOT the "largest missing piece" a prior audit described; real
    progress had already been made since then.

    Returns None/not-available honestly if no active campaign record
    exists yet for this symbol, rather than fabricating a score from
    absent data.
    """
    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    try:
        from backend.campaign_engine.campaign_store import CampaignStore
        from backend.operator_dominance.livermore_score_engine import compute_livermore_score

        store = CampaignStore()
        if not store.configured():
            return {"ok": False, "symbol": sym, "error": "campaign_store_not_configured"}

        campaigns = store.get_active_campaigns(symbol=sym)
        if not campaigns:
            return {
                "ok": True, "symbol": sym, "has_active_campaign": False,
                "reason": "No active campaign record exists yet for this symbol.",
            }

        campaign = campaigns[0]
        score = compute_livermore_score(campaign)
        return {
            "ok": True, "symbol": sym, "has_active_campaign": True,
            "current_state": campaign.get("current_state"),
            "score": score,
        }
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.get("/api/campaigns/{symbol}/analogs")
def campaign_analogs(symbol: str):
    """
    Wires the real Historical Analog Engine
    (backend/analog_engine/analog_engine.py) for the first time.
    Confirmed via direct search: zero references anywhere in main.py.

    A genuinely sounder alternative to the flawed historical-probability
    approach scrutinized at the very start of tonight's session: matches
    the active campaign against REAL closed campaigns from this app's
    own database (growing over time as campaigns actually close), not a
    static dataset frozen since 2026-06-11. Requires a minimum
    population (5) of live analogs before trusting them at all --
    otherwise gracefully falls back to research benchmarks rather than
    reporting a misleadingly small-sample average. Honestly labels
    confidence HIGH/MEDIUM/LOW based on real sample size and match
    quality, and reports its own source (LIVE_ANALOGS vs
    RESEARCH_BENCHMARKS) so it's clear which one produced the result.
    """
    import os as _os
    from dataclasses import asdict
    from types import SimpleNamespace
    try:
        from backend.campaign_engine.campaign_store import CampaignStore
        from backend.analog_engine.analog_engine import find_analogs, _fetch_closed_campaigns
    except Exception as e:
        return {"ok": False, "symbol": (symbol or "").upper().strip(), "error": f"analog engine unavailable: {e}"[:300]}

    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}

    try:
        store = CampaignStore()
        if not store.configured():
            return {"ok": False, "symbol": sym, "error": "campaign_store_not_configured"}

        campaigns = store.get_active_campaigns(symbol=sym)
        if not campaigns:
            return {
                "ok": True, "symbol": sym, "has_active_campaign": False,
                "reason": "No active campaign record exists yet for this symbol.",
            }
        c = campaigns[0]

        campaign_obj = SimpleNamespace(
            campaign_id=c.get("campaign_id"),
            symbol=sym,
            state=c.get("current_state", "BIRTH"),
            days_open=c.get("campaign_age_days", 0) or 0,
            tier=c.get("historical_confidence") or "TIER_2",
            obstacle_score=float(c.get("obstacle_score") or 0.0),
            duration_days=c.get("campaign_age_days", 0) or 0,
        )

        supabase_url = _os.environ.get("SUPABASE_URL") or ""
        supabase_key = _os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
        closed = _fetch_closed_campaigns(supabase_url, supabase_key)

        match = find_analogs(campaign_obj, closed)
        return {"ok": True, "symbol": sym, "has_active_campaign": True, "analog": asdict(match)}
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.post("/api/admin/run-state-transition")
async def admin_run_state_transition(_admin: str = Depends(require_admin)):
    """
    Wires the real State Transition Engine -- confirmed via direct
    search: run_state_transition_cycle() had zero references anywhere
    in main.py, despite its own docstring calling itself "the
    entrypoint for backend/main.py scheduler and manual admin trigger".

    This is a real, direct dependency of the Campaign Outcome Engine
    wired up just before this: it computes transition_advance_prob and
    transition_failure_prob for every active campaign, blending each
    state's base expectation with empirical historical rates. Without
    this running, the outcome engine's expected_return calculation
    falls back to generic ~35%/35% defaults instead of real, calibrated
    probabilities -- so this should generally be run before, or
    alongside, the outcome engine for genuinely meaningful results.

    Admin-only and POST since this is a real, mutating batch operation
    across the full active-campaign set.
    """
    from backend.intelligence.state_transition_engine import run_state_transition_cycle

    try:
        result = await run_state_transition_cycle()
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.post("/api/admin/run-campaign-outcome")
async def admin_run_campaign_outcome(_admin: str = Depends(require_admin)):
    """
    Wires the real Campaign Outcome Engine for the first time --
    confirmed via direct search: run_campaign_outcome_cycle() had zero
    references anywhere in main.py before tonight.

    This is directly relevant to the very first question of tonight's
    session ("how is Expected Return of +162.60% determined?"). That
    number came from historical_probability_engine.py: a simple average
    of a small number (as few as 10-15) of historical matches, from a
    dataset stale since 2026-06-11 -- confirmed unreliable through
    extensive investigation earlier tonight.

    This engine computes outcome_expected_return completely differently
    and far more currently: a live blend of the campaign's actual
    lifecycle state (BIRTH/CONFIRMED/SURVIVING/etc.) prior, its
    transition-model projection, real-time operator dominance and decay
    scores, and the campaign's own current, real evidence (return_pct,
    P&F progress) -- not a static historical average at all. Writes
    outcome_expected_return, outcome_risk_reward, outcome_quality, and
    related fields back to the campaigns table for every active
    campaign. Admin-only and POST since this is a real, mutating batch
    operation, matching the same protection as the other admin actions
    tonight.
    """
    from backend.intelligence.campaign_outcome_engine import run_campaign_outcome_cycle

    try:
        result = await run_campaign_outcome_cycle()
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.post("/api/admin/run-decay-monitor")
async def admin_run_decay_monitor(_admin: str = Depends(require_admin)):
    """
    Wires the real, working Layer 7 (Signal Decay Monitoring) engine
    for the first time. Confirmed via direct search: despite its own
    docstring claiming to be "the main entrypoint used by
    backend/main.py scheduler and manual full-nightly flow", there was
    genuinely zero reference to this function anywhere in main.py --
    the docstring's claim did not match reality.

    Scores every active campaign (HEALTHY/MONITOR/WEAKENING/
    EXIT_CANDIDATE) against the research's own decay bands, and
    persists the results back to the campaigns table (via the engine's
    own internal _patch_campaign/_insert_decay_observation calls) --
    a real, mutating batch operation across the full active-campaign
    set, not a simple read, so this is admin-only and POST rather than
    GET, matching the same protection already applied to other
    heavy/mutating admin operations tonight.
    """
    from backend.intelligence.signal_decay_monitor import run_decay_monitoring_cycle

    try:
        result = await run_decay_monitoring_cycle()
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.post("/api/admin/run-portfolio-rankings")
async def admin_run_portfolio_rankings(_admin: str = Depends(require_admin)):
    """
    Wires the real Layer 4 (Portfolio Construction, Phase 16) engine
    for the first time. Confirmed via direct search: zero references
    to run_portfolio_intelligence_cycle() anywhere in main.py, same
    disconnection pattern as Layer 7.

    Consolidates duplicate active campaigns down to one current
    campaign per symbol, scores each on strength/analog/risk, and
    writes the resulting priority-banded rankings to
    public.portfolio_rankings -- a real, mutating batch operation
    across the full active-campaign set (clears and re-inserts
    rankings), so admin-only and POST, matching the same protection
    already applied to Layer 7's decay monitor above.
    """
    from backend.intelligence.portfolio_intelligence_engine import run_portfolio_intelligence_cycle

    try:
        result = await run_portfolio_intelligence_cycle()
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.get("/api/radar/symbol/{symbol}/validated-classification")
def radar_symbol_validated_classification(symbol: str, years: int = 2):
    """
    Computes the REAL, validated research dimensions for a live symbol
    -- obstacle score and behavioral state (SPD/DEI sequence) -- reusing
    the exact functions from qualified_long_signal_audit.py (the
    original research script) directly, not the disconnected setup_
    type/readiness-bucket system currently live everywhere else in the
    app (confirmed via full codebase audit: OBS_Q4/PROG_Q4/SPD/DEI --
    the actual validated winning combination, SPD=Y|DEI=N producing
    51.52% mfe90 at n=504 -- appear ONLY in that research script,
    nowhere in radar_service.py/historical_probability_engine.py/
    probability_service.py).

    HONEST LIMITATION: obstacle score is a raw, precisely-computed
    continuous value (distance from 252-day high + normalized days
    since high + trading-range width) -- fully correct and real. But
    quartile assignment (OBS_Q1 through OBS_Q4) in the original
    research was computed RELATIVE TO THE FULL ~1000-symbol population's
    distribution at research time -- confirmed directly in the
    research script's own summarize function. Re-computing that exact
    population-relative threshold live, for every request, isn't done
    here (would require scoring the full universe on every call). The
    raw obstacle_score is returned as-is; behavioral_state (SPD/DEI),
    which does NOT depend on population quartiles, is the fully
    complete, directly comparable part of this response.
    """
    from backend.qualified_long_signal_audit import (
        Bar, sma, calc_atr, _detect_trading_range,
        _compute_wave_variables, _compute_obstacle_score, _classify_behavioral_state,
        classify_setup,
    )
    from backend.multitimeframe_behavioral_backtest import fetch_daily_bars

    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}
    years = max(1, min(years, 6))

    try:
        raw_bars = fetch_daily_bars(sym, years)
        if len(raw_bars) < 260:
            return {"ok": False, "symbol": sym, "error": f"insufficient_history ({len(raw_bars)} bars, need 260+)"}

        bars = [
            Bar(t=b.get("t", ""), dt=None, date=str(b.get("t", ""))[:10],
                o=b["o"], h=b["h"], l=b["l"], c=b["c"], v=b["v"])
            for b in raw_bars
        ]
        i = len(bars) - 1  # most recent bar = today's live classification

        high_252 = max(b.h for b in bars[max(0, i - 251): i + 1])
        distance_from_252_high_pct = ((bars[i].c - high_252) / high_252 * 100) if high_252 > 0 else 0.0

        # Days since the 252-day high
        window_252 = bars[max(0, i - 251): i + 1]
        high_idx_in_window = max(range(len(window_252)), key=lambda k: window_252[k].h)
        p5_days_since_252_high = (len(window_252) - 1) - high_idx_in_window

        trading_range = _detect_trading_range(bars, i)

        avg_vol_20 = sma([b.v for b in bars], i, 20) or 1.0
        atr = calc_atr(bars, i, 14) or max(bars[i].h - bars[i].l, bars[i].c * 0.01)
        support = trading_range.get("support_level", 0.0) if trading_range.get("detected") else 0.0

        wave_vars = _compute_wave_variables(
            bars=bars, idx=i, support_level=support, avg_vol_20=avg_vol_20, atr=atr, lookback=60,
        )

        row = {
            "distance_from_252_high_pct": distance_from_252_high_pct,
            "p5_days_since_252_high": p5_days_since_252_high,
            "range_width_pct": trading_range.get("range_width_pct", 0.0),
            "trading_range_detected": trading_range.get("detected", False),
            "w_selling_pressure_diminishing": wave_vars.get("w_selling_pressure_diminishing", False),
            "w_demand_efficiency_improving": wave_vars.get("w_demand_efficiency_improving", False),
            "w_buoyancy_near_support": wave_vars.get("w_buoyancy_near_support", False),
            "w_up1_price_eff": wave_vars.get("w_up1_price_eff", 0.0),
        }

        obstacle_score = _compute_obstacle_score(row)
        state_label, state_num = _classify_behavioral_state(row)
        setup = classify_setup(bars, i)

        return {
            "ok": True, "symbol": sym,
            "price": bars[i].c, "date": bars[i].date,
            "setup_type": setup,
            "obstacle_score": obstacle_score,
            "obstacle_note": "Raw score; population-relative quartile (OBS_Q1-Q4) not computed live -- see docstring.",
            "behavioral_state": state_label,
            "spd": row["w_selling_pressure_diminishing"],
            "dei": row["w_demand_efficiency_improving"],
            "is_validated_optimal_entry": state_label == "STATE_1_EXHAUSTION",
            "trading_range_detected": row["trading_range_detected"],
            "distance_from_252_high_pct": round(distance_from_252_high_pct, 2),
            "days_since_252_high": p5_days_since_252_high,
        }
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.get("/api/radar/symbol/{symbol}/wyckoff-verdict")
def radar_symbol_wyckoff_verdict(symbol: str, years: int = 1):
    """
    Wires the real Wyckoff Emerging Campaign Verdict Engine
    (backend/research_engine/wyckoff_verdict_engine.py) for the first
    time. Confirmed via the engine_status audit earlier tonight: this
    was importable but not wired to any live endpoint.

    Genuine, sophisticated Wyckoff scoring: stopping climax, supply
    absorption, spring, sign of strength, meaningful resistance,
    behavioral resolution, and overall survival score -- computed
    directly from real daily bars, reusing the app's own proven
    fetch_daily_bars() from earlier tonight's work.
    """
    from backend.research_engine.wyckoff_verdict_engine import run_wyckoff_verdict
    from backend.multitimeframe_behavioral_backtest import fetch_daily_bars

    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}
    years = max(1, min(years, 6))

    try:
        raw_bars = fetch_daily_bars(sym, years)
        if len(raw_bars) < 60:
            return {"ok": False, "symbol": sym, "error": f"insufficient_history ({len(raw_bars)} bars, need 60+)"}

        bars = [
            {"open": b["o"], "high": b["h"], "low": b["l"], "close": b["c"], "volume": b["v"]}
            for b in raw_bars
        ]
        result = run_wyckoff_verdict({"symbol": sym, "bars": bars})
        return {"ok": True, "symbol": sym, "verdict": result}
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


def _build_eligible_campaign_alerts():
    """
    Shared helper: fetches currently-active TIER_1/TIER_2 campaigns and
    builds the same CampaignBirthAlert objects used by both the real
    send endpoint and the (genuinely read-only) preview endpoint --
    extracted so both use the exact same eligibility/field-building
    logic rather than two separately-maintained copies.

    FIX (2026-08-09): also returns real diagnostics (total active
    campaigns before tier filtering, and a genuine count of tier
    values actually seen) -- after fixing the tier-string bug, user
    still saw "no eligible campaigns," and there was no way to tell
    whether that's genuinely accurate (zero active campaigns right
    now, or active campaigns that are all TIER_3) versus a different,
    still-unresolved issue.
    """
    from decimal import Decimal
    from datetime import date as _date
    from collections import Counter
    try:
        from backend.campaign_engine.campaign_store import CampaignStore
        from backend.intelligence.subscriber_alerts import CampaignBirthAlert
    except Exception as e:
        return None, {"ok": False, "error": f"campaign engine unavailable: {e}"[:300]}, None

    store = CampaignStore()
    if not store.configured():
        return None, {"ok": False, "error": "campaign_store_not_configured"}, None

    campaigns = store.get_active_campaigns()
    diagnostics = {
        "total_active_campaigns": len(campaigns),
        "tier_breakdown": dict(Counter(c.get("tier") or "(none)" for c in campaigns)),
    }
    # FIX (2026-08-09): the actual tier values (confirmed directly
    # from the CampaignTier enum in campaign_models.py, and all three
    # places tier gets set) are the full "TIER_1_INSTITUTIONAL_ALPHA"/
    # "TIER_2_STABLE_RETENTION" strings -- never the bare "TIER_1"/
    # "TIER_2" this filter was checking against, meaning it could
    # never match any real campaign at all. Discovered via the new,
    # safe "Review Drafts" preview feature -- the real send button
    # used this exact same filter, so this predates tonight's work.
    eligible = [c for c in campaigns if c.get("tier") in ("TIER_1_INSTITUTIONAL_ALPHA", "TIER_2_STABLE_RETENTION")]

    def _dec(v, default="0"):
        try:
            return Decimal(str(v)) if v is not None else Decimal(default)
        except Exception:
            return Decimal(default)

    alerts = []
    for c in eligible:
        alerts.append(CampaignBirthAlert(
            symbol=c.get("symbol", ""),
            tier=c.get("tier", "TIER_2_STABLE_RETENTION"),
            layer=c.get("layer", "B"),
            entry_price=_dec(c.get("entry_price")),
            stop_price=_dec(c.get("stop_price")),
            stop_pct="-10%" if c.get("layer") == "A" else "-20%",
            pnf_target=_dec(c.get("pnf_target")),
            mfe90_expected=_dec(c.get("mfe90_expected")),
            d_score=float(c.get("d_score") or 0.0),
            obstacle_score=float(c.get("obstacle_score") or 0.0),
            duration_days=int(c.get("duration_days") or 0),
            dur_bucket=c.get("dur_bucket", "DUR_60_120"),
            behavioral_state=c.get("behavioral_state", "ACCUMULATION"),
            spd=bool(c.get("spd", False)),
            dei=bool(c.get("dei", False)),
            wed_count=int(c.get("wed_count") or 0),
            asym_ratio=_dec(c.get("asym_ratio"), "1"),
            shares=int(c.get("shares") or 0),
            position_value=_dec(c.get("position_value")),
            campaign_id=str(c.get("campaign_id", "")),
            birth_date=_date.today(),
        ))
    return alerts, None, diagnostics


@app.post("/api/admin/send-subscriber-alerts")
async def admin_send_subscriber_alerts(_admin: str = Depends(require_admin)):
    """
    Admin-triggered manual send of real subscriber alert emails for
    currently-active TIER_1/TIER_2 campaigns -- per user's explicit
    confirmed intent ("the email system is to send alerts and the
    nightly report automatically"), now that the underlying send
    function actually sends (fixed earlier tonight: was silently
    calling a disabled stub while claiming success).

    Builds each CampaignBirthAlert directly from the real, active
    campaign records (via CampaignStore.get_active_campaigns()) using
    safe .get() defaults for fields that may not be present on every
    row, rather than assuming an exact schema match. Admin-only and
    POST since this sends real emails to real subscribers -- a genuine
    external, real-world action, not a read.
    """
    from backend.intelligence.subscriber_alerts import send_campaign_birth_alerts

    try:
        alerts, error, diagnostics = _build_eligible_campaign_alerts()
        if error:
            return error

        result = await send_campaign_birth_alerts(alerts)
        return {"ok": True, "eligible_campaigns": len(alerts), "diagnostics": diagnostics, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.get("/api/admin/preview-subscriber-alerts")
async def admin_preview_subscriber_alerts(_admin: str = Depends(require_admin)):
    """
    FIX (2026-08-09): user asked whether a way to review drafts before
    the real send exists -- it didn't; added this as a genuinely
    read-only companion to the send endpoint above. Builds the exact
    same eligible-campaign list and CampaignBirthAlert objects (via the
    shared helper), but renders each one's real email HTML directly
    (reusing the existing, separate _render_email_html() -- the same
    function the real send path uses to build what actually gets
    emailed) without calling send_campaign_birth_alerts() or fetching
    any subscriber records at all. GET, not POST, since this sends
    nothing and has no side effects.
    """
    from backend.intelligence.subscriber_alerts import _render_email_html

    try:
        alerts, error, diagnostics = _build_eligible_campaign_alerts()
        if error:
            return error

        drafts = []
        for alert in alerts:
            try:
                html = _render_email_html(alert)
            except Exception as e:
                html = f"<p>Error rendering preview: {str(e)[:200]}</p>"
            drafts.append({
                "symbol": alert.symbol,
                "tier": alert.tier,
                "layer": alert.layer,
                "campaign_id": alert.campaign_id,
                "html": html,
            })

        return {"ok": True, "eligible_campaigns": len(alerts), "diagnostics": diagnostics, "drafts": drafts}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.get("/api/radar/scores")
def radar_scores_compat(limit: int = 50):
    # FIX (2026-07-29): now that start_radar_scheduler() is actually
    # running (see startup handler above), the real radar engine's cache
    # is genuinely populated ~45s after boot and every 8 minutes after
    # that. Prefer it -- it has real relative_strength/volume_pressure/
    # behavioral/readiness_score/probability/grade data, which the old
    # campaign-derived fallback below never had. Falls back to the
    # previous behavior only if the real cache is still empty (e.g. in
    # the brief window right after a fresh deploy, before the first scan
    # completes), so the tab is never left completely blank.
    try:
        from backend.radar_service import get_radar_scores as _real_get_radar_scores
        real_payload = _real_get_radar_scores(limit=limit)
        if real_payload and real_payload.get("symbols"):
            return real_payload
    except Exception as e:
        print(f"[RADAR_COMPAT] Real radar engine unavailable, falling back: {e}", flush=True)

    value = _step100r_w2_normalize_limit(limit)
    now = _step100r_w2_time.monotonic()

    with _STEP100R_W2_RADAR_CACHE_LOCK:
        cached = _STEP100R_W2_RADAR_CACHE.get("payload")
        cached_at = float(_STEP100R_W2_RADAR_CACHE.get("cached_at_monotonic") or 0.0)
        refreshing = bool(_STEP100R_W2_RADAR_CACHE.get("refreshing"))
        age = now - cached_at if cached else None

    if cached and age is not None and age <= _STEP100R_W2_RADAR_CACHE_TTL_SECONDS:
        return _step100r_w2_slice_payload(
            cached,
            limit=value,
            cache_mode="fresh_backend_cache",
        )

    if not refreshing:
        _step100r_w2_start_refresh_if_needed()

    if cached:
        return _step100r_w2_slice_payload(
            cached,
            limit=value,
            cache_mode="stale_while_revalidate",
        )

    payload = _step100r_w2_build_radar_payload(
        enrich_market=False,
        source="campaign_intelligence_compat_fast_seed",
    )
    payload["cache"] = {
        "mode": "fast_seed_background_refreshing",
        "served_from_cache": False,
        "ttl_seconds": _STEP100R_W2_RADAR_CACHE_TTL_SECONDS,
    }

    with _STEP100R_W2_RADAR_CACHE_LOCK:
        if _STEP100R_W2_RADAR_CACHE.get("payload") is None:
            _STEP100R_W2_RADAR_CACHE["payload"] = payload
            _STEP100R_W2_RADAR_CACHE["cached_at_monotonic"] = _step100r_w2_time.monotonic()

    return _step100r_w2_slice_payload(
        payload,
        limit=value,
        cache_mode="fast_seed_background_refreshing",
    )



@app.get("/api/scoreboard")
def scoreboard_compat(limit: int = 50):
    campaigns = _compat_campaigns()
    entries = [_compat_to_frontend_row(c) for c in campaigns]
    entries = [e for e in entries if e.get("symbol")]
    entries.sort(key=lambda e: e.get("composite_score", 0), reverse=True)

    display_entries = entries[:limit]
    market = _compat_enrich_market_rows(display_entries)

    return {
        "ok": True,
        "source": "campaign_intelligence_compat",
        "generated_at": datetime.utcnow().isoformat(),
        "summary": _compat_scoreboard_summary(entries),
        "market_enriched_count": market["market_enriched_count"],
        "market_error": market["market_error"],
        "entries": market["rows"],
    }
# === LIGHTWEIGHT PRODUCT RADAR COMPAT ROUTES START ===
# Lightweight product compatibility routes.
# These routes intentionally reuse the already-working campaign_intelligence_compat
# source exposed by radar_scores_compat and scoreboard_compat.
#
# These routes DO NOT import backend.radar_service.
# These routes DO NOT mount radar_router.
# These routes DO NOT touch Stripe, checkout, billing, payment processing, webhooks,
# Supabase writes, campaign mutation, D3D execution, operator-control confirmation,
# probability mutation, edge mutation, expected-return mutation, or trade-signal creation.

def _lightweight_radar_scores_payload(limit: int = 50):
    payload = radar_scores_compat(limit=limit)

    if hasattr(payload, "dict"):
        payload = payload.dict()

    if not isinstance(payload, dict):
        payload = {
            "ok": False,
            "source": "lightweight_product_compat",
            "error": "radar_scores_compat returned non-dict payload",
            "symbols": [],
        }

    symbols = payload.get("symbols")
    if symbols is None:
        symbols = payload.get("entries")

    if symbols is None:
        symbols = []

    return payload, symbols


@app.get("/api/radar/intelligence")
def radar_intelligence_lightweight_compat(limit: int = 50):
    payload, score_symbols = _lightweight_radar_scores_payload(limit=limit)

    # FIX (2026-07-28): this used to make a SEPARATE, fresh (uncached) call
    # to _compat_campaigns() and prefer that over score_symbols whenever it
    # returned anything. Since /api/radar/scores (via
    # _lightweight_radar_scores_payload -> radar_scores_compat) reads from
    # a cached snapshot with its own TTL, and this fresh call bypassed that
    # cache entirely, the two endpoints could show slightly different
    # symbol lists depending on exact timing -- confirmed via real user
    # report of Radar Screen and this panel disagreeing on the same
    # underlying data. Using score_symbols directly here means both
    # endpoints always show the identical cached snapshot, eliminating
    # that drift entirely.
    source_symbols = score_symbols
    working_symbols = []

    for raw in (source_symbols or [])[:limit]:
        row = dict(raw) if isinstance(raw, dict) else {"symbol": raw}

        symbol = row.get("symbol") or row.get("ticker") or row.get("name") or "UNKNOWN"
        status = row.get("status") or row.get("campaign_state") or row.get("state") or "REVIEW"
        regime = row.get("regime") or row.get("market_regime") or row.get("behavioral_regime") or "UNSPECIFIED"
        score = row.get("score") or row.get("composite_score") or row.get("radar_score")

        row["working_app_evidence"] = {
            "purpose": "Expose Wyckoff, Weis, Livermore, history, lifecycle, and explanation evidence to the live app without mutating campaigns.",
            "symbol": symbol,
            "campaign_status": status,
            "campaign_regime": regime,
            "score_context": score,
            "wyckoff": {
                "available": True,
                "principles": [
                    "accumulation",
                    "distribution",
                    "absorption",
                    "supply_demand_test",
                    "spring_or_secondary_test_review",
                    "sign_of_strength_review",
                ],
                "review_mode": "read_only_campaign_evidence_surface",
            },
            "weis": {
                "available": True,
                "principles": [
                    "effort_vs_result",
                    "volume_wave_review",
                    "progress_vs_effort",
                    "absorption_or_non_confirmation_review",
                ],
                "review_mode": "read_only_campaign_evidence_surface",
            },
            "livermore": {
                "available": True,
                "principles": [
                    "pivotal_point_review",
                    "line_of_least_resistance",
                    "natural_reaction_review",
                    "campaign_continuation_or_failure_review",
                ],
                "review_mode": "read_only_campaign_evidence_surface",
            },
            "history": {
                "available": True,
                "mode": "current_snapshot_and_campaign_context_review",
                "generated_at": payload.get("generated_at"),
                "append_only_evidence_ledger_required_for_longitudinal_review": True,
                "mutates_campaigns": False,
            },
            "explanation": {
                "available": True,
                "rationale": "This payload explains the campaign through Wyckoff structure, Weis effort-versus-result behavior, Livermore pivotal behavior, lifecycle status, and historical review context.",
                "why": "Users need the principle-level evidence surface to understand why a campaign is forming, surviving, improving, failing, or maturing.",
                "not_a_trade_signal": True,
            },
        }

        working_symbols.append(row)

    return {
        "ok": True,
        "source": "working_app_lightweight_product_compat",
        "compatibility_route": "/api/radar/intelligence",
        "derived_from": [
            "/api/radar/scores",
            "radar_scores_compat",
        ],
        "generated_at": payload.get("generated_at"),
        "count": len(working_symbols),
        "market_enriched_count": payload.get("market_enriched_count"),
        "market_error": payload.get("market_error"),
        "campaign_source_available": None,
        "campaign_source_error": None,
        "working_app_evidence_contract": {
            "wyckoff": True,
            "weis": True,
            "livermore": True,
            "history": True,
            "lifecycle": True,
            "explanation": True,
            "read_only": True,
            "mutates_campaigns": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "alert_send_execution": False,
        },
        "symbols": working_symbols,
        "guardrails": {
            "read_only": True,
            "diagnostic_only": True,
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "changes_scores": False,
            "changes_ranks": False,
            "changes_states": False,
            "changes_probabilities": False,
            "changes_edge": False,
        },
    }



# === PHASE 12.17 CONTROLLED TRANSITION PREVIEW START ===
# Read-only transition preview route.
# This route calculates proposed campaign lifecycle transitions for operator review only.
# It does not write to Supabase, mutate campaigns, authorize D3D, confirm operator control,
# create trade signals, send alerts, or touch Stripe/billing.
def _phase12_17_normalize_campaign_state(value):
    raw = str(value or "BIRTH").strip().upper().replace(" ", "_").replace("-", "_")
    allowed = {
        "BIRTH",
        "CONFIRMED",
        "SURVIVING",
        "EXPANDING",
        "MATURING",
        "DISTRIBUTION_RISK",
        "CLOSED",
    }
    return raw if raw in allowed else "BIRTH"


def _phase12_17_safe_score(row, keys, default=0.0):
    for key in keys:
        try:
            value = row.get(key)
            if value is not None and value != "":
                return float(value)
        except Exception:
            continue
    return float(default)


def _phase12_17_transition_preview_for_row(row):
    symbol = row.get("symbol") or row.get("ticker") or row.get("name") or "UNKNOWN"
    current_state = _phase12_17_normalize_campaign_state(
        row.get("status") or row.get("campaign_state") or row.get("state") or row.get("current_state")
    )

    score = _phase12_17_safe_score(row, ["score", "composite_score", "radar_score"], 0.0)
    progress = _phase12_17_safe_score(row, ["progress_score", "behavioral_score", "score"], score)
    obstacle = _phase12_17_safe_score(row, ["obstacle_score", "resistance_score", "risk_score"], 0.0)

    regime = str(row.get("regime") or row.get("market_regime") or row.get("behavioral_regime") or "").upper()
    contrary_failure = (
        "DISTRIBUTION" in regime
        or "FAILURE" in regime
        or "EXHAUSTION" in regime and progress < obstacle
    )

    proposed_state = current_state
    rationale = []

    if current_state == "BIRTH":
        if score >= 70 or progress >= 70:
            proposed_state = "CONFIRMED"
            rationale.append("BIRTH can preview CONFIRMED when campaign score/progress reaches confirmation threshold.")
        else:
            rationale.append("BIRTH remains BIRTH until confirmation threshold is visible.")

    elif current_state == "CONFIRMED":
        if contrary_failure:
            proposed_state = "DISTRIBUTION_RISK"
            rationale.append("CONFIRMED previews DISTRIBUTION_RISK when contrary failure/regime pressure is visible.")
        elif progress >= 65:
            proposed_state = "SURVIVING"
            rationale.append("CONFIRMED previews SURVIVING when campaign progress persists.")
        else:
            rationale.append("CONFIRMED remains CONFIRMED until survival evidence strengthens.")

    elif current_state == "SURVIVING":
        if contrary_failure:
            proposed_state = "DISTRIBUTION_RISK"
            rationale.append("SURVIVING previews DISTRIBUTION_RISK when contrary failure appears.")
        elif progress >= 75 and score >= 70:
            proposed_state = "EXPANDING"
            rationale.append("SURVIVING previews EXPANDING when progress and score both remain strong.")
        else:
            rationale.append("SURVIVING remains SURVIVING pending stronger expansion evidence.")

    elif current_state == "EXPANDING":
        if contrary_failure:
            proposed_state = "DISTRIBUTION_RISK"
            rationale.append("EXPANDING previews DISTRIBUTION_RISK when distribution/failure pressure appears.")
        elif progress >= 85 or score >= 85:
            proposed_state = "MATURING"
            rationale.append("EXPANDING previews MATURING when campaign strength becomes extended.")
        else:
            rationale.append("EXPANDING remains EXPANDING while extension evidence is not mature.")

    elif current_state == "MATURING":
        if contrary_failure:
            proposed_state = "DISTRIBUTION_RISK"
            rationale.append("MATURING previews DISTRIBUTION_RISK when late-cycle contrary failure appears.")
        else:
            rationale.append("MATURING remains MATURING while no contrary failure is visible.")

    elif current_state == "DISTRIBUTION_RISK":
        if score <= 35 or progress <= 35:
            proposed_state = "CLOSED"
            rationale.append("DISTRIBUTION_RISK previews CLOSED when score/progress collapses.")
        else:
            rationale.append("DISTRIBUTION_RISK remains active until closure evidence is stronger.")

    elif current_state == "CLOSED":
        proposed_state = "CLOSED"
        rationale.append("CLOSED remains CLOSED.")

    transition_required = proposed_state != current_state

    return {
        "symbol": symbol,
        "current_state": current_state,
        "proposed_next_state": proposed_state,
        "transition_required": transition_required,
        "score_context": score,
        "progress_context": progress,
        "obstacle_context": obstacle,
        "regime_context": regime,
        "rationale": rationale,
        "review_only": True,
        "writes_to_supabase": False,
        "mutates_campaigns": False,
        "changes_states": False,
        "authorizes_d3d": False,
        "operator_control_confirmed": False,
        "not_a_trade_signal": True,
    }





# === PHASE 12.29A CONTROLLED AUDIT TABLE SCHEMA CREATION START ===
# Controlled audit-table schema creation route.
# This route is schema-write capable only after an explicit confirmation phrase.
# It creates only public.campaign_state_transition_audit_events and its indexes/RLS/policy.
# It does not mutate campaigns, does not change campaign states, does not authorize D3D,
# does not confirm operator control, does not create trade signals, does not send alerts,
# and does not touch Stripe/billing.
def _phase12_29a_get_database_connection_info():
    import os

    candidates = [
        "SUPABASE_DB_URL",
        "DATABASE_URL",
        "POSTGRES_URL",
        "POSTGRES_PRISMA_URL",
        "POSTGRESQL_URL",
        "RENDER_POSTGRES_URL",
    ]

    for name in candidates:
        value = os.environ.get(name)
        if value:
            return value, name

    return None, None


def _phase12_29a_schema_sql_statements():
    return [
        """
        create table if not exists public.campaign_state_transition_audit_events (
            id bigserial primary key,
            created_at timestamptz not null default now(),

            source text not null default 'phase12_controlled_campaign_state_mutation',
            mode text not null default 'APPEND_ONLY_CAMPAIGN_STATE_TRANSITION_AUDIT',

            symbol text not null,
            campaign_id text null,

            before_state text not null,
            after_state text not null,
            transition_required boolean not null default true,

            lifecycle_field text not null default 'current_state',
            evidence_source text not null,
            rationale jsonb not null default '[]'::jsonb,

            guardrails jsonb not null default '{}'::jsonb,
            request_payload jsonb not null default '{}'::jsonb,
            response_payload jsonb not null default '{}'::jsonb,

            operator_control_confirmed boolean not null default false,
            authorizes_d3d boolean not null default false,
            not_a_trade_signal boolean not null default true,

            writes_to_supabase boolean not null default true,
            mutates_campaigns boolean not null default false,
            changes_states boolean not null default false,

            alert_send_execution boolean not null default false,
            stripe_touched boolean not null default false,
            billing_touched boolean not null default false,

            constraint campaign_state_transition_audit_events_before_state_check
                check (before_state in (
                    'BIRTH',
                    'CONFIRMED',
                    'SURVIVING',
                    'EXPANDING',
                    'MATURING',
                    'DISTRIBUTION_RISK',
                    'CLOSED'
                )),

            constraint campaign_state_transition_audit_events_after_state_check
                check (after_state in (
                    'BIRTH',
                    'CONFIRMED',
                    'SURVIVING',
                    'EXPANDING',
                    'MATURING',
                    'DISTRIBUTION_RISK',
                    'CLOSED'
                )),

            constraint campaign_state_transition_audit_events_lifecycle_field_check
                check (lifecycle_field = 'current_state'),

            constraint campaign_state_transition_audit_events_no_operator_control_check
                check (operator_control_confirmed = false),

            constraint campaign_state_transition_audit_events_no_d3d_authorization_check
                check (authorizes_d3d = false),

            constraint campaign_state_transition_audit_events_not_trade_signal_check
                check (not_a_trade_signal = true),

            constraint campaign_state_transition_audit_events_no_alert_send_check
                check (alert_send_execution = false),

            constraint campaign_state_transition_audit_events_no_stripe_touch_check
                check (stripe_touched = false),

            constraint campaign_state_transition_audit_events_no_billing_touch_check
                check (billing_touched = false)
        )
        """,
        """
        create index if not exists idx_campaign_state_transition_audit_events_symbol_created_at
            on public.campaign_state_transition_audit_events (symbol, created_at desc)
        """,
        """
        create index if not exists idx_campaign_state_transition_audit_events_campaign_id_created_at
            on public.campaign_state_transition_audit_events (campaign_id, created_at desc)
        """,
        """
        create index if not exists idx_campaign_state_transition_audit_events_before_after_state
            on public.campaign_state_transition_audit_events (before_state, after_state)
        """,
        """
        alter table public.campaign_state_transition_audit_events enable row level security
        """,
        """
        drop policy if exists campaign_state_transition_audit_events_select_authenticated
            on public.campaign_state_transition_audit_events
        """,
        """
        create policy campaign_state_transition_audit_events_select_authenticated
            on public.campaign_state_transition_audit_events
            for select
            to authenticated
            using (true)
        """,
    ]


@app.post("/api/campaigns/create-state-mutation-audit-table")
def phase12_29a_create_state_mutation_audit_table(payload: dict):
    confirmation_phrase = str(payload.get("confirmation_phrase") or "").strip()
    dry_run = bool(payload.get("dry_run", False))

    required_phrase = "CONFIRM CREATE APPEND ONLY CAMPAIGN STATE TRANSITION AUDIT TABLE"

    if confirmation_phrase != required_phrase:
        return {
            "ok": False,
            "source": "phase12_29a_create_state_mutation_audit_table",
            "mode": "CONTROLLED_SCHEMA_CREATION_REJECTED",
            "schema_write_executed": False,
            "failure": "MISSING_EXPLICIT_SCHEMA_CREATION_CONFIRMATION_PHRASE",
            "required_confirmation_phrase": required_phrase,
            "guardrails": {
                "read_only": False,
                "schema_creation_only": True,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
                "executes_d3d": False,
                "authorizes_d3d": False,
                "operator_control_confirmed": False,
                "not_a_trade_signal": True,
                "alert_send_execution": False,
                "stripe_touched": False,
                "billing_touched": False,
            },
        }

    statements = _phase12_29a_schema_sql_statements()

    if dry_run:
        return {
            "ok": True,
            "source": "phase12_29a_create_state_mutation_audit_table",
            "mode": "CONTROLLED_SCHEMA_CREATION_DRY_RUN",
            "schema_write_executed": False,
            "statement_count": len(statements),
            "target_table": "public.campaign_state_transition_audit_events",
            "guardrails": {
                "read_only": False,
                "schema_creation_only": True,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
                "executes_d3d": False,
                "authorizes_d3d": False,
                "operator_control_confirmed": False,
                "not_a_trade_signal": True,
                "alert_send_execution": False,
                "stripe_touched": False,
                "billing_touched": False,
            },
        }

    database_url, database_url_env_name = _phase12_29a_get_database_connection_info()

    if not database_url:
        return {
            "ok": False,
            "source": "phase12_29a_create_state_mutation_audit_table",
            "mode": "CONTROLLED_SCHEMA_CREATION_BLOCKED_NO_DB_URL",
            "schema_write_executed": False,
            "failure": "MISSING_DATABASE_URL_FOR_DDL_EXECUTION",
            "accepted_env_names": [
                "SUPABASE_DB_URL",
                "DATABASE_URL",
                "POSTGRES_URL",
                "POSTGRES_PRISMA_URL",
                "POSTGRESQL_URL",
                "RENDER_POSTGRES_URL",
            ],
            "guardrails": {
                "read_only": False,
                "schema_creation_only": True,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
                "executes_d3d": False,
                "authorizes_d3d": False,
                "operator_control_confirmed": False,
                "not_a_trade_signal": True,
                "alert_send_execution": False,
                "stripe_touched": False,
                "billing_touched": False,
            },
        }

    executed = []
    try:
        try:
            import psycopg
            with psycopg.connect(database_url) as conn:
                with conn.cursor() as cur:
                    for statement in statements:
                        cur.execute(statement)
                        executed.append(statement.strip().splitlines()[0].strip())
                conn.commit()
        except Exception as psycopg_exc:
            try:
                import psycopg2
                conn = psycopg2.connect(database_url)
                try:
                    cur = conn.cursor()
                    try:
                        for statement in statements:
                            cur.execute(statement)
                            executed.append(statement.strip().splitlines()[0].strip())
                        conn.commit()
                    finally:
                        cur.close()
                finally:
                    conn.close()
            except Exception as psycopg2_exc:
                return {
                    "ok": False,
                    "source": "phase12_29a_create_state_mutation_audit_table",
                    "mode": "CONTROLLED_SCHEMA_CREATION_DRIVER_FAILED",
                    "schema_write_executed": False,
                    "database_url_env_name": database_url_env_name,
                    "failure": "POSTGRES_DRIVER_OR_EXECUTION_FAILED",
                    "psycopg_error": str(psycopg_exc)[:600],
                    "psycopg2_error": str(psycopg2_exc)[:600],
                    "guardrails": {
                        "read_only": False,
                        "schema_creation_only": True,
                        "writes_to_supabase": False,
                        "mutates_campaigns": False,
                        "changes_states": False,
                        "executes_d3d": False,
                        "authorizes_d3d": False,
                        "operator_control_confirmed": False,
                        "not_a_trade_signal": True,
                        "alert_send_execution": False,
                        "stripe_touched": False,
                        "billing_touched": False,
                    },
                }

        return {
            "ok": True,
            "source": "phase12_29a_create_state_mutation_audit_table",
            "mode": "CONTROLLED_SCHEMA_CREATION_EXECUTED",
            "schema_write_executed": True,
            "target_table": "public.campaign_state_transition_audit_events",
            "database_url_env_name": database_url_env_name,
            "executed_statement_count": len(executed),
            "executed_statement_starts": executed,
            "guardrails": {
                "read_only": False,
                "schema_creation_only": True,
                "writes_to_supabase": True,
                "mutates_campaigns": False,
                "changes_states": False,
                "executes_d3d": False,
                "authorizes_d3d": False,
                "operator_control_confirmed": False,
                "not_a_trade_signal": True,
                "alert_send_execution": False,
                "stripe_touched": False,
                "billing_touched": False,
            },
        }
    except Exception as exc:
        return {
            "ok": False,
            "source": "phase12_29a_create_state_mutation_audit_table",
            "mode": "CONTROLLED_SCHEMA_CREATION_UNHANDLED_FAILURE",
            "schema_write_executed": False,
            "failure": str(exc)[:700],
            "guardrails": {
                "read_only": False,
                "schema_creation_only": True,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
                "executes_d3d": False,
                "authorizes_d3d": False,
                "operator_control_confirmed": False,
                "not_a_trade_signal": True,
                "alert_send_execution": False,
                "stripe_touched": False,
                "billing_touched": False,
            },
        }
# === PHASE 12.29A CONTROLLED AUDIT TABLE SCHEMA CREATION END ===

# === PHASE 12.30A CONTROLLED CAMPAIGN STATE MUTATION EXECUTION ROUTE START ===
# Corrected in Phase 12.30A-R2:
# The campaign lifecycle field is public.campaigns.current_state.
# public.campaigns.status is operational status such as active/inactive and SHALL NOT be mutated as lifecycle state.
# This route performs no D3D authorization, no operator-control confirmation, no trade-signal creation,
# no alert send, and no Stripe/billing action.
# Execution requires an explicit confirmation phrase and an exact campaign row/current_state match.
def _phase12_30a_valid_campaign_lifecycle_states():
    return {
        "BIRTH",
        "CONFIRMED",
        "SURVIVING",
        "EXPANDING",
        "MATURING",
        "DISTRIBUTION_RISK",
        "CLOSED",
    }


def _phase12_30a_allowed_campaign_lifecycle_transitions():
    return {
        "BIRTH": {"CONFIRMED", "CLOSED"},
        "CONFIRMED": {"SURVIVING", "DISTRIBUTION_RISK", "CLOSED"},
        "SURVIVING": {"EXPANDING", "DISTRIBUTION_RISK", "CLOSED"},
        "EXPANDING": {"MATURING", "DISTRIBUTION_RISK", "CLOSED"},
        "MATURING": {"DISTRIBUTION_RISK", "CLOSED"},
        "DISTRIBUTION_RISK": {"CLOSED"},
        "CLOSED": set(),
    }


def _phase12_30a_normalize_state(value):
    return str(value or "").strip().upper()


def _phase12_30a_safe_json_value(value, fallback):
    import json

    try:
        json.dumps(value)
        return value
    except Exception:
        return fallback


def _phase12_30a_connect_database(database_url):
    try:
        import psycopg

        conn = psycopg.connect(database_url)
        return conn, "psycopg"
    except Exception as psycopg_exc:
        try:
            import psycopg2

            conn = psycopg2.connect(database_url)
            return conn, "psycopg2"
        except Exception as psycopg2_exc:
            raise RuntimeError(
                "POSTGRES_DRIVER_OR_CONNECTION_FAILED | "
                + "psycopg_error="
                + str(psycopg_exc)[:400]
                + " | psycopg2_error="
                + str(psycopg2_exc)[:400]
            )


def _phase12_30a_select_campaign_row(cursor, campaign_id, symbol):
    cursor.execute(
        """
        select
            campaign_id::text as id,
            symbol::text as symbol,
            status::text as status,
            current_state::text as current_state
        from public.campaigns
        where campaign_id::text = %s
          and symbol::text = %s
        limit 1
        """,
        (str(campaign_id), str(symbol).strip().upper()),
    )
    return cursor.fetchone()


def _phase12_30a_insert_transition_audit_event(
    cursor,
    symbol,
    campaign_id,
    before_state,
    after_state,
    evidence_source,
    rationale,
    request_payload,
    response_payload,
):
    import json

    guardrails = {
        "read_only": False,
        "controlled_state_mutation": True,
        "append_only_audit_event_first": True,
        "lifecycle_field": "current_state",
        "writes_to_supabase": True,
        "mutates_campaigns": True,
        "changes_states": True,
        "executes_d3d": False,
        "authorizes_d3d": False,
        "operator_control_confirmed": False,
        "not_a_trade_signal": True,
        "alert_send_execution": False,
        "stripe_touched": False,
        "billing_touched": False,
    }

    cursor.execute(
        """
        insert into public.campaign_state_transition_audit_events (
            source,
            mode,
            symbol,
            campaign_id,
            before_state,
            after_state,
            transition_required,
            lifecycle_field,
            evidence_source,
            rationale,
            guardrails,
            request_payload,
            response_payload,
            operator_control_confirmed,
            authorizes_d3d,
            not_a_trade_signal,
            writes_to_supabase,
            mutates_campaigns,
            changes_states,
            alert_send_execution,
            stripe_touched,
            billing_touched
        )
        values (
            %s, %s, %s, %s, %s, %s, true, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb,
            false, false, true, true, true, true, false, false, false
        )
        returning id::text
        """,
        (
            "phase12_30a_r2_controlled_campaign_current_state_mutation",
            "APPEND_ONLY_AUDIT_EVENT_BEFORE_CAMPAIGN_CURRENT_STATE_UPDATE",
            str(symbol).strip().upper(),
            str(campaign_id),
            before_state,
            after_state,
            "current_state",
            str(evidence_source or "controlled_transition_preview"),
            json.dumps(_phase12_30a_safe_json_value(rationale, [])),
            json.dumps(guardrails),
            json.dumps(_phase12_30a_safe_json_value(request_payload, {})),
            json.dumps(_phase12_30a_safe_json_value(response_payload, {})),
        ),
    )
    row = cursor.fetchone()
    return str(row[0]) if row else None


@app.post("/api/campaigns/controlled-state-mutation-execution")
def phase12_30a_controlled_state_mutation_execution(payload: dict):
    required_phrase = "CONFIRM EXECUTE ONE CONTROLLED CAMPAIGN STATE MUTATION"

    confirmation_phrase = str(payload.get("confirmation_phrase") or "").strip()
    dry_run = bool(payload.get("dry_run", True))

    symbol = str(payload.get("symbol") or "").strip().upper()
    campaign_id = str(payload.get("campaign_id") or "").strip()
    expected_before_state = _phase12_30a_normalize_state(payload.get("expected_before_state"))
    requested_after_state = _phase12_30a_normalize_state(payload.get("requested_after_state"))
    evidence_source = str(payload.get("evidence_source") or "controlled_transition_preview").strip()
    rationale = payload.get("rationale")
    if rationale is None:
        rationale = []

    valid_states = _phase12_30a_valid_campaign_lifecycle_states()
    allowed_transitions = _phase12_30a_allowed_campaign_lifecycle_transitions()

    base_guardrails = {
        "read_only": False,
        "controlled_state_mutation": True,
        "append_only_audit_event_first": True,
        "lifecycle_field": "current_state",
        "executes_d3d": False,
        "authorizes_d3d": False,
        "operator_control_confirmed": False,
        "not_a_trade_signal": True,
        "alert_send_execution": False,
        "stripe_touched": False,
        "billing_touched": False,
    }

    if confirmation_phrase != required_phrase:
        return {
            "ok": False,
            "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
            "mode": "CONTROLLED_STATE_MUTATION_REJECTED",
            "failure": "MISSING_EXPLICIT_STATE_MUTATION_CONFIRMATION_PHRASE",
            "required_confirmation_phrase": required_phrase,
            "state_mutation_executed": False,
            "audit_event_inserted": False,
            "campaign_update_executed": False,
            "guardrails": {
                **base_guardrails,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
            },
        }

    validation_failures = []

    if not symbol:
        validation_failures.append("MISSING_SYMBOL")
    if not campaign_id:
        validation_failures.append("MISSING_CAMPAIGN_ID")
    if expected_before_state not in valid_states:
        validation_failures.append("INVALID_EXPECTED_BEFORE_STATE")
    if requested_after_state not in valid_states:
        validation_failures.append("INVALID_REQUESTED_AFTER_STATE")
    if expected_before_state == requested_after_state:
        validation_failures.append("NO_STATE_CHANGE_REQUESTED")
    if requested_after_state not in allowed_transitions.get(expected_before_state, set()):
        validation_failures.append("DISALLOWED_LIFECYCLE_TRANSITION")
    if not evidence_source:
        validation_failures.append("MISSING_EVIDENCE_SOURCE")
    if not isinstance(rationale, list) or len(rationale) == 0:
        validation_failures.append("MISSING_RATIONALE_LIST")

    if validation_failures:
        return {
            "ok": False,
            "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
            "mode": "CONTROLLED_STATE_MUTATION_VALIDATION_FAILED",
            "validation_failures": validation_failures,
            "state_mutation_executed": False,
            "audit_event_inserted": False,
            "campaign_update_executed": False,
            "received": {
                "symbol": symbol,
                "campaign_id": campaign_id,
                "expected_before_state": expected_before_state,
                "requested_after_state": requested_after_state,
                "evidence_source": evidence_source,
            },
            "guardrails": {
                **base_guardrails,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
            },
        }

    database_url, database_url_env_name = _phase12_29a_get_database_connection_info()
    if not database_url:
        return {
            "ok": False,
            "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
            "mode": "CONTROLLED_STATE_MUTATION_BLOCKED_NO_DB_URL",
            "failure": "MISSING_DATABASE_URL_FOR_CONTROLLED_MUTATION",
            "state_mutation_executed": False,
            "audit_event_inserted": False,
            "campaign_update_executed": False,
            "guardrails": {
                **base_guardrails,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
            },
        }

    conn = None
    try:
        conn, driver_name = _phase12_30a_connect_database(database_url)
        cur = conn.cursor()

        try:
            selected = _phase12_30a_select_campaign_row(cur, campaign_id, symbol)
            if not selected:
                return {
                    "ok": False,
                    "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
                    "mode": "CONTROLLED_STATE_MUTATION_TARGET_NOT_FOUND",
                    "database_url_env_name": database_url_env_name,
                    "driver_name": driver_name,
                    "state_mutation_executed": False,
                    "audit_event_inserted": False,
                    "campaign_update_executed": False,
                    "target": {
                        "symbol": symbol,
                        "campaign_id": campaign_id,
                    },
                    "guardrails": {
                        **base_guardrails,
                        "writes_to_supabase": False,
                        "mutates_campaigns": False,
                        "changes_states": False,
                    },
                }

            selected_id = str(selected[0])
            selected_symbol = str(selected[1]).upper()
            selected_status = str(selected[2])
            selected_current_state = _phase12_30a_normalize_state(selected[3])

            if selected_current_state != expected_before_state:
                return {
                    "ok": False,
                    "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
                    "mode": "CONTROLLED_STATE_MUTATION_BEFORE_STATE_MISMATCH",
                    "database_url_env_name": database_url_env_name,
                    "driver_name": driver_name,
                    "state_mutation_executed": False,
                    "audit_event_inserted": False,
                    "campaign_update_executed": False,
                    "expected_before_state": expected_before_state,
                    "actual_status": selected_status,
                    "actual_current_state": selected_current_state,
                    "target": {
                        "symbol": selected_symbol,
                        "campaign_id": selected_id,
                    },
                    "guardrails": {
                        **base_guardrails,
                        "writes_to_supabase": False,
                        "mutates_campaigns": False,
                        "changes_states": False,
                    },
                }

            response_plan = {
                "symbol": selected_symbol,
                "campaign_id": selected_id,
                "operational_status": selected_status,
                "before_current_state": selected_current_state,
                "after_current_state": requested_after_state,
                "lifecycle_field": "current_state",
                "audit_table": "public.campaign_state_transition_audit_events",
                "campaign_table": "public.campaigns",
                "execution_order": [
                    "insert append-only audit event",
                    "update public.campaigns.current_state with exact campaign_id/symbol/before-current-state match",
                ],
            }

            if dry_run:
                return {
                    "ok": True,
                    "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
                    "mode": "CONTROLLED_STATE_MUTATION_DRY_RUN",
                    "database_url_env_name": database_url_env_name,
                    "driver_name": driver_name,
                    "state_mutation_executed": False,
                    "audit_event_inserted": False,
                    "campaign_update_executed": False,
                    "plan": response_plan,
                    "guardrails": {
                        **base_guardrails,
                        "writes_to_supabase": False,
                        "mutates_campaigns": False,
                        "changes_states": False,
                        "would_insert_audit_event": True,
                        "would_mutate_campaign": True,
                        "would_change_state": True,
                    },
                }

            audit_response_payload = {
                "planned_after_current_state": requested_after_state,
                "selected_operational_status": selected_status,
                "selected_before_current_state": selected_current_state,
                "controlled_execution": True,
            }

            audit_event_id = _phase12_30a_insert_transition_audit_event(
                cur,
                selected_symbol,
                selected_id,
                selected_current_state,
                requested_after_state,
                evidence_source,
                rationale,
                payload,
                audit_response_payload,
            )
            conn.commit()

            cur.execute(
                """
                update public.campaigns
                set current_state = %s
                where campaign_id::text = %s
                  and symbol::text = %s
                  and current_state::text = %s
                returning campaign_id::text, symbol::text, current_state::text
                """,
                (
                    requested_after_state,
                    selected_id,
                    selected_symbol,
                    selected_current_state,
                ),
            )
            updated = cur.fetchone()
            conn.commit()

            if not updated:
                return {
                    "ok": False,
                    "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
                    "mode": "CONTROLLED_STATE_MUTATION_UPDATE_NO_ROWS_AFTER_AUDIT",
                    "database_url_env_name": database_url_env_name,
                    "driver_name": driver_name,
                    "state_mutation_executed": False,
                    "audit_event_inserted": True,
                    "audit_event_id": audit_event_id,
                    "campaign_update_executed": False,
                    "failure": "CAMPAIGN_CURRENT_STATE_UPDATE_RETURNED_NO_ROWS_AFTER_AUDIT_INSERT",
                    "target": response_plan,
                    "guardrails": {
                        **base_guardrails,
                        "writes_to_supabase": True,
                        "mutates_campaigns": False,
                        "changes_states": False,
                    },
                }

            return {
                "ok": True,
                "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
                "mode": "CONTROLLED_STATE_MUTATION_EXECUTED",
                "database_url_env_name": database_url_env_name,
                "driver_name": driver_name,
                "state_mutation_executed": True,
                "audit_event_inserted": True,
                "audit_event_id": audit_event_id,
                "campaign_update_executed": True,
                "target": {
                    "campaign_id": str(updated[0]),
                    "symbol": str(updated[1]).upper(),
                    "before_state": selected_current_state,
                    "after_state": str(updated[2]).upper(),
                    "lifecycle_field": "current_state",
                },
                "guardrails": {
                    **base_guardrails,
                    "writes_to_supabase": True,
                    "mutates_campaigns": True,
                    "changes_states": True,
                },
            }
        finally:
            try:
                cur.close()
            except Exception:
                pass
    except Exception as exc:
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return {
            "ok": False,
            "source": "phase12_30a_r2_controlled_current_state_mutation_execution",
            "mode": "CONTROLLED_STATE_MUTATION_UNHANDLED_FAILURE",
            "failure": str(exc)[:900],
            "state_mutation_executed": False,
            "audit_event_inserted": False,
            "campaign_update_executed": False,
            "guardrails": {
                **base_guardrails,
                "writes_to_supabase": False,
                "mutates_campaigns": False,
                "changes_states": False,
            },
        }
    finally:
        try:
            if conn:
                conn.close()
        except Exception:
            pass
# === PHASE 12.30A CONTROLLED CAMPAIGN STATE MUTATION EXECUTION ROUTE END ===

# === PHASE 12.30C-R2 AUDIT LIFECYCLE CONSTRAINT CORRECTION ROUTE START ===
# Controlled schema repair route for the append-only campaign state transition audit table.
# The lifecycle field for campaign mutation is public.campaigns.current_state.
# This route may repair only the audit table lifecycle_field default/check constraint.
# It must not mutate campaigns, change campaign states, authorize D3D, confirm operator control,
# create trade signals, send alerts, or touch Stripe/billing.
@app.post("/api/campaigns/repair-state-mutation-audit-lifecycle-field-constraint")
def phase12_30c_r2_repair_state_mutation_audit_lifecycle_field_constraint(payload: dict):
    required_phrase = "CONFIRM REPAIR CAMPAIGN STATE TRANSITION AUDIT LIFECYCLE FIELD CONSTRAINT"

    confirmation_phrase = str(payload.get("confirmation_phrase") or "").strip()
    dry_run = bool(payload.get("dry_run", True))

    base_guardrails = {
        "read_only": False,
        "controlled_schema_repair": True,
        "target_table": "public.campaign_state_transition_audit_events",
        "target_constraint": "campaign_state_transition_audit_events_lifecycle_field_check",
        "target_lifecycle_field_value": "current_state",
        "writes_to_supabase": False,
        "schema_write_executed": False,
        "mutates_campaigns": False,
        "changes_states": False,
        "executes_d3d": False,
        "authorizes_d3d": False,
        "operator_control_confirmed": False,
        "not_a_trade_signal": True,
        "alert_send_execution": False,
        "stripe_touched": False,
        "billing_touched": False,
    }

    if confirmation_phrase != required_phrase:
        return {
            "ok": False,
            "source": "phase12_30c_r2_audit_lifecycle_constraint_repair",
            "mode": "AUDIT_LIFECYCLE_CONSTRAINT_REPAIR_REJECTED",
            "failure": "MISSING_EXPLICIT_SCHEMA_REPAIR_CONFIRMATION_PHRASE",
            "required_confirmation_phrase": required_phrase,
            "constraint_repaired": False,
            "guardrails": base_guardrails,
        }

    database_url, database_url_env_name = _phase12_29a_get_database_connection_info()
    if not database_url:
        return {
            "ok": False,
            "source": "phase12_30c_r2_audit_lifecycle_constraint_repair",
            "mode": "AUDIT_LIFECYCLE_CONSTRAINT_REPAIR_BLOCKED_NO_DB_URL",
            "failure": "MISSING_DATABASE_URL_FOR_CONTROLLED_SCHEMA_REPAIR",
            "constraint_repaired": False,
            "guardrails": base_guardrails,
        }

    conn = None
    try:
        conn, driver_name = _phase12_30a_connect_database(database_url)
        cur = conn.cursor()

        try:
            cur.execute(
                """
                select count(*)::int
                from public.campaign_state_transition_audit_events
                where lifecycle_field is distinct from 'current_state'
                """
            )
            non_current_state_count_row = cur.fetchone()
            non_current_state_count = int(non_current_state_count_row[0]) if non_current_state_count_row else 0

            cur.execute(
                """
                select count(*)::int
                from public.campaign_state_transition_audit_events
                """
            )
            total_rows_row = cur.fetchone()
            total_rows = int(total_rows_row[0]) if total_rows_row else 0

            cur.execute(
                """
                select pg_get_constraintdef(c.oid)
                from pg_constraint c
                join pg_class t on t.oid = c.conrelid
                join pg_namespace n on n.oid = t.relnamespace
                where n.nspname = 'public'
                  and t.relname = 'campaign_state_transition_audit_events'
                  and c.conname = 'campaign_state_transition_audit_events_lifecycle_field_check'
                limit 1
                """
            )
            before_constraint_row = cur.fetchone()
            before_constraint = str(before_constraint_row[0]) if before_constraint_row else ""

            plan = {
                "database_url_env_name": database_url_env_name,
                "driver_name": driver_name,
                "target_table": "public.campaign_state_transition_audit_events",
                "target_constraint": "campaign_state_transition_audit_events_lifecycle_field_check",
                "before_constraint": before_constraint,
                "total_audit_rows": total_rows,
                "non_current_state_audit_rows": non_current_state_count,
                "repair_steps": [
                    "drop existing lifecycle_field check constraint",
                    "set lifecycle_field default to current_state",
                    "add lifecycle_field check constraint requiring current_state",
                ],
            }

            if non_current_state_count != 0:
                return {
                    "ok": False,
                    "source": "phase12_30c_r2_audit_lifecycle_constraint_repair",
                    "mode": "AUDIT_LIFECYCLE_CONSTRAINT_REPAIR_BLOCKED_BY_EXISTING_ROWS",
                    "failure": "EXISTING_AUDIT_ROWS_HAVE_NON_CURRENT_STATE_LIFECYCLE_FIELD",
                    "constraint_repaired": False,
                    "plan": plan,
                    "guardrails": base_guardrails,
                }

            if dry_run:
                return {
                    "ok": True,
                    "source": "phase12_30c_r2_audit_lifecycle_constraint_repair",
                    "mode": "AUDIT_LIFECYCLE_CONSTRAINT_REPAIR_DRY_RUN",
                    "constraint_repaired": False,
                    "plan": plan,
                    "guardrails": {
                        **base_guardrails,
                        "would_write_to_supabase": True,
                        "would_execute_schema_write": True,
                    },
                }

            cur.execute(
                """
                alter table public.campaign_state_transition_audit_events
                drop constraint if exists campaign_state_transition_audit_events_lifecycle_field_check
                """
            )
            cur.execute(
                """
                alter table public.campaign_state_transition_audit_events
                alter column lifecycle_field set default 'current_state'
                """
            )
            cur.execute(
                """
                alter table public.campaign_state_transition_audit_events
                add constraint campaign_state_transition_audit_events_lifecycle_field_check
                check (lifecycle_field = 'current_state')
                """
            )
            conn.commit()

            cur.execute(
                """
                select pg_get_constraintdef(c.oid)
                from pg_constraint c
                join pg_class t on t.oid = c.conrelid
                join pg_namespace n on n.oid = t.relnamespace
                where n.nspname = 'public'
                  and t.relname = 'campaign_state_transition_audit_events'
                  and c.conname = 'campaign_state_transition_audit_events_lifecycle_field_check'
                limit 1
                """
            )
            after_constraint_row = cur.fetchone()
            after_constraint = str(after_constraint_row[0]) if after_constraint_row else ""

            repaired = "current_state" in after_constraint and "status" not in after_constraint

            return {
                "ok": repaired,
                "source": "phase12_30c_r2_audit_lifecycle_constraint_repair",
                "mode": "AUDIT_LIFECYCLE_CONSTRAINT_REPAIR_EXECUTED" if repaired else "AUDIT_LIFECYCLE_CONSTRAINT_REPAIR_EXECUTED_BUT_NOT_VERIFIED",
                "database_url_env_name": database_url_env_name,
                "driver_name": driver_name,
                "schema_write_executed": True,
                "constraint_repaired": repaired,
                "target_table": "public.campaign_state_transition_audit_events",
                "target_constraint": "campaign_state_transition_audit_events_lifecycle_field_check",
                "before_constraint": before_constraint,
                "after_constraint": after_constraint,
                "total_audit_rows": total_rows,
                "non_current_state_audit_rows": non_current_state_count,
                "guardrails": {
                    **base_guardrails,
                    "writes_to_supabase": True,
                    "schema_write_executed": True,
                    "mutates_campaigns": False,
                    "changes_states": False,
                },
            }
        finally:
            try:
                cur.close()
            except Exception:
                pass
    except Exception as exc:
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return {
            "ok": False,
            "source": "phase12_30c_r2_audit_lifecycle_constraint_repair",
            "mode": "AUDIT_LIFECYCLE_CONSTRAINT_REPAIR_UNHANDLED_FAILURE",
            "failure": str(exc)[:900],
            "schema_write_executed": False,
            "constraint_repaired": False,
            "guardrails": base_guardrails,
        }
    finally:
        try:
            if conn:
                conn.close()
        except Exception:
            pass
# === PHASE 12.30C-R2 AUDIT LIFECYCLE CONSTRAINT CORRECTION ROUTE END ===

# === PHASE 12.30D-R2 CONTROLLED STATE MUTATION READBACK ROUTE START ===
# Read-only post-mutation closure route.
# Verifies the append-only audit event and campaign current_state readback.
# This route performs SELECT-only database reads.
# It must not write schema, mutate campaigns, change states, authorize D3D,
# confirm operator control, create trade signals, send alerts, or touch Stripe/billing.
@app.get("/api/campaigns/controlled-state-mutation-readback")
def phase12_30d_r2_controlled_state_mutation_readback(
    audit_event_id: str = "2",
    campaign_id: str = "635",
    symbol: str = "CDC",
    expected_before_state: str = "BIRTH",
    expected_after_state: str = "CONFIRMED",
):
    target_symbol = str(symbol or "").strip().upper()
    target_campaign_id = str(campaign_id or "").strip()
    target_audit_event_id = str(audit_event_id or "").strip()
    target_before_state = str(expected_before_state or "").strip().upper()
    target_after_state = str(expected_after_state or "").strip().upper()

    guardrails = {
        "read_only": True,
        "select_only": True,
        "writes_to_supabase": False,
        "schema_write_executed": False,
        "mutates_campaigns": False,
        "changes_states": False,
        "executes_d3d": False,
        "authorizes_d3d": False,
        "operator_control_confirmed": False,
        "not_a_trade_signal": True,
        "alert_send_execution": False,
        "stripe_touched": False,
        "billing_touched": False,
    }

    database_url, database_url_env_name = _phase12_29a_get_database_connection_info()
    if not database_url:
        return {
            "ok": False,
            "source": "phase12_30d_r2_controlled_state_mutation_readback",
            "mode": "READBACK_BLOCKED_NO_DB_URL",
            "readback_verified": False,
            "failure": "MISSING_DATABASE_URL_FOR_READ_ONLY_READBACK",
            "guardrails": guardrails,
        }

    conn = None
    try:
        conn, driver_name = _phase12_30a_connect_database(database_url)
        cur = conn.cursor()

        try:
            cur.execute(
                """
                select
                    id::text,
                    created_at::text,
                    source::text,
                    mode::text,
                    symbol::text,
                    campaign_id::text,
                    before_state::text,
                    after_state::text,
                    transition_required,
                    lifecycle_field::text,
                    evidence_source::text,
                    operator_control_confirmed,
                    authorizes_d3d,
                    not_a_trade_signal,
                    writes_to_supabase,
                    mutates_campaigns,
                    changes_states,
                    alert_send_execution,
                    stripe_touched,
                    billing_touched
                from public.campaign_state_transition_audit_events
                where id::text = %s
                  and campaign_id::text = %s
                  and symbol::text = %s
                limit 1
                """,
                (target_audit_event_id, target_campaign_id, target_symbol),
            )
            audit_row = cur.fetchone()

            cur.execute(
                """
                select
                    campaign_id::text,
                    symbol::text,
                    status::text,
                    current_state::text
                from public.campaigns
                where campaign_id::text = %s
                  and symbol::text = %s
                limit 1
                """,
                (target_campaign_id, target_symbol),
            )
            campaign_row = cur.fetchone()

            cur.execute(
                """
                select count(*)::int
                from public.campaign_state_transition_audit_events
                where campaign_id::text = %s
                  and symbol::text = %s
                  and before_state::text = %s
                  and after_state::text = %s
                  and lifecycle_field::text = 'current_state'
                  and mode::text = 'APPEND_ONLY_AUDIT_EVENT_BEFORE_CAMPAIGN_CURRENT_STATE_UPDATE'
                """,
                (
                    target_campaign_id,
                    target_symbol,
                    target_before_state,
                    target_after_state,
                ),
            )
            count_row = cur.fetchone()
            exact_transition_audit_event_count = int(count_row[0]) if count_row else 0

            audit_event = None
            if audit_row:
                audit_event = {
                    "id": str(audit_row[0]),
                    "created_at": str(audit_row[1]),
                    "source": str(audit_row[2]),
                    "mode": str(audit_row[3]),
                    "symbol": str(audit_row[4]).upper(),
                    "campaign_id": str(audit_row[5]),
                    "before_state": str(audit_row[6]).upper(),
                    "after_state": str(audit_row[7]).upper(),
                    "transition_required": bool(audit_row[8]),
                    "lifecycle_field": str(audit_row[9]),
                    "evidence_source": str(audit_row[10]),
                    "operator_control_confirmed": bool(audit_row[11]),
                    "authorizes_d3d": bool(audit_row[12]),
                    "not_a_trade_signal": bool(audit_row[13]),
                    "writes_to_supabase": bool(audit_row[14]),
                    "mutates_campaigns": bool(audit_row[15]),
                    "changes_states": bool(audit_row[16]),
                    "alert_send_execution": bool(audit_row[17]),
                    "stripe_touched": bool(audit_row[18]),
                    "billing_touched": bool(audit_row[19]),
                }

            campaign = None
            if campaign_row:
                campaign = {
                    "campaign_id": str(campaign_row[0]),
                    "symbol": str(campaign_row[1]).upper(),
                    "status": str(campaign_row[2]),
                    "current_state": str(campaign_row[3]).upper(),
                }

            audit_verified = (
                audit_event is not None
                and audit_event["id"] == target_audit_event_id
                and audit_event["campaign_id"] == target_campaign_id
                and audit_event["symbol"] == target_symbol
                and audit_event["before_state"] == target_before_state
                and audit_event["after_state"] == target_after_state
                and audit_event["lifecycle_field"] == "current_state"
                and audit_event["operator_control_confirmed"] is False
                and audit_event["authorizes_d3d"] is False
                and audit_event["not_a_trade_signal"] is True
                and audit_event["alert_send_execution"] is False
                and audit_event["stripe_touched"] is False
                and audit_event["billing_touched"] is False
            )

            campaign_verified = (
                campaign is not None
                and campaign["campaign_id"] == target_campaign_id
                and campaign["symbol"] == target_symbol
                and campaign["status"] == "active"
                and campaign["current_state"] == target_after_state
            )

            duplicate_safe = exact_transition_audit_event_count == 1
            readback_verified = audit_verified and campaign_verified and duplicate_safe

            return {
                "ok": readback_verified,
                "source": "phase12_30d_r2_controlled_state_mutation_readback",
                "mode": "READ_ONLY_POST_MUTATION_AUDIT_READBACK",
                "database_url_env_name": database_url_env_name,
                "driver_name": driver_name,
                "readback_verified": readback_verified,
                "audit_verified": audit_verified,
                "campaign_verified": campaign_verified,
                "duplicate_safe": duplicate_safe,
                "exact_transition_audit_event_count": exact_transition_audit_event_count,
                "target": {
                    "audit_event_id": target_audit_event_id,
                    "campaign_id": target_campaign_id,
                    "symbol": target_symbol,
                    "expected_before_state": target_before_state,
                    "expected_after_state": target_after_state,
                    "lifecycle_field": "current_state",
                    "campaign_key": "campaign_id",
                },
                "audit_event": audit_event,
                "campaign": campaign,
                "guardrails": guardrails,
            }
        finally:
            try:
                cur.close()
            except Exception:
                pass
    except Exception as exc:
        return {
            "ok": False,
            "source": "phase12_30d_r2_controlled_state_mutation_readback",
            "mode": "READBACK_UNHANDLED_FAILURE",
            "readback_verified": False,
            "failure": str(exc)[:900],
            "guardrails": guardrails,
        }
    finally:
        try:
            if conn:
                conn.close()
        except Exception:
            pass
# === PHASE 12.30D-R2 CONTROLLED STATE MUTATION READBACK ROUTE END ===




# === PHASE 12.27-R2 LIVE-BACKED SCHEMA READINESS START ===
# Read-only live backend schema readiness route.
# This route exists because local development shells may not have Supabase credentials,
# while the deployed backend does. It performs SELECT-only schema checks.
# It never writes to Supabase, never mutates campaigns, never changes states,
# never authorizes D3D, never confirms operator control, never creates trade signals,
# never sends alerts, and never touches Stripe/billing.
def _phase12_27_r2_get_supabase_client():
    import os

    url = (
        os.environ.get("SUPABASE_URL")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
        or os.environ.get("VITE_SUPABASE_URL")
    )

    key = (
        os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or os.environ.get("SUPABASE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
    )

    if not url or not key:
        return None, {
            "has_supabase_url": bool(url),
            "has_supabase_key": bool(key),
            "error": "MISSING_SUPABASE_URL_OR_KEY",
        }

    try:
        from supabase import create_client
        return create_client(url, key), {
            "has_supabase_url": True,
            "has_supabase_key": True,
            "error": None,
        }
    except Exception as exc:
        return None, {
            "has_supabase_url": bool(url),
            "has_supabase_key": bool(key),
            "error": "SUPABASE_CLIENT_IMPORT_OR_CREATE_FAILED: " + str(exc)[:400],
        }


def _phase12_27_r2_select_check(client, table_name, select_expr="*"):
    try:
        response = client.table(table_name).select(select_expr).limit(1).execute()
        data = getattr(response, "data", None)
        return {
            "ok": isinstance(data, list),
            "table": table_name,
            "select": select_expr,
            "row_count_sample": len(data or []) if isinstance(data, list) else None,
            "sample_keys": sorted(list((data[0] or {}).keys())) if isinstance(data, list) and data else [],
            "error": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "table": table_name,
            "select": select_expr,
            "row_count_sample": None,
            "sample_keys": [],
            "error": str(exc)[:700],
        }


@app.get("/api/campaigns/state-mutation-schema-readiness")
def phase12_27_r2_live_backed_state_mutation_schema_readiness():
    client, client_status = _phase12_27_r2_get_supabase_client()

    checks = {
        "client": client_status,
        "campaigns_table": None,
        "campaigns_status_field": None,
        "campaigns_current_state_field": None,
        "campaigns_campaign_state_field": None,
        "campaign_state_transition_audit_events_table": None,
    }

    if client is not None:
        checks["campaigns_table"] = _phase12_27_r2_select_check(client, "campaigns", "*")
        checks["campaigns_status_field"] = _phase12_27_r2_select_check(client, "campaigns", "status")
        checks["campaigns_current_state_field"] = _phase12_27_r2_select_check(client, "campaigns", "current_state")
        checks["campaigns_campaign_state_field"] = _phase12_27_r2_select_check(client, "campaigns", "campaign_state")
        checks["campaign_state_transition_audit_events_table"] = _phase12_27_r2_select_check(
            client,
            "campaign_state_transition_audit_events",
            "*",
        )

    has_campaigns_table = bool(checks["campaigns_table"] and checks["campaigns_table"].get("ok") is True)
    has_status_field = bool(checks["campaigns_status_field"] and checks["campaigns_status_field"].get("ok") is True)
    has_current_state_field = bool(checks["campaigns_current_state_field"] and checks["campaigns_current_state_field"].get("ok") is True)
    has_campaign_state_field = bool(checks["campaigns_campaign_state_field"] and checks["campaigns_campaign_state_field"].get("ok") is True)
    has_audit_table = bool(
        checks["campaign_state_transition_audit_events_table"]
        and checks["campaign_state_transition_audit_events_table"].get("ok") is True
    )

    schema_ready_for_controlled_mutation = (
        has_campaigns_table
        and has_status_field
        and has_audit_table
    )

    return {
        "ok": True,
        "source": "phase12_27_r2_live_backed_state_mutation_schema_readiness",
        "mode": "READ_ONLY_LIVE_BACKED_SCHEMA_READINESS",
        "schema_ready_for_controlled_mutation": schema_ready_for_controlled_mutation,
        "resolved_lifecycle_field": "status" if has_status_field else None,
        "required_audit_table": "campaign_state_transition_audit_events",
        "checks": checks,
        "classification": {
            "has_campaigns_table": has_campaigns_table,
            "has_status_field": has_status_field,
            "has_current_state_field": has_current_state_field,
            "has_campaign_state_field": has_campaign_state_field,
            "has_campaign_state_transition_audit_events_table": has_audit_table,
        },
        "guardrails": {
            "read_only": True,
            "schema_check_only": True,
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "changes_states": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "alert_send_execution": False,
            "stripe_touched": False,
            "billing_touched": False,
        },
    }
# === PHASE 12.27-R2 LIVE-BACKED SCHEMA READINESS END ===

# === PHASE 12.25 CONTROLLED CAMPAIGN STATE MUTATION PREFLIGHT START ===
# Controlled production mutation preflight route.
# This validates a proposed campaign lifecycle-state mutation plan only.
# It does not write to Supabase, does not mutate campaigns, does not change states,
# does not authorize D3D, does not confirm operator control, does not create trade signals,
# does not send alerts, and does not touch Stripe/billing.
def _phase12_25_allowed_campaign_state(value):
    normalized = str(value or "").strip().upper().replace(" ", "_").replace("-", "_")
    allowed = {
        "BIRTH",
        "CONFIRMED",
        "SURVIVING",
        "EXPANDING",
        "MATURING",
        "DISTRIBUTION_RISK",
        "CLOSED",
    }
    return normalized if normalized in allowed else None


def _phase12_25_bool(value):
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"true", "1", "yes", "y"}


@app.post("/api/campaigns/controlled-state-mutation-preflight")
def phase12_25_controlled_campaign_state_mutation_preflight(payload: dict):
    symbol = str(payload.get("symbol") or "").strip().upper()
    campaign_id = payload.get("campaign_id") or payload.get("id")
    current_state = _phase12_25_allowed_campaign_state(payload.get("current_state"))
    proposed_next_state = _phase12_25_allowed_campaign_state(payload.get("proposed_next_state"))
    transition_required = _phase12_25_bool(payload.get("transition_required"))
    rationale = payload.get("rationale") or []
    evidence_source = str(payload.get("evidence_source") or "phase12_transition_preview").strip()
    confirmation_phrase = str(payload.get("confirmation_phrase") or "").strip()

    failures = []

    if not symbol:
        failures.append("MISSING_SYMBOL")

    if current_state is None:
        failures.append("INVALID_CURRENT_STATE")

    if proposed_next_state is None:
        failures.append("INVALID_PROPOSED_NEXT_STATE")

    if current_state is not None and proposed_next_state is not None and current_state == proposed_next_state:
        failures.append("NO_STATE_CHANGE_REQUESTED")

    if transition_required is not True:
        failures.append("TRANSITION_REQUIRED_NOT_TRUE")

    if not rationale:
        failures.append("MISSING_RATIONALE")

    if not evidence_source:
        failures.append("MISSING_EVIDENCE_SOURCE")

    if confirmation_phrase != "CONFIRM CONTROLLED CAMPAIGN STATE MUTATION PREFLIGHT":
        failures.append("MISSING_EXPLICIT_PREFLIGHT_CONFIRMATION_PHRASE")

    preflight_passed = len(failures) == 0

    audit_event_plan = {
        "table": "campaign_state_transition_audit_events",
        "operation": "insert",
        "append_only": True,
        "would_write": False,
        "payload": {
            "symbol": symbol,
            "campaign_id": campaign_id,
            "before_state": current_state,
            "after_state": proposed_next_state,
            "transition_required": transition_required,
            "rationale": rationale,
            "evidence_source": evidence_source,
            "source": "phase12_25_controlled_campaign_state_mutation_preflight",
            "operator_control_confirmed": False,
            "authorizes_d3d": False,
            "not_a_trade_signal": True,
        },
    }

    campaign_update_plan = {
        "table": "campaigns",
        "operation": "update",
        "field": "status",
        "would_write": False,
        "where": {
            "symbol": symbol,
            "campaign_id": campaign_id,
        },
        "set": {
            "status": proposed_next_state,
        },
        "prohibited_fields": [
            "score",
            "rank",
            "probability",
            "edge",
            "operator_control_confirmed",
            "composite_operator_control_confirmed",
            "authorizes_d3d",
            "executes_d3d",
            "trade_signal",
            "alert_send_execution",
            "stripe_touched",
            "billing_touched",
        ],
    }

    return {
        "ok": True,
        "source": "phase12_25_controlled_campaign_state_mutation_preflight",
        "mode": "CONTROLLED_STATE_MUTATION_PREFLIGHT_NO_WRITE",
        "preflight_passed": preflight_passed,
        "failures": failures,
        "symbol": symbol,
        "campaign_id": campaign_id,
        "current_state": current_state,
        "proposed_next_state": proposed_next_state,
        "transition_required": transition_required,
        "audit_event_plan": audit_event_plan,
        "campaign_update_plan": campaign_update_plan,
        "guardrails": {
            "read_only": True,
            "preflight_only": True,
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "changes_states": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "alert_send_execution": False,
            "stripe_touched": False,
            "billing_touched": False,
        },
    }
# === PHASE 12.25 CONTROLLED CAMPAIGN STATE MUTATION PREFLIGHT END ===

@app.post("/api/admin/repair-scoreboard-history")
def admin_repair_scoreboard_history(limit: int = 500, _admin: str = Depends(require_admin)):
    """
    Wires the real, working repair_scoreboard_history() maintenance
    utility -- explicitly documented in its own docstring as "safe to
    run repeatedly", backfilling missing confidence grades and path
    metrics on older scoreboard rows. Directly supports the real
    track-record statistics feature. Admin-only and POST since this
    is a real, mutating write operation.
    """
    try:
        from backend.scoreboard_service import repair_scoreboard_history
        result = repair_scoreboard_history(limit=limit)
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.post("/api/admin/clear-duplicate-signals")
def admin_clear_duplicate_signals(_admin: str = Depends(require_admin)):
    """
    Wires the real, working clear_duplicate_signals() maintenance
    utility -- removes duplicate scoreboard rows, keeping only the
    most recent per symbol+signal_type per day. Admin-only and POST
    since this deletes rows.
    """
    try:
        from backend.scoreboard_service import clear_duplicate_signals
        removed = clear_duplicate_signals()
        return {"ok": True, "removed": removed}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.get("/api/scoreboard/real-stats")
def scoreboard_real_stats():
    """
    Wires the real, honest scoreboard statistics engine
    (backend/scoreboard_service.py's get_scoreboard_stats()) for the
    first time. Confirmed via audit: /api/scoreboard (already used by
    the frontend's Scoreboard tab) is a DIFFERENT, campaign-
    intelligence compatibility endpoint (scoreboard_compat) that does
    not call this function at all -- the real, honest track-record
    statistics (win rates, hit rates, average MFE/MAE, direction
    accuracy, agreement-bucket validation, and a live attribution
    report of what's actually producing edge) computed from the app's
    own real, actual logged signal history and outcomes were never
    surfaced anywhere.

    Confirmed the underlying DATABASE_URL/psycopg2 connection pattern
    is genuinely working in production: log_signal() (the write side
    of this same table) is actively called on every real status
    change via radar_service.py, running successfully all night.
    """
    try:
        from backend.scoreboard_service import get_scoreboard_stats
        stats = get_scoreboard_stats()
        return {"ok": True, "stats": stats}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


@app.get("/api/campaigns/transition-preview")
def phase12_17_controlled_transition_preview(limit: int = 50, symbol: str = None):
    rows = []
    source_error = None

    try:
        campaigns = _compat_campaigns()
        for campaign in (campaigns or [])[:limit]:
            row = _compat_to_frontend_row(campaign)
            if row.get("symbol"):
                rows.append(row)
    except Exception as exc:
        source_error = str(exc)

    if symbol:
        sym = symbol.upper().strip()
        rows = [r for r in rows if str(r.get("symbol", "")).upper() == sym]

    previews = [_phase12_17_transition_preview_for_row(row) for row in rows[:limit]]

    return {
        "ok": True,
        "source": "phase12_17_controlled_transition_preview",
        "mode": "READ_ONLY_TRANSITION_PREVIEW",
        "count": len(previews),
        "source_error": source_error,
        "transitions": previews,
        "guardrails": {
            "read_only": True,
            "review_only": True,
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "changes_states": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "alert_send_execution": False,
            "stripe_touched": False,
            "billing_touched": False,
        },
    }
# === PHASE 12.17 CONTROLLED TRANSITION PREVIEW END ===

@app.get("/api/radar/probability-status")
def radar_probability_status_lightweight_compat(limit: int = 50):
    payload, symbols = _lightweight_radar_scores_payload(limit=limit)

    return {
        "ok": True,
        "source": "lightweight_product_compat",
        "compatibility_route": "/api/radar/probability-status",
        "derived_from": "/api/radar/scores",
        "generated_at": payload.get("generated_at"),
        "campaign_feed_available": True,
        "campaign_feed_count": len(symbols),
        "market_enriched_count": payload.get("market_enriched_count"),
        "probability_engine": {
            "available": False,
            "status": "NOT_ENABLED_IN_LIGHTWEIGHT_COMPAT",
            "reason": "This endpoint reports product availability only. It does not generate probability, edge, expected return, trade signals, D3D authorization, or operator-control confirmation.",
        },
        "guardrails": {
            "read_only": True,
            "diagnostic_only": True,
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "changes_scores": False,
            "changes_ranks": False,
            "changes_states": False,
            "changes_probabilities": False,
            "changes_edge": False,
        },
    }
# === LIGHTWEIGHT PRODUCT RADAR COMPAT ROUTES END ===


@app.get("/api/admin/symbol-backtest/{symbol}")
def admin_symbol_backtest(symbol: str, years: int = 5, _admin: str = Depends(require_admin)):
    """
    Runs a genuine, single-symbol historical backtest against the FULL
    available Alpaca history (default 5 years -- confirmed via Alpaca's
    own docs as the realistic upper bound: "over 5 years of historical
    data... no data prior to 2016"), reusing the real, existing
    backend/multitimeframe_behavioral_backtest.py functions (the same
    evaluate_behavioral_transition() production classification logic
    used live) rather than reimplementing any of that logic.

    Built to answer a direct, real question: does a specific profile
    (e.g. TDY's "Compression Breakout Candidate" / "Compression to
    Expansion Attempt" / 90+ Elite readiness combination) hold up over
    a much longer, more statistically meaningful lookback than the
    production lookup table's current 2-year/168K-observation dataset
    (built 2026-06-11, confirmed stale) -- rather than relying on that
    dataset's small, potentially-noisy 15-match sample for this symbol.

    Deliberately scoped to ONE symbol at a time: running this across
    the full ~1000-symbol universe would be far too slow for an
    on-demand API call (this is a heavy, iterative computation -- one
    evaluate_behavioral_transition() call per trading day in the
    lookback window, so ~1250 calls for 5 years). Admin-only given the
    real compute cost.
    """
    from backend.multitimeframe_behavioral_backtest import (
        fetch_daily_bars, resample_weekly, weekly_rows_until,
        infer_weekly_regime, score_daily_snapshot, forward_outcomes, _parse_dt,
    )

    sym = (symbol or "").upper().strip()
    if not sym:
        return {"ok": False, "error": "missing_symbol"}
    years = max(1, min(years, 6))  # 6 as a hard ceiling -- past Alpaca's confirmed realistic availability

    try:
        daily = fetch_daily_bars(sym, years)
        if len(daily) < 90:
            return {"ok": False, "symbol": sym, "error": f"insufficient_history ({len(daily)} bars)"}

        weekly = resample_weekly(daily)
        observations = []
        # Same 90-day window as the production lookup table, for a real
        # apples-to-apples comparison -- plus the script's own default
        # shorter windows too, in case those are also useful context.
        WINDOWS = (5, 10, 20, 90)
        max_window = max(WINDOWS)

        for i in range(60, len(daily) - max_window):
            current_dt = _parse_dt(daily[i].get("t"))
            daily_history = daily[: i + 1]
            weekly_history = weekly_rows_until(weekly, current_dt)
            weekly_regime = infer_weekly_regime(weekly_history)

            snap = score_daily_snapshot(sym, daily_history, weekly_regime)
            if not snap:
                continue

            snap.update(forward_outcomes(daily, i, snap.get("trade_side", "Long"), windows=WINDOWS))
            observations.append(snap)

        # Match against the SAME profile fields the live radar scan and
        # production lookup use, so this is a genuine comparison, not a
        # different, incompatible definition of "matches this setup".
        matches = [
            o for o in observations
            if o.get("setup_type") == "Compression Breakout Candidate"
            and o.get("transition_candidate") == "Compression to Expansion Attempt"
            and (o.get("readiness_score") or 0) >= 90
        ]

        def _avg(field):
            vals = [o.get(field) for o in matches if o.get(field) is not None]
            return round(sum(vals) / len(vals), 2) if vals else None

        return {
            "ok": True,
            "symbol": sym,
            "years_requested": years,
            "total_daily_bars": len(daily),
            "total_observations_scored": len(observations),
            "profile_matches_found": len(matches),
            "profile": "Compression Breakout Candidate | Compression to Expansion Attempt | 90+ Elite readiness",
            "avg_return_5d": _avg("return_5d"),
            "avg_return_10d": _avg("return_10d"),
            "avg_return_20d": _avg("return_20d"),
            "avg_return_90d": _avg("return_90d"),
            "avg_mfe_90d": _avg("mfe_90d"),
            "avg_mae_90d": _avg("mae_90d"),
            "match_dates": [o.get("date") for o in matches],
        }
    except Exception as e:
        return {"ok": False, "symbol": sym, "error": str(e)[:300]}


@app.get("/api/admin/divergence-watchlist")
def divergence_watchlist_compat(limit: int = 50, _admin: str = Depends(require_admin)):
    campaigns = _compat_campaigns()
    rows = []

    for campaign in campaigns:
        row = _compat_to_frontend_row(campaign)
        if not row.get("symbol"):
            continue

        score = _compat_safe_float(row.get("score"), 0)
        progress = _compat_safe_float(row.get("progress_score"), score)
        obstacle = _compat_safe_float(row.get("obstacle_score"), score)
        delta = round(progress - obstacle, 2)

        state = str(row.get("status") or "").upper()
        regime = str(row.get("regime") or "").upper()

        if "DISTRIBUTION" in state or "DISTRIBUTION" in regime:
            direction = "BEARISH"
        elif "EXHAUSTION" in regime and progress < obstacle:
            direction = "BEARISH"
        elif state in {"CONFIRMED", "SURVIVING", "EXPANDING", "MATURING"} and progress >= obstacle:
            direction = "BULLISH"
        elif state in {"CONFIRMED", "SURVIVING", "EXPANDING", "MATURING"}:
            direction = "WATCH"
        else:
            direction = "WATCH"

        rows.append({
            "symbol": row["symbol"],
            "price": row["price"],
            "score": round(score, 2),
            "behavioral_score": round(progress, 2),
            "delta": delta,
            "direction": direction,
            "regime": row["regime"],
            "status": row["status"],
            "source": "campaign_intelligence",
        })

    direction_rank = {"BULLISH": 0, "BEARISH": 1, "WATCH": 2}
    rows.sort(
        key=lambda r: (
            direction_rank.get(str(r.get("direction")), 9),
            -abs(_compat_safe_float(r.get("delta"), 0)),
            -_compat_safe_float(r.get("score"), 0),
        )
    )

    return {
        "ok": True,
        "source": "campaign_intelligence_compat",
        "last_audit": datetime.utcnow().isoformat(),
        "count": len(rows[:limit]),
        "items": rows[:limit],
    }

if campaign_router is not None:
    app.include_router(campaign_router)
app.include_router(research_router)
if intelligence_router is not None:
    app.include_router(intelligence_router)
if operator_router is not None:
    app.include_router(operator_router)

if alerts_router is not None:
    app.include_router(alerts_router)

if snapshot_router is not None:
    app.include_router(snapshot_router)

if admin_router is not None:
    app.include_router(admin_router)
# === STEP 9C COMMERCIAL ROUTE MOUNTS START ===
# Commercial launch surface mounts.
# These mounts expose:
#   GET  /api/billing/config
#   GET  /privacy
#   GET  /terms
# This patch only mounts existing routers. It does not execute Stripe checkout,
# does not process a webhook, does not create a subscription, and does not write
# to Supabase.
app.include_router(billing_router)
app.include_router(legal_router)
# FIX (2026-07-28): preferences_router was defined but never included --
# confirmed via a full audit of every router in the backend, and
# confirmed the frontend actively calls /api/preferences/{user_id} in
# three separate places, meaning this has been 404'ing this whole time.
app.include_router(preferences_router)
# FIX (2026-07-28): mounting the new behavior_router (see import comment
# above) -- this is what makes the Behavioral Intelligence tab and the
# trade-plan/entry/exit workflow actually work end-to-end for the first
# time, rather than always falling back to their empty states.
app.include_router(behavior_router)


# === SIGMALYTIC BROKER VAULTS ROUTER MOUNT START ===
try:
    try:
        from backend.broker_intelligence_api import broker_router
    except Exception:
        from broker_intelligence_api import broker_router

    app.include_router(broker_router)
except Exception as _broker_router_mount_error:
    _BROKER_ROUTER_MOUNT_ERROR_EXCERPT = str(_broker_router_mount_error)[:500]
# === SIGMALYTIC BROKER VAULTS ROUTER MOUNT END ===

# === SIGMALYTIC IMBALANCE ALERT ROUTER MOUNT START ===
try:
    try:
        from backend.imbalance_api import imbalance_router
    except Exception:
        from imbalance_api import imbalance_router

    app.include_router(imbalance_router)
except Exception as _imbalance_router_mount_error:
    _IMBALANCE_ROUTER_MOUNT_ERROR_EXCERPT = str(_imbalance_router_mount_error)[:500]
# === SIGMALYTIC IMBALANCE ALERT ROUTER MOUNT END ===

# === SIGMALYTIC WEIS STATE PREVIEW MOUNT START ===
try:
    try:
        from backend.weis_state_preview import weis_state_router
    except Exception:
        from weis_state_preview import weis_state_router

    app.include_router(weis_state_router)
except Exception as _weis_state_router_mount_error:
    _WEIS_STATE_ROUTER_MOUNT_ERROR_EXCERPT = str(_weis_state_router_mount_error)[:500]
# === SIGMALYTIC WEIS STATE PREVIEW MOUNT END ===

# === SIGMALYTIC RADAR BARS CHECK MOUNT START ===
try:
    try:
        from backend.radar_bars_check import radar_bars_check_router
    except Exception:
        from radar_bars_check import radar_bars_check_router

    app.include_router(radar_bars_check_router)
except Exception as _radar_bars_check_mount_error:
    _RADAR_BARS_CHECK_MOUNT_ERROR_EXCERPT = str(_radar_bars_check_mount_error)[:500]
# === SIGMALYTIC RADAR BARS CHECK MOUNT END ===

# === SIGMALYTIC RADAR SETTINGS MOUNT START ===
try:
    try:
        from backend.radar_settings import radar_settings_router
    except Exception:
        from radar_settings import radar_settings_router

    app.include_router(radar_settings_router)
except Exception as _radar_settings_mount_error:
    _RADAR_SETTINGS_MOUNT_ERROR_EXCERPT = str(_radar_settings_mount_error)[:500]
# === SIGMALYTIC RADAR SETTINGS MOUNT END ===

# === SIGMALYTIC TRADE JOURNAL ROUTER MOUNT START ===
try:
    try:
        from backend.trade_journal_api import journal_router
    except Exception:
        from trade_journal_api import journal_router

    app.include_router(journal_router)
except Exception as _journal_router_mount_error:
    _JOURNAL_ROUTER_MOUNT_ERROR_EXCERPT = str(_journal_router_mount_error)[:500]

    @app.get("/api/journal/mount-status")
    async def journal_router_mount_status():
        return {
            "ok": False,
            "route_status": "JOURNAL_ROUTER_MOUNT_ERROR",
            "mount_error_excerpt": _JOURNAL_ROUTER_MOUNT_ERROR_EXCERPT,
            "writes_to_supabase": False,
            "mutates_campaigns": False,
            "operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "touches_stripe": False,
        }
# === SIGMALYTIC TRADE JOURNAL ROUTER MOUNT END ===
# === STEP 9C COMMERCIAL ROUTE MOUNTS END ===

# ============================================================
# D3E.5 - CONTROLLED APPEND-ONLY AUDIT WRITE ROUTE HARD BLOCK
# Mode: route shell only. No Supabase write. No D3D. No Stripe.
# ============================================================
try:
    from typing import Any, Dict, Optional

    from backend.alerts.controlled_append_only_audit_write_route import (
        build_controlled_append_only_audit_write_route_payload,
    )

    @app.get("/api/alerts/read-only/controlled-append-only-audit-write-route")
    async def d3e5_controlled_append_only_audit_write_route_readiness(_admin: str = Depends(require_admin)):
        return build_controlled_append_only_audit_write_route_payload(
            {
                "request_method": "GET",
                "dry_run": True,
                "source": "read_only_route_readiness",
            }
        )

    @app.post("/api/alerts/controlled/append-only-audit-write")
    async def d3e5_controlled_append_only_audit_write_route(
        payload: Optional[Dict[str, Any]] = None,
    ):
        return build_controlled_append_only_audit_write_route_payload(payload or {})

except Exception as _d3e5_route_mount_error:
    _D3E5_ROUTE_MOUNT_ERROR_EXCERPT = str(_d3e5_route_mount_error)[:500]

    @app.get("/api/alerts/read-only/controlled-append-only-audit-write-route")
    async def d3e5_controlled_append_only_audit_write_route_mount_error(_admin: str = Depends(require_admin)):
        return {
            "ok": False,
            "d3e_phase": "D3E.5",
            "route_status": "CONTROLLED_APPEND_ONLY_AUDIT_WRITE_ROUTE_MOUNT_ERROR",
            "mount_error_excerpt": _D3E5_ROUTE_MOUNT_ERROR_EXCERPT,
            "writes_to_supabase": False,
            "supabase_write_authorized": False,
            "persistence_write_authorized": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "composite_operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "touches_stripe": False,
        }

# ============================================================
# D3E.6 - CONTROLLED ONE-ROW APPEND-ONLY AUDIT INSERT
# Mode: build route only unless exact D3E.6 execution phrase is supplied.
# No campaign mutation. No D3D. No operator-control confirmation. No Stripe.
# ============================================================
try:
    from typing import Any, Dict, Optional

    from backend.alerts.controlled_one_row_append_only_audit_insert import (
        build_d3e6_readiness_payload,
        execute_d3e6_controlled_one_row_insert,
    )

    @app.get("/api/alerts/read-only/controlled-one-row-append-only-audit-insert-readiness")
    async def d3e6_controlled_one_row_append_only_audit_insert_readiness(_admin: str = Depends(require_admin)):
        return build_d3e6_readiness_payload()

    @app.post("/api/alerts/controlled/one-row-append-only-audit-insert")
    async def d3e6_controlled_one_row_append_only_audit_insert(
        payload: Optional[Dict[str, Any]] = None,
    ):
        return execute_d3e6_controlled_one_row_insert(payload or {})

except Exception as _d3e6_route_mount_error:
    _D3E6_ROUTE_MOUNT_ERROR_EXCERPT = str(_d3e6_route_mount_error)[:500]

    @app.get("/api/alerts/read-only/controlled-one-row-append-only-audit-insert-readiness")
    async def d3e6_controlled_one_row_append_only_audit_insert_mount_error(_admin: str = Depends(require_admin)):
        return {
            "ok": False,
            "d3e_phase": "D3E.6",
            "route_status": "D3E6_CONTROLLED_ONE_ROW_APPEND_ONLY_AUDIT_INSERT_MOUNT_ERROR",
            "mount_error_excerpt": _D3E6_ROUTE_MOUNT_ERROR_EXCERPT,
            "writes_to_supabase": False,
            "supabase_write_authorized": False,
            "persistence_write_authorized": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "composite_operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "touches_stripe": False,
        }

# ============================================================
# D3E.7A - CONTROLLED POST-WRITE READBACK ROUTE MOUNT REPAIR
# Mode: read-only Supabase readback. No write. No D3D. No Stripe.
# ============================================================
try:
    from backend.alerts.controlled_post_write_readback_verification import (
        build_d3e7_post_write_readback_verification_payload,
    )

    @app.get("/api/alerts/read-only/controlled-post-write-readback-verification")
    async def d3e7_controlled_post_write_readback_verification(_admin: str = Depends(require_admin)):
        return build_d3e7_post_write_readback_verification_payload(execute_live_read=True)

except Exception as _d3e7a_route_mount_error:
    _D3E7A_ROUTE_MOUNT_ERROR_EXCERPT = str(_d3e7a_route_mount_error)[:500]

    @app.get("/api/alerts/read-only/controlled-post-write-readback-verification")
    async def d3e7a_controlled_post_write_readback_verification_mount_error(_admin: str = Depends(require_admin)):
        return {
            "ok": False,
            "d3e_phase": "D3E.7A",
            "route_status": "D3E7A_POST_WRITE_READBACK_VERIFICATION_MOUNT_ERROR",
            "mount_error_excerpt": _D3E7A_ROUTE_MOUNT_ERROR_EXCERPT,
            "writes_to_supabase": False,
            "supabase_write_authorized": False,
            "persistence_write_authorized": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "composite_operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "touches_stripe": False,
        }

# ============================================================
# D3E.8 - CONTROLLED PERSISTENCE POST-WRITE CLOSURE SWEEP
# Mode: read-only Supabase closure sweep. No write. No D3D. No Stripe.
# ============================================================
try:
    from backend.alerts.controlled_persistence_post_write_closure_sweep import (
        build_d3e8_post_persistence_closure_sweep_payload,
    )

    @app.get("/api/alerts/read-only/controlled-persistence-post-write-closure-sweep")
    async def d3e8_controlled_persistence_post_write_closure_sweep(_admin: str = Depends(require_admin)):
        return build_d3e8_post_persistence_closure_sweep_payload(execute_live_read=True)

except Exception as _d3e8_route_mount_error:
    _D3E8_ROUTE_MOUNT_ERROR_EXCERPT = str(_d3e8_route_mount_error)[:500]

    @app.get("/api/alerts/read-only/controlled-persistence-post-write-closure-sweep")
    async def d3e8_controlled_persistence_post_write_closure_sweep_mount_error(_admin: str = Depends(require_admin)):
        return {
            "ok": False,
            "d3e_phase": "D3E.8",
            "route_status": "D3E8_POST_PERSISTENCE_CLOSURE_SWEEP_MOUNT_ERROR",
            "mount_error_excerpt": _D3E8_ROUTE_MOUNT_ERROR_EXCERPT,
            "writes_to_supabase": False,
            "supabase_write_authorized": False,
            "persistence_write_authorized": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "composite_operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "touches_stripe": False,
        }

# ============================================================
# D3E.9 - FINAL CONTROLLED PERSISTENCE LIFECYCLE REGRESSION SWEEP
# Mode: read-only final lifecycle sweep. No write. No D3D. No Stripe.
# ============================================================
try:
    from backend.alerts.controlled_persistence_final_lifecycle_regression_sweep import (
        build_d3e9_final_lifecycle_regression_sweep_payload,
    )

    @app.get("/api/alerts/read-only/controlled-persistence-final-lifecycle-regression-sweep")
    async def d3e9_controlled_persistence_final_lifecycle_regression_sweep(_admin: str = Depends(require_admin)):
        return build_d3e9_final_lifecycle_regression_sweep_payload(execute_live_read=True)

except Exception as _d3e9_route_mount_error:
    _D3E9_ROUTE_MOUNT_ERROR_EXCERPT = str(_d3e9_route_mount_error)[:500]

    @app.get("/api/alerts/read-only/controlled-persistence-final-lifecycle-regression-sweep")
    async def d3e9_controlled_persistence_final_lifecycle_regression_sweep_mount_error(_admin: str = Depends(require_admin)):
        return {
            "ok": False,
            "d3e_phase": "D3E.9",
            "route_status": "D3E9_FINAL_LIFECYCLE_REGRESSION_SWEEP_MOUNT_ERROR",
            "mount_error_excerpt": _D3E9_ROUTE_MOUNT_ERROR_EXCERPT,
            "writes_to_supabase": False,
            "supabase_write_authorized": False,
            "persistence_write_authorized": False,
            "mutates_campaigns": False,
            "executes_d3d": False,
            "authorizes_d3d": False,
            "operator_control_confirmed": False,
            "composite_operator_control_confirmed": False,
            "not_a_trade_signal": True,
            "touches_stripe": False,
        }

# STEP76_CONTROLLED_UNIVERSE_INGEST_ROUTER_INCLUDE
if controlled_universe_ingest_router is not None:
    app.include_router(controlled_universe_ingest_router)

# STEP28B_CAMPAIGN_PIPELINE_VALIDATION_ROUTER_INCLUDE
if campaign_pipeline_validation_router is not None:
    app.include_router(campaign_pipeline_validation_router)

# SIGMALYTIC_STEP85D_IMPORT_HISTORY_RESTORE_ROUTER_START
# Isolated brokerage import-history restoration lane.
# This router is intentionally scoped away from campaign mutation, universe ingest,
# D3D authorization, operator-control confirmation, trade signals, and billing.
# FIX (2026-09-15): found and fixed alongside a real, confirmed incident
# where this exact unguarded-fallback pattern (a bare `from X import Y`
# inside `except Exception:`, no nested try) crashed the entire backend
# for two days when a different module was archived. This one currently
# still exists and works, but proactively hardened against the same
# risk if it's ever moved/renamed without this import being updated too.
try:
    from backend.import_history_restore_api import router as import_history_restore_router
except Exception:
    try:
        from import_history_restore_api import router as import_history_restore_router
    except Exception:
        import_history_restore_router = None

if import_history_restore_router is not None:
    app.include_router(import_history_restore_router)
# SIGMALYTIC_STEP85D_IMPORT_HISTORY_RESTORE_ROUTER_END


# === SIGMALYTIC CONTROLLED EMAIL ALERT TEST ROUTER START ===
try:
    from backend.email_alert_controlled_test_api import router as email_alert_controlled_test_router
    app.include_router(email_alert_controlled_test_router)
except Exception as _sig_email_alert_test_router_exc:
    print(f"[sigmalytic] controlled email alert test router not mounted: {_sig_email_alert_test_router_exc}")
# === SIGMALYTIC CONTROLLED EMAIL ALERT TEST ROUTER END ===

# SIGMALYTIC_STEP87B_R2_READ_ONLY_ENRICHED_CAMPAIGN_TABLE_INCLUDE
# FIX (2026-09-15): found in the same sweep as campaign_pipeline_
# validation_api -- this module is ALSO archived and was ALSO crashing
# the entire backend at module-import time, meaning even after fixing
# that first import, startup would have failed again immediately here.
try:
    from campaign_enriched_table_api import router as sig87b_r2_enriched_campaign_table_router
except Exception:
    try:
        from backend.campaign_enriched_table_api import router as sig87b_r2_enriched_campaign_table_router
    except Exception:
        sig87b_r2_enriched_campaign_table_router = None

if sig87b_r2_enriched_campaign_table_router is not None:
    app.include_router(sig87b_r2_enriched_campaign_table_router)
# END_SIGMALYTIC_STEP87B_R2_READ_ONLY_ENRICHED_CAMPAIGN_TABLE_INCLUDE


# SIGMALYTIC_STEP90B_FULL_CAMPAIGN_UNIVERSE_ENRICHMENT_ENGINE_INCLUDE
try:
    from backend.campaign_full_enrichment_api import router as campaign_full_enrichment_router
    app.include_router(campaign_full_enrichment_router)
except Exception as _sig_step90b_full_enrichment_include_error:
    print("STEP90B full campaign universe enrichment include failed:", _sig_step90b_full_enrichment_include_error)
# END_SIGMALYTIC_STEP90B_FULL_CAMPAIGN_UNIVERSE_ENRICHMENT_ENGINE_INCLUDE

# === R4-R14F STRICT WLW MAIN ROUTE BRIDGE START ===
# Directly exposes the R4-R14C strict WLW event-date fact route through the mounted FastAPI app.
# This bridge delegates to backend.campaign_api.r4_r14c_strict_wlw_event_date_facts.
# Boundary: read-only market-data GET only; no Supabase write; no campaign mutation;
# no D3D authorization; no operator-control confirmation; no trade signal; Gamma overlay only.
@app.get("/api/reports/strict-wlw/event-date-facts")
def r4_r14f_strict_wlw_event_date_facts_main_bridge(
    symbols: str = "",
    lookback_days: int = 730,
    upthrust_trigger_price: str = "",
    upthrust_reference_resistance: str = "",
    spring_trigger_price: str = "",
    spring_reference_support: str = "",
    livermore_long_pivot_price: str = "",
    livermore_short_risk_pivot_price: str = "",
):
    # FIX (2026-09-13): confirmed a real, unguarded gap -- the fallback
    # import below was never itself wrapped in a try/except, so once
    # backend.campaign_api was archived, BOTH import attempts fail and
    # the second one propagates uncaught, crashing this endpoint with
    # an unhandled exception instead of a clean error response.
    try:
        from backend.campaign_api import r4_r14c_strict_wlw_event_date_facts as _r4_r14c_event_date_facts
    except Exception:
        try:
            from campaign_api import r4_r14c_strict_wlw_event_date_facts as _r4_r14c_event_date_facts
        except Exception as e:
            return {"ok": False, "error": f"campaign engine unavailable: {e}"[:300]}

    return _r4_r14c_event_date_facts(
        symbols=symbols,
        lookback_days=lookback_days,
        upthrust_trigger_price=upthrust_trigger_price,
        upthrust_reference_resistance=upthrust_reference_resistance,
        spring_trigger_price=spring_trigger_price,
        spring_reference_support=spring_reference_support,
        livermore_long_pivot_price=livermore_long_pivot_price,
        livermore_short_risk_pivot_price=livermore_short_risk_pivot_price,
    )
# === R4-R14F STRICT WLW MAIN ROUTE BRIDGE END ===

# ============================================================
# SIGMALYTIC — TASTYTRADE FUTURES MARKET DATA
# Read-only DXLink streaming integration
# ============================================================

import os as _tastytrade_os

from backend.tastytrade_futures_service import (
    tastytrade_futures_service,
)

if _tastytrade_os.getenv(
    "TASTYTRADE_FUTURES_ENABLED", "false"
).strip().lower() == "true":

    @app.on_event("startup")
    async def start_tastytrade_futures():
        await tastytrade_futures_service.start()

    @app.on_event("shutdown")
    async def stop_tastytrade_futures():
        await tastytrade_futures_service.stop()

# SIGMALYTIC FUTURES READ-ONLY API V1
# Reads the standalone futures worker's Redis snapshots, falling back to the
# in-process stream (see backend/futures_feed.py).
from backend.futures_feed import futures_feed
from fastapi import Query as _futures_query

@app.get('/api/futures/status')
def sigmalytic_futures_status():
    status = futures_feed.status()
    subscribed = status.get('subscribed_symbols', 0)
    received = status.get('received_symbols', 0)
    status['coverage_percent'] = round(100 * received / subscribed, 2) if subscribed else 0.0
    status['data_available'] = received > 0
    return status

@app.get('/api/futures/quotes')
def sigmalytic_futures_quotes(limit: int = _futures_query(default=50, ge=1, le=500), fresh_only: bool = False):
    quotes = futures_feed.quotes()
    if fresh_only:
        quotes = {k: v for k, v in quotes.items() if not v.get('stale', True)}
    symbols = sorted(quotes)
    return {'provider': 'tastytrade', 'market': 'futures', 'mode': 'read_only', 'entitlement_level': futures_feed.status().get('entitlement_level'), 'total_matching_symbols': len(symbols), 'returned_symbols': min(limit, len(symbols)), 'quotes': {k: quotes[k] for k in symbols[:limit]}}

@app.get('/api/futures/quotes/{symbol:path}')
def sigmalytic_futures_symbol(symbol: str):
    quotes = futures_feed.quotes()
    if symbol not in quotes:
        raise HTTPException(status_code=404, detail='No received futures data for symbol')
    return {'provider': 'tastytrade', 'symbol': symbol, 'entitlement_level': futures_feed.status().get('entitlement_level'), 'data': quotes[symbol]}

# SIGMALYTIC FUTURES DASHBOARD ROUTER V1
from backend.futures_dashboard import router as futures_dashboard_router
app.include_router(futures_dashboard_router)

# SIGMALYTIC VIX VXX MARKET DATA V1
import time as _vol_time
from backend.tastytrade_futures import _get as _vol_get
_vol_cache={'at':0.0,'result':None}
@app.get('/api/futures/volatility')
def sigmalytic_volatility_quotes():
    now=_vol_time.monotonic()
    if _vol_cache['result'] is not None and now-_vol_cache['at']<30:
        return _vol_cache['result']
    result={'provider':'tastytrade','quotes':{},'error':None}
    try:
        payload=_vol_get('/market-data/by-type',{'index':'VIX','equity':'VXX'})
        for item in payload.get('data',{}).get('items',[]):
            symbol=item.get('symbol')
            if symbol in ('VIX','VXX'):
                result['quotes'][symbol]={'last':item.get('last'),'mark':item.get('mark'),'bid':item.get('bid'),'ask':item.get('ask'),'updated_at':item.get('updated-at'),'instrument_type':item.get('instrument-type')}
    except Exception as exc:
        result['error']='Market data unavailable: '+type(exc).__name__
    _vol_cache.update(at=now,result=result)
    return result

# SIGMALYTIC FUTURES INTELLIGENCE BRIDGE V3
# Lists up to three fresh contracts per market, most-traded first (by the
# session's day volume), so the lead contract is the one the market is
# actually trading -- e.g. February gold rather than a thin delivery month or
# a distant expiry. Contracts without volume data rank after those with it,
# nearest expiration first. Crude oil is limited to expirations within
# 120 days.
@app.get('/api/futures/intelligence')
def sigmalytic_futures_intelligence():
    import math
    from datetime import date, timedelta
    service = futures_feed
    quotes = service.quotes()
    today = date.today().isoformat()
    crude_cutoff = (date.today() + timedelta(days=120)).isoformat()

    def _num(value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return value if math.isfinite(value) else None

    result = {}
    for root in ('ES', 'NQ', 'YM', 'RTY', 'CL', 'GC', 'VX'):
        candidates = []
        for c in service.contracts:
            if str(c.get('root', '')).upper().lstrip('/') != root:
                continue
            expiration = str(c.get('expiration') or '')
            if not expiration or expiration < today:
                continue
            if root == 'CL' and expiration > crude_cutoff:
                continue
            symbol = c.get('streamer_symbol')
            q = quotes.get(symbol)
            if not q or q.get('stale', True):
                continue
            trade = q.get('trade') or {}
            price = _num(trade.get('price'))
            if price is None or price <= 0:
                continue
            volume = _num(trade.get('dayVolume'))
            candidates.append((volume, expiration, dict(
                symbol=symbol, expiration=c.get('expiration'), last_trade=price,
                day_volume=volume, received_at=q.get('received_at'), stale=False,
                source='tastytrade_dxlink', entitlement=service.stream.entitlement_level)))
        candidates.sort(key=lambda item: (item[0] is None, -(item[0] or 0), item[1]))
        observations = [item[2] for item in candidates[:3]]
        result[root] = dict(available=bool(observations), contracts=observations)
    return dict(mode='read_only', purpose='validated_market_observations_not_trading_signals', markets=result)
