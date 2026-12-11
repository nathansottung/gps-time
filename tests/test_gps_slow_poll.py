"""Exercise the gpsd poll with fixture messages and a quiet low-baud stream."""

import socket
import unittest
from unittest.mock import patch

from gps_time_pi import gps


class SlowGpsd:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.timeout = 0
        self.elapsed = 0.0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def sendall(self, data):
        assert b"WATCH" in data

    def settimeout(self, timeout):
        self.timeout = timeout

    def recv(self, size):
        delay, data = next(self.frames)
        if delay > self.timeout:
            self.elapsed += self.timeout
            raise socket.timeout
        self.elapsed += delay
        return data


class TestSlowPoll(unittest.TestCase):
    def poll(self, fake):
        with patch.object(gps.socket, "create_connection", return_value=fake), \
             patch.object(gps.time, "monotonic", side_effect=lambda: fake.elapsed):
            return gps._poll()

    def test_reads_a_fix_after_a_quiet_interval_at_9600_baud(self):
        fake = SlowGpsd([
            (0.0, b'{"class":"DEVICES","devices":[{"bps":9600}]}\n'),
            (1.8, b'{"class":"TPV","mode":3,"lat":38.9217,"lon":-77.0669,'),
            (0.1, b'"time":"2026-12-10T00:00:00Z"}\n'),
            (0.7, b'{"class":"SKY","satellites":[{"PRN":1}]}\n'),
        ])
        fix, sky, _, device = self.poll(fake)
        self.assertEqual(device["bps"], 9600)
        self.assertIsNotNone(gps._candidate(fix)[0])
        self.assertTrue(sky["satellites"])

    def test_respects_the_poll_budget_on_a_quiet_stream(self):
        fake = SlowGpsd([(0, b'{"class":"VERSION"}\n'), (4, b"late")])
        fix, sky, _, _ = self.poll(fake)
        self.assertFalse(fix or sky)
        self.assertEqual(fake.elapsed, 3)

    def test_eof_ends_the_poll(self):
        fake = SlowGpsd([(0, b"")])
        fix, sky, _, _ = self.poll(fake)
        self.assertFalse(fix or sky)
