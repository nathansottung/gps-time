from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gps_time_pi import system


class TestPiDiagnostics(unittest.TestCase):
    def test_named_cpu_sensor_can_be_on_a_different_zone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, kind, temp in [(0, "rp1-thermal", "36500"), (1, "cpu-thermal", "42500")]:
                zone = root / f"thermal_zone{index}"
                zone.mkdir()
                (zone / "type").write_text(kind)
                (zone / "temp").write_text(temp)
            self.assertEqual(system.cpu_temp(root), 42.5)

    def test_legacy_thermal_zone_and_missing_temperature(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(system.cpu_temp(root))
            zone = root / "thermal_zone0"
            zone.mkdir()
            (zone / "temp").write_text("39000")
            self.assertEqual(system.cpu_temp(root), 39.0)

    def test_pi5_external_input_power_and_pi4_unavailable(self):
        with patch.object(system, "_run", return_value="EXT5V_V volt(24)=5.12V\nEXT5V_A current(25)=1.25A"):
            self.assertEqual(system._pmic_power(), {"volts": 5.12, "amps": 1.25, "watts": 6.4})
        with patch.object(system, "_run", return_value="error=unsupported"):
            self.assertIsNone(system._pmic_power())
        with patch.object(system, "_run", return_value="EXT5V_V volt(24)=..V\nEXT5V_A current(25)=1.25A"):
            self.assertIsNone(system._pmic_power())
