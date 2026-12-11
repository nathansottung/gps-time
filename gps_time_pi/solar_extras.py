"""Offline modeled solar geometry and clear-sky energy."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
import math

from . import shadow


def maidenhead(lat, lon, precision=6):
    lat = min(89.999999999, lat) + 90
    lon = lon + 180
    lon %= 360
    x, y = int(lon // 20), int(lat // 10)
    lon, lat = lon - x * 20, lat - y * 10
    a, b = int(lon // 2), int(lat)
    locator = f"{chr(65+x)}{chr(65+y)}{a}{b}"
    if precision == 4:
        return locator
    return locator + chr(97 + min(23, int((lon - a*2)*12))) + chr(97 + min(23, int((lat - b)*24)))


def position(site, when):
    jd = shadow.julian_date(when)
    ra, declination, _ = shadow.sun_equatorial(jd)
    sun, _ = shadow.sun_ecef(when)
    az, alt = shadow.Observer.from_site(site).altaz(sun)
    apparent = ((shadow.gmst_deg(jd) + site["lon"] - ra) * 4 + 720) % 1440
    utc = when.astimezone(timezone.utc)
    mean = (utc.hour * 60 + utc.minute + utc.second / 60 + 4 * site["lon"]) % 1440
    eot = (apparent - mean + 720) % 1440 - 720
    return az, alt, declination, apparent, mean, eot


def irradiance(altitude):
    """Haurwitz modeled clear-sky global horizontal irradiance, W/m²."""
    cosine = math.sin(math.radians(altitude))
    return 1098 * cosine * math.exp(-0.059 / cosine) if cosine > 0 else 0.0


@lru_cache(maxsize=12)
def seasons(year):
    results = []
    for name, month, maximum in (
        ("March equinox", 3, None), ("June solstice", 6, True),
        ("September equinox", 9, None), ("December solstice", 12, False),
    ):
        lo = datetime(year, month, 17, tzinfo=timezone.utc).timestamp()
        hi = lo + 10 * 86400

        def decl(epoch):
            return shadow.sun_equatorial(shadow.julian_date(datetime.fromtimestamp(epoch, timezone.utc)))[1]

        for _ in range(32):
            if maximum is None:
                mid = (lo + hi) / 2
                if (decl(mid) < 0) == (month == 3):
                    lo = mid
                else:
                    hi = mid
            else:
                a, b = (2*lo + hi)/3, (lo + 2*hi)/3
                if (decl(a) < decl(b)) == maximum:
                    lo = a
                else:
                    hi = b
        results.append({"name": name, "utc": datetime.fromtimestamp((lo + hi)/2, timezone.utc).isoformat(timespec="minutes")})
    return tuple(results)


def report(site, when, start, end, privacy_mode):
    az, alt, dec, apparent, mean, eot = position(site, when)
    cursor, end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    energy = 0.0
    while cursor < end:
        stop = min(end, cursor + timedelta(minutes=30))
        mid = cursor + (stop - cursor) / 2
        energy += irradiance(position(site, mid)[1]) * (stop - cursor).total_seconds() / 3600000
        cursor = stop
    return {
        "provenance": "modeled", "altitude_deg": round(alt, 2), "azimuth_deg": round(az, 2),
        "declination_deg": round(dec, 2), "apparent_minutes": round(apparent, 2),
        "mean_minutes": round(mean, 2), "equation_minutes": round(eot, 2),
        "civil_greyline": -6 <= alt <= 0, "clear_sky_w_m2": round(irradiance(alt)),
        "clear_sky_kwh_m2_day": round(energy, 2),
        "maidenhead": maidenhead(site["lat"], site["lon"], 4 if privacy_mode == "rounded" else 6),
        "seasons": seasons(when.year),
    }
