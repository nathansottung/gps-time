"""Read a current, local weather observation without network or sensor privileges."""

import json
from pathlib import Path
from threading import Event

from gps_time_pi.labels import q
from gps_time_pi.modkit import Observation, Source

FIELDS = {
    "temperature_c": (-95, 70, "°C"),
    "humidity_pct": (0, 100, "%"),
    "pressure_hpa": (300, 1200, "hPa"),
}


def read_sample(path, now_ns):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(8193)
        row = json.loads(raw) if len(raw) <= 8192 else None
    except (OSError, ValueError):
        return None
    if not isinstance(row, dict):
        return None
    timestamp = row.get("time_ns")
    if type(timestamp) is not int or not 0 <= now_ns - timestamp <= 120 * 10**9:
        return None
    values = {}
    for key, (lo, hi, unit) in FIELDS.items():
        value = row.get(key)
        if type(value) in (int, float) and lo <= value <= hi:
            values[key] = q(value, unit, "observed")
    return (timestamp, values) if values else None


class WeatherSource(Source):
    def __init__(self):
        self._stop = Event()

    def stop(self):
        self._stop.set()

    def start(self, ctx):
        demo = bool(ctx.config.get("demo"))
        path = ctx.config.get("snapshot_path", "/run/gps-time-weather/weather.json")
        last = None
        while not self._stop.is_set():
            now = ctx.now_ns()
            if demo:
                fixture = Path(__file__).resolve().parents[1] / "fixtures" / "sample.json"
                sample = read_sample(fixture, 1796904000000000000)
            else:
                sample = read_sample(path, now)
            if sample and sample[0] != last:
                last, values = sample
                ctx.emit(Observation(time_ns=last, source="source-weather", values=values,
                                     timing=ctx.timing_quality()))
            if demo:
                return
            self._stop.wait(max(5, min(600, float(ctx.config.get("interval_s", 15)))))
