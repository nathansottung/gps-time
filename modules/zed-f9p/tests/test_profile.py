import json
from pathlib import Path
import tomllib
import unittest

from gps_time_pi.modkit import manifest

ROOT = Path(__file__).resolve().parents[1]


class TestReceiverProfile(unittest.TestCase):
    def test_is_a_valid_declarative_receiver(self):
        identity = json.loads((ROOT / "fixtures" / "profile.json").read_text())
        profile, errors = manifest.read(ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(profile.name, identity["name"])
        self.assertEqual(profile.types, ("receiver",))
        self.assertFalse(profile.entry)
        self.assertTrue(tomllib.loads((ROOT / "module.toml").read_text())["receiver"]["uart"].startswith("/dev/"))
