"""Offline arrival picking, bounded correlation and grid-based event location."""

from math import isfinite, sqrt
from statistics import fmean


def pick(samples, threshold):
    """Return the first sample index with magnitude at or above threshold."""
    if not isfinite(threshold) or threshold <= 0:
        raise ValueError("threshold must be finite and positive")
    return next((index for index, sample in enumerate(samples) if abs(sample) >= threshold), None)


def correlate(reference, target, max_lag, min_overlap=4):
    """Return (lag, Pearson coefficient), with positive lag for a delayed target."""
    if max_lag < 0 or min_overlap < 3:
        raise ValueError("invalid correlation bounds")
    first_lag = max(-max_lag, min_overlap - len(reference))
    last_lag = min(max_lag, len(target) - min_overlap)
    best = None
    for lag in range(first_lag, last_lag + 1):
        start = max(0, -lag)
        stop = min(len(reference), len(target) - lag)
        left = reference[start:stop]
        right = target[start + lag:stop + lag]
        left_mean, right_mean = fmean(left), fmean(right)
        centered = [(a - left_mean, b - right_mean) for a, b in zip(left, right)]
        left_power = sum(a * a for a, _ in centered)
        right_power = sum(b * b for _, b in centered)
        if not left_power or not right_power:
            continue
        score = sum(a * b for a, b in centered) / sqrt(left_power * right_power)
        if isfinite(score) and (best is None or (score, -abs(lag)) > (best[1], -abs(best[0]))):
            best = lag, score
    return best


def locate(arrivals, candidates, travel_time):
    """Fit (position, origin time, RMS residual) over a supplied search grid.

    Arrivals maps receiver IDs to seconds on the same clock. The propagation
    model takes a candidate position and a receiver ID and returns seconds.
    """
    if len(arrivals) < 3 or any(not isfinite(time) for time in arrivals.values()):
        raise ValueError("at least three finite arrivals are required")
    reference = min(arrivals.values())
    best = None
    for position in candidates:
        delays = [travel_time(position, receiver) for receiver in arrivals]
        if any(not isfinite(delay) or delay < 0 for delay in delays):
            raise ValueError("propagation delays must be finite and nonnegative")
        offsets = [time - reference - delay for time, delay in zip(arrivals.values(), delays)]
        origin_offset = fmean(offsets)
        residual = sqrt(fmean([(offset - origin_offset) ** 2 for offset in offsets]))
        if best is None or residual < best[2]:
            best = position, reference + origin_offset, residual
    return best
