import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from gps_time_pi.data_packs import install


class DataPackTests(unittest.TestCase):
    def test_verified_install_and_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, destination = root / "source", root / "installed"
            source.mkdir()
            manifest = {"kind": "geoid", "version": "v1", "license": "CC0-1.0",
                        "sha256": hashlib.sha256(b"fixture").hexdigest()}
            (source / "manifest.json").write_text(json.dumps(manifest))
            (source / "LICENSE").write_text("Synthetic public domain fixture")
            (source / "payload").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                install(source, destination)
            self.assertEqual(list((destination / "geoid").iterdir()), [])
            (source / "payload").write_bytes(b"fixture")
            target = install(source, destination)
            self.assertEqual(target, destination / "geoid" / "v1")
            self.assertEqual((target / "payload").read_bytes(), b"fixture")
            with self.assertRaises(FileExistsError):
                install(source, destination)
            manifest["version"] = "../../escape"
            (source / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "version"):
                install(source, destination)
