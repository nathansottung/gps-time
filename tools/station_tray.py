#!/usr/bin/env python3
"""Optional desktop tray launcher for an existing GPS Time dashboard."""

import argparse
import webbrowser
from urllib.parse import urlsplit, urlunsplit


def dashboard_url(address):
    """Normalize an explicit HTTP(S) station origin to its dashboard route."""
    parts = urlsplit(address)
    if (parts.scheme not in {"http", "https"} or not parts.hostname
            or parts.username is not None or parts.password is not None
            or parts.path not in {"", "/", "/app/"} or parts.query or parts.fragment):
        raise ValueError("supply an HTTP(S) station origin without credentials")
    # Validate malformed ports before passing the URL to the default browser.
    if parts.port is not None and parts.port == 0:
        raise ValueError("station port must be positive")
    return urlunsplit((parts.scheme, parts.netloc, "/app/", "", ""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station", help="station HTTP(S) origin")
    args = parser.parse_args()
    try:
        url = dashboard_url(args.station)
        from PIL import Image, ImageDraw
        import pystray
    except (ImportError, ValueError) as exc:
        parser.error(str(exc))

    image = Image.new("RGBA", (64, 64), "#163446")
    draw = ImageDraw.Draw(image)
    draw.ellipse((8, 8, 56, 56), outline="#ffffff", width=4)
    draw.line(((32, 16), (32, 32), (44, 38)), fill="#ffffff", width=4)
    menu = pystray.Menu(
        pystray.MenuItem("Open GPS Time", lambda: webbrowser.open(url), default=True),
        pystray.MenuItem("Quit", lambda icon: icon.stop()),
    )
    pystray.Icon("gps-time", image, "GPS Time", menu).run()


if __name__ == "__main__":
    main()
