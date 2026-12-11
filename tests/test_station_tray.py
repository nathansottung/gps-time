import unittest

from tools.station_tray import dashboard_url


class StationTrayTests(unittest.TestCase):
    def test_opens_canonical_dashboard_route(self):
        self.assertEqual(dashboard_url("https://station.example:8443/"),
                         "https://station.example:8443/app/")
        self.assertEqual(dashboard_url("http://[::1]/app/"), "http://[::1]/app/")

    def test_rejects_addresses_outside_station_origin(self):
        for url in ("file:///tmp/page", "http://user:pass@station.example",
                    "http://station.example:0", "http://station.example/api"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                dashboard_url(url)
