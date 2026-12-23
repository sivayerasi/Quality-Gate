# ADR-008: Run History and Regression Baseline — Local Files

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Data
**Reversibility**: 🚪🚪 Two-way door

## Context
R7.3 says a test that passed before and fails now must be flagged, even when the thresholds are met. This needs stored run history. Quality Gate is a local command, there is one user, the budget is $5 a month, and the deadline is 4 days away. CI/CD is out of scope for v1.

## Decision
- Every run is saved locally to `runs/<target>/<run_id>.json`. The `run_id` is a UTC timestamp.
- `runs/<target>/baseline.json` points to the run the owner marked as known-good, using the command `qg baseline set <run_id>`.
- **Compare with the baseline.** If no baseline is set, compare with the latest previous run.
- A regression is a test id that has `pass` in the comparison run and `fail`, `error` or `needs_review` in the current run. Regressions are listed in `report.json` and `report.md`, and they are flagged even when the gate passes.
- A test that does not exist in the comparison run is reported as **new**, not as a regression.

## Options Considered
### Option A: Local files, baseline first, latest run as fallback (chosen)
- Pros: free; simple; works offline; easy to inspect and demo. A bug keeps being flagged until it is fixed.
### Option B: S3
- Pros: durable; CI/CD can read it.
- Cons: needs extra IAM, setup and cost; too much for the deadline.
### Option C: Local files, always compare with the latest run
- Pros: simplest.
- Cons: a failure is only flagged once. After that it hides, because the latest run also failed.

## Consequences
### Positive
- Regressions keep showing until they are fixed or a new baseline is set.
### Negative
- History lives on a single machine. Moving to S3 is the path when CI/CD arrives (D11).
### Follow-up Actions
- [ ] Add `runs/` to `.gitignore`, or commit only the baseline (owner, Build)

## Review Trigger
Revisit when CI/CD integration (D11) starts.

---

## Plain-Language Summary
**What we decided**: Each run is saved as a file on your computer. You mark one good run as the "baseline". New runs are compared with it to catch anything that broke.
**What this means**: A bug keeps getting flagged until you fix it.
**What this costs**: Nothing.
**What we're giving up**: Cloud storage. That can be added later for CI/CD.
**What would trigger a change**: Starting CI/CD.
