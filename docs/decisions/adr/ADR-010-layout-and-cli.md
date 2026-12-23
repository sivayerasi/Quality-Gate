# ADR-010: Project Layout and CLI

**Date**: 2026-12-23
**Status**: Accepted (the command details will be refined in Build)
**Deciders**: sivayerasi (owner)
**Category**: Boundaries
**Reversibility**: 🚪🚪 Two-way door

## Context
The instructor needs a one-command live demo, readable code and reports. ADR-001 defines a fixed pipeline of small parts.

## Decision
### Layout
```
quality_gate/   cli.py config.py suite.py generator.py runner.py traces.py rules.py judge.py gate.py report.py
targets/order_helper/        AgentCore project for the target
suites/<target>.json         saved, reviewed test suite (ADR-002)
runs/<target>/               run history + baseline.json (ADR-008)
qg.config.json               models, rate limits, thresholds, pass mark, calibration minimum
iam/qg-runner-policy.json    least-privilege role (ADR-009)
tests/                       unit tests for Quality Gate itself
docs/                        decisions, explorations
```
The exploration code (`target_agent/`, `qgtarget/`, `spike_*.py`, `run_rules.py`) is kept for reference and will move to `explore/`.

### CLI (`qg`)
| Command | Purpose |
|---|---|
| `qg doctor` | Checks login, the role, models, quotas and the target |
| `qg generate --target T` | Writes `suites/T.json` (once) |
| `qg suite show --target T` | Prints the suite as a table for review |
| `qg calibrate --target T` | The owner marks answers; checks judge agreement ≥ 80% |
| `qg run --target T` | Runs the gate. Writes `report.json` and `report.md`. Exit code 0 = pass, non-zero = fail or incomplete |
| `qg baseline set <run_id>` | Marks a known-good run |

The demo command is `qg run --target order_helper`.

## Options Considered
- **A single script:** rejected. It is hard to test and to explain.
- **A package plus a CLI (chosen):** each ADR part maps to one module.

## Consequences
- Each module can be unit-tested on its own.
- The exact flags and the exit-code numbers will be finalized in Build.

## Review Trigger
Revisit when D11 (CI/CD) starts.

---

## Plain-Language Summary
**What we decided**: Each job lives in its own file, and a few simple `qg` commands run them. The main command is `qg run`.
**What this means**: The demo is a single command, and the code is easy for the instructor to follow.
**What this costs**: Nothing.
**What we're giving up**: Nothing important.
**What would trigger a change**: Adding CI/CD.
