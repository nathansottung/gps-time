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
