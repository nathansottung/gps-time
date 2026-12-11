import unittest
from math import dist

from coordinator.gps_time_coordinator.event_analysis import correlate, locate, pick


class EventAnalysisTests(unittest.TestCase):
    def test_pick_and_lag(self):
        signal = (0, 0, 1, 5, -2, 3, 0, 0, 0)
        delayed = (0, 0, *signal)
        self.assertEqual(pick(signal, 4), 3)
        self.assertIsNone(pick(signal, 6))
        lag, coefficient = correlate(signal, delayed, 3)
        self.assertEqual(lag, 2)
        self.assertAlmostEqual(coefficient, 1)
        self.assertEqual(correlate(delayed, signal, 3)[0], -2)
        self.assertIsNone(correlate([0] * 10, [0] * 10, 4))

    def test_locate_with_noisy_arrivals(self):
        sites = {"a": (0, 0), "b": (100, 0), "c": (0, 100), "d": (100, 100)}
        truth = (42, 62)

        def model(point, receiver):
            return dist(point, sites[receiver]) / 343

        arrivals = {site: 100 + model(truth, site) + index * 0.00005
                    for index, site in enumerate(sites)}
        grid = ((x, y) for x in range(0, 101, 2) for y in range(0, 101, 2))
        point, origin, residual = locate(arrivals, grid, model)
        self.assertLessEqual(dist(point, truth), 2)
        self.assertAlmostEqual(origin, 100, places=3)
        self.assertLess(residual, 0.0001)
