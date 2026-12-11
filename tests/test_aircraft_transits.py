"""Aircraft forecasts use synthetic tracks and an offline observer fixture."""

import http.client
import json
import math
import threading
from http.server import ThreadingHTTPServer
import unittest
from unittest.mock import patch

from gps_time_pi import aircraft_transits as transit, server


SITE = {"lat": 38.9217, "lon": -77.0669, "alt_hae": 59.0}
ROW = {"hex": "123abc", "flight": "TEST123", "lat": SITE["lat"], "lon": SITE["lon"], "alt_geom": 10000,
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
                [ROW], SITE, 0, {"Moon": lambda _: (transit.direction(45, 0), 0.25)}, {ROW["hex"]}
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
                [ROW], SITE, 0, {"Sun": lambda _: (transit.direction(-45, 0), 0.25)}, {ROW["hex"]}
            )
        self.assertEqual(candidates, [])

    def test_hidden_and_rounded_observers(self):
        self.assertIsNone(transit.observer_site({"location_display": "hidden", "site": SITE}))
        self.assertEqual(transit.observer_site({"location_display": "rounded", "site": SITE}),
                         {"lat": 38.9, "lon": -77.1, "alt_hae": 60})
        self.assertEqual(transit.observer_site({"location_display": "exact", "site": SITE}), SITE)

    def test_uncertainty_grows_over_the_entire_forecast(self):
        for rate_known in (True, False):
            margins = [transit.angular_uncertainty(t, 2, 1500, rate_known) for t in (0, 30, 60, 90)]
            self.assertTrue(all(a < b for a, b in zip(margins, margins[1:])))

    def test_large_late_uncertainty_does_not_expand_the_candidate_search(self):
        # The closest point occurs at 80 s, with a miss well inside the raw
        # uncertainty but more than 0.75 degrees outside the lunar limb.
        vector = ((-8000, 1000, 1000), (100, 0, 0), 0, True)
        self.assertGreater(transit.angular_uncertainty(80, 0, math.sqrt(2) * 1000, True), 1.25)
        with patch.object(transit, "project", return_value=vector):
            for elevation, expected in ((46.5, False), (45.75, True)):
                with self.subTest(elevation=elevation):
                    body = lambda _: (transit.direction(elevation, 0), 0.25)
                    candidates, _ = transit.forecast([ROW], SITE, 0, {"Moon": body}, {ROW["hex"]})
                    self.assertEqual(bool(candidates), expected)
                    if expected:
                        self.assertGreater(candidates[0]["uncertainty_deg"], 0.75)

    def test_possible_candidate_requires_fresh_distinct_positions(self):
        history = transit.TrackHistory()
        fixture = ((-1020, 1000, 1000), (100, 0, 0), 0, True)
        bodies = {"Moon": lambda _: (transit.direction(45.4, 0), .25)}
        with patch.object(transit, "project", return_value=fixture):
            for second, row, expected in (
                (100, ROW, False),
                (101, ROW, False),
                (103, dict(ROW, lon=ROW["lon"] + .001), True),
                (114, dict(ROW, lon=ROW["lon"] + .002), False),
            ):
                rows, confirmed = history.observe([row], second, second)
                candidates, _ = transit.forecast(rows, SITE, 0, bodies, confirmed)
                self.assertEqual(bool(candidates), expected)
                if candidates:
                    self.assertFalse(candidates[0]["centerline_on_disk"])

    def test_drops_turning_or_climbing_aircraft_and_wraps_heading(self):
        for previous, updates, expected in (
            (ROW, {"track": 99}, False),
            (ROW, {"geom_rate": 1300}, False),
            (ROW, {"alt_geom": 10100}, False),
            (dict(ROW, track=358), {"track": 2}, True),
        ):
            history = transit.TrackHistory()
            history.observe([previous], 100, 100)
            changed = dict(ROW, lon=ROW["lon"] + .001, **updates)
            rows, confirmed = history.observe([changed], 103, 103)
            self.assertEqual(bool(rows), expected)
            self.assertEqual(bool(confirmed), expected)

    def test_hidden_and_rounded_http_never_compute_forecasts(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as httpd:
            worker = threading.Thread(target=httpd.serve_forever)
            worker.start()
            try:
                with patch.object(server, "DEMO_MODE", False), \
                     patch.object(server, "memo", side_effect=lambda key, ttl, build: build()), \
                     patch.object(transit, "predict", return_value={"available": True}) as predict:
                    for mode, status in (("hidden", 204), ("rounded", 200)):
                        with patch.object(server.config, "load", return_value={"location_display": mode, "site": SITE}):
                            conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
                            try:
                                conn.request("GET", "/api/aircraft-transits")
                                response = conn.getresponse()
                                self.assertEqual(response.status, status)
                                payload = response.read()
                                if mode == "hidden":
                                    self.assertEqual(payload, b"")
                                else:
                                    self.assertEqual(json.loads(payload), {
                                        "available": False,
                                        "reason": "Transit forecasts need exact location mode.",
                                    })
                                predict.assert_not_called()
                            finally:
                                conn.close()
                    exact = {"location_display": "exact", "site": SITE}
                    rounded = dict(exact, location_display="rounded")
                    with patch.object(server.config, "load", side_effect=[exact, rounded]):
                        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
                        try:
                            conn.request("GET", "/api/aircraft-transits")
                            response = conn.getresponse()
                            self.assertEqual(response.status, 200)
                            self.assertEqual(json.loads(response.read()), {
                                "available": False,
                                "reason": "Transit forecasts need exact location mode.",
                            })
                            predict.assert_called_once()
                        finally:
                            conn.close()
            finally:
                httpd.shutdown()
                worker.join()

    def test_api_returns_sky_coordinates_without_observer_coordinates(self):
        with patch.object(transit.astro, "STATUS", {"available": True}), \
             patch.object(transit.astro, "transit_disks", return_value={"Moon": [(45, 0, .25), (45, 0, .25)]}), \
             patch.object(transit.tar1090, "aircraft_snapshot", return_value={"now": 1796872500, "aircraft": [ROW]}):
            data = transit.predict(SITE, 1796872500)
        self.assertTrue(data["available"])
        self.assertEqual(data["bodies"], [{"body": "Moon", "point": [0, 45]}])
        self.assertNotIn("site", data)
