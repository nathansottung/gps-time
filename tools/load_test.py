#!/usr/bin/env python3
"""Compare GPS Time timing telemetry during idle and ordinary station use."""

import argparse
import json
import statistics
import time
from urllib.parse import urlsplit

from soak_check import get, _val


def sample(base):
    core = get(base, "/api")
    chain = get(base, "/api/timing-chain")
    quality = core.get("quality") or {}
    pps = chain.get("pps") or {}
    source = (chain.get("chrony") or {}).get("pps") or {}
    return {
        "offset_s": _val(quality.get("last_offset_s")),
        "rms_offset_s": _val(quality.get("rms_offset_s")),
        "pps_jitter_s": _val(source.get("std_dev_s")),
        "missed": _val(pps.get("missed_pulses")),
        "polls": (pps.get("poller") or {}).get("polls"),
    }


def summary(samples):
    result = {}
    for name in ("offset_s", "rms_offset_s", "pps_jitter_s"):
        known = [row[name] for row in samples if isinstance(row[name], (int, float))]
        result[name + "_median"] = statistics.median(known) if known else None
    missed = [row["missed"] for row in samples]
    polls = [row["polls"] for row in samples]
    counters_ok = all(isinstance(value, int) for value in missed + polls) and (
        missed == sorted(missed) and polls == sorted(polls)
    )
    result["missed_pulses_delta"] = missed[-1] - missed[0] if counters_ok else None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station", help="station origin, for example http://station.local")
    parser.add_argument("--phase", choices=("idle", "loaded"), required=True)
    parser.add_argument("--samples", type=int, choices=range(2, 61), default=12, metavar="2..60")
    args = parser.parse_args()
    parsed = urlsplit(args.station)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or (
        parsed.path.rstrip("/") or parsed.query or parsed.fragment
    ):
        parser.error("station must be an HTTP(S) origin without credentials, query, or path")
    rows = []
    try:
        for index in range(args.samples):
            if index:
                time.sleep(5)
            rows.append(sample(args.station.rstrip("/")))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Could not read station telemetry: {exc}\n")
    print(json.dumps({"phase": args.phase, "interval_s": 5, "samples": rows, "summary": summary(rows)}, indent=2))


if __name__ == "__main__":
    main()
