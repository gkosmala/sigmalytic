# Copyright (c) 2026 Sigmalytic Quant Corporation.
"""News feeds for the HorizonX monitor, fetched on the backend.

The monitor page fetched every RSS feed through free browser relays (rss2json, allorigins), which limit or refuse
requests. The backend now fetches the same feeds directly, in parallel, and returns plain-text headlines; the page
falls back to the relays only for a feed the backend could not read. Only the feeds listed here are fetched (this
is not an open proxy). Results are cached for 5 minutes.

Regional English-language press was added for Southeast Asia, Latin America, Africa, Europe and Russia.
"""
from __future__ import annotations

import html
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

UA = {"User-Agent": "Mozilla/5.0 (compatible; SigmalyticHorizonX/1.0; +https://sigmalytic.com)",
      "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}
CACHE_SECONDS = 300
MAX_ITEMS = 15
MAX_BYTES = 3_000_000

# id -> url; ids match FEEDS in frontend/terminal/horizonx_terrapulse_monitor_v9.html
FEED_URLS: Dict[str, str] = {
    # original monitor feeds
    "f0": "https://www.defense.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=9&Site=945&max=12",
    "f1": "https://news.usni.org/feed",
    "f2": "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml",
    "f3": "https://www.twz.com/feed",
    "f4": "https://gcaptain.com/feed/",
    "f5": "https://theaviationist.com/feed/",
    "f6": "https://www.flightglobal.com/rss",
    "f7": "https://travel.state.gov/_res/rss/TAsTWs.xml",
    "f8": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "f9": "https://www.aljazeera.com/xml/rss/all.xml",
    "f10": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.atom",
    "f11": "https://www.gdacs.org/xml/rss.xml",
    "f12": "https://reliefweb.int/disasters/rss.xml",
    "f13": "https://www.cisa.gov/cybersecurity-advisories/all.xml",
    "f14": "https://www.who.int/rss-feeds/news-english.xml",
    # Southeast Asia
    "sea1": "https://e.vnexpress.net/rss/news.rss",
    "sea2": "https://www.malaymail.com/feed/rss/malaysia",
    "sea3": "https://www.inquirer.net/fullfeed",
    "sea4": "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml",
    "sea5": "https://www.straitstimes.com/news/asia/rss.xml",
    # Latin America
    "lat1": "https://en.mercopress.com/rss",
    "lat2": "https://www.batimes.com.ar/feed",
    "lat3": "https://mexiconewsdaily.com/feed/",
    "lat4": "https://www.riotimesonline.com/feed/",
    "lat5": "https://insightcrime.org/feed/",
    "lat6": "https://ticotimes.net/feed",
    # Africa
    "afr1": "https://allafrica.com/tools/headlines/rdf/latest/headlines.rdf",
    "afr2": "https://www.africanews.com/feed/rss",
    "afr3": "https://www.premiumtimesng.com/feed",
    "afr4": "https://www.dailymaverick.co.za/dmrss/",
    # Europe
    "eur1": "https://www.euronews.com/rss",
    "eur2": "https://rss.dw.com/rdf/rss-en-all",
    "eur3": "https://www.france24.com/en/rss",
    "eur4": "https://www.theguardian.com/world/rss",
    "eur5": "https://kyivindependent.com/news-archive/rss/",
    # Russia
    "rus1": "https://tass.com/rss/v2.xml",
    "rus2": "https://www.themoscowtimes.com/rss/news",
    "rus3": "https://meduza.io/rss/en/all",
}

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "data": None}
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _text(s: Optional[str], limit: int = 600) -> str:
    if not s:
        return ""
    s = html.unescape(_TAG.sub(" ", html.unescape(s)))
    return _WS.sub(" ", s).strip()[:limit]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _child(el, *names):
    for c in el:
        if _local(c.tag) in names:
            return c
    return None


def _all_text(el) -> str:
    return "".join(el.itertext()) if el is not None else ""


def _date(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return ""
    from email.utils import parsedate_to_datetime
    for fn in (parsedate_to_datetime, lambda x: datetime.fromisoformat(x.replace("Z", "+00:00"))):
        try:
            d = fn(s)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d.astimezone(timezone.utc).isoformat()
        except Exception:
            continue
    return s


def parse_feed(raw: bytes) -> List[Dict[str, Any]]:
    """RSS 2.0, RSS 1.0 (RDF) and Atom. Documents that declare entities are refused."""
    head = raw[:4096].upper()
    if b"<!ENTITY" in head or b"<!ENTITY" in raw.upper():
        raise ValueError("feed declares XML entities; refused")
    root = ET.fromstring(raw)
    nodes = [el for el in root.iter() if _local(el.tag) in ("item", "entry")]
    out = []
    for n in nodes[:MAX_ITEMS]:
        title = _child(n, "title")
        link_el = _child(n, "link")
        link = ""
        if link_el is not None:
            link = (link_el.text or "").strip() or link_el.get("href", "")
        if not link:
            g = _child(n, "guid", "id")
            link = (g.text or "").strip() if g is not None else ""
        date_el = _child(n, "pubdate", "date", "updated", "published")
        desc_el = _child(n, "description", "summary", "content", "encoded")
        point = _child(n, "point")
        lat = lon = None
        if point is not None and point.text:
            parts = point.text.split()
            if len(parts) >= 2:
                try:
                    lat, lon = float(parts[0]), float(parts[1])
                except ValueError:
                    pass
        item = {"title": _text(_all_text(title), 300) or "Untitled",
                "link": link if link.startswith(("http://", "https://")) else "#",
                "pubDate": _date(date_el.text if date_el is not None else ""),
                "description": _text(_all_text(desc_el), 600),
                "lat": lat, "lon": lon}
        out.append(item)
    if not out:
        raise ValueError("no items")
    return out


def _fetch(fid: str, url: str) -> Dict[str, Any]:
    try:
        r = requests.get(url, headers=UA, timeout=12, stream=True)
        if not r.ok:
            return {"ok": False, "error": f"HTTP {r.status_code}"}
        raw = r.raw.read(MAX_BYTES + 1, decode_content=True)
        if len(raw) > MAX_BYTES:
            return {"ok": False, "error": "feed too large"}
        return {"ok": True, "items": parse_feed(raw)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:120]}


def _build() -> Dict[str, Any]:
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = {fid: pool.submit(_fetch, fid, url) for fid, url in FEED_URLS.items()}
        feeds = {fid: f.result() for fid, f in futs.items()}
    return {"fetched_at": datetime.now(timezone.utc).isoformat(), "feeds": feeds,
            "ok_count": sum(1 for v in feeds.values() if v.get("ok")), "total": len(feeds)}


def feeds() -> Dict[str, Any]:
    with _lock:
        if _cache["data"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
        data = _build()
        _cache.update(at=time.time(), data=data)
        return data
