import unittest
from math import dist

from coordinator.gps_time_coordinator.mlat import locate_horizontal, propagation, reference_residuals


class MlatTests(unittest.TestCase):
    def test_receiver_counts(self):
        stations = {"a": (0, 0, 0), "b": (100, 0, 0), "c": (0, 100, 0)}
        reference = (26, 38, 20)
        arrivals = {name: propagation(reference, point) for name, point in stations.items()}
        self.assertEqual(reference_residuals({"a": arrivals["a"]}, stations, reference), ())
        pair = {"a": arrivals["a"], "b": arrivals["b"] + 5e-8}
        (station, residual), = reference_residuals(pair, stations, reference)
        self.assertEqual(station, "b")
        self.assertAlmostEqual(residual, 5e-8, places=12)
        grid = ((x, y, 20) for x in range(0, 101, 2) for y in range(0, 101, 2))
        position, _, residual = locate_horizontal(arrivals, stations, grid)
        self.assertLessEqual(dist(reference, position), 2)
        self.assertLess(residual, 1e-10)
