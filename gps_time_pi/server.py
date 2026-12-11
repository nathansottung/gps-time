"""GPS Time Pi web server.

Routes:
  /            redirects to /app/ (so do the retired legacy page paths, for old bookmarks)
  /time        plain-text UTC timestamp
  /api         core status JSON (never depends on the astronomy layer)
  /api/almanac /api/object /api/history
  /api/setting?location_display=exact|rounded|hidden
  /api/timing-chain  GNSS -> PPS -> chrony stage-by-stage status, PPS state, events (JSON)
  /api/diagnostics   copyable plain-text diagnostic snapshot (privacy mode applied)
  /api/modules       installed modules (from their manifests; code is never imported), the
                     experimental switch, each module's setting and settings, the SDR modules'
                     readiness; changed by POST /api/setting
  /api/sdr           the optional SDR stack, read only: units, RTL-SDR dongles, decoder feeds
  /api/feeders       the opt-in ADS-B feeders (what each shares) and every location-sharing item;
                     turned on and off by POST /api/setting {feeder, enabled|mlat, confirm}
  /api/time-quality  where this Pi's clock gets its time (refclock, or ntp on an SDR node) and chrony's bound
  /api/clips         recorded clips (audio, IQ) and their storage; /api/clips/file?name=&ext= downloads one;
                     recorded and deleted by POST /api/setting {clip} / {clip_delete}
  /api/airband       airband bookmarks for the web SDR: built-ins and the FAA NASR set with its cycle
                     and staleness; refreshed by the admin action refresh_airband
  /api/websdr        the optional web SDR (OpenWebRX+): installed, running, port; its usage log
                     (CPU, temperature, PPS jitter while it runs); started/stopped by /api/admin
  /api/aircraft-map  the live aircraft maps (tar1090 on readsb, skyaware978): installed, live/paused, marker
  /tar1090/          the 1090 MHz map (static page, readsb's JSON, receiver.json by the privacy mode)
  /skyaware978/      the 978 MHz map the same way (skyaware978's page and its JSON)
  Every GET route answers HEAD too (the same headers, no body).
  /api/sky-obstruction  the learned sky-obstruction map (skymap.py; off in hidden mode)
  /api/capability    the station's capability record (no exact position; opt-in sky quality)
  /app/        the web UI: the built React app from web/dist (GTP_WEB_DIST to override)

Run: python3 -m gps_time_pi.server  (port 80 by default, GTP_PORT to override)
"""

import json
import logging
import math
import os
import re
import sys
import threading
import time
import traceback
from collections import Counter
from datetime import date as _date
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse
from zoneinfo import ZoneInfo, available_timezones

import platform

from . import (__version__, astro, catalog, chrony, config, demo, gps, localtime, satellites, security,
               shadow, system, timescales, timing_chain)
from . import aircraft_transits, airband, capability, clips, feeders, sdr, sky_transits, skymap, solar_extras, tar1090, timequality, websdr
from .modkit import settings as modsettings

_HERE = os.path.dirname(__file__)
DEMO_MODE = os.environ.get("GTP_DEMO", "0").lower() in ("1", "true", "yes", "on")
PORT = int(os.environ.get("GTP_PORT", "8080" if DEMO_MODE else "80"))
BIND = os.environ.get("GTP_BIND", "127.0.0.1" if DEMO_MODE else "0.0.0.0")

# Built web UI (cd web && corepack pnpm run build). Read per request, never written.
WEB_DIST = os.environ.get("GTP_WEB_DIST") or os.path.join(os.path.dirname(_HERE), "web", "dist")
WEB_PREFIX = "/app/"
_WEB_TYPES = {
    ".html": "text/html", ".js": "application/javascript", ".mjs": "application/javascript",
    ".webmanifest": "application/manifest+json",
    ".css": "text/css", ".json": "application/json", ".map": "application/json",
    ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".webp": "image/webp",
    ".woff2": "font/woff2", ".woff": "font/woff", ".txt": "text/plain",
}
WEB_NOT_BUILT = ("The new web UI has not been built on this machine.\n"
                 "Build it with:  cd web && corepack pnpm install --frozen-lockfile && corepack pnpm run build\n"
                 "or set GTP_WEB_DIST to a directory containing a built index.html.\n"
                 "The JSON API under /api works without it.\n")


def web_file(rel):
    """Resolve rel inside WEB_DIST. Returns (path, ctype, cache_control), or None
    if the file does not exist, is not a regular file, or resolves outside the
    dist directory (path traversal, symlinks pointing out)."""
    root = os.path.realpath(WEB_DIST)
    full = os.path.realpath(os.path.join(root, rel))
    try:
        inside = os.path.commonpath([root, full]) == root
    except ValueError:                    # different drives on Windows
        inside = False
    if not inside or not os.path.isfile(full):
        return None
    ext = os.path.splitext(full)[1].lower()
    ctype = _WEB_TYPES.get(ext, "application/octet-stream")
    if os.path.basename(full) == "index.html":
        cache = "no-store"                # always pick up a rebuilt app
    elif os.path.relpath(full, root).replace(os.sep, "/").startswith("assets/"):
        cache = "public, max-age=31536000, immutable"   # Vite content-hashed names
    else:
        cache = "max-age=300"
    return full, ctype, cache


PRIVACY_HIDDEN_REASON = ("Location is hidden by the station's privacy setting. Sun, moon and sky "
                         "times would reveal the station's position, so they are not computed.")


def sidereal_for(cfg, site):
    """Local sidereal time under the privacy mode (LST − GST is the longitude)."""
    s, _mode = config.privacy_site(cfg, site)
    return astro.sidereal(s) if (s and astro.STATUS["available"]) else None


def _clock_label(dt, with_date=False):
    """'10:00 PM' / '10:00 PM · Oct 1, 2026 · ' without the glibc-only %-I/%-d."""
    s = f"{dt.hour % 12 or 12}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"
    return s + (f" · {dt.strftime('%b')} {dt.day}, {dt.year} · " if with_date else "")


def core_api():
    if DEMO_MODE:
        d = demo.core_api()
        cfg = config.load()
        d["location"] = config.displayed_location(cfg, DEMO_SITE)   # demo honors the privacy mode too
        d["gps"] = {**d["gps"], "sats": config.privacy_sats(cfg, d["gps"].get("sats", []))}
        if cfg.get("location_display") == "hidden":
            d["sidereal"] = None
        d["timezone"] = localtime.display_zone(cfg, DEMO_SITE)
        return d
    now = datetime.now(timezone.utc)
    trk = chrony.tracking()
    srcs = chrony.sources()
    snap = gps.snapshot()
    q = chrony.quality(trk)
    status = timing_chain.timing_status(trk, srcs, gnss=snap, refclocks=chrony.refclock_config())
    if timing_chain.SERVICE is not None and timing_chain.SERVICE.running():
        status = timing_chain.SERVICE.apply_boot_phase(status)   # ACQUIRING after boot
    cfg = config.load()
    site, provenance = (snap["live"], "live") if snap["live"] else \
        ((cfg.get("site"), "stored") if cfg.get("site") else (None, "none"))
    return {
        "epoch_ms": now.timestamp() * 1000,
        "utc": now.strftime("%Y-%m-%d %H:%M:%S.%f UTC"),
        "timing_status": status,
        "quality": q,
        "sources": srcs,
        "sourcestats": chrony.sourcestats(),
        "clients": chrony.clients(),
        "gps": {**{k: snap[k] for k in ("fix", "used", "visible", "tdop", "hdop",
                                        "last_fix", "last_fix_time", "stale", "data_age_s",
                                        "sky_stale", "sky_age_s")},
                "sats": config.privacy_sats(cfg, snap["sats"])},
        "location": config.displayed_location(cfg, snap["live"]),
        "survey": config.site_stats(cfg),
        "position_provenance": provenance,
        "sidereal": sidereal_for(cfg, site),
        # Local-time display zone. The surveyed site is preferred over a single live fix.
        "timezone": localtime.display_zone(cfg, cfg.get("site") or snap["live"]),
        "astro_available": astro.STATUS["available"],
        "astro_reason": astro.STATUS["reason"],     # why not, when unavailable; None when available
        "cpu_temp_c": system.cpu_temp(),
        "versions": {
            "app": __version__,
            "chrony": chrony.version(),
            "gpsd": snap.get("gpsd_version"),
            "receiver": snap.get("receiver"),
            "python": platform.python_version(),
        },
    }


def _obs_datetime(d, tzname, at):
    tz = ZoneInfo(tzname)
    if at == "now":
        return datetime.now(tz)
    m = re.match(r"^(\d{1,2}):(\d{2})", at or "")
    h, mi = (int(m.group(1)), int(m.group(2))) if m else (22, 0)
    return datetime(d.year, d.month, d.day, h, mi, tzinfo=tz)


def _astro_failure(e):
    """An astronomy calculation raised. Say so with the reason instead of a bare
    {"error": ...}, which the pages can't tell from "unavailable"; the traceback
    goes to the journal. Astronomy must never take the timing pages down."""
    traceback.print_exc()
    return {"available": False,
            "reason": f"Astronomy calculation failed ({e.__class__.__name__}: {str(e)[:200]}). "
                      "See journalctl -u gps-time-pi."}


# The almanac is the station's most expensive answer: on a Raspberry Pi 4 a full
# /api/almanac took about 15 s of CPU, and the legacy dashboard (since removed) asked
# for it on every 5 s refresh. While it runs, every other request (including /api/ping,
# which the browser uses to measure its round trip) waits behind it in the same
# Python process. The day-level parts depend only on the date, the zone and the
# (privacy-reduced) site, so they are computed once and kept; the sky snapshot
# is kept for a minute. Identical requests that arrive while one is being
# computed wait for that result instead of starting their own.
ALMANAC_DAY_TTL_S = 6 * 3600.0
ALMANAC_SKY_TTL_S = 60.0
_MEMO = {}
_MEMO_LOCK = threading.Lock()
_MEMO_INFLIGHT = {}
MEMO_MAX = 64


def sdr_payload():
    """/api/sdr: read only; at most one systemctl call every 5 s however many pages poll."""
    if DEMO_MODE:
        return demo.sdr_status()
    return memo(("sdr",), 5.0, sdr.status)


def websdr_payload():
    """/api/websdr: read only; at most one systemctl call every 5 s."""
    if DEMO_MODE:
        return demo.websdr_status()
    return memo(("websdr",), 5.0, websdr.status)


def feeders_payload():
    """/api/feeders: the feeders and the location-sharing list; read only."""
    if DEMO_MODE:
        return demo.feeders_status(config.load())
    cfg = config.load()
    st = memo(("feeders",), 5.0, lambda: feeders.status(cfg))
    return {**st, "sharing": feeders.location_sharing(cfg, st)}


def memo(key, ttl_s, build):
    """build() once per key per ttl_s; concurrent callers of the same key share one build."""
    while True:
        now = time.monotonic()
        with _MEMO_LOCK:
            hit = _MEMO.get(key)
            if hit and now - hit[0] < ttl_s:
                return hit[1]
            waiting = _MEMO_INFLIGHT.get(key)
            if waiting is None:
                done = threading.Event()
                _MEMO_INFLIGHT[key] = done
                break
        if not waiting.wait(120):
            return build()                           # the other build hung: don't wait forever
    try:
        value = build()
        with _MEMO_LOCK:
            if len(_MEMO) >= MEMO_MAX:
                oldest = min(_MEMO, key=lambda k: _MEMO[k][0])
                _MEMO.pop(oldest, None)
            _MEMO[key] = (time.monotonic(), value)
        return value
    finally:
        with _MEMO_LOCK:
            _MEMO_INFLIGHT.pop(key, None)
        done.set()


def almanac_api(qs):
    try:
        return _almanac_api(qs)
    except Exception as e:  # noqa: BLE001
        return _astro_failure(e)


def _almanac_api(qs):
    cfg = config.load()
    if cfg.get("location_display") == "hidden":
        return {"available": False, "reason": PRIVACY_HIDDEN_REASON, "location_display": "hidden"}
    try:
        d = _date.fromisoformat(qs.get("date", [""])[0])
    except ValueError:
        d = datetime.now(timezone.utc).date()
    if not astro.date_supported(d):
        return {"available": False,
                "reason": f"Date outside supported range {astro.DATE_MIN} to {astro.DATE_MAX}"}
    if DEMO_MODE:
        return {**demo.almanac_api(qs), "location_display": cfg.get("location_display", "exact")}
    if not astro.STATUS["available"]:
        return {"available": False, "reason": astro.STATUS["reason"]}
    tzname = qs.get("tz", ["UTC"])[0]
    if tzname not in available_timezones():
        tzname = "UTC"
    site, provenance = gps.observing_site()
    if site is None:
        return {"available": False,
                "reason": "No valid location is available (no GPS fix yet and no stored site)."}
    site, mode = config.privacy_site(cfg, site)     # rounded mode: compute from the rounded site only
    obs_dt = _obs_datetime(d, tzname, qs.get("at", ["now"])[0])

    one_day = __import__("datetime").timedelta(days=1)
    where = (round(site["lat"], 5), round(site["lon"], 5), site.get("alt_msl"), mode, tzname)

    def day(name, fn, dd):
        return memo(("almanac", name, dd.isoformat(), where), ALMANAC_DAY_TTL_S, lambda: fn(dd, site, tzname))
    sun = day("sun", astro.solar_day, d)
    sun_y = day("sun", astro.solar_day, d - one_day)
    sun_t = day("sun", astro.solar_day, d + one_day)
    dy, dt_ = day("deltas", astro.daylight_deltas, d)
    moon = day("moon", astro.lunar_day, d)
    nite = day("night", astro.night, d)
    # The sky map marks the target this request names (?target=, as /api/object reads q), never
    # another client's lookup: no server-global target (review GPS-030).
    tq = qs.get("target", [""])[0].strip()
    target = catalog.lookup(tq) if tq else None
    sky = memo(("almanac", "sky", obs_dt.strftime("%Y-%m-%dT%H:%M"), where, repr(target)), ALMANAC_SKY_TTL_S,
               lambda: astro.sky_snapshot(site, obs_dt, target))

    day_start = datetime(d.year, d.month, d.day, tzinfo=ZoneInfo(tzname))
    extras = memo(("solar-extras", obs_dt.strftime("%Y-%m-%dT%H:%M"), where), ALMANAC_SKY_TTL_S,
                  lambda: solar_extras.report(site, obs_dt, day_start, day_start + one_day, mode))
    age = None
    if provenance == "stored" and site.get("updated"):
        age = "last live fix " + str(site["updated"])
    def _neighbor(x):
        return {"sunrise": x.get("events", {}).get("sunrise"),
                "sunset": x.get("events", {}).get("sunset"),
                "noon": x.get("noon"),
                "daylight_s": x.get("daylight_s")} if x.get("available") else {}
    return {"available": True, "sun": sun, "moon": moon, "night": nite,
            "delta_yesterday": dy, "delta_tomorrow": dt_,
            "neighbors": {"yesterday": _neighbor(sun_y), "tomorrow": _neighbor(sun_t)},
            "sky": sky, "solar_extras": extras,
            "sky_when": _clock_label(obs_dt, with_date=True) + tzname,
            "position_provenance": provenance, "position_age": age,
            "location_display": mode}


def object_api(qs):
    try:
        return _object_api(qs)
    except Exception as e:  # noqa: BLE001
        return _astro_failure(e)


def _object_api(qs):
    q = qs.get("q", [""])[0]
    target = catalog.lookup(q)
    if target is None:
        return {"error": "unparsed"}
    cfg = config.load()
    if cfg.get("location_display") == "hidden":
        return {"available": False, "reason": PRIVACY_HIDDEN_REASON, "location_display": "hidden"}
    try:
        d = _date.fromisoformat(qs.get("date", [""])[0])
    except ValueError:
        d = datetime.now(timezone.utc).date()
    tzname = qs.get("tz", ["UTC"])[0]
    if tzname not in available_timezones():
        tzname = "UTC"
    if DEMO_MODE:   # synthetic; the demo's own clock (no IANA database needed on the desktop)
        when = demo._demo_when(qs, d, datetime.now().astimezone().tzinfo)
        return _object_labels(demo.object_api(target, d, when), target, when, cfg.get("location_display", "exact"))
    if not astro.STATUS["available"]:
        return {"available": False, "reason": astro.STATUS["reason"]}
    site, _prov = gps.observing_site()
    if site is None:
        return {"available": False, "reason": "No valid location is available."}
    site, mode = config.privacy_site(cfg, site)
    obs_dt = _obs_datetime(d, tzname, qs.get("at", ["now"])[0])

    rep = astro.object_report(target, d, site, tzname, obs_dt)
    if not rep.get("available"):
        return rep
    return _object_labels(rep, target, obs_dt, mode)


def _object_labels(rep, target, obs_dt, mode):
    if target["kind"] == "planet":
        rep["name"], rep["meta"], rep["emphasis"] = target["name"], "planet", "dark"
    elif target["kind"] == "fixed":
        rep["name"] = target["name"]
        rep["meta"] = target["type"] + (f", mag {target['mag']}" if target["mag"] is not None else "") \
            + (f", in {target['con']}" if target.get("con") else "") \
            + (f"; {target['note']}" if target.get("note") else "")
        rep["emphasis"] = "moonless" if target["deepsky"] else "dark"
    else:
        rep["name"] = f"RA {target['ra']:.4f}°, Dec {target['dec']:+.4f}° (J2000)"
        rep["meta"] = "coordinates"
        rep["emphasis"] = "both"
    rep["at_label"] = _clock_label(obs_dt)
    rep["location_display"] = mode
    return rep


def survey_api():
    """Position-survey convergence data for the History page: the persisted
    precision curve plus this session's fixes in meters around the mean."""
    import math
    cfg = config.load()
    site = cfg.get("site") or {}
    stats = config.site_stats(cfg)
    fixes = []
    if site.get("lat") is not None:
        mlat, mlon = site["lat"], site["lon"]
        k_lat = 111320.0
        k_lon = 111320.0 * max(math.cos(math.radians(mlat)), 0.01)
        for _t, la, lo in gps.recent_fixes():
            fixes.append([round((la - mlat) * k_lat, 2),
                          round((lo - mlon) * k_lon, 2)])
    return {"available": bool(site.get("history")),
            "history": site.get("history", []),
            "fixes": fixes, "stats": stats, "ingest": gps.ingest_status(),
            "persistence": config.persistence_status(),
            "note": None if site.get("history") else
                    "Survey history builds as 3D fixes arrive (about one per minute)."}


DEMO_SITE = {"lat": 38.9217, "lon": -77.0669, "alt_msl": 92.0, "alt_hae": 59.0}


def timing_chain_payload(qs):
    if DEMO_MODE:
        return demo.timing_chain(qs.get("scenario", ["pps_selected"])[0])
    return timing_chain.service().latest()


def stability_payload():
    if DEMO_MODE:
        return demo.stability()
    return timing_chain.service().stability.report()


SKY_HIDDEN_REASON = ("Location is hidden by the station's privacy setting. The Earth-shadow geometry and "
                     "satellite passes depend on the station's position, so they are not computed.")
_SKY_CACHE = {}
SKY_CACHE_S = 20.0


def _sky_site():
    """(site, mode, reason): the position sky calculations may use under the
    privacy mode, or (None, mode, why not)."""
    cfg = config.load()
    mode = cfg.get("location_display", "exact")
    if mode == "hidden":
        return None, mode, SKY_HIDDEN_REASON
    site = DEMO_SITE if DEMO_MODE else gps.observing_site()[0]
    if site is None:
        return None, mode, "No valid location is available (no GPS fix yet and no stored site)."
    site, mode = config.privacy_site(cfg, site)      # rounded mode: compute from the rounded site only
    return site, mode, None


def _sky_cached(key, build):
    """Keep one answer per distinct request for SKY_CACHE_S seconds (the geometry moves slowly)."""
    now = datetime.now(timezone.utc).timestamp()
    hit = _SKY_CACHE.get(key)
    if hit and 0 <= now - hit[0] < SKY_CACHE_S:
        return hit[1]
    if len(_SKY_CACHE) > 32:
        _SKY_CACHE.clear()
    value = build()
    _SKY_CACHE[key] = (now, value)
    return value


def _float_arg(qs, name, lo, hi):
    try:
        v = float(qs.get(name, [""])[0])
    except ValueError:
        return None
    return v if math.isfinite(v) and lo <= v <= hi else None


def shadow_payload(qs):
    site, mode, reason = _sky_site()
    if site is None:
        return {"available": False, "reason": reason, "location_display": mode}
    shell = shadow.valid_shell(qs.get("shell", ["550"])[0]) or 550.0
    az, alt = _float_arg(qs, "az", 0.0, 360.0), _float_arg(qs, "alt", 0.0, 90.0)
    query = (az, alt) if az is not None and alt is not None else None
    key = ("shadow", round(site["lat"], 3), round(site["lon"], 3), shell, query)
    rep = _sky_cached(key, lambda: shadow.report(site, datetime.now(timezone.utc), shell, query))
    return {**rep, "location_display": mode}


def satellites_payload(qs):
    site, mode, reason = _sky_site()
    if site is None:
        return {"available": False, "reason": reason, "location_display": mode}
    if DEMO_MODE:
        return {**demo.satellites(), "location_display": mode}
    try:
        norad = int(qs.get("sat", [""])[0])
    except ValueError:
        norad = None
    if norad is not None and not 0 < norad < 1_000_000_000:
        norad = None
    query = qs.get("q", [""])[0][:40]
    key = ("sat", round(site["lat"], 3), round(site["lon"], 3), norad, query)
    rep = _sky_cached(key, lambda: satellites.report(site, datetime.now(timezone.utc), norad, query))
    return {**rep, "location_display": mode}


def evidence_payload(qs):
    if DEMO_MODE:
        return demo.evidence(qs.get("id", [None])[0])
    store = timing_chain.service().evidence
    eid = qs.get("id", [None])[0]
    if eid is None:
        return store.index()
    doc = store.read(eid)
    return doc if doc is not None else {"available": False, "reason": f"no evidence file for {eid!r}"}


def oscillator_payload():
    if DEMO_MODE:
        return demo.oscillator()
    return timing_chain.service().oscillator.report()


def oscillator_log():
    return demo.oscillator_log() if DEMO_MODE else timing_chain.service().oscillator


def oscillator_export():
    """The profile export file (GET /api/oscillator/profile): no position, no raw serial."""
    if DEMO_MODE:
        receiver = {"driver": "u-blox", "firmware": "MAX-M8Q sample"}
    else:
        try:
            r = gps.snapshot().get("receiver") or {}
            receiver = {"driver": r.get("driver"), "firmware": r.get("firmware")}
        except Exception:  # noqa: BLE001
            receiver = None
    return oscillator_log().export(receiver=receiver, software_version=__version__)


def ntp_service_payload():
    if DEMO_MODE:
        return demo.ntp_service()
    svc = timing_chain.service()
    svc.latest()                      # make sure the counters have been read at least once
    return svc.ntp_service.report()


def references_payload(qs):
    if DEMO_MODE:
        return demo.references(qs.get("scenario", ["agree"])[0])
    svc = timing_chain.service()
    svc.latest()                      # make sure chrony has been read at least once
    return svc.references.report(qs.get("history", [None])[0])


def timescales_payload():
    now = datetime.now(timezone.utc).timestamp()
    if DEMO_MODE:
        return demo.timescales(now)
    raw = (timing_chain.service().latest().get("raw") or {}).get("tracking")
    leap = chrony.parse_tracking(raw).get("Leap status") if raw else None
    return timescales.report(now, chrony_leap=leap)


def diagnostics_text(qs):
    chain = timing_chain_payload(qs)
    cfg = config.load()
    live = DEMO_SITE if DEMO_MODE else gps.snapshot()["live"]
    text = timing_chain.diagnostic_snapshot(chain, config.displayed_location(cfg, live))
    # The opt-in sky-quality summary (sectors only; never in hidden mode).
    lines = skymap.diagnostic_lines(sky_map(), cfg)
    return text.rstrip("\n") + "\n\n" + "\n".join(lines) + "\n"


def sky_map():
    if DEMO_MODE:
        return demo.sky_map(lambda: config.load().get("location_display", "exact"))
    return skymap.service()


def sky_obstruction_payload():
    cfg = config.load()
    return skymap.payload(sky_map(), cfg.get("location_display", "exact"))


def capability_payload():
    """GET /api/capability: the station's capability record (capability.py). No exact position."""
    cfg = config.load()
    if DEMO_MODE:
        status = demo.core_api().get("timing_status")
        receiver = {"driver": "u-blox", "firmware": "MAX-M8Q sample"}
        site = DEMO_SITE
    else:
        snap = gps.snapshot()
        status = timing_chain.timing_status(chrony.tracking(), chrony.sources(), gnss=snap,
                                            refclocks=chrony.refclock_config())
        receiver = snap.get("receiver")
        site = cfg.get("site") or snap["live"]
    return capability.record(cfg, version=__version__, status=status, receiver=receiver,
                             sdr=sdr_payload(), site=site, sky=sky_map())


HOST_REFUSED = ("Host not allowed. Use the station's IP address or hostname, or add this "
                "name to GTP_ALLOWED_HOSTS (comma-separated) in the service environment.\n")
ADMIN_DISABLED = ("admin is disabled: no admin token is configured on the station "
                  "(create one with: sudo python3 -m gps_time_pi.admin_token)")
POST_ROUTES = ("/api/admin", "/api/setting", "/api/oscillator/profile", "/api/login", "/api/logout")
# The retired legacy pages (removed after v1.4.0): their paths redirect to the web UI.
LEGACY_PATHS = ("/legacy", "/almanac", "/history", "/admin", "/configure", "/zones")
MAX_BODY = 256000
ROUTE_MAX_BODY = {"/api/oscillator/profile": 2_000_000}   # a 90-day profile export


def auth_payload(authenticated, session=None):
    out = {"demo": DEMO_MODE, "auth_required": not DEMO_MODE,
           "admin_configured": security.admin_configured(),
           "authenticated": DEMO_MODE or authenticated}
    if session:
        out["session"] = {"expires_utc": datetime.fromtimestamp(session["expires"], timezone.utc).isoformat(timespec="seconds"),
                          "remembered": session["remembered"]}
    return out


class _HeadWriter:
    """wfile for a HEAD request: the status line and headers go out, the body doesn't."""

    def __init__(self, raw):
        self.raw = raw
        self.body = False

    def write(self, b):
        if self.body:
            return len(b)
        return self.raw.write(b)

    def flush(self):
        self.raw.flush()


class StationHTTPServer(ThreadingHTTPServer):
    """Bound connection threads and almanac work before they reach the pollers."""

    request_queue_size = 32
    MAX_CONNECTIONS = 32
    MAX_PER_CLIENT = 12
    ALMANAC_PER_MINUTE = 24
    ALMANAC_CLIENT_LIMIT = 256

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self._slots = threading.BoundedSemaphore(self.MAX_CONNECTIONS)
        self.almanac_slots = threading.BoundedSemaphore(2)
        self._lock = threading.Lock()
        self._clients = Counter()
        self._almanac_window = None
        self._almanac_requests = Counter()

    def process_request(self, request, client_address):
        address = client_address[0]
        with self._lock:
            allowed = self._clients[address] < self.MAX_PER_CLIENT and self._slots.acquire(False)
            if allowed:
                self._clients[address] += 1
        if not allowed:
            try:
                request.settimeout(0.1)
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nConnection: close\r\n"
                                b"Retry-After: 1\r\nContent-Length: 0\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._release(address)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(client_address[0])

    def _release(self, address):
        with self._lock:
            self._clients[address] -= 1
            if not self._clients[address]:
                del self._clients[address]
            self._slots.release()

    def allow_almanac(self, address):
        window = int(time.monotonic() // 60)
        with self._lock:
            if window != self._almanac_window:
                self._almanac_window = window
                self._almanac_requests.clear()
            if address not in self._almanac_requests and len(self._almanac_requests) >= self.ALMANAC_CLIENT_LIMIT:
                return False
            if self._almanac_requests[address] >= self.ALMANAC_PER_MINUTE:
                return False
            self._almanac_requests[address] += 1
            return True


class Handler(BaseHTTPRequestHandler):
    timeout = 10.0  # bound idle header/body reads on station connections

    def end_headers(self):
        # Security headers on every response, including send_error() pages. One strict CSP
        # for everything but the map pages (tar1090, skyaware978), which set their own (tar1090.csp_for).
        self.send_header("Content-Security-Policy", getattr(self, "_csp", None) or security.CSP_STRICT)
        for k, v in security.SECURITY_HEADERS.items():
            self.send_header(k, v)
        super().end_headers()
        if isinstance(self.wfile, _HeadWriter):
            self.wfile.body = True

    def do_HEAD(self):
        """HEAD: what GET would answer, headers only (Content-Length as for GET). GET routes change nothing."""
        raw = self.wfile
        self.wfile = _HeadWriter(raw)
        try:
            self.do_GET()
        finally:
            self.wfile = raw

    def _redirect(self, location, code=302):
        self.send_response(code)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _check_token(self, route):
        """True if the Authorization header holds the admin token. Otherwise this
        sends 429 (backoff active) or 401, logs the failure (never the token)
        and returns False."""
        ip = self.client_address[0]
        wait = security.THROTTLE.retry_after(ip)
        if wait > 0:
            security.log.warning("admin token attempt refused (backoff): ip=%s route=%s retry_after_s=%d",
                                 ip, route, math.ceil(wait))
            self._json({"ok": False, "error": "too many failed attempts; try again later"}, code=429,
                       headers={"Retry-After": str(math.ceil(wait))})
            return False
        header = self.headers.get("Authorization")
        if security.verify_authorization(header):
            security.THROTTLE.success(ip)
            return True
        if not header and security.session_from(self.headers.get("Cookie")):
            return True                   # signed in on the admin login page (POST /api/login)
        security.note_auth_failure(ip, route, header)
        self._json({"ok": False, "error": "admin token required"}, code=401,
                   headers={"WWW-Authenticate": 'Bearer realm="gps-time"'})
        return False

    def _login(self, body):
        """POST /api/login {"token": "...", "remember": bool}: the admin login page. The token is
        checked with the same backoff and logging as a Bearer header; it buys a signed cookie."""
        if DEMO_MODE:
            self._json({"ok": True, "simulated": True, "detail": "demo mode: no token needed"})
            return
        if not security.admin_configured():
            self._json({"ok": False, "error": ADMIN_DISABLED}, code=403)
            return
        ip = self.client_address[0]
        wait = security.THROTTLE.retry_after(ip)
        if wait > 0:
            self._json({"ok": False, "error": "too many failed attempts; try again later"}, code=429,
                       headers={"Retry-After": str(math.ceil(wait))})
            return
        token = body.get("token")
        header = f"Bearer {token.strip()}" if isinstance(token, str) and token.strip() else None
        if not security.verify_authorization(header):
            security.note_auth_failure(ip, "/api/login", header)
            self._json({"ok": False, "error": "wrong admin token"}, code=401)
            return
        security.THROTTLE.success(ip)
        remember = body.get("remember") is True
        cookie, exp = security.new_session(remember)
        security.log.info("admin signed in: ip=%s remembered=%s", ip, remember)
        self._json({"ok": True, "remembered": remember,
                    "expires_utc": datetime.fromtimestamp(exp, timezone.utc).isoformat(timespec="seconds")},
                   headers={"Set-Cookie": cookie})

    def _logout(self, body):
        """POST /api/logout {"all": bool}: this browser's cookie cleared; with all (signed in), a new
        session key signs every browser out."""
        if body.get("all") is True and not DEMO_MODE:
            if not security.admin_configured():
                self._json({"ok": False, "error": ADMIN_DISABLED}, code=403)
                return
            if not self._check_token("/api/logout"):
                return
            security.rotate_session_key()
            security.log.info("admin: every browser signed out (new session key): ip=%s", self.client_address[0])
        self._json({"ok": True, "all": body.get("all") is True, **({"simulated": True} if DEMO_MODE else {})},
                   headers={"Set-Cookie": security.SIGNED_OUT_COOKIE})

    def _send(self, body, ctype, code=200, cache=None, headers=None):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        charset = ctype.startswith("text") or "json" in ctype or ctype == "application/javascript"
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if charset else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache or ("no-store" if "json" in ctype or ctype.startswith("text/html") else "max-age=300"))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def _web(self, u):
        """Serve the built web UI under /app/. Unknown extensionless paths get
        index.html so client-side routes survive a reload."""
        if u.path == WEB_PREFIX.rstrip("/"):
            self.send_response(301)
            self.send_header("Location", WEB_PREFIX + (("?" + u.query) if u.query else ""))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if not os.path.isfile(os.path.join(WEB_DIST, "index.html")):
            self._send(WEB_NOT_BUILT, "text/plain", code=503)
            return
        rel = unquote(u.path[len(WEB_PREFIX):]) or "index.html"
        if "\x00" in rel:
            self.send_error(404)
            return
        hit = web_file(rel)
        if hit is None and "." not in rel.rsplit("/", 1)[-1]:
            hit = web_file("index.html")
        if hit is None:
            self.send_error(404)
            return
        full, ctype, cache = hit
        with open(full, "rb") as f:
            self._send(f.read(), ctype, cache=cache)

    def _map(self, rel, site="tar1090"):
        """An aircraft map: the decoder's data (receiver.json by the privacy mode), else the static page."""
        if rel.startswith("data/"):
            name = rel[len("data/"):]
            body = tar1090.data(name, config.load(), site=site)
            if body is not None:
                self._send(body, "application/json")
            elif site == "tar1090" and tar1090.DATA_RE.fullmatch(name) and tar1090.installed(site):
                empty = json.dumps({"now": time.time(), "messages": 0, "aircraft": []})
                self._send(empty, "application/json", headers={"X-GPS-Time-Decoder": "no-data"})
            else:
                self.send_error(404)
            return
        if not tar1090.installed(site):
            if site == "tar1090":
                msg = ("The aircraft map (tar1090) is not installed. It comes with the SDR stack's 1090 MHz role: "
                       "sudo GTP_SDR=1 GTP_SDR_1090_SERIAL=<serial> bash install.sh (docs/deploy/sdr-stack.md).\n")
            else:
                msg = ("The 978 MHz map (skyaware978) is not installed. It comes with the SDR stack's 978 MHz role: "
                       "sudo GTP_SDR=1 GTP_SDR_978_SERIAL=<serial> bash install.sh (docs/deploy/sdr-stack.md).\n")
            self._send(msg, "text/plain", code=503)
            return
        hit = tar1090.static(rel, site)
        if hit is None:
            self.send_error(404)
            return
        full, ctype = hit
        with open(full, "rb") as f:
            body = f.read()
        if ctype == "text/html":
            self._csp = tar1090.csp_for(body)
        if tar1090.gzipped(rel, body):
            # The aircraft database files are stored gzipped; tar1090's own server config sends
            # them as Content-Encoding: gzip, and its loader expects the browser to inflate them.
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=86400")
            self.end_headers()
            self.wfile.write(body)
            return
        self._send(body, ctype, cache="no-cache")

    def _json(self, obj, code=200, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _host_ok(self):
        if security.host_allowed(self.headers.get("Host")):
            return True
        self._send(HOST_REFUSED, "text/plain", code=403)
        return False

    def do_GET(self):
        self._csp = None                  # per request: a kept-alive connection serves several
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        p = u.path
        if not self._host_ok():
            return
        try:
            if p in ("/api/admin", "/api/setting"):
                # State changes are POST-only (GPS-014): a GET can be triggered by any page.
                self._json({"ok": False, "error": "method not allowed: use POST with a JSON body"},
                           code=405, headers={"Allow": "POST"})
            elif p == "/api/auth":
                # A sent token is checked with the same logging/backoff as POSTs, so
                # this read-only route can't be used to guess tokens faster.
                if self.headers.get("Authorization") and not DEMO_MODE and security.admin_configured():
                    if self._check_token("/api/auth"):
                        self._json(auth_payload(True))
                else:
                    session = None if DEMO_MODE else security.session_from(self.headers.get("Cookie"))
                    self._json(auth_payload(bool(session), session))
            elif p == WEB_PREFIX.rstrip("/") or p.startswith(WEB_PREFIX):
                self._web(u)
            elif p == "/" or p in LEGACY_PATHS:
                self._redirect(WEB_PREFIX + (("?" + u.query) if u.query else ""))
            elif p == "/api/system":
                self._json(demo.system_diagnostics() if DEMO_MODE else system.diagnostics())
            elif p == "/time":
                self._send(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f UTC\n"),
                           "text/plain")
            elif p == "/api":
                self._json(core_api())
            elif p == "/api/ping":
                t2 = datetime.now(timezone.utc).timestamp() * 1000
                # Keep the endpoint tiny: the browser uses t2/t3 as the server side
                # of an NTP-like four timestamp exchange.
                t3 = datetime.now(timezone.utc).timestamp() * 1000
                self._json({"server_receive_epoch_ms": t2, "server_send_epoch_ms": t3})
            elif p == "/api/almanac":
                guard = getattr(self.server, "allow_almanac", None)
                if guard is not None and not guard(self.client_address[0]):
                    self._json({"available": False, "reason": "Almanac request limit reached"},
                               code=429, headers={"Retry-After": "60"})
                else:
                    slots = getattr(self.server, "almanac_slots", None)
                    if slots is not None and not slots.acquire(False):
                        self._json({"available": False, "reason": "Almanac is busy"},
                                   code=503, headers={"Retry-After": "2"})
                    else:
                        try:
                            self._json(almanac_api(qs))
                        finally:
                            if slots is not None:
                                slots.release()
            elif p == "/api/object":
                self._json(object_api(qs))
            elif p == "/api/history":
                # The whole tracking log is parsed for this; once a minute is enough.
                self._json(demo.history() if DEMO_MODE else memo(("history",), 60.0, chrony.history))
            elif p == "/api/timing-chain":
                self._json(timing_chain_payload(qs))
            elif p == "/api/stability":
                self._json(stability_payload())
            elif p == "/api/shadow":
                self._json(shadow_payload(qs))
            elif p == "/api/sky-transits":
                cfg = config.load()
                mode = cfg.get("location_display", "exact")
                site = aircraft_transits.observer_site(cfg)
                if mode == "hidden":
                    self._send("", "text/plain", code=204, cache="no-store")
                    return
                if DEMO_MODE or site is None:
                    self._json({"available": False, "reason": "Forecast needs a live surveyed station."})
                    return
                sat = _float_arg(qs, "sat", 1, 999999999)
                if sat is None or not sat.is_integer():
                    self._json({"available": False, "reason": "Choose a NORAD catalogue number."}, code=400)
                    return
                camera = tuple(_float_arg(qs, field, lo, hi) for field, lo, hi in (
                    ("az", 0, 360), ("alt", 0, 90), ("fov", 0.1, 90)
                ))
                if any(field in qs for field in ("az", "alt", "fov")) and None in camera:
                    self._json({"available": False, "reason": "Supply valid azimuth, altitude and field diameter."}, code=400)
                    return
                slots = getattr(self.server, "almanac_slots", None)
                if slots is not None and not slots.acquire(False):
                    self._json({"available": False, "reason": "Sky calculations are busy."}, code=503)
                    return
                try:
                    result = sky_transits.satellite_report(site, datetime.now(timezone.utc), int(sat),
                                                          camera if None not in camera else None)
                finally:
                    if slots is not None:
                        slots.release()
                latest = config.load()
                if latest.get("location_display") == "hidden":
                    self._send("", "text/plain", code=204, cache="no-store")
                elif aircraft_transits.observer_site(latest) != site:
                    self._json({"available": False, "reason": "Station location changed; refresh the forecast."})
                else:
                    self._json(result)
            elif p == "/api/satellites":
                self._json(satellites_payload(qs))
            elif p == "/api/evidence":
                self._json(evidence_payload(qs))
            elif p == "/api/oscillator":
                self._json(oscillator_payload())
            elif p == "/api/oscillator/profile":
                doc = oscillator_export()
                day = (doc.get("exported_utc") or "")[:10]
                self._json(doc, headers={"Content-Disposition":
                                         f'attachment; filename="oscillator-profile-{day}.json"'})
            elif p == "/api/ntp-service":
                self._json(ntp_service_payload())
            elif p == "/api/references":
                self._json(references_payload(qs))
            elif p == "/api/timescales":
                self._json(timescales_payload())
            elif p == "/api/sky-obstruction":
                self._json(sky_obstruction_payload())
            elif p == "/api/capability":
                self._json(capability_payload())
            elif p == "/api/diagnostics":
                self._send(diagnostics_text(qs), "text/plain")
            elif p == "/api/survey":
                self._json(survey_api())
            elif p == "/api/modules":
                cfg = config.load()
                self._json(modsettings.listing(cfg, readiness=sdr.readiness(sdr_payload(), cfg)))
            elif p == "/api/sdr":
                self._json(sdr_payload())
            elif p == "/api/websdr":
                self._json(websdr_payload())
            elif p == "/api/clips":
                self._json(demo.clips_status() if DEMO_MODE else clips.status())
            elif p == "/api/clips/file":
                if DEMO_MODE:
                    self.send_error(404)
                else:
                    try:
                        fname, ctype, body = clips.file_for(qs.get("name", [""])[0], qs.get("ext", [""])[0])
                    except clips.ClipError:
                        self.send_error(404)
                    else:
                        self.send_response(200)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(len(body)))
                        self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(body)
            elif p == "/api/feeders":
                self._json(feeders_payload())
            elif p == "/api/time-quality":
                self._json(demo.time_quality() if DEMO_MODE else memo(("timequality",), 5.0, timequality.current))
            elif p == "/api/airband":
                self._json(demo.airband_status(config.load()) if DEMO_MODE else airband.status(config.load()))
            elif p == "/api/aircraft-transits":
                cfg = config.load()
                mode = cfg.get("location_display", "exact")
                if mode == "hidden":
                    self._send("", "text/plain", code=204, cache="no-store")
                elif mode != "exact":
                    self._json({"available": False, "reason": "Transit forecasts need exact location mode."})
                elif DEMO_MODE:
                    self._json({"available": False, "reason": "Forecasts require a live station."})
                elif (site := aircraft_transits.observer_site(cfg)) is None:
                    self._json({"available": False, "reason": "A station survey with ellipsoid height is required."})
                else:
                    coordinates = tuple(site[key] for key in ("lat", "lon", "alt_hae"))
                    result = memo(("aircraft-transits", mode, coordinates), 3.0,
                                  lambda: aircraft_transits.predict(site, time.time()))
                    latest = config.load()
                    if latest.get("location_display") == "hidden":
                        self._send("", "text/plain", code=204, cache="no-store")
                    elif latest.get("location_display", "exact") != "exact":
                        self._json({"available": False, "reason": "Transit forecasts need exact location mode."})
                    elif aircraft_transits.observer_site(latest) != site:
                        self._json({"available": False, "reason": "Station location changed; refresh the forecast."})
                    else:
                        self._json(result)
            elif p == "/api/aircraft-map":
                # Paused only for the map whose dongle the web SDR is running on.
                active = None if DEMO_MODE else websdr.unit_active()
                band = sdr.websdr_band()
                self._json(tar1090.status(config.load(), websdr_active=active and band == "1090",
                                          websdr_978=active and band == "978"))
            elif p in (tar1090.PREFIX.rstrip("/"), tar1090.SKY_PREFIX.rstrip("/")):
                self._redirect(p + "/", 301)
            elif p.startswith(tar1090.PREFIX):
                self._map(unquote(p[len(tar1090.PREFIX):]), "tar1090")
            elif p.startswith(tar1090.SKY_PREFIX):
                self._map(unquote(p[len(tar1090.SKY_PREFIX):]), "skyaware978")
            else:
                self.send_error(404)
        except BrokenPipeError:
            pass
        except Exception as e:  # noqa: BLE001
            try:
                self._json({"error": str(e)})
            except Exception:  # noqa: BLE001
                pass

    def do_POST(self):
        """State-changing requests (GPS-014, GPS-017, GPS-019). Checks, in order:
        Host allowlist -> route -> Origin (same-origin or GTP_ALLOWED_ORIGINS) ->
        Content-Type application/json -> body size -> admin token (not in demo)."""
        p = urlparse(self.path).path
        # Close on early refusal, since its body has not been consumed.
        connection_mode = self.close_connection
        self.close_connection = True
        if not self._host_ok():
            return
        if p not in POST_ROUTES:
            self.send_error(404)
            return
        if not security.origin_allowed(self.headers.get("Origin"), self.headers.get("Host")):
            self._json({"ok": False, "error": "cross-origin request refused"}, code=403)
            return
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            self._json({"ok": False, "error": "Content-Type must be application/json"}, code=415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        cap = ROUTE_MAX_BODY.get(p, MAX_BODY)
        if not 0 < length <= cap:
            self._json({"ok": False, "error": f"request body must be 1..{cap} bytes of JSON"}, code=400)
            return
        raw = self.rfile.read(length)
        if len(raw) != length:
            self._json({"ok": False, "error": "incomplete request body"}, code=400)
            return
        self.close_connection = connection_mode
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._json({"ok": False, "error": "invalid JSON"}, code=400)
            return
        if not isinstance(body, dict):
            self._json({"ok": False, "error": "JSON body must be an object"}, code=400)
            return
        if p == "/api/login":
            self._login(body)
            return
        if p == "/api/logout":
            self._logout(body)
            return
        open_action = p == "/api/admin" and body.get("action") in system.OPEN_ACTIONS
        if not DEMO_MODE and not open_action:
            if not security.admin_configured():
                self._json({"ok": False, "error": ADMIN_DISABLED}, code=403)
                return
            if not self._check_token(p):
                return
        try:
            if p == "/api/oscillator/profile":
                # Import: only a file from this board joins the fit (oscillator.Log.import_profile).
                res = oscillator_log().import_profile(body, dry_run=DEMO_MODE)
                self._json(res, code=200 if res.get("ok") else 400)
            elif p == "/api/admin":
                action = body.get("action")
                if DEMO_MODE:
                    # Never touch the host from demo mode (GPS-019).
                    known = action in system.ADMIN_ACTIONS
                    self._json({"ok": known, "action": action, "simulated": True,
                                "detail": f"demo mode: {action} was not executed" if known else "unknown action"})
                else:
                    self._json(system.admin(action))
            elif p == "/api/setting":
                mode = body.get("location_display")
                if mode in ("exact", "rounded", "hidden"):
                    cfg = config.load()
                    cfg["location_display"] = mode
                    config.save(cfg)
                    # Hidden: nothing may go on sharing the exact location (PiAware MLAT goes off).
                    mlat_off = feeders.privacy_hidden() if mode == "hidden" and not DEMO_MODE else False
                    if not DEMO_MODE:
                        # Airband bookmarks: their distances and nearby facilities place the station.
                        try:
                            airband.privacy_changed(mode)
                        except OSError as e:
                            security.log.warning("airband bookmarks not reduced to %s mode: %s", mode, e)
                    _MEMO.pop(("feeders",), None)
                    self._json({"ok": True, "location_display": mode, **({"mlat_turned_off": True} if mlat_off else {})})
                elif "timezone" in body:
                    # Display only: the system clock and every API timestamp stay on UTC.
                    tz = body.get("timezone") or None
                    if tz is not None and not localtime.valid_zone(tz):
                        self._json({"ok": False, "error": "unknown time zone (expected an IANA name such as "
                                                          "America/New_York, or null for automatic)"}, code=400)
                    else:
                        cfg = config.load()
                        cfg["timezone"] = tz
                        config.save(cfg)
                        self._json({"ok": True, "timezone": tz})
                elif "sky_quality_share" in body:
                    # Opt-in: the sky-quality summary in the capability record and the diagnostics export.
                    share = body.get("sky_quality_share")
                    if not isinstance(share, bool):
                        self._json({"ok": False, "error": "sky_quality_share must be true or false"}, code=400)
                    else:
                        cfg = config.load()
                        cfg["sky_quality_share"] = share
                        config.save(cfg)
                        self._json({"ok": True, "sky_quality_share": share})
                elif "clip" in body or "clip_delete" in body:
                    # Clip recording: the recorder unit does the work (polkit: start of that unit only).
                    if DEMO_MODE:
                        self._json({"ok": True, "simulated": True, "detail": "demo: nothing was recorded"})
                    else:
                        try:
                            res = clips.request(body["clip"]) if "clip" in body else clips.delete(body["clip_delete"])
                        except clips.ClipError as e:
                            self._json({"ok": False, "error": str(e)}, code=e.code)
                        else:
                            self._json(res)
                elif "feeder" in body:
                    # Opt-in feeders: admin token (checked above) and a typed confirmation to turn one on.
                    cfg = config.load()
                    if DEMO_MODE:
                        self._json(demo.feeder_apply(cfg, body))
                    else:
                        try:
                            res = feeders.apply(cfg, body)
                        except feeders.FeederError as e:
                            self._json({"ok": False, "error": str(e)}, code=e.code)
                        else:
                            _MEMO.pop(("feeders",), None)
                            self._json(res)
                elif body.get("reset_site") is True:
                    config.reset_site()
                    self._json({"ok": True, "reset_site": True})
                elif modsettings.MASTER in body or "module" in body:
                    # Experimental modules: the switch, then each module by itself (modkit/settings.py).
                    cfg = config.load()
                    try:
                        result = modsettings.apply(cfg, body)
                    except modsettings.SettingError as e:
                        self._json({"ok": False, "error": str(e)}, code=e.code)
                    else:
                        config.save(cfg)
                        self._json(result)
                else:
                    self._json({"ok": False, "error": "expected location_display, timezone, sky_quality_share, "
                                                      "reset_site, feeder, clip, clip_delete, modules_experimental or module"}, code=400)
            else:
                self.send_error(404)
        except Exception as e:  # noqa: BLE001
            self._json({"ok": False, "error": str(e)})

    def log_message(self, *args):
        pass


def main():
    # Warnings (failed admin-token attempts) go to stderr, i.e. the systemd journal.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(levelname)s %(name)s: %(message)s")
    # Flush survey/config state on SIGTERM (systemctl stop/restart, reboot).
    config.install_signal_handlers()
    if not DEMO_MODE:
        # GNSS sampling and survey ingestion run on their own schedule,
        # independent of how many pages or API clients are polling.
        gps.add_sky_listener(skymap.service().observe)   # the learned sky-obstruction map
        gps.start_collector()
        timing_chain.service().start()
        # The web SDR's usage log: PPS phases from the poller, CPU and temperature every 10 s.
        timing_chain.service().pps_listeners.append(websdr.service().add_pps)
        websdr.service().start()
    with StationHTTPServer((BIND, PORT), Handler) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    main()
