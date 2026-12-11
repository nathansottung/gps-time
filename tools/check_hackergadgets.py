"""Read-only post-boot hardware checks for the HackerGadgets AIO profile."""

import argparse
from pathlib import Path
import time

from gps_time_pi import pps


def read_text(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def count_asserts(device, seconds=5, clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + seconds
    last_seq = pps.read_assert(device)[2]
    seen = 0
    remaining = deadline - clock()
    while remaining > 0:
        sleep(min(0.1, remaining))
        remaining = deadline - clock()
        state, _, seq = pps.read_assert(device)
        if state != "ok":
            last_seq = None
            continue
        if last_seq is not None and seq > last_seq:
            seen += seq - last_seq
        last_seq = seq
    return seen


def inspect(sysfs, pps_device, boot_config, count=count_asserts):
    """Return (passed, message) pairs from local observations."""
    checks = []
    boot_text = read_text(boot_config)
    if boot_text is not None:
        overlays = [
            line.split("#", 1)[0].strip().removeprefix("dtoverlay=").split(",")
            for line in boot_text.splitlines()
            if line.strip().startswith("dtoverlay=")
        ]
        gpio18 = any(
            name == "pps-gpio" and
            ("gpiopin=18" in params or not any(p.startswith("gpiopin=") for p in params))
            for name, *params in overlays
        )
        if gpio18:
            checks.append((False, "GPIO 18 PPS conflicts with the HAT's SPI1 chip select. Check for a Uputronics overlay or spi1-1cs."))
    else:
        checks.append((False, "Could not read the boot configuration; GPIO conflicts are unknown."))

    rtc = sysfs / "bus/i2c/devices/1-0051"
    name = read_text(rtc / "name")
    rtc_ok = name == "pcf85063a" and (rtc / "driver").exists()
    checks.append((rtc_ok, "PCF85063A driver bound at I²C1 address 0x51." if rtc_ok else
                   "A bound PCF85063A was not observed at I²C1 address 0x51."))

    dongles = [
        read_text(device / "serial")
        for device in sorted((sysfs / "bus/usb/devices").glob("*"))
        if read_text(device / "idVendor") == "0bda"
        and read_text(device / "idProduct") in {"2832", "2838"}
    ]
    unique_serial = len(dongles) == 1 and bool(dongles[0])
    checks.append((unique_serial, f"One RTL-SDR with serial {dongles[0]}." if unique_serial else
                   f"Expected one RTL-SDR with a readable serial; observed {len(dongles)} matching devices."))

    device = sysfs / "class/pps" / pps_device
    asserted = count(device) if (device / "assert").is_file() else 0
    checks.append((asserted >= 3, f"Observed {asserted} PPS asserts in five seconds." if asserted >= 3 else
                   f"Observed {asserted} PPS asserts; check GNSS lock, GPIO 6 and SW1-2 ON."))
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pps-device", choices=[f"pps{i}" for i in range(16)], default="pps0")
    parser.add_argument("--boot-config", type=Path, default=Path("/boot/firmware/config.txt"))
    args = parser.parse_args()
    checks = inspect(Path("/sys"), args.pps_device, args.boot_config)
    for passed, message in checks:
        print(f"{'OK' if passed else 'CHECK'}: {message}")
    return 0 if all(passed for passed, _ in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
