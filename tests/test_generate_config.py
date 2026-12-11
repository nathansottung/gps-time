import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "generate_config.py"


class TestPpsPin(unittest.TestCase):
    def generate(self, *args, env_pin=None, profile="uputronics"):
        env = os.environ.copy()
        env.pop("GTP_PPS_GPIO", None)
        if env_pin is not None:
            env["GTP_PPS_GPIO"] = env_pin
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, str(SCRIPT), "--profile", profile, *args],
                                    env=env, cwd=tmp, capture_output=True, text=True, timeout=10)
            generated = Path(tmp) / "generated" / "config.txt.snippet"
            return result, generated.read_text() if generated.exists() else None

    def test_profile_default_and_environment_override(self):
        for env_pin, expected in [(None, 18), ("6", 6)]:
            with self.subTest(env_pin=env_pin):
                result, config = self.generate(env_pin=env_pin)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"dtoverlay=pps-gpio,gpiopin={expected}\n", config)

    def test_explicit_pin_zero_overrides_environment(self):
        result, config = self.generate("--pps-gpio", "0", env_pin="6")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("dtoverlay=pps-gpio,gpiopin=0\n", config)

    def test_no_pps_omits_the_overlay(self):
        result, config = self.generate("--no-pps", env_pin="6")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("pps-gpio", config)

    def test_invalid_pin_creates_no_configuration(self):
        result, config = self.generate(env_pin="28")
        self.assertEqual(result.returncode, 2)
        self.assertIsNone(config)

    def test_hat_defaults_to_pi5_uart_gpio6_and_pcf85063a(self):
        result, config = self.generate(profile="hackergadgets-aio")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("dtparam=uart0=on\n", config)
        self.assertIn("dtoverlay=pps-gpio,gpiopin=6\n", config)
        self.assertIn("dtoverlay=i2c-rtc,pcf85063a\n", config)
        self.assertNotIn("disable-bt", config)
        self.assertNotIn("arm_freq=", config)

    def test_hat_rejects_the_gpio18_pin_conflict(self):
        result, config = self.generate(profile="hackergadgets-aio", env_pin="18")
        self.assertEqual(result.returncode, 2)
        self.assertIn("LoRa SPI chip select", result.stderr)
        self.assertIsNone(config)

    def test_pi4_retains_the_uputronics_overlay(self):
        result, config = self.generate("--board", "pi4")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("dtoverlay=disable-bt\n", config)
        self.assertIn("dtoverlay=i2c-rtc,rv3028,backup-switchover-mode=1\n", config)
