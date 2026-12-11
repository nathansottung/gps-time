# Decision ledger

The entries below come from [STATUS](STATUS.md#decisions). Architecture records are indexed after the historical decisions.

## Recorded decisions

- **2026-10-26, v1.4.0 tagged:** the owner authorized on 2026-10-19 a scheduled read-only soak check that tags v1.4.0 on the rc.11 commit only if `tools/soak_check.py` reports CLEAN. It did (6 days 17 h, no outages but the installer's), so `v1.4.0` is on `cbd891c` with a GitHub release. Done in [#124](https://github.com/nathansottung/gps-time/pull/124).

- **2026-10-21, desktop app:** owner: drop Electron. A tray app runs the same Python backend, packaged per OS (e.g. PyInstaller), and opens the UI in the default browser; nothing is ported to TypeScript. Recorded in ADR-0006 and `roadmap/ROADMAP-DESKTOP-FIELD-APP.md` (Goal, shared code, open questions) in [#107](https://github.com/nathansottung/gps-time/pull/107). The roadmap stays FUTURE, not scheduled.

- **2026-10-21, M102:** owner: map M102 to NGC 5866 (Spindle Galaxy) with a note that this departs from OpenNGC (which lists it as a duplicate of M101), and restore the "Spindle" lookup. Done in [#102](https://github.com/nathansottung/gps-time/pull/102).

- **2026-10-21, sky data:** owner asked for the bundled Messier, star and constellation files to be compared with OpenNGC, the Yale BSC and d3-celestial, attributed, and regenerated where a source can't be confirmed. Done in [#101](https://github.com/nathansottung/gps-time/pull/101). M102 follows OpenNGC (a duplicate of M101), with the NGC 5866 identification in a note.

- **2026-10-21, public release preparation:** owner asked for the full checklist, a history scan, license and notices, CONTRIBUTING and a public README, and a report before the repository is made public. Done in [#100](https://github.com/nathansottung/gps-time/pull/100); the repository stays private until the owner flips it.

- **2026-10-21, legacy removal:** owner asked for removal steps 7–9 together while rc.11 soaks (no deploy). Done in [#99](https://github.com/nathansottung/gps-time/pull/99): `/` and the old page paths redirect to `/app/`; the legacy pages and the code only they used are removed. v1.4.0 (on the rc.11 commit) still has them; this is on main for the next release.

- **2026-10-19, next hardware:** owner asked for a dual-band u-blox receiver profile (ZED-F9T for timing or ZED-F9P for positioning), scoped as a plan and marked next. Plan: `hardware/zed-f9-dual-band.md`. On this Pi the GPIO timestamp spread (1.3 µs) hides the F9T's nanosecond PPS; the gain here is fewer outages and better tracking, and nanosecond timestamps need the PTP work (TM §5).

- **2026-10-19, the current station:** owner: it is a development unit (Pi 4, Uputronics MAX-M8Q, current antenna and site), and its weak C/N₀ (best about 25 dB-Hz) is an antenna and site limit. Recorded in `development/raspberry-pi-deploy.md`. The soak criteria are unchanged; a run that fails only on outages is reported, not tagged.

- **2026-10-19, release route:** owner chose rc.11 from main (with #93's release-blocker fix and the `/app/` port) over tagging v1.4.0 on rc.10. v1.4.0 goes on the rc.11 commit after three clean days. Removal step 7 stays out of rc.11.

- **2026-10-19, legacy parity items 2 and 21, and module storage:** owner decisions. **Per-browser time-zone picker (2):** dropped; the station-wide override covers it. **Throttle flags (21):** kept, decoded per condition (under-voltage, frequency capped, throttled, soft temperature limit), now and since boot; under-voltage is worth showing because it can upset timing. Done in [#91](https://github.com/nathansottung/gps-time/pull/91). **Module visibility** (Configure, #90) stays per browser.

- **2026-10-19, legacy parity (removal step 1):** owner decisions. **Themes (1):** keep dark and the red night theme; drop light. **Saved layout editor and layout-driven pages (4, 5):** replaced by show/hide modules in `/app/`; the saved-layout model (`/api/dashboard*`, `dashboard.py`, `dashboard.default.json`, `tools/promote_dashboard.py`, `-UseDemoLayout`) goes with the legacy pages (step 8). **`custom.css` (18) and `/zones` (19):** dropped. **The 1/|ppm| "projected 1 s holdover" figure (20):** dropped (the explicit yes ADR-0004 asks for). Not decided: the per-browser zone picker (2; `/app/` has the station-wide override) and individual throttle flags (21; `/app/` lists active flags); they stay as they are until the owner confirms.

- **2026-10-02, location privacy, `hidden` mode:** the station drops satellite azimuth and elevation, sun/moon/sky times and sidereal time. It **keeps** satellite IDs, constellation, C/N₀ and used flags, so GNSS health stays visible. The residual (which satellites are tracked) narrows position only coarsely. Owner decision; see `api/endpoints.md` privacy notes.
- **2026-10-02, order:** administrative security before shipping `web/dist` to the Pi. Administrative security was done in #24.
- **2026-10-19, v1.4.0 not tagged:** the rc.8 soak run (14 days) had real PPS/GNSS outages on 2026-10-17 (owner confirms; outage detection must not be weakened). chrony coasted through a 56-minute gap and was 1.7 µs off afterwards. rc.9 comes first (list above).
- **2026-10-05, legacy pages:** a removal plan is written; nothing is removed. The owner asked for a report before any deletion. Open decisions are listed in the plan (themes, the saved-layout model, `custom.css`, `/zones`, dropping the 1/ppm holdover figure).
- **2026-10-05, merged rows:** three feature-registry rows (Feature E "ADS-B 1090 adapter" and "Fox-hunt TOA/TDoA research", Feature F "MLAT metadata/solver") described the same work as three RF-spec rows. Each pair is now one row, in the RF block, with both sources named in the Area column. Owner's request.
- **2026-10-05, RF nodes and TDOA:** `specs/SPEC-RF-NODE-AND-TDOA.md` added as PLANNED. It builds on `roadmap/ROADMAP-SDR-RF-OBSERVATORY.md` and starts after v1.4.0. Nothing is scheduled; the next-5 list is unchanged.
- **2026-10-05, release:** rc.6 has run on the Pi since 2026-10-04 (PPS selected, stratum 1, about 300 ns). The owner will upgrade it to rc.8 and run that for 3 days before v1.4.0.
- **2026-10-04, timing metrology:** `specs/SPEC-TIMING-METROLOGY.md` added as NEXT. The owner asked for §1, §3, §4 and §6 to be built now, in that order, one PR each, and for work to stop before NTS (§2) and PTP (§5). Items 1–3 of the list stay pre-release blockers. The former item 4 (GPS-021) was done in [#30](https://github.com/nathansottung/gps-time/pull/30).
- **2026-10-04, next-5:** shipping `web/dist` was done in [#35](https://github.com/nathansottung/gps-time/pull/35), so the list has 4 items until the owner picks a fifth. Item 4 (GPS-021) is already done.
- **2026-10-02, deploys:** GPS-021 (deploy scripts stop on failure and verify the upload) is next-5 item 5 and must land before any Pi deploy. Owner decision.

## Architecture records

- [ADR-0001: Tiered station / analysis / coordinator architecture](decisions/ADR-0001-tiered-platform.md)
- [ADR-0002: Windows demo uses the production dashboard renderer](decisions/ADR-0002-demo-same-ui.md)
- [ADR-0003: Open-source-first core and protocols](decisions/ADR-0003-open-source-first.md)
- [ADR-0004: Serve the React web UI from the station at /app/, beside the legacy pages](decisions/ADR-0004-web-ui-at-app.md)
- [ADR-0005: Admin token, POST-only state changes, Host/Origin checks, unprivileged service](decisions/ADR-0005-admin-auth.md)
- [ADR-0006: Desktop app is a tray app running the Python backend, not Electron](decisions/ADR-0006-desktop-tray-app.md)
- [ADR-0007: Modules through one kit, off by default, outside the timing core](decisions/ADR-0007-module-architecture.md)
- [ADR-0008: Coordinator skeleton: one container, signed HTTP messages, SQLite](decisions/ADR-0008-coordinator-skeleton.md)
- [ADR-0009: A web SDR on the station, behind a LAN gate (login optional since rc.5), sharing the 1090 MHz dongle](decisions/ADR-0009-web-sdr-on-station.md)

## Proposed

- Select a release-signing tool in GT-P042.
