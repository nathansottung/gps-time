"""Offline checks for synchronized aircraft arrival observations."""

from math import dist, isfinite

from .event_analysis import locate

LIGHT_SPEED_M_S = 299_792_458


def propagation(point, station):
    return dist(point, station) / LIGHT_SPEED_M_S


def reference_residuals(arrivals, stations, reference):
    """Return (station ID, observed minus expected TDOA in seconds) pairs.

    The reference point and station positions share a Cartesian metre frame.
    One station permits no differential consistency check.
    """
    if len(arrivals) < 2:
        return ()
    if any(not isfinite(time) for time in arrivals.values()):
        raise ValueError("arrival times must be finite")
    anchor = next(iter(arrivals))
    anchor_travel = propagation(reference, stations[anchor])
    return tuple(
        (station, (observed - arrivals[anchor]) -
         (propagation(reference, stations[station]) - anchor_travel))
        for station, observed in arrivals.items() if station != anchor
    )


def locate_horizontal(arrivals, stations, candidates):
    """Fit synchronized arrivals over a fixed-altitude grid in metres."""
    return locate(arrivals, candidates, lambda point, station: propagation(point, stations[station]))
