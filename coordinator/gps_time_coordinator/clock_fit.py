"""Fit node clock offsets from arrivals with known propagation delays."""

from math import isfinite, sqrt
from statistics import fmean


def fit_clock(samples):
    """Return (clock offset s, formal standard error s, residual RMS s).

    Each sample contains a measured arrival difference, the modeled arrival
    difference in the same direction, and a positive 1-sigma uncertainty.
    The formal error assumes independent, unbiased sample errors.
    """
    residuals, uncertainties = [], []
    for observed, modeled, sigma in samples:
        if not all(isfinite(value) for value in (observed, modeled, sigma)) or sigma <= 0:
            raise ValueError("clock input must be finite with positive uncertainty")
        residuals.append(observed - modeled)
        uncertainties.append(sigma)
    if len(residuals) < 2:
        raise ValueError("two or more reference samples required")
    scale = min(uncertainties)
    weights = [(scale / sigma) ** 2 for sigma in uncertainties]
    total_weight = sum(weights)
    offset = sum(weight * value for weight, value in zip(weights, residuals)) / total_weight
    rms = sqrt(fmean([(value - offset) ** 2 for value in residuals]))
    return offset, scale / sqrt(total_weight), rms
