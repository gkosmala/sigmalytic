# Copyright (c) 2026 Sigmalytic Quant Corporation.
"""Financial System Early Warning Radar: the platform version of financial_radar_server.py.

backend/financial_radar_engine.py is the original financial_radar_server.py, unchanged; only its data collection and
scoring (collect / score_payload) are used, so the scoring stays server-side exactly as written. This module adds
what the standalone server's HTTP layer did, adapted to the platform:
  * a background thread collects every 300 s (as the original worker); it starts on the first request, so cron jobs
    and other workers that import the backend do not start fetching;
  * the last good reading is cached on the backend's disk, so it is served immediately after a backend restart
    (marked STALE if it is old or the latest collection failed), and the history file lives there too
    (seeded once from the history recorded by the standalone radar);
  * "Refresh Now" (?refresh=1) starts a collection in the background, at most once a minute, instead of making the
    request wait; the very first request waits up to 45 s for the first reading."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from backend import financial_radar_engine as engine

REFRESH = 300            # the original worker's interval
MANUAL_MIN_GAP = 60
FIRST_WAIT = 45
SEED = Path(__file__).resolve().parent / "financial_radar_history_seed.json"


def _data_dir() -> Path:
    for cand in (os.getenv("FIN_RADAR_DATA_DIR"), "/data/sigmalytic/financial_radar",
                 str(Path(__file__).resolve().parent / "data" / "financial_radar")):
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
CACHE_FILE = DATA / "financial_radar_cache.json"
engine.HISTORY_FILE = str(DATA / "financial_radar_history.json")   # the engine's save_history() writes here

_lock = threading.Lock()
_run_lock = threading.Lock()
_first_done = threading.Event()
_started = False
_last_manual = 0.0


def _seed_history() -> None:
    try:
        if not os.path.exists(engine.HISTORY_FILE) and SEED.exists():
            shutil.copyfile(SEED, engine.HISTORY_FILE)
    except OSError:
        pass


def _load_cache():
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def _cache_age() -> float:
    try:
        return time.time() - CACHE_FILE.stat().st_mtime
    except OSError:
        return float("inf")


FETCH_WORKERS = 8
FRED_API = "https://api.stlouisfed.org/fred/series/observations"
FRED_HISTORY_DAYS = 3 * 366


def fetch_fred_api(series: str):
    """FRED series through the official FRED API (the backend's FRED_API_KEY), in the same format as the engine's
    fetch_fred: [(datetime UTC, value)], oldest first, missing values skipped.

    The engine's fetch_fred downloads fred.stlouisfed.org/graph/fredgraph.csv, which does not answer requests from
    Render's servers (every one timed out). The API serves the same series and is what the market wire already uses.
    Without a key, the engine's original fetch_fred is used."""
    key = os.getenv("FRED_API_KEY", "")
    if not key:
        return engine.fetch_fred(series)
    import requests
    from datetime import date, timedelta
    r = requests.get(FRED_API, params={"series_id": series, "api_key": key, "file_type": "json",
                                       "observation_start": (date.today() - timedelta(days=FRED_HISTORY_DAYS)).isoformat()},
                     timeout=15)
    if not r.ok:
        raise ValueError(f"FRED API HTTP {r.status_code}")
    rows = []
    for o in (r.json() or {}).get("observations") or []:
        v = o.get("value")
        if v in (None, "", "."):
            continue
        try:
            rows.append((datetime.strptime(o["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc), float(v)))
        except (KeyError, ValueError):
            continue
    if len(rows) < 2:
        raise ValueError(f"Insufficient FRED history for {series}")
    return rows


def _spawn(target, name):
    """Starts a background thread (a single seam, so tests can replace it without touching threading itself)."""
    threading.Thread(target=target, name=name, daemon=True).start()


def _parallel_collect():
    """Runs the original engine.collect() unchanged, but with its 34 downloads done in parallel first.

    The original fetches one series after another, which can take minutes when FRED is slow; the backend's web
    worker restarts every few minutes and would cut it off. Every series is downloaded with the engine's own
    fetch_yahoo / fetch_fred, then collect() reads the results (or the same errors) from memory."""
    jobs = [("y", s) for s in engine.YAHOO.values()] + [("f", s) for s in engine.FRED.values()]

    def run(job):
        kind, sym = job
        fn = engine.fetch_yahoo if kind == "y" else fetch_fred_api
        try:
            return job, fn(sym), None
        except Exception as e:  # kept and re-raised inside collect(), so its error messages are the original ones
            return job, None, e
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
        results = {job: (val, err) for job, val, err in pool.map(run, jobs)}

    def memo(kind):
        def fetch(sym):
            val, err = results[(kind, sym)]
            if err is not None:
                raise err
            return val
        return fetch
    orig_y, orig_f = engine.fetch_yahoo, engine.fetch_fred
    engine.fetch_yahoo, engine.fetch_fred = memo("y"), memo("f")
    try:
        payload = engine.collect()
    finally:
        engine.fetch_yahoo, engine.fetch_fred = orig_y, orig_f
    failed = [f"{k}:{s}" for (k, s), (v, e) in results.items() if e is not None]
    print(f"[FIN_RADAR] collected {len(jobs)} series in {time.time() - t0:.1f}s; failed: {failed or 'none'}", flush=True)
    return payload


def collect_now() -> None:
    if not _run_lock.acquire(blocking=False):
        return
    try:
        try:
            payload = _parallel_collect()       # engine.collect() updates engine.CACHE and appends to the history
            tmp = CACHE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(tmp, CACHE_FILE)
        except Exception as e:
            print(f"[FIN_RADAR] collection failed: {str(e)[:500]}", flush=True)
            with engine.LOCK:
                engine.CACHE["error"] = str(e)[:800]
    finally:
        _run_lock.release()
        _first_done.set()


def _worker() -> None:
    while True:
        age = _cache_age()
        if age >= REFRESH or engine.CACHE.get("payload") is None:
            collect_now()
            time.sleep(REFRESH)
        else:
            _first_done.set()
            time.sleep(max(5.0, REFRESH - age))


def ensure_started() -> None:
    global _started
    with _lock:
        if _started:
            return
        _started = True
        _seed_history()
        cached = _load_cache()
        if cached:
            with engine.LOCK:
                engine.CACHE["payload"] = cached
    _spawn(_worker, "financial-radar-collect")


def current(force: bool = False):
    """Returns (status_code, body) in the original /api/financial-radar/current format."""
    global _last_manual
    ensure_started()
    if force and time.time() - _last_manual >= MANUAL_MIN_GAP and not _run_lock.locked():
        _last_manual = time.time()
        _spawn(collect_now, "financial-radar-manual")
    with engine.LOCK:
        payload = engine.CACHE.get("payload")
    if payload is None:
        _first_done.wait(FIRST_WAIT)
    with engine.LOCK:
        payload = engine.CACHE.get("payload")
        err = engine.CACHE.get("error")
        att = engine.CACHE.get("last_attempt")
    if payload is None:
        msg = err or "The first reading is still being collected from the live sources; it will appear shortly."
        return 503, {"status": "ERROR", "error": msg, "last_attempt": att}
    out = dict(payload)
    out["last_attempt"] = att
    out["feed_error"] = err
    if err or _cache_age() > 2 * REFRESH:
        out["status"] = "STALE"
    return 200, out


def history() -> list:
    ensure_started()
    try:
        with open(engine.HISTORY_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []
