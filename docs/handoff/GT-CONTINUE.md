# Continue the GPS Time roadmap

The roadmap uses an integration branch and a stack of draft pull requests.
The standalone favicon fix comes from `main` and has been merged upward
through the stack. No merge to `main`, tag, deployment, or force push has
been performed.

## Stack, from bottom to top

| Branch | Base | Draft PR |
|---|---|---|
| `fix/station-favicon` | `main` | [#188](https://github.com/nathansottung/gps-time/pull/188) |
| `gps-time-roadmap` | `main` | [#186 Roadmap integration](https://github.com/nathansottung/gps-time/pull/186) |
| `gt-p024-migration` | `gps-time-roadmap` | [#187](https://github.com/nathansottung/gps-time/pull/187) |
| `gt-p031-load-limits` | `gt-p024-migration` | [#189](https://github.com/nathansottung/gps-time/pull/189) |
| `gt-p030-privileged-runtime` | `gt-p031-load-limits` | [#190](https://github.com/nathansottung/gps-time/pull/190) |
| `gt-p032-supply-chain` | `gt-p030-privileged-runtime` | [#191](https://github.com/nathansottung/gps-time/pull/191) |
| `gt-p033-missed-pulse-report` | `gt-p032-supply-chain` | [#192](https://github.com/nathansottung/gps-time/pull/192) |
| `gt-p040-docs-site` | `gt-p033-missed-pulse-report` | [#193](https://github.com/nathansottung/gps-time/pull/193) |
| `gt-p041-verified-bootstrap` | `gt-p040-docs-site` | [#194](https://github.com/nathansottung/gps-time/pull/194) |
| `gt-p042-signing-decision` | `gt-p041-verified-bootstrap` | [#195](https://github.com/nathansottung/gps-time/pull/195) |
| `gt-p043-web-bundle` | `gt-p042-signing-decision` | [#196](https://github.com/nathansottung/gps-time/pull/196) |
| `gt-p050-pps-history` | `gt-p043-web-bundle` | [#197](https://github.com/nathansottung/gps-time/pull/197) |
| `gt-p080-aircraft-transits` | `gt-p050-pps-history` | [#198](https://github.com/nathansottung/gps-time/pull/198) |
| `gt-p080-followups` | `gt-p080-aircraft-transits` | [#199](https://github.com/nathansottung/gps-time/pull/199) |
| `gt-p081-sky-transits` | `gt-p080-followups` | [#200](https://github.com/nathansottung/gps-time/pull/200) |
| `gt-p082-solar-extras` | `gt-p081-sky-transits` | [#201](https://github.com/nathansottung/gps-time/pull/201) |
| `gt-p090-weather-receivers` | `gt-p082-solar-extras` | [#202](https://github.com/nathansottung/gps-time/pull/202) |
| `gt-p091-lookback` | `gt-p090-weather-receivers` | [#203](https://github.com/nathansottung/gps-time/pull/203) |
| `gt-p092-event-analysis` | `gt-p091-lookback` | [#204](https://github.com/nathansottung/gps-time/pull/204) |
| `gt-p093-data-packs` | `gt-p092-event-analysis` | [#205](https://github.com/nathansottung/gps-time/pull/205) |
| `gt-p094-clock-fit` | `gt-p093-data-packs` | [#206](https://github.com/nathansottung/gps-time/pull/206) |
| `gt-p095-mlat-fixtures` | `gt-p094-clock-fit` | [#207](https://github.com/nathansottung/gps-time/pull/207) |
| `gt-p102-thunder-range` | `gt-p095-mlat-fixtures` | [#208](https://github.com/nathansottung/gps-time/pull/208) |
| `gt-p105-desktop-tray` | `gt-p102-thunder-range` | [#209](https://github.com/nathansottung/gps-time/pull/209) |

Resolve fixes on their original branches, then merge them upward normally.
Review from the bottom to the top. When the accepted stack and GitHub
checks are ready, merge the standalone favicon PR to `main`, then land the
stack from the top down, each into its named base, with merge commits.
Merge Roadmap integration last. Keep all lower branches until the PRs that
use them as bases are closed.

## Validation

The pull request checks show the live GitHub CI state. Run the repo
checks before advancing a branch: Python compilation, generator smoke
test, Python suite, frozen web install, web type check, unit tests,
build and browser suite. Local browser coverage used the Cloud machine's
Chromium. The standalone favicon was also checked against the station
server's `/app/` route, including the previously failing 360 px overview.

## Next work and owner dependencies

- GT-P051–GT-P079 remain open below the transit work. Put future fixes on their
  applicable branches and merge upward. Keep persistence away from the PPS poller.
- Validate GT-P024 migration, GT-P031 timing under normal load, and GT-P030
  upgrade and rollback on a Pi. Gate H still requires the Pi 5/HAT and the
  owner-run 72-hour soak.
- GT-P032 needs the authoritative ephemeris digest and decisions on the
  remaining review findings and per-module account lifecycle. GT-P033 needs
  the original timestamped series for the 176 pulses.
- GT-P040 builds in CI. Pages setup/publication is an owner step. GT-P041
  still needs a clean-image build stage and first-boot profile verification.
  GT-P042 is awaiting the signing-tool choice.
- Later F9P and multi-station validation need physical equipment and the
  planned hardware data. Confirm the existing NTS/PTP hold before
  implementing [GT-P100](GT-P100.md) and [GT-P101](GT-P101.md).

## Aircraft transit feature request

GT-P080 was developed on `gt-p080-aircraft-transits` directly above the
GT-P050 branch at the owner's request. GT-P051 through GT-P079 remain open.
Use the [GT-P080 handoff](GT-P080.md) for the reader data requirements and
hardware validation. The built-in all-sky view shipped in this branch.
A native Stellarium bridge remains future work.


## Phase 8 remainder

- Validate the aircraft track limits and freshness on a live receiver.
  Aircraft forecasts require exact location mode. Candidate search extends
  at most 0.75° beyond the disk edge.
- GT-P081 needs an owner-selected radiosonde source and its data contract.
- GT-P082 still needs WMM coefficients and a global greyline overlay.

## Phase 9 remainder

- GT-P091 needs owner-approved acquisition streams, capture budgets and key
  provisioning before signed tasking and dashboard audit wiring.
- GT-P092 needs real sensor propagation calibration. GT-P093 needs selected
  redistributable datasets and consumers.
- GT-P094 and GT-P095 provide offline fixtures. RF hardware capture,
  timestamp calibration, uncertainty ellipses, reference catalogs, trust
  clusters and coordinated trials remain open.

## Phase 10 remainder

- [GT-P100](GT-P100.md) and [GT-P101](GT-P101.md) are held pending confirmation of the earlier owner
  instruction to stop before NTS/PTP.
- GT-P102 has a modeled acoustic range. Weather and VLF drivers, bearing
  and distributed timing remain open.
- [GT-P103](GT-P103.md) needs device and format selection for the proposed sensor suite.
- [GT-P104](GT-P104.md) needs partner selection, terms and sample payloads.
- GT-P105 needs a supported tray environment and packaging validation.
