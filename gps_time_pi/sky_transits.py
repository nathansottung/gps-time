"""Short, bounded track forecasts for one selected satellite."""

from datetime import timedelta
import math

from . import aircraft_transits as geometry, astro, satellites, shadow

WINDOW_S = 120


def separation(left, right):
    return math.degrees(2 * math.asin(min(1, math.dist(left, right) / 2)))


def forecast(look, disks, center=None, field_deg=None):
    """Angular closest approaches and camera-field points of a predicted track."""
    def point(t):
        sight = look(t)
        if sight is None or sight[1] <= 0:
            return None
        return geometry.direction(sight[1], sight[0])

    def closest(target):
        def distance(t):
            pose, goal = point(t), target(t)
            return separation(pose, goal) if pose is not None and goal[2] > 0 else math.inf

        grid = range(0, WINDOW_S + 1, 2)
        seed = min(grid, key=distance)
        lo, hi = max(0, seed - 2), min(WINDOW_S, seed + 2)
        for _ in range(15):
            a, b = (2 * lo + hi) / 3, (lo + 2 * hi) / 3
            if distance(a) < distance(b):
                hi = b
            else:
                lo = a
        best = min((seed, (lo + hi) / 2), key=distance)
        return best, distance(best)

    crossings = []
    for name, (start, end) in disks.items():
        def target(seconds):
            first, last = geometry.direction(*start[:2]), geometry.direction(*end[:2])
            v = tuple(a + (b - a) * seconds / WINDOW_S for a, b in zip(first, last))
            length = math.hypot(*v)
            return tuple(x / length for x in v)

        seconds, angle = closest(target)
        radius = start[2] + (end[2] - start[2]) * seconds / WINDOW_S
        if angle <= radius:
            crossings.append({"body": name, "in_s": round(seconds, 1),
                              "separation_deg": round(angle, 3)})

    camera = []
    if center is not None:
        target = geometry.direction(center[1], center[0])
        seconds, angle = closest(lambda _: target)
        times = set(range(WINDOW_S + 1))
        if angle <= field_deg / 2:
            times.add(seconds)
        for t in sorted(times):
            pose = point(t)
            if pose is not None and separation(pose, target) <= field_deg / 2:
                camera.append({"in_s": round(t, 2), "point": list(look(t))})
    return {"crossings": sorted(crossings, key=lambda item: item["in_s"]), "camera_trail": camera}


def satellite_report(site, when, norad, camera=None):
    if not satellites.SGP4["available"] or not astro.STATUS["available"]:
        return {"available": False, "reason": "Satellite propagation or Sun and Moon ephemeris is unavailable."}
    if not astro.date_supported(when.date()):
        return {"available": False, "reason": "The current date is outside the ephemeris."}
    elements = satellites.load_cache()["sats"].get(norad)
    if not elements or abs(when.timestamp() - elements["epoch"]) > satellites.STALE_DAYS * 86400:
        return {"available": False, "reason": "This satellite needs fresh cached orbital elements."}

    observer = shadow.Observer.from_site(site)
    satellite = satellites._satrec(elements)
    cache = {}

    def look(t):
        if t not in cache:
            xyz = satellites.position_ecef(satellite, when + timedelta(seconds=t))
            cache[t] = observer.altaz(tuple(a - b for a, b in zip(xyz, observer.pos))) if xyz else None
        return cache[t]

    center = camera[:2] if camera else None
    field = camera[2] if camera else None
    return {"available": True, "provenance": "predicted", "satellite": elements["name"],
            "generated_utc": when.isoformat(), "horizon_s": WINDOW_S,
            **forecast(look, astro.transit_disks(site, when, WINDOW_S), center, field)}
