# Compare station timing at idle and during use

Run the monitor from a second host on the station network. Take an idle sample
before opening the dashboard, then repeat with your ordinary dashboard and
receiver workload running. Use the same sample count for both phases.

```sh
python tools/load_test.py http://station.local --phase idle > idle.json
python tools/load_test.py http://station.local --phase loaded > loaded.json
```

The monitor samples offset, RMS offset, PPS source jitter and missed-pulse
counters every five seconds. A missing value or a reset during a sample window
leaves the corresponding result unavailable. The monitor makes read-only
requests. Open the workloads you want to measure separately. Compare both
reports and record the Pi model, software revision and workload before drawing
a conclusion. No release soak criteria are changed.

## Compare missed pulses with station observations

For an offline review, export cumulative missed-pulse samples and timestamped
CPU, USB, SDR, Web SDR and log-flush observations into the format shown in
[the synthetic fixture](https://github.com/nathansottung/gps-time/blob/main/tests/fixtures/missed_pulse_report.json). Use
the same time basis for every source. Point observations have a start time
only. Session observations have start and end times.

```sh
python tools/missed_pulse_report.py capture.json
```

The report uses counter differences and shows the observation types that
overlapped each interval. One interval can contribute to several types.
Keep the original sample intervals when comparing results, and treat temporal
overlap as a lead for investigation. Counter resets are counted separately.
