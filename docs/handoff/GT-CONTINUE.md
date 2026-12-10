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
| `gt-p050-pps-history` | `gt-p043-web-bundle` | See the integration PR's stack |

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

- Start GT-P051 from `gt-p050-pps-history`. Continue stability persistence,
  TIE/MTIE, integrity and diagnostics in the order in the implementation
  plan. Keep persistence away from the PPS poller.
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
  implementing GT-P100 and GT-P101.

## Aircraft transit feature request

GT-P080 was developed on `gt-p080-aircraft-transits` directly above the
GT-P050 branch at the owner's request. GT-P051 through GT-P079 remain open.
Use the [GT-P080 handoff](GT-P080.md) for the reader data requirements and
hardware validation. The built-in all-sky view shipped in this branch.
A native Stellarium bridge remains future work.
