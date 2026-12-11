from datetime import datetime, timezone
import unittest

from gps_time_pi.solar_extras import irradiance, maidenhead, position, seasons


class TestSolarExtras(unittest.TestCase):
    def test_equinox_and_equation_of_time_near_reference(self):
        at = datetime(2026, 3, 20, 12, tzinfo=timezone.utc)
        _, _, dec, apparent, mean, eot = position({"lat": 38.9217, "lon": -77.0669}, at)
        self.assertAlmostEqual(dec, 0, delta=1)
        self.assertAlmostEqual(mean, 411.73, places=1)
        self.assertAlmostEqual(eot, -7.5, delta=1)
        self.assertAlmostEqual(apparent, mean + eot)
        self.assertTrue(seasons(2026)[0]["utc"].startswith("2026-03-20"))
        self.assertTrue(seasons(2026)[1]["utc"].startswith("2026-06-21"))

    def test_locator_and_clear_sky_values(self):
        self.assertEqual(maidenhead(38.9217, -77.0669), "FM18lw")
        self.assertEqual(maidenhead(38.9, -77.1, 4), "FM18")
        self.assertEqual(irradiance(-6), 0)
        self.assertGreater(irradiance(60), irradiance(30))
