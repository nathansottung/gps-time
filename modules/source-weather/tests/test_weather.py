from pathlib import Path
import unittest

from source_weather.reader import read_sample


class TestWeather(unittest.TestCase):
    def test_reports_values_with_provenance_and_rejects_stale_snapshot(self):
        path = Path(__file__).resolve().parents[1] / "fixtures" / "sample.json"
        now = 1796904000000000000
        _, values = read_sample(path, now)
        self.assertEqual(values["humidity_pct"]["value"], 71)
        self.assertEqual(values["humidity_pct"]["provenance"], "observed")
        self.assertIsNone(read_sample(path, now + 121 * 10**9))
