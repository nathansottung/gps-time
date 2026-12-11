# Weather observation source

Write an atomic UTF-8 JSON snapshot to `/run/gps-time-weather/weather.json`
and allow the station's module account to read it. Include UTC Unix
`time_ns` and any of `temperature_c`, `humidity_pct`, and `pressure_hpa`.
See the synthetic fixture for an example. Configure the sensor adapter
and its permissions separately from the module.

Enable the experimental module in Administration. Confirm that observations
carry the sensor timestamp and observed provenance. The module emits each
timestamp once and ignores samples older than two minutes. Missing or invalid
fields produce no observation for that field. The module has no network or
device permissions and does not write state.
