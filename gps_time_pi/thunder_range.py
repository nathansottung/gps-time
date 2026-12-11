"""Modeled one-station acoustic range from a paired flash and thunder."""

from math import isfinite

from .labels import q


def estimate(flash_utc_ns, thunder_utc_ns, temperature_c, pairing_uncertainty_s):
    """Estimate slant range in still air from a caller-associated event pair.

    The uncertainty contribution represents only the supplied timing error.
    Atmospheric variation and the flash/thunder source geometry are unmodeled.
    """
    if type(flash_utc_ns) is not int or type(thunder_utc_ns) is not int:
        raise TypeError("event times must be integer UTC nanoseconds")
    delay_s = (thunder_utc_ns - flash_utc_ns) / 1e9
    if not 0 < delay_s <= 120:
        raise ValueError("flash-to-thunder delay must be within 120 seconds")
    if not isfinite(temperature_c) or not -50 <= temperature_c <= 60:
        raise ValueError("temperature is outside the supported model range")
    if not isfinite(pairing_uncertainty_s) or pairing_uncertainty_s < 0:
        raise ValueError("pairing uncertainty must be nonnegative and finite")
    sound_speed_m_s = 331.3 + 0.606 * temperature_c
    return {
        "range": q(sound_speed_m_s * delay_s, "m", "modeled"),
        "timing_uncertainty": q(sound_speed_m_s * pairing_uncertainty_s, "m", "modeled"),
    }
