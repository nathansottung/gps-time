"""Tests for the station's HTTP resource budget."""

import unittest
from unittest.mock import Mock, patch

from tests import _env  # noqa: F401
from gps_time_pi import server


class TestStationLimits(unittest.TestCase):
    def test_per_address_allowance_resets_and_does_not_use_forwarded_for(self):
        with server.StationHTTPServer(("127.0.0.1", 0), server.Handler) as station:
            station.ALMANAC_PER_MINUTE = 1
            with patch.object(server.time, "monotonic", return_value=120) as clock:
                self.assertTrue(station.allow_almanac("192.0.2.1"))
                self.assertFalse(station.allow_almanac("192.0.2.1"))
                self.assertTrue(station.allow_almanac("192.0.2.2"))
                clock.return_value = 180
                self.assertTrue(station.allow_almanac("192.0.2.1"))

    def test_connection_slots_are_returned_after_a_handler_finishes(self):
        with server.StationHTTPServer(("127.0.0.1", 0), server.Handler) as station:
            station.MAX_PER_CLIENT = 1
            client = ("192.0.2.1", 12345)
            with patch.object(server.ThreadingHTTPServer, "process_request") as start, \
                 patch.object(server.ThreadingHTTPServer, "process_request_thread"), \
                 patch.object(station, "shutdown_request"):
                first, refused, next_request = Mock(), Mock(), Mock()
                station.process_request(first, client)
                station.process_request(refused, client)
                start.assert_called_once_with(first, client)
                self.assertIn(b"503 Service Unavailable", refused.sendall.call_args.args[0])
                station.process_request_thread(first, client)
                station.process_request(next_request, client)
                self.assertEqual(start.call_count, 2)
                station.process_request_thread(next_request, client)
                self.assertFalse(station._clients)

    def test_out_of_range_requests_stop_before_the_demo_renderer(self):
        with patch.object(server, "DEMO_MODE", True), patch.object(server.config, "load", return_value={}), \
             patch.object(server.demo, "almanac_api") as render:
            result = server.almanac_api({"date": ["2150-01-01"]})
        self.assertFalse(result["available"])
        render.assert_not_called()
