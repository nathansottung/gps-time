import unittest

from gps_time_pi.lookback import Lookback


class LookbackTests(unittest.TestCase):
    def test_byte_and_age_limits(self):
        buffer = Lookback(10, 5)
        for time in (100, 102, 104):
            buffer.append(time, b"ab")
        self.assertEqual(buffer.read(90, 106, now_ns=106), ((102, b"ab"), (104, b"ab")))
        self.assertEqual(buffer.read(90, 114, now_ns=114), ((104, b"ab"),))
        self.assertEqual(buffer.read(90, 115, now_ns=115), ())

    def test_invalid_frames_leave_existing_data(self):
        buffer = Lookback(10, 5)
        buffer.append(100, b"ab")
        for timestamp, payload in ((100, b"x"), (99, b"x"), (101, b""), (101, b"123456")):
            with self.assertRaises(ValueError):
                buffer.append(timestamp, payload)
        self.assertEqual(buffer.read(100, 101, now_ns=101), ((100, b"ab"),))
