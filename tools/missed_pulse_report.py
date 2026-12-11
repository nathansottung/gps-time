#!/usr/bin/env python3
"""Match increases in the missed-PPS counter to nearby station observations."""

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path

KINDS = ("cpu", "usb", "sdr", "websdr", "log_flush")


def _instant(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("timestamps must include UTC or a numeric offset")
    return stamp


def report(document):
    samples = [(_instant(row["at"]), row["missed"]) for row in document["samples"]]
    if len(samples) < 2:
        raise ValueError("at least two PPS counter samples are required")
    if any(type(count) is not int or count < 0 for _, count in samples):
        raise ValueError("missed counter samples must be nonnegative integers")
    if any(start >= end for (start, _), (end, _) in zip(samples, samples[1:])):
        raise ValueError("PPS counter samples must be strictly chronological")

    observations = []
    for event in document["observations"]:
        name = event["kind"]
        if name not in KINDS:
            raise ValueError(f"unknown observation kind: {name}")
        start = _instant(event["start"])
        end = _instant(event["end"]) if event.get("end") else start
        if end < start:
            raise ValueError(f"{name} observation ends before it starts")
        observations.append((start, end, name))

    intervals, overlap_counts, resets = [], Counter(), 0
    for (start, before), (end, after) in zip(samples, samples[1:]):
        if after < before:
            resets += 1
            continue
        if after == before:
            continue
        kinds = sorted({kind for event_start, event_end, kind in observations
                        if event_start <= end and event_end > start})
        amount = after - before
        overlap_counts.update({kind: amount for kind in kinds})
        intervals.append({"after": start.isoformat(), "through": end.isoformat(),
                          "missed": amount, "overlap": kinds})
    return {
        "missed_total": sum(row["missed"] for row in intervals),
        "missed_without_overlap": sum(row["missed"] for row in intervals if not row["overlap"]),
        "counter_resets": resets,
        "missed_with_overlap_by_kind": dict(overlap_counts),
        "intervals": intervals,
        "interpretation": "Temporal overlap only. Pulse times within each sample interval and causes are unknown.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="JSON capture with PPS samples and observation windows")
    args = parser.parse_args()
    try:
        result = report(json.loads(args.capture.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Cannot read PPS capture: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
