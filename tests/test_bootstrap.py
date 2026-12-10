"""The release bootstrap verifies a local bundle and supports offline dry runs."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tests.test_packaging import _load_build_bundles


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("sha256sum"),
                     "Bash and sha256sum required")
class TestVerifiedBootstrap(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bundle = self.root / "release.tar.gz"
        _load_build_bundles().build_pi_tar(self.bundle, version="1.7.0-rc.1")

    def run_bootstrap(self, digest, tag="v1.7.0-rc.1"):
        return subprocess.run(
            ["bash", str(ROOT / "scripts/bootstrap.sh"), "--tag", tag, "--sha256", digest,
             "--profile", "hackergadgets-aio", "--bundle", str(self.bundle), "--dry-run",
             "--profile-dir", "profile"],
            cwd=self.root, capture_output=True, text=True, timeout=30,
        )

    def test_verified_bundle_prepares_profile_without_installing(self):
        digest = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
        result = self.run_bootstrap(digest)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No installation performed", result.stdout)
        self.assertFalse((self.root / "profile").exists())

    def test_wrong_digest_and_mismatched_release_are_refused(self):
        result = self.run_bootstrap("0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256 did not match", result.stderr)
        digest = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
        result = self.run_bootstrap(digest, "v1.7.0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("version does not match", result.stderr)
