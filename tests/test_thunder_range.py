import unittest

from gps_time_pi.thunder_range import estimate


class ThunderRangeTests(unittest.TestCase):
    def test_modeled_range_from_integer_timestamps(self):
        epoch = 1_800_000_000_000_000_000
        result = estimate(epoch, epoch + 3_000_000_000, 20, 0.25)
        self.assertAlmostEqual(result["range"]["value"], 1030.26)
        self.assertAlmostEqual(result["timing_uncertainty"]["value"], 85.855)
        self.assertEqual(result["range"]["provenance"], "modeled")

    def test_refuses_bad_pairing(self):
        with self.assertRaises(ValueError):
            estimate(100, 99, 20, 0.25)
        with self.assertRaises(ValueError):
            estimate(100, 101, 20, float("nan"))
