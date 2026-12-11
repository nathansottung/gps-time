from pathlib import Path
import json
import subprocess
import sys
import unittest

from tools.missed_pulse_report import report


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/missed_pulse_report.json"


class TestMissedPulseReport(unittest.TestCase):
    def test_cli_separates_overlaps_and_counter_resets(self):
        run = subprocess.run([sys.executable, str(ROOT / "tools/missed_pulse_report.py"), str(FIXTURE)],
                             check=True, text=True, capture_output=True, timeout=10)
        result = json.loads(run.stdout)
        self.assertEqual(result["missed_total"], 4)
        self.assertEqual(result["missed_without_overlap"], 1)
        self.assertEqual(result["counter_resets"], 1)
        self.assertEqual(result["missed_with_overlap_by_kind"], {"cpu": 3, "sdr": 3, "log_flush": 3})
        self.assertIn("causes are unknown", result["interpretation"])

    def test_refuses_an_unsorted_capture(self):
        doc = json.loads(FIXTURE.read_text())
        doc["samples"].reverse()
        with self.assertRaisesRegex(ValueError, "chronological"):
            report(doc)
