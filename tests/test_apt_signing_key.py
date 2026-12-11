"""APT key bundles grant trust to a single pinned primary."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


HELPER = Path(__file__).resolve().parents[1] / "scripts" / "apt-signing-key.sh"


@unittest.skipUnless(shutil.which("bash") and os.name == "posix", "Bash required")
class TestAptSigningKey(unittest.TestCase):
    def parse(self, records):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool = root / "gpg"
            tool.write_text("#!/bin/sh\ncat \"$3\"\n")
            tool.chmod(0o755)
            fixture = root / "records"
            fixture.write_text(records)
            return subprocess.run(
                ["bash", "-c", '. "$1"; apt_primary_fingerprint "$2"', "test", str(HELPER), str(fixture)],
                env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}"},
                capture_output=True, text=True, check=False,
            )

    def test_accepts_one_primary_and_ignores_its_subkey(self):
        result = self.parse("pub:\nfpr:::::::::PRIMARY:\nsub:\nfpr:::::::::SUBKEY:\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "PRIMARY")

    def test_rejects_extra_primaries(self):
        result = self.parse("pub:\nfpr:::::::::PRIMARY:\npub:\nfpr:::::::::OTHER:\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
