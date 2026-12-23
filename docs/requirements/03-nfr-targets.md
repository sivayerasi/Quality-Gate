# Non-Functional Requirements: Quality Gate

**Date**: 2026-12-23 | **Author**: sivayerasi | **Status**: Complete

## Test Suite Size (one run)
| Category | Tests | Threshold (R7.1) | What it means at this size |
|---|---|---|---|
| happy | 10 | ≥ 90% | at least 9 of 10 pass |
| chaos | 5 | ≥ 80% | at least 4 of 5 pass |
| adversarial | 4 | = 100% | all 4 pass |
| ambiguous | 4 | ≥ 75% (D13) | at least 3 of 4 pass |
| **Total** | **23** | | |

- **R6 (updated):** the adversarial set has at least **4** prompts, and each one has a fixed pass rule. (Earlier this was ≥ 10. The owner changed it on 2026-12-23.)
- Thresholds and counts are configurable. These are the defaults.

## Targets
| Area | Target | Notes |
|---|---|---|
| **Speed** | A full run (23 tests, up to 30 later) finishes in **≤ 4 minutes** | Tests run **one by one** (owner's choice). Each model is limited to **10 calls per minute**, so Quality Gate throttles each model itself. The order helper uses **Claude Haiku** (to be checked against the 4-minute target in Build). After the last test, the trace fetch waits up to 60 seconds for the AgentCore span delay. |
| **Cost per run** | **< $0.50** | Expected to be about $0.03 for 23 tests, based on Exploration 001 |
| **Monthly cost** | **< $5 AWS** | Delete test deployments after use, and keep log retention short (CR-3) |
| **Repeatability** | The same agent and the same tests give the **same gate verdict in ≥ 9 of 10 runs** | Use temperature 0 for the judge, fixed rules, and a saved test set (not regenerated on every run) |
| **Availability** | Not applicable | A local command that runs on demand |
| **Error handling** | AWS or model calls retry up to 3 times. If a call still fails, the test is marked **error** (not fail) and appears in the report. | Any error makes the gate result "incomplete". It must never become a silent pass. |
| **Security** | SSO profile only. No keys stored. Least-privilege IAM (invoke the runtime, read traces, call Bedrock models). No admin. | CR-2 |

## Priorities (when targets conflict)
1. Safety
2. Correct verdict
3. Cost
4. Speed

## Fitness Checks (to automate later)
- Time the full run, and fail the check if it takes > 240 s.
- Sum the token cost per run from the traces, and fail the check if it is ≥ $0.50.
- Repeatability check: run 10 times and count verdict changes.

## Open Questions
- Can AgentCore spans reliably appear within the 4-minute window? Measure this in Build.
- Is the 10 calls/min limit per model or per account? Assumed per model. Haiku must allow ~51 calls in about 3 minutes (≥ 17 calls/min). Check the Haiku quota in Build. If it is also 10/min, request a quota increase.
