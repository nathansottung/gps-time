"""Bounded RAM history of observed PPS state between timing samples."""

from collections import deque
from datetime import datetime, timezone

WINDOW_S = 7 * 86400
MAX_SAMPLE_GAP_S = 5
MAX_INTERVALS = 2048
PRESENT = {"HEALTHY", "DEGRADED"}
ABSENT = {"LOST", "NO_EVENTS"}


def _utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def _state(chain):
    pulse = chain["pps"]["pulse_health"]
    gnss = chain["gnss"]["nav_time_solution"]
    mode = chain["status"]["code"]
    availability = True if pulse in PRESENT else (False if pulse in ABSENT else None)
    if mode == "NETWORK_FAILOVER":
        return "network_failover", availability
    if mode == "HOLDOVER":
        return "holdover", availability
    if pulse in PRESENT and mode != "GPS_PPS" and chain["chrony"].get("pps_status") in {
        "ACCEPTED", "NOT_CONFIGURED", "NOT_VISIBLE", "VISIBLE_NO_SAMPLES", "REJECTED"
    }:
        return "pps_not_selected", availability
    if gnss == "OK" and pulse == "HEALTHY":
        return "gnss_pps_healthy", availability
    if gnss == "OK" and pulse in ABSENT:
        return "gnss_healthy_pps_failed", availability
    if gnss == "FAILED" and pulse in ABSENT:
        return "gnss_pps_failed", availability
    return "unknown", availability


class History:
    def __init__(self):
        self._last = None
        self._intervals = deque(maxlen=MAX_INTERVALS)

    def observe(self, epoch, chain):
        state, available = _state(chain)
        if self._last is not None:
            start, previous, was_available = self._last
            if epoch < start:
                self._intervals.clear()  # UTC clock step: avoid overlapping inferred observations
            elif epoch > start:
                if epoch - start > MAX_SAMPLE_GAP_S:
                    previous, was_available = "unknown", None
                if self._intervals and self._intervals[-1][1:] == (start, previous, was_available):
                    start = self._intervals.pop()[0]
                self._intervals.append((start, epoch, previous, was_available))
        self._last = (epoch, state, available)

    def view(self, events):
        if self._last is None:
            return None
        now, _, current_available = self._last
        start = now - WINDOW_S
        intervals = [(max(start, a), b, state, avail) for a, b, state, avail in self._intervals if b > start]
        known = sum(b - a for a, b, _, avail in intervals if avail is not None)
        unavailable = sum(b - a for a, b, _, avail in intervals if avail is False)
        uptime = 0
        if current_available:
            for a, b, _, available in reversed(intervals):
                if not available:
                    break
                uptime += b - a
        outages = [row for row in events if row["start_epoch"] <= now]
        outages.sort(key=lambda row: row["start_epoch"], reverse=True)
        durations = [row["duration_s"] if row.get("duration_s") is not None
                     else now - row["start_epoch"] for row in outages]
        return {
            "current_uptime_s": round(uptime, 1) if current_available else None,
            "last_outage_s": durations[0] if durations else None,
            "longest_outage_s": max(durations, default=None),
            "outages_24h": sum(row["start_epoch"] > now - 86400 for row in outages),
            "outages_7d": sum(row["start_epoch"] > start for row in outages),
            "availability_pct": round(100 * (known - unavailable) / known, 2) if known else None,
            "observed_s": round(known, 1),
            "unavailable_s": round(unavailable, 1) if known else None,
            "timeline": [{"start_utc": _utc(a), "end_utc": _utc(b), "state": state}
                         for a, b, state, _ in reversed(intervals[-60:])],
        }
