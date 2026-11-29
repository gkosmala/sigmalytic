# Copyright (c) 2026 Sigmalytic Quant Corporation.
"""AI Enterprise Early Warning Radar: the platform version of ai_radar_server.py.

Runs the unchanged ai_radar_engine.build_snapshot() on the backend, so the scoring stays server-side, exactly as in
the standalone server: a background thread refreshes every CONFIG["refresh_seconds"] (300 s), the last good
snapshot is cached on disk and served as STALE if a refresh fails, and a bounded history is kept.

Platform differences from the standalone server:
  * the thread starts on the first request (not at import), so cron jobs and other workers that import the
    backend do not start fetching;
  * the backend worker restarts often, so after a restart the cached snapshot is served at once and a new
    refresh runs only when the cache is older than the refresh interval;
  * "Refresh now" is limited to one run per minute, because the endpoint is public."""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from backend import ai_radar_engine as engine

REFRESH = int(engine.CONFIG.get("refresh_seconds", 300))
MANUAL_MIN_GAP = 60
HISTORY_MAX = 1200


def _data_dir() -> Path:
    for cand in (os.getenv("AI_RADAR_DATA_DIR"), "/data/sigmalytic/ai_radar", str(Path(__file__).resolve().parent / "data" / "ai_radar")):
        if not cand:
            continue
        p = Path(cand)
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except OSError:
            continue
    return Path("/tmp")


DATA = _data_dir()
CACHE = DATA / "ai_radar_cache.json"
HISTORY = DATA / "ai_radar_history.jsonl"

_lock = threading.Lock()
_refresh_lock = threading.Lock()
_state = {"snapshot": None, "status": "STARTING", "error": None, "last_attempt": None, "next_refresh": None}
_started = False
_last_manual = 0.0


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_cache():
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return None


def _cache_age() -> float:
    try:
        return time.time() - CACHE.stat().st_mtime
    except OSError:
        return float("inf")


def _persist(snapshot: dict) -> None:
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    os.replace(tmp, CACHE)
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(snapshot, separators=(",", ":")) + "\n")
    try:
        lines = HISTORY.read_text(encoding="utf-8").splitlines()
        if len(lines) > HISTORY_MAX:
            HISTORY.write_text("\n".join(lines[-HISTORY_MAX:]) + "\n", encoding="utf-8")
    except Exception:
        pass


FETCH_WORKERS = 8


def _spawn(target, name):
    """Starts a background thread (a single seam, so tests can replace it without touching threading itself)."""
    threading.Thread(target=target, name=name, daemon=True).start()


def _parallel_build():
    """Runs the original engine.build_snapshot() unchanged, with the downloads for every ticker done in parallel first
    (with the engine's own fetch_series, Yahoo then Stooq), so a refresh finishes well inside the backend worker's
    lifetime instead of fetching ~40 symbols one after another."""
    symbols = [engine.CONFIG.get("benchmark", "QQQ")]
    for s in engine.CONFIG["sectors"]:
        for t in s["tickers"]:
            if t not in symbols:
                symbols.append(t)

    def run(sym):
        try:
            return sym, engine.fetch_series(sym), None
        except Exception as e:
            return sym, None, e
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
        results = {sym: (val, err) for sym, val, err in pool.map(run, symbols)}

    def memo(sym):
        val, err = results.get(sym, (None, None))
        if err is not None:
            raise err
        return val if val is not None else orig(sym)
    orig = engine.fetch_series
    engine.fetch_series = memo
    try:
        snap = engine.build_snapshot()
    finally:
        engine.fetch_series = orig
    failed = [s for s, (v, e) in results.items() if e is not None]
    print(f"[AI_RADAR] fetched {len(symbols)} symbols in {time.time() - t0:.1f}s; failed: {failed or 'none'}", flush=True)
    return snap


def refresh_now() -> None:
    if not _refresh_lock.acquire(blocking=False):
        return  # a refresh is already running
    try:
        with _lock:
            _state["last_attempt"] = _now_iso()
        try:
            snap = _parallel_build()
            _persist(snap)
            with _lock:
                _state.update(snapshot=snap, status="LIVE", error=None)
        except Exception as e:
            cached = _load_cache()
            with _lock:
                _state["snapshot"] = cached
                _state["status"] = "STALE" if cached else "ERROR"
                _state["error"] = str(e)[:500]
        finally:
            with _lock:
                _state["next_refresh"] = datetime.fromtimestamp(time.time() + REFRESH, timezone.utc).isoformat()
    finally:
        _refresh_lock.release()


def _worker() -> None:
    while True:
        age = _cache_age()
        if age >= REFRESH or _state["snapshot"] is None:
            refresh_now()
            time.sleep(REFRESH)
        else:
            with _lock:
                _state["next_refresh"] = datetime.fromtimestamp(time.time() + REFRESH - age, timezone.utc).isoformat()
            time.sleep(max(5.0, REFRESH - age))


def ensure_started() -> None:
    global _started
    with _lock:
        if _started:
            return
        _started = True
        cached = _load_cache()
        if cached:
            _state["snapshot"] = cached
            _state["status"] = "LIVE" if _cache_age() < REFRESH * 2 else "STALE"
    _spawn(_worker, "ai-radar-refresh")


def current_payload() -> dict:
    ensure_started()
    with _lock:
        return {"feed_status": _state["status"], "feed_error": _state["error"], "last_attempt": _state["last_attempt"],
                "next_refresh": _state["next_refresh"], "refresh_seconds": REFRESH, "snapshot": _state["snapshot"]}


def request_refresh() -> dict:
    global _last_manual
    ensure_started()
    now = time.time()
    if _refresh_lock.locked():
        return {"ok": True, "message": "A refresh is already running"}
    if now - _last_manual < MANUAL_MIN_GAP:
        return {"ok": True, "message": f"Refreshed less than {MANUAL_MIN_GAP} seconds ago; showing the latest reading"}
    _last_manual = now
    _spawn(refresh_now, "ai-radar-manual")
    return {"ok": True, "message": "Refresh started"}


def history(limit: int = 200) -> list:
    limit = max(1, min(500, int(limit)))
    rows = []
    try:
        lines = HISTORY.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return rows
    for line in lines:
        try:
            obj = json.loads(line)
            rows.append({k: obj.get(k) for k in ("timestamp", "data_date", "aggregate_stress", "regime", "breadth", "first_bird")})
        except Exception:
            pass
    return rows
