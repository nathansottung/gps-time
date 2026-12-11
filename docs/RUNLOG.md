# Implementation run log

| Prompt | Branch | Scope | State | Handoff |
|---|---|---|---|---|
| Favicon | `fix/station-favicon` | Serve the local station icon | Fix prepared | [Station favicon](handoff/STATION-FAVICON.md) |
| GT-P001 | `gps-time-roadmap` | Plan, agent workflow and decision ledger | Prepared locally | [GT-P001](handoff/GT-P001.md) |
| GT-P002 | `gps-time-roadmap` | Community, module maturity and radio docs | Prepared locally | [GT-P002](handoff/GT-P002.md) |
| GT-P010 | `gps-time-roadmap` | Decoder startup and tar1090 data availability | Fixture-tested, hardware pending | [GT-P010](handoff/GT-P010.md) |
| GT-P011 | `gps-time-roadmap` | PiAware UAT source verification | PiAware checked, other providers open | [GT-P011](handoff/GT-P011.md) |
| GT-P020 | `gps-time-roadmap` | Configurable GPIO in profile generation | Fixture-tested | [GT-P020](handoff/GT-P020.md) |
| GT-P021 | `gps-time-roadmap` | Pi 5 generator and board diagnostics | Partial, fixture-tested | [GT-P021](handoff/GT-P021.md) |
| GT-P022 | `gps-time-roadmap` | HackerGadgets profile and hardware preflight | Fixture-tested, hardware pending | [GT-P022](handoff/GT-P022.md) |
| GT-P023 | `gps-time-roadmap` | Slow gpsd input polling | Partial, fixture-tested | [GT-P023](handoff/GT-P023.md) |
| GT-P024 | `gt-p024-migration` | Pi 4 to Pi 5 migration guide and fixture | Fixture-tested, hardware pending | [GT-P024](handoff/GT-P024.md) |
| GT-P030 | `gt-p030-privileged-runtime` | Root-owned runtime and validated supervisor state | Software checks, Pi validation pending | [GT-P030](handoff/GT-P030.md) |
| GT-P031 | `gt-p031-load-limits` | Station resource limits and remote timing monitor | Software checks, Pi validation pending | [GT-P031](handoff/GT-P031.md) |
| GT-P032 | `gt-p032-supply-chain` | Hash-locked station dependencies and APT signing keys | Partial, hardware pending | [GT-P032](handoff/GT-P032.md) |
| GT-P033 | `gt-p033-missed-pulse-report` | Offline PPS and station activity correlation | Fixture-tested, capture pending | [GT-P033](handoff/GT-P033.md) |
| GT-P040 | `gt-p040-docs-site` | MkDocs Material site and Pages build workflow | Local build passed, publication pending | [GT-P040](handoff/GT-P040.md) |
| GT-P041 | `gt-p041-verified-bootstrap` | Verified Pi bootstrap and image plan | Dry run tested, image stage pending | [GT-P041](handoff/GT-P041.md) |
| GT-P042 | `gt-p042-signing-decision` | Release bundle signing | Owner decision pending | [GT-P042](handoff/GT-P042.md) |
| GT-P043 | `gt-p043-web-bundle` | Route chunks, kiosk clock and offline app shell | Browser checks | [GT-P043](handoff/GT-P043.md) |
| GT-P050 | `gt-p050-pps-history` | PPS uptime, outage rollups and state history | Fixture-tested, Pi validation pending | [GT-P050](handoff/GT-P050.md) |
| GT-P080 | `gt-p080-aircraft-transits` | Local ADS-B aircraft crossing forecast and sky paths | Fixture validation, Pi validation pending | [GT-P080](handoff/GT-P080.md) |
| GT-P080 follow-up | `gt-p080-followups` | Exact-mode transit forecasts, capped candidate search, fresh tracks and maneuver limits | Fixture-tested, Pi validation pending | [Handoff](handoff/GT-P080-FOLLOWUP.md) |
| GT-P081 | `gt-p081-sky-transits` | Satellite disk and camera-field forecasts | Radiosonde decoder pending | [GT-P081](handoff/GT-P081.md) |
| GT-P082 | `gt-p082-solar-extras` | Modeled solar time, geometry, energy and seasons | WMM coefficient pack pending | [GT-P082](handoff/GT-P082.md) |
| GT-P090 | `gt-p090-weather-receivers` | Example weather source and declarative receiver profiles | Fixtures covered, hardware pending | [GT-P090](handoff/GT-P090.md) |
| GT-P091 | `gt-p091-lookback` | Bounded UTC look-back buffer | Fixture-tested buffer; capture policy and dashboard pending | [GT-P091](handoff/GT-P091.md) |
| GT-P092 | `gt-p092-event-analysis` | Coordinator event picking, correlation and grid location | Synthetic fixture passes; field calibration pending | [GT-P092](handoff/GT-P092.md) |
| GT-P093 | `gt-p093-data-packs` | Offline versioned reference-pack installer library | Fixture-tested integrity and install; dataset and consumers pending | [GT-P093](handoff/GT-P093.md) |
| GT-P094 | `gt-p094-clock-fit` | Offline weighted clock offset fit | Synthetic fixture passes; RF node and live coordination pending | [GT-P094](handoff/GT-P094.md) |
| GT-P095 | `gt-p095-mlat-fixtures` | Offline two-node residuals and three-node fixed-altitude solve | Synthetic fixture passes; reference catalog and trust modules pending | [GT-P095](handoff/GT-P095.md) |
| GT-P102 | `gt-p102-thunder-range` | Modeled acoustic thunder range from paired timestamps | Synthetic fixture passes; weather and VLF acquisition pending | [GT-P102](handoff/GT-P102.md) |
| GT-P105 | `gt-p105-desktop-tray` | Optional desktop tray launcher and plan | URL tests pass; native desktop testing pending | [GT-P105](handoff/GT-P105.md) |
| GT-P100 | `gt-p105-desktop-tray` | NTS server | Owner hold pending confirmation | [GT-P100](handoff/GT-P100.md) |
| GT-P101 | `gt-p105-desktop-tray` | PTP via linuxptp | Owner hold and hardware selection pending | [GT-P101](handoff/GT-P101.md) |
| GT-P103 | `gt-p105-desktop-tray` | Additional metrology sensors | Input priorities and samples pending | [GT-P103](handoff/GT-P103.md) |
| GT-P104 | `gt-p105-desktop-tray` | Network partner adapters | Partner selection and interface terms pending | [GT-P104](handoff/GT-P104.md) |
