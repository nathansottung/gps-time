import unittest

from coordinator.gps_time_coordinator.clock_fit import fit_clock


class ClockFitTests(unittest.TestCase):
    def test_offset_and_error(self):
        offset, formal_error, residual = fit_clock([
            (12e-6, 10e-6, 1e-6),
            (8e-6, 6e-6, 1e-6),
            (20e-6, 14e-6, 10e-6),
        ])
        self.assertAlmostEqual(offset, 2e-6, delta=3e-8)
        self.assertAlmostEqual(formal_error, 1e-6 / (2.01 ** 0.5))
        self.assertGreater(residual, formal_error)
        with self.assertRaises(ValueError):
            fit_clock([(12e-6, 10e-6, 0)])
