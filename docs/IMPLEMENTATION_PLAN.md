# GPS Time — implementation plan

Repository: `nathansottung/gps-time`. Target hardware: **Raspberry Pi 5 with the HackerGadgets RTL-SDR + LoRa + GPS + RTC HAT**; Pi 4 + Uputronics stays supported. Later: a **ZED-F9P** USB board for centimetre position and better timing.

Put this file at `docs/IMPLEMENTATION_PLAN.md` in the first prompt. It orders the work already listed in `docs/STATUS.md`, the specs in `docs/specs/`, and the roadmaps in `docs/roadmap/` into a queue of Codex prompts. STATUS stays the master list of items; this file sets the order and the size of each step. Where they disagree, stop and ask Nathan.

---

## How every prompt runs

1. **Read first:** `AGENTS.md` (made in GT-P001), `CLAUDE.md`, the top of `docs/STATUS.md`, the newest file in `docs/handoff/`.
2. **IDs and branches:** prompt ID `GT-P###`; branch `gt-p###-<name>` from `main`; one PR per prompt. If a prompt grows past ~1,500 changed lines (excluding fixtures), split it into lettered parts (GT-P010a, GT-P010b).
3. **Rules from `CLAUDE.md` always hold:**
   - no change to chrony, gpsd or PPS setup unless the prompt says so;
   - one provenance label per value;
   - UNKNOWN or NOT_OBSERVABLE, never guessed health;
   - no cause the evidence can't establish;
   - privacy modes everywhere;
   - minimal SD writes;
   - tests with no live GNSS, Internet or root;
   - UI per `web/guidelines/Guidelines.md`;
   - only the USNO example location.
4. **Checks** (all must pass):
   ```sh
   python -m compileall gps_time_pi tools tests modules coordinator
   python tools/generate_config.py --help
   python -m unittest discover -s tests -t . -v
   cd web && corepack pnpm install --frozen-lockfile && corepack pnpm run typecheck && corepack pnpm run test && corepack pnpm run build && corepack pnpm run test:e2e
   ```
5. **Review your own diff fresh** before opening the PR. Fix every High and Medium; list Lows in the handoff.
6. **Docs in the same PR:**
   - `docs/STATUS.md`: rows and the next-5 list;
   - `docs/provenance/change-log.md`;
   - the relevant guide;
   - an ADR for architecture changes;
   - a `docs/RUNLOG.md` row;
   - `docs/handoff/GT-P###.md` from the template.
7. **Never merge, tag, deploy, push to `main` or change repo settings.** A PR is done when CI is green. Nathan merges with a merge commit, tags and deploys.
8. **Hardware truth:**
   - anything not run on a Pi says "not verified on hardware" in the PR, the docs and STATUS;
   - accuracy figures come only from measurements;
   - stable tags only after a clean 72 h soak (`tools/soak_check.py`, criteria never relaxed).
9. **Receive-only.** Nothing transmits on request. The software never drives LoRa or Meshtastic.
10. **Stop and ask** when a change needs the timing core and the prompt doesn't allow it, when specs disagree, or when a test would need hardware.

Commit trailers: `Prompt: GT-P###`, `Started:`, `Committed:` (Eastern time, `TZ=America/New_York date -Iseconds`), `Tool: Codex`.

## Gates

- **Gate H (new hardware live):** phases 1–3 merged. Nathan deploys to the Pi 5 + HAT, and a 72 h soak is clean. Tag v1.7.0.
- **Gate P (public-ready):** phase 4 merged; the repo is public; the docs site is up; the installer works from a clean image.
- **Gate F9 (centimetre station):** phase 6 merged, the F9P is installed, and a soak is clean. Tag v1.8.0.
- **Gate N (network science):** phases 7–9 merged, two stations or nodes run, and the first TDOA result is written up with its uncertainty.

---

## Phase 0 — Workflow and housekeeping

| Prompt | Work | Done when |
|---|---|---|
| GT-P001 | **Agent workflow:** `AGENTS.md` (points to `CLAUDE.md`, adds the prompt and handoff workflow above), `docs/IMPLEMENTATION_PLAN.md` (this file), `docs/RUNLOG.md`, `docs/handoff/TEMPLATE.md`, `docs/DECISIONS.md` (a ledger seeded from the STATUS "Decisions" section and ADRs, with a "Proposed" list). Fix PR #183's STATUS row ("PR pending" → #183). | docs only; CI green |
| GT-P002 | **Community and legal:** `MAINTAINERS.md`, the module maturity rule, issue labels script `tools/setup_labels.sh` (not run), a "new module proposal" template, `docs/legal.md` (receive-only, RF and privacy law, ADS-B data terms, feeder/MLAT location sharing). Fix GPS-025 doc contradictions; make `docs/ROADMAP.md` counts match STATUS. | linked from README |

## Phase 1 — Fix the SDR stack (v1.6.0-rc.10)

Evidence from rc.9 on the Pi: readsb started, got SIGTERM ~10 s later during the web SDR install step, and systemd hit `start-limit-hit`; `/run/readsb` vanished; the check reported `CHECK FAILED`. A manual `reset-failed` + start worked.

| Prompt | Work | Done when |
|---|---|---|
| GT-P010 | **The installer never restarts decoders:** find what stops readsb in `websdr.sh` (drop-in reload / handoff); only `websdr_start`/`websdr_stop` may touch decoders. Run the decoder check last, `reset-failed` first, and wait up to 30 s. Add `RuntimeDirectory=readsb` + `RuntimeDirectoryPreserve=yes`. tar1090 data routes return empty valid JSON plus a "decoder not running" header instead of 404. | `tests/test_sdr_stack.py` cases for each; release notes `v1.6.0-rc.10.md` |
| GT-P011 | **Feeders and UAT:** confirm from current aggregator docs which accept 978 data; feed where documented; cite sources in `docs/deploy/feeders.md`. | tests; docs |

## Phase 2 — Pi 5 + HackerGadgets HAT (the new platform)

Vendor page: https://hackergadgets.com/pages/rpi-aio-instruction. Mark anything unconfirmed.

| Function | Pins / device |
|---|---|
| GPS NMEA | UART0 GPIO14/15; Pi 5 `dtparam=uart0=on`, `/dev/ttyAMA0`; Pi 4 `/dev/ttyS0`; 9600 baud |
| GPS PPS | **GPIO 6** (pin 31), only with **SW1-2 ON**; `dtoverlay=pps-gpio,gpiopin=6` |
| GPS RESET / EN | GPIO22 / 23 via SW1-4 / SW1-5 (keep OFF) |
| RTC | PCF85063A, I²C1 0x51; `dtoverlay=i2c-rtc,pcf85063a`; INT GPIO16 via SW1-6 |
| SDR | RTL2832U + R860, TCXO; **USB only** (internal J6 cable or J2 USB-C, never both); bias tee via `rtl_biast` |
| LoRa | SX1262, SPI1: CE0 **GPIO18**, SCK 21, MOSI 20, MISO 19, BUSY 24, RESET 25, DIO1 26 |

| Prompt | Work | Done when |
|---|---|---|
| GT-P020 | **Configurable PPS pin:** one `GTP_PPS_GPIO` setting replaces every hard-coded GPIO 18 (installer, generator, docs, the PPS page). Default comes from the profile. | tests for 6 and 18; generator smoke test |
| GT-P021 | **Pi 5 support (GPS-032):** `/boot/firmware/config.txt`, UART names, throttle/temperature/power readers (5 V/5 A), NVMe as an optional log/clip drive; fixture sysfs trees for Pi 4 and Pi 5. | tests per board |
| GT-P022 | **`hackergadgets-aio` profile:** `generate_config.py` and `HARDWARE-PROFILES.md` (untested). Preflight: PPS seen (≥3 asserts in 5 s via sysfs, else "set SW1-2 ON"), RTC at 0x51, one RTL-SDR with serial. **Pin-conflict guard:** refuse stacking with Uputronics (GPIO 18), warn on `spi1-1cs` + `pps-gpio,gpiopin=18`. Explain the meshtasticd vs gpsd UART conflict (never stop or configure meshtasticd). Docs `docs/deploy/hackergadgets-aio.md`, including setting a unique SDR serial with `rtl_eeprom` (avoid `00000001`). | tests; doc |
| GT-P023 | **Low-baud GPS:** the collector and survey handle 9600 baud and a slower NMEA rate without false "stale" states; the RTC holds time at boot before GNSS (boot ACQUIRING state uses it, labeled as RTC). | tests with a 9600-baud fixture |
| GT-P024 | **Migration guide Pi 4 → Pi 5** (`migrate.py`): what moves, what starts fresh (oscillator profile is board-bound), a checklist. | doc + a test of an export from a Pi 4 fixture imported with Pi 5 fixtures |

## Phase 3 — Security and timing integrity

| Prompt | Work | Done when |
|---|---|---|
| GT-P030 | **M1:** root never reads gps-time-writable files (`gps-time-modules.service` and `install.sh` `WorkingDirectory`, `chown`, `migrate import`); move code to root-owned paths or validate and copy. Add a test that fails if a root unit reads a web-writable path. | tests |
| GT-P031 | **M2 / GPS-018 load limits:** `Handler.timeout`, checks before the body is read, a request semaphore, unit caps (CPUQuota, Nice, IOSchedulingClass), almanac range cap, per-client rate limits. `tools/load_test.py` (runs from another host; records chrony offset/jitter and missed pulses vs idle). | tests; tool documented |
| GT-P032 | **Lows and supply chain:** the six Lows fixed or accepted in the review doc; GPS-020 pip pinned with hashes and the ephemeris checksum pinned; GPS-002 single-writer survey; one OS user per module. | tests |
| GT-P033 | **Missed-pulse report:** `tools/missed_pulse_report.py` correlates the 176 stray missed pulses with CPU, USB, SDR/web SDR sessions and log flushes. Report only. | runs on fixtures |

**→ Gate H.** Release notes for v1.7.0-rc.1 (Pi 5 + HAT); Nathan deploys and runs the soak.

## Phase 4 — Public readiness and distribution

| Prompt | Work | Done when |
|---|---|---|
| GT-P040 | **Docs website:** MkDocs Material built in CI from `docs/`, deployed to GitHub Pages by a workflow (Nathan enables Pages). | site builds in CI |
| GT-P041 | **One-line installer and image plan:** `curl … \| bash`-style bootstrap that clones a tag, verifies its signature or checksum, and runs `install.sh` with a profile picker; an `rpi-image-gen`/`pi-gen` stage that ships with only core timing on. | dry-run in CI with a fake root |
| GT-P042 | **Release signing** of bundles and `SHA256SUMS` (Nathan picks minisign or cosign keyless). | verifiable in CI |
| GT-P043 | **Web bundle code-split** (1 MB warning); kiosk full-screen clock; mobile layout pass; installable offline PWA (app shell only, no third-party hosts). | e2e at all widths; Lighthouse-style offline check in Playwright |

## Phase 5 — Timing core features

| Prompt | Work | Done when |
|---|---|---|
| GT-P050 | **PPS history views** (next-5 item 3): rollups (uptime, longest outage, 24 h/7 d counts, availability %, total unavailable), six-category timeline, PPS loss vs GNSS view, "has this happened before". | fixture event histories |
| GT-P051 | **Stability history persistence** (minute summaries on SD, capped); TIE/MTIE added. | restart test keeps history |
| GT-P052 | **Integrity:** metric history and baselines; "POSSIBLE GNSS RF INTERFERENCE" on mass C/N₀ collapse (inferred, evidence listed); position-anomaly detection vs the accepted position; multi-subsystem correlation; the fifteen event types. | fixture scenarios per type |
| GT-P053 | **Advanced PPS page:** ppstest equivalent, kernel/dmesg info, evidence-capture button (read-only). | tests |
| GT-P054 | **Holdover time-to-1 ms…1 s** (modeled) and an **error-budget + light-distance card**. | tests |
| GT-P055 | **Validation tooling:** `docs/validation/utc-validation.md` (two receivers, scope or counter CSV via `secpulse`/`pps_compare`); CPU-clock experiment script (explicit flag, restores the governor). | tools run on fixtures |

## Phase 6 — Centimetre receiver (ZED-F9P over USB)

On the HAT: F9P over **USB**, its PPS to a free GPIO (e.g. 13 or 17; never 6, 14–16, 18–26). Dual-band antenna.

| Prompt | Work | Done when |
|---|---|---|
| GT-P060 | **`zed-f9p` / `zed-f9t` profiles** (USB and UART), with the option "F9 for NMEA and PPS" (recommended) vs "HAT GPS for NMEA, F9 PPS". Receiver identity from gpsd. | generator tests |
| GT-P061 | **Per-signal satellites:** group by gnssid/svid, count satellites not signals; band column and C/N₀ per band in the UI. | fixture UBX/gpsd JSON |
| GT-P062 | **NTRIP/RTK client** (off by default): caster settings, credentials 0600 and never shown or logged, fix type and correction age in the UI, a clear note on what position the NTRIP protocol sends. | tests with a fake caster |
| GT-P063 | **Accepted station coordinate:** live vs candidate vs accepted; h/H/N heights; EGM geoid data pack; antenna/cable/user-delay calibration fields. | tests |
| GT-P064 | **Raw-data collector** (RAWX/SFRBX, RAM ring, 30 s chunks to a drive, never SD) and a documented coordinator-tier PPP path (RTKLIB / PRIDE PPP-AR). F9T survey-in state and qErr logging (research). | tests |

**→ Gate F9.**

## Phase 7 — SDR timing research (PPS marker)

Prior art: DART (Landon Mello), RTL-SDR Blog V3 + NEO-M8N PPS through an attenuator and resistive combiner; 306 ns RMS between two nodes on FM 90.1 MHz; no code released. https://www.rtl-sdr.com/dart-low-cost-rtl-sdr-tdoa-direction-finding-synced-via-gps-pps-injection/

| Prompt | Work | Done when |
|---|---|---|
| GT-P070 | **Spec update:** add DART as prior art; ~300 ns RMS is the baseline to beat; 50–100 ns stays an unmeasured hypothesis. HAT note: the marker enters through the SDR's SMA via a combiner; PPS from GPIO 6 via the buffer. | docs |
| GT-P071 | **Bench tooling:** marker visibility vs band and attenuation, detection rate, sample-rate error over hours; two-SDR splitter test with pass/fail against the stated uncertainty. | runs on synthetic captures in CI |
| GT-P072 | **SDR timing tiers** (free-running, NTP, PPS marker) on the Radio & SDR page; sample-clock and sample-epoch characterization. | UI e2e |
| GT-P073 | **`time_source: pps_marker`** in observation files with measured uncertainty only. | schema + tests |

## Phase 8 — Aviation and sky

| Prompt | Work | Done when |
|---|---|---|
| GT-P080 | **Aircraft Sun/Moon transit alerts:** topocentric alignment from readsb positions and velocities (predicted, with uncertainty that grows with lead time); path line, time and alert; solar-safety acknowledgement; hidden mode shows no exact site. | fixture tracks with known transits |
| GT-P081 | **Satellite and radiosonde transits;** radiosonde decoder unit and tracks; satellite-trail prediction for a camera field of view. | fixtures |
| GT-P082 | **Sun and sky extras:** darkness card, AST/MST/EoT, solar geometry, solar-energy estimate, equinoxes/solstices, greyline, Maidenhead, WMM declination. | reference values in tests |

## Phase 9 — Modules, observations, network

| Prompt | Work | Done when |
|---|---|---|
| GT-P090 | **`source-weather` example module** and the worked guide; receiver profiles as `receiver` modules (incl. `hackergadgets-aio`, `zed-f9*`). | module tests |
| GT-P091 | **Rolling look-back buffers** (RAM) and **single-owner capture requests** (signed, owner rules, logged in the dashboard). | tests |
| GT-P092 | **Generic pick / correlate / locate analyses** with pluggable propagation models. | synthetic events located within stated error |
| GT-P093 | **Data packs** (manifest, licence, checksum, version, offline install): geoid, terrain/horizon, FAA airband. | tests |
| GT-P094 | **RF node agent** (`rf-node/`, SoapySDR snippets tagged with UTC, offset, uncertainty) and **coordinator** clock solve from ADS-B, TDOA with error ellipses, hunt mode, RF rules enforced. | synthetic two- and three-node scenarios |
| GT-P095 | **MLAT path:** one-node ADS-B consistency, two-node residuals, three-node solve; reference catalog and trust cluster modules. | fixtures |

**→ Gate N.**

## Phase 10 — Metrology and sensors (as hardware allows)

| Prompt | Work |
|---|---|
| GT-P100 | NTS server (off by default, flag, certificates, expiry in UI). |
| GT-P101 | PTP via linuxptp with runtime hardware-timestamp detection ("not supported" on Pi 4/5 without a PTP PHY; supported on CM4/CM5 IO boards). |
| GT-P102 | Weather sensors; VLF lightning (single-station, crossed-loop bearing, multi-station TOA); acoustic thunder ranging. |
| GT-P103 | Magnetometer, Raspberry Shake/miniSEED ingest, all-sky camera hooks, grid frequency, WWV/CHU, WSPR, spectrum/RFI history, meteor scatter. |
| GT-P104 | Network partners (Blitzortung, Raspberry Shake, GMN, HiSPARC) docs and adapters. |
| GT-P105 | Desktop tray app plan and skeleton; USB GNSS PPS on Windows noted as limited (DCD or i210 only). |

---

## Nathan's actions and decisions

1. Merge PR #183, then flip the repo public (Settings → General) and turn on secret scanning, push protection, private reporting and branch protection.
2. After GT-P010: deploy rc.10 and confirm the aircraft maps stay up.
3. Gate H: build the Pi 5 + HAT, set **SW1-2 ON**, deploy, and run the 72 h soak.
4. Pick the release-signing tool (GT-P042).
5. Buy the ZED-F9P board (USB-C with a PPS pin) and a dual-band antenna before phase 6 reaches hardware; choose an NTRIP caster.
6. Move the antenna outdoors for the formal soak.