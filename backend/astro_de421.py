"""High-precision positions for the Astro Hub timing tools (JPL DE421).

Conventions were calibrated against the published tables in Michael Chalek's TradersWorld article
(Oct-Dec 2026) and reproduce them:
  * Heliocentric Mercury / Venus / Mars: DE421, light-time corrected (planet at t - r/c), true ecliptic and
    equinox of date (IAU 1976 precession + IAU 1980 nutation). All published Mercury rows match within 1 second.
  * Moon (sidereal): DE421 geocentric, light-time corrected, no aberration, mean ecliptic of date, minus a mean Lahiri ayanamsa
    (23.85709 deg at J2000 + 0.0139693 deg/yr). Every published Lunar Time Cycle row falls inside its minute.
  * Time: TT = UTC + DELTA_T_S. The default 69.184 s (TAI-UTC 37 s + 32.184 s) holds while no leap second is added.

Positions are pure functions of a UTC datetime; nothing here touches the network.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Callable, Optional, Tuple

DELTA_T_S = 69.184
C_KM_D = 299792.458 * 86400.0
_AS = math.pi / (180.0 * 3600.0)
_J2000 = 2451545.0
_TROPICAL_YEAR_DAYS = 365.25


@lru_cache(maxsize=1)
def _eph():
    import de421
    from jplephem.ephem import Ephemeris
    return Ephemeris(de421)


def coverage() -> Tuple[datetime, datetime]:
    e = _eph()
    return _from_jd(e.jalpha), _from_jd(e.jomega)


def _jd_utc(dt: datetime) -> float:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return 2440587.5 + dt.astimezone(timezone.utc).timestamp() / 86400.0


def _from_jd(jd: float) -> datetime:
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(days=jd - 2440587.5)


def _jd_tt(dt: datetime) -> float:
    return _jd_utc(dt) + DELTA_T_S / 86400.0


def _pos(name: str, t: float):
    v = _eph().position(name, t).reshape(3)
    return float(v[0]), float(v[1]), float(v[2])


# ── frame: ICRF/J2000 equatorial -> ecliptic of date ──
def _rx(a, v):
    c, s = math.cos(a), math.sin(a); x, y, z = v
    return (x, c * y + s * z, -s * y + c * z)


def _ry(a, v):
    c, s = math.cos(a), math.sin(a); x, y, z = v
    return (c * x - s * z, y, s * x + c * z)


def _rz(a, v):
    c, s = math.cos(a), math.sin(a); x, y, z = v
    return (c * x + s * y, -s * x + c * y, z)


# IAU 1980 nutation, 13 largest terms: D, M, M', F, Om, dpsi (0.0001"), dpsi*T, deps, deps*T
_NUT = (
    (0, 0, 0, 0, 1, -171996, -174.2, 92025, 8.9), (-2, 0, 0, 2, 2, -13187, -1.6, 5736, -3.1),
    (0, 0, 0, 2, 2, -2274, -0.2, 977, -0.5), (0, 0, 0, 0, 2, 2062, 0.2, -895, 0.5),
    (0, 1, 0, 0, 0, 1426, -3.4, 54, -0.1), (0, 0, 1, 0, 0, 712, 0.1, -7, 0),
    (-2, 1, 0, 2, 2, -517, 1.2, 224, -0.6), (0, 0, 0, 2, 1, -386, -0.4, 200, 0),
    (0, 0, 1, 2, 2, -301, 0, 129, -0.1), (-2, -1, 0, 2, 2, 217, -0.5, -95, 0.3),
    (-2, 0, 1, 0, 0, -158, 0, 0, 0), (-2, 0, 0, 2, 1, 129, 0.1, -70, 0), (0, 0, -1, 2, 2, 123, 0, -53, 0),
)


def _nutation_lon(T: float) -> float:
    D = math.radians(297.85036 + 445267.111480 * T - 0.0019142 * T * T + T ** 3 / 189474)
    M = math.radians(357.52772 + 35999.050340 * T - 0.0001603 * T * T - T ** 3 / 300000)
    Mp = math.radians(134.96298 + 477198.867398 * T + 0.0086972 * T * T + T ** 3 / 56250)
    F = math.radians(93.27191 + 483202.017538 * T - 0.0036825 * T * T + T ** 3 / 327270)
    Om = math.radians(125.04452 - 1934.136261 * T + 0.0020708 * T * T + T ** 3 / 450000)
    dp = 0.0
    for d, m, mp, f, om, a, at, _b, _bt in _NUT:
        dp += (a + at * T) * math.sin(d * D + m * M + mp * Mp + f * F + om * Om)
    return dp * 1e-4 * _AS


def _ecliptic_of_date(v, T: float, true: bool) -> Tuple[float, float]:
    zeta = (2306.2181 * T + 0.30188 * T * T + 0.017998 * T ** 3) * _AS
    z = (2306.2181 * T + 1.09468 * T * T + 0.018203 * T ** 3) * _AS
    th = (2004.3109 * T - 0.42665 * T * T - 0.041833 * T ** 3) * _AS
    w = _rz(-z, _ry(th, _rz(-zeta, v)))
    eps = (84381.448 - 46.8150 * T - 0.00059 * T * T + 0.001813 * T ** 3) * _AS
    w = _rx(eps, w)
    dpsi = _nutation_lon(T) if true else 0.0
    lon = math.degrees(math.atan2(w[1], w[0]) + dpsi) % 360.0
    lat = math.degrees(math.atan2(w[2], math.hypot(w[0], w[1])))
    return lon, lat


# ── public positions ──
HELIO_BODIES = {"mercury": "mercury", "venus": "venus", "mars": "mars"}


def helio(body: str, dt_utc: datetime) -> Tuple[float, float]:
    """Heliocentric (longitude, latitude) in degrees, tropical, true ecliptic and equinox of date."""
    name = HELIO_BODIES[body.lower()]
    t = _jd_tt(dt_utc)
    s = _pos("sun", t)
    p = _pos(name, t)
    r = math.dist(p, s)
    p = _pos(name, t - r / C_KM_D)
    return _ecliptic_of_date(tuple(p[i] - s[i] for i in range(3)), (t - _J2000) / 36525.0, True)


def lahiri_mean(dt_utc: datetime) -> float:
    """Mean Lahiri ayanamsa in degrees (linear model calibrated to the article's lunar tables)."""
    years = (_jd_tt(dt_utc) - _J2000) / _TROPICAL_YEAR_DAYS
    return 23.85709 + 0.0139693 * years


def moon_tropical(dt_utc: datetime) -> Tuple[float, float]:
    """Geocentric Moon (longitude, latitude), light-time corrected, no aberration, mean ecliptic of date."""
    t = _jd_tt(dt_utc)
    m = _pos("moon", t)
    m = _pos("moon", t - math.sqrt(sum(x * x for x in m)) / C_KM_D)
    return _ecliptic_of_date(m, (t - _J2000) / 36525.0, False)


def moon_sidereal(dt_utc: datetime) -> Tuple[float, float]:
    lon, lat = moon_tropical(dt_utc)
    return (lon - lahiri_mean(dt_utc)) % 360.0, lat


def mercury_minus(other: str, dt_utc: datetime) -> float:
    """Directed heliocentric angle Mercury - other (0..360)."""
    return (helio("mercury", dt_utc)[0] - helio(other, dt_utc)[0]) % 360.0


# ── solver ──
def solve_crossing(f: Callable[[datetime], float], target: float, start: datetime,
                   step: timedelta = timedelta(hours=6), limit: Optional[datetime] = None) -> Optional[datetime]:
    """First time after `start` at which angle f(t) passes `target` moving forward (wrap-safe, bisection to ~1 ms).
    The step must be shorter than the time f needs to advance 90 degrees."""
    def d(t):
        return ((f(t) - target + 180.0) % 360.0) - 180.0
    t, prev = start, d(start)
    hard = limit or (start + timedelta(days=3660))
    while t < hard:
        t2 = t + step
        cur = d(t2)
        if prev < 0.0 <= cur and (cur - prev) < 90.0:
            a, b = t, t2
            for _ in range(40):
                m = a + (b - a) / 2
                if d(m) < 0.0:
                    a = m
                else:
                    b = m
            return a + (b - a) / 2
        t, prev = t2, cur
    return None
