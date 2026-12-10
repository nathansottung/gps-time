# HackerGadgets RTL-SDR + LoRa + GPS + RTC HAT

This profile is not verified on hardware. Check the board revision and switch
layout against the [vendor guide](https://hackergadgets.com/pages/rpi-aio-instruction).

Generate and review the files on a development machine:

```bash
python3 tools/generate_config.py --profile hackergadgets-aio --board pi5
```

The Pi 5 profile enables UART0 on GPIO 14/15 and expects `/dev/ttyAMA0`. The
receiver is specified at 9600 baud. PPS is on GPIO 6 (pin 31) with **SW1-2 ON**.
The RTC uses I²C1 at `0x51` (PCF85063A). The generator does not add a fixed
600 MHz CPU clock to the Pi 5 snippet.

Use only one of the SDR USB connections, either the internal J6 cable or J2
USB-C. Check the SDR serial before assigning a role. If needed, use
`rtl_eeprom -s <unique-serial>` with only the intended dongle connected. Avoid
the factory `00000001` when multiple dongles are installed.

The LoRa SPI1 chip-select uses GPIO 18. Do not stack this HAT with a Uputronics
PPS board using GPIO 18. Review any existing `spi1-1cs` and `pps-gpio` overlays
for pin conflicts. GPS Time does not configure the LoRa radio or Meshtastic.
The GPS UART can have only one owner. Check for a Meshtastic service using the
same UART before configuring gpsd.

Apply the snippets following [Hardware profiles](../HARDWARE-PROFILES.md).
After reboot, confirm the serial device and GNSS data, check that the RTC
driver is bound, and use `ppstest` to confirm at least three PPS asserts in
five seconds. If the receiver is locked and no PPS asserts appear, check
SW1-2 and the GPIO 6 overlay. Use a suitable 5 V / 5 A supply for the Pi 5
and attached hardware. A mounted NVMe drive can hold clips through the
existing `GTP_CLIPS_DIR` setting.

From the source checkout, run the read-only post-boot check:

```bash
python3 -m tools.check_hackergadgets
```

It checks the boot file for GPIO 18 PPS, looks for the bound RTC and the SDR's
serial, and observes the selected kernel PPS device for five seconds. Use
`--pps-device` if the receiver is assigned a different PPS device.
