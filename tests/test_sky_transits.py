from unittest import TestCase

from gps_time_pi.sky_transits import forecast


class TestSkyTransits(TestCase):
    def test_satellite_crossing_and_camera_trail(self):
        result = forecast(lambda t: (t, 45), {"Moon": ((45, 10.25, .25), (45, 10.25, .25))},
                          (10, 45), 4)
        self.assertAlmostEqual(result["crossings"][0]["in_s"], 10.25, delta=.1)
        self.assertTrue(any(point["in_s"] == 10 for point in result["camera_trail"]))

    def test_ignores_below_horizon_objects(self):
        result = forecast(lambda t: (t, -10), {"Sun": ((-10, 10, .25), (-10, 10, .25))}, (10, 15), 20)
        self.assertEqual(result, {"crossings": [], "camera_trail": []})
