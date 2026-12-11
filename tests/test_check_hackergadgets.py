from pathlib import Path
import tempfile
import unittest

from tools import check_hackergadgets as check


class TestHatPreflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.boot = self.root / "config.txt"
        self.boot.write_text("dtoverlay=pps-gpio,gpiopin=6\n")
        self.pps = self.root / "class/pps/pps0/assert"

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_rtc_usb_and_pps_present(self):
        rtc = self.root / "bus/i2c/devices/1-0051"
        self.write(rtc / "name", "pcf85063a\n")
        (rtc / "driver").mkdir()
        usb = self.root / "bus/usb/devices/1-1"
        for name, value in (("idVendor", "0bda"), ("idProduct", "2838"), ("serial", "00001090")):
            self.write(usb / name, value)
        self.write(self.pps, "1700000000.123456789#1\n")
        results = check.inspect(self.root, "pps0", self.boot, count=lambda _: 5)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(passed for passed, _ in results))

    def test_missing_devices_and_conflicting_overlay_are_reported(self):
        self.boot.write_text("dtoverlay=spi1-1cs\ndtoverlay=pps-gpio\n")
        results = check.inspect(self.root, "pps0", self.boot)
        self.assertFalse(any(passed for passed, _ in results))
        self.assertIn("GPIO 18", results[0][1])
        self.assertIn("SW1-2 ON", results[-1][1])

    def test_counts_new_kernel_asserts_instead_of_poll_reads(self):
        self.write(self.pps, "1700000000.123456789#10\n")
        elapsed = 0.0

        def sleep(delay):
            nonlocal elapsed
            elapsed += delay
            self.pps.write_text(f"1700000000.123456789#{10 + int(elapsed)}\n")

        self.assertEqual(check.count_asserts(self.pps.parent, clock=lambda: elapsed, sleep=sleep), 5)
