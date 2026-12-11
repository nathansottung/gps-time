"""Short-horizon, topocentric forecasts from local readsb tracks."""

import math
import threading
from datetime import datetime, timezone

from . import astro, tar1090

HORIZON_S = 90
STEP_S = 2
MAX_AGE_S = 10
MAX_TURN_DEG = 8
MAX_CLIMB_FPM = 1200
KNOT_MPS = 1852 / 3600
FOOT_M = 0.3048
MAX_SEARCH_MARGIN_DEG = 0.75


def _number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def observer_site(config):
    """The forecast is available only from a surveyed observer in a location-sharing mode."""
    site = config.get("site")
    mode = config.get("location_display", "exact")
    if mode not in ("exact", "rounded") or not isinstance(site, dict):
        return None
    if (_number(site.get("lat"), -90, 90) and _number(site.get("lon"), -180, 180)
            and _number(site.get("alt_hae"), -500, 9000)):
        if mode == "rounded":
            return {"lat": round(site["lat"], 1), "lon": round(site["lon"], 1),
                    "alt_hae": round(site["alt_hae"], -1)}
        return {key: site[key] for key in ("lat", "lon", "alt_hae")}
    return None


class TrackHistory:
    """Bounded, in-memory history keyed by decoder aircraft ID."""

    def __init__(self):
        self._previous = {}
        self._lock = threading.Lock()

    def observe(self, rows, stamp, now):
        usable, confirmed = [], set()
        with self._lock:
            self._previous = {key: value for key, value in self._previous.items()
                              if 0 <= now - value[0] <= MAX_AGE_S}
            for row in rows[:400]:
                if not isinstance(row, dict):
                    continue
                ident = row.get("hex")
                seen = row.get("seen_pos")
                lat, lon = row.get("lat"), row.get("lon")
                alt, track, rate = row.get("alt_geom"), row.get("track"), row.get("geom_rate")
                if not (isinstance(ident, str) and 0 < len(ident) <= 12
                        and _number(seen, 0, MAX_AGE_S) and 0 <= now - stamp + seen <= MAX_AGE_S
                        and _number(lat, -90, 90) and _number(lon, -180, 180)
                        and _number(alt, -2000, 65000) and _number(track, 0, 360)
                        and row.get("alt_baro") != "ground"):
                    continue
                at = stamp - seen
                position = (lat, lon)
                previous = self._previous.get(ident)
                stable = None
                if previous is not None:
                    before, old_position, old_alt, old_track, old_stable = previous
                    if at < before:
                        continue
                    if position == old_position or at - before < 0.5:
                        stable = old_stable
                    else:
                        turn = abs((track - old_track + 180) % 360 - 180)
                        climb = abs(alt - old_alt) * 60 / (at - before)
                        stable = turn <= MAX_TURN_DEG and climb <= MAX_CLIMB_FPM
                if previous is None or (position != previous[1] and at - previous[0] >= 0.5):
                    self._previous[ident] = at, position, alt, track, stable
                if stable is False or (_number(rate, -12000, 12000) and abs(rate) > MAX_CLIMB_FPM):
                    continue
                usable.append(row)
                if stable is True:
                    confirmed.add(ident)
            if len(self._previous) > 400:
                self._previous = dict(sorted(self._previous.items(), key=lambda item: item[1][0])[-400:])
        return usable, confirmed


_HISTORY = TrackHistory()


def angular_uncertainty(seconds, age, reference_range, rate_known):
    """Use a fixed conservative range so the angular allowance grows with lead time."""
    growth_mps = 4 if rate_known else 10
    return math.degrees(math.atan2(35 + growth_mps * (seconds + age), reference_range))


def _ecef(lat, lon, height):
    sin_lat, cos_lat = math.sin(lat), math.cos(lat)
    e2 = 0.00669437999014
    n = 6378137 / math.sqrt(1 - e2 * sin_lat**2)
    return ((n + height) * cos_lat * math.cos(lon),
            (n + height) * cos_lat * math.sin(lon),
            (n * (1 - e2) + height) * sin_lat)


def _basis(lat, lon):
    sl, cl = math.sin(lat), math.cos(lat)
    so, co = math.sin(lon), math.cos(lon)
    return ((-so, co, 0), (-sl * co, -sl * so, cl), (cl * co, cl * so, sl))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def direction(alt, az):
    """Unit vector in local east/north/up coordinates, with azimuth clockwise from north."""
    a, z = math.radians(alt), math.radians(az)
    return math.cos(a) * math.sin(z), math.cos(a) * math.cos(z), math.sin(a)


def _angles(position):
    e, n, u = position
    return [round(math.degrees(math.atan2(e, n)) % 360, 3),
            round(math.degrees(math.atan2(u, math.hypot(e, n))), 3)]


def project(row, site, age):
    """Use geometric altitude and ground track. Exclude stale or incomplete vectors."""
    lat, lon = row.get("lat"), row.get("lon")
    alt, course, speed = row.get("alt_geom"), row.get("track"), row.get("gs")
    seen = row.get("seen_pos")
    if row.get("alt_baro") == "ground" or not (_number(lat, -90, 90) and _number(lon, -180, 180)
            and _number(alt, -2000, 65000) and _number(course, 0, 360)
            and _number(speed, 40, 750) and _number(seen, 0, MAX_AGE_S)
            and age + seen <= MAX_AGE_S):
        return None
    rate = row.get("geom_rate")
    rate_known = _number(rate, -12000, 12000)
    plat, plon, heading = map(math.radians, (lat, lon, course))
    slat, slon = map(math.radians, (site["lat"], site["lon"]))
    aircraft = _ecef(plat, plon, alt * FOOT_M)
    origin = _ecef(slat, slon, site["alt_hae"])
    aircraft_basis = _basis(plat, plon)
    local_velocity = (speed * KNOT_MPS * math.sin(heading), speed * KNOT_MPS * math.cos(heading),
                      rate * FOOT_M / 60 if rate_known else 0)
    velocity = tuple(sum(v * axis[i] for v, axis in zip(local_velocity, aircraft_basis)) for i in range(3))
    delay = age + seen
    offset = tuple(x - y + delay * v for x, y, v in zip(aircraft, origin, velocity))
    basis = _basis(slat, slon)
    return tuple(_dot(offset, axis) for axis in basis), tuple(_dot(velocity, axis) for axis in basis), delay, rate_known


def _position(start, velocity, seconds):
    return tuple(x + seconds * v for x, v in zip(start, velocity))


def forecast(rows, site, age, bodies, confirmed=()):
    tracks = []
    for row in rows[:400]:
        if isinstance(row, dict) and (track := project(row, site, age)) is not None:
            tracks.append((row, track))
    tracks.sort(key=lambda item: math.hypot(*item[1][0]))
    candidates, paths = [], []
    grid = list(range(0, HORIZON_S + 1, STEP_S))

    for row, (start, velocity, delay, rate_known) in tracks[:80]:
        ident = str(row.get("flight") or row.get("hex") or "Unknown").strip()[:12] or "Unknown"
        if len(paths) < 30:
            points = [_angles(_position(start, velocity, t)) for t in range(0, HORIZON_S + 1, 10)]
            if any(alt > 0 for _, alt in points):
                paths.append({"aircraft": ident, "points": points})
        if row.get("hex") not in confirmed:
            continue
        speed_squared = _dot(velocity, velocity)
        nearest_t = max(0, min(HORIZON_S, -_dot(start, velocity) / speed_squared)) if speed_squared else 0
        reference_range = max(100, math.hypot(*_position(start, velocity, nearest_t)))
        for name, body in bodies.items():
            def measure(t):
                target, radius = body(t)
                pos = _position(start, velocity, t)
                distance = math.hypot(*pos)
                cross = (pos[1]*target[2] - pos[2]*target[1], pos[2]*target[0] - pos[0]*target[2],
                         pos[0]*target[1] - pos[1]*target[0])
                angle = math.degrees(math.atan2(math.hypot(*cross), _dot(pos, target)))
                return angle - radius if pos[2] > 0 and target[2] > 0 and distance > 100 else math.inf

            best = min(range(len(grid)), key=lambda i: measure(grid[i]))
            lo, hi = grid[max(0, best - 1)], grid[min(best + 1, len(grid) - 1)]
            for _ in range(16):
                a, b = (2*lo + hi)/3, (lo + 2*hi)/3
                if measure(a) < measure(b):
                    hi = b
                else:
                    lo = a
            t = min((grid[best], (lo + hi)/2), key=measure)
            pos = _position(start, velocity, t)
            # An illustrative envelope, not a calibrated probability or ADS-B integrity bound.
            uncertainty = angular_uncertainty(t, delay, reference_range, rate_known)
            margin = measure(t)
            if margin > min(uncertainty, MAX_SEARCH_MARGIN_DEG):
                continue
            _, radius = body(t)
            candidates.append({"aircraft": ident, "body": name, "in_s": round(t, 1),
                               "separation_deg": round(margin + radius, 3),
                               "disk_radius_deg": round(radius, 3),
                               "uncertainty_deg": round(uncertainty, 3),
                               "centerline_on_disk": margin <= 0, "point": _angles(pos)})
    return sorted(candidates, key=lambda c: c["in_s"])[:20], paths


def predict(site, now, history=_HISTORY):
    tick = datetime.fromtimestamp(now, timezone.utc)
    if not astro.STATUS["available"] or not astro.date_supported(tick.date()):
        return {"available": False, "reason": "Sun and Moon ephemeris is unavailable for the current date."}
    try:
        doc = tar1090.aircraft_snapshot()
    except (OSError, ValueError):
        return {"available": False, "reason": "No readable readsb aircraft data."}
    stamp = doc.get("now")
    rows = doc.get("aircraft")
    if not _number(stamp, now - MAX_AGE_S, now + 1) or not isinstance(rows, list):
        return {"available": False, "reason": "Local aircraft positions are stale or unavailable."}
    rows, confirmed = history.observe(rows, stamp, now)
    bodies = {}
    markers = []
    for name, samples in astro.transit_disks(site, tick, HORIZON_S).items():
        first, last = samples
        start, end = direction(*first[:2]), direction(*last[:2])
        def at(t, start=start, end=end, first=first, last=last):
            k = t / HORIZON_S
            return tuple(a + k*(b-a) for a, b in zip(start, end)), first[2] + k*(last[2]-first[2])
        bodies[name] = at
        markers.append({"body": name, "point": [round(first[1], 3), round(first[0], 3)]})
    candidates, paths = forecast(rows, site, max(0, now - stamp), bodies, confirmed)
    return {"available": True, "generated_utc": tick.isoformat(), "horizon_s": HORIZON_S,
            "provenance": "predicted", "candidates": candidates, "tracks": paths, "bodies": markers}
