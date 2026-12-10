"""Aircraft forecasts use synthetic tracks and an offline observer fixture."""

import math
import unittest
from unittest.mock import patch

from gps_time_pi import aircraft_transits as transit


SITE = {"lat": 38.9217, "lon": -77.0669, "alt_hae": 59.0}
ROW = {"flight": "TEST123", "lat": SITE["lat"], "lon": SITE["lon"], "alt_geom": 10000,
       "track": 90, "gs": 250, "seen_pos": 0, "geom_rate": 0}


class TestForecast(unittest.TestCase):
    def test_projects_geometric_height_and_heading_in_observer_coordinates(self):
        pos, vel, _, _ = transit.project(ROW, SITE, 0)
        self.assertAlmostEqual(pos[2], 10000 * transit.FOOT_M - SITE["alt_hae"], places=4)
        self.assertAlmostEqual(vel[0], 250 * transit.KNOT_MPS, places=4)
        self.assertAlmostEqual(vel[1], 0, places=4)

    def test_finds_a_crossing_between_sample_times(self):
        vector = ((-1020, 1000, 1000), (100, 0, 0), 0, True)
        with patch.object(transit, "project", return_value=vector):
            candidates, paths = transit.forecast(
                [ROW], SITE, 0, {"Moon": lambda _: (transit.direction(45, 0), 0.25)}
            )
        self.assertEqual(candidates[0]["aircraft"], "TEST123")
        self.assertTrue(candidates[0]["centerline_on_disk"])
        self.assertAlmostEqual(candidates[0]["in_s"], 10.2, places=1)
        self.assertEqual(len(paths[0]["points"]), 10)
        self.assertTrue(math.isfinite(candidates[0]["uncertainty_deg"]))

    def test_ignores_ground_stale_baro_only_and_below_horizon_tracks(self):
        self.assertIsNone(transit.project(dict(ROW, alt_baro="ground"), SITE, 0))
        self.assertIsNone(transit.project(dict(ROW, seen_pos=11), SITE, 2))
        self.assertIsNone(transit.project(dict(ROW, alt_geom=None, alt_baro=8000), SITE, 0))
        with patch.object(transit, "project", return_value=((0, 0, 1500), (100, 0, 0), 0, True)):
            candidates, _ = transit.forecast(
                [ROW], SITE, 0, {"Sun": lambda _: (transit.direction(-45, 0), 0.25)}
            )
        self.assertEqual(candidates, [])

    def test_hidden_and_rounded_modes_cannot_select_an_observer(self):
        for mode in ("hidden", "rounded"):
            self.assertIsNone(transit.observer_site({"location_display": mode, "site": SITE}))
        self.assertEqual(transit.observer_site({"location_display": "exact", "site": SITE}), SITE)

    def test_api_returns_sky_coordinates_without_observer_coordinates(self):
        with patch.object(transit.astro, "STATUS", {"available": True}), \
             patch.object(transit.astro, "transit_disks", return_value={"Moon": [(45, 0, .25), (45, 0, .25)]}), \
             patch.object(transit.tar1090, "aircraft_snapshot", return_value={"now": 1796872500, "aircraft": [ROW]}):
            data = transit.predict(SITE, 1796872500)
        self.assertTrue(data["available"])
        self.assertEqual(data["bodies"], [{"body": "Moon", "point": [0, 45]}])
        self.assertNotIn("site", data)
