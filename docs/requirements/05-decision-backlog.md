# Decision Backlog: Quality Gate

**Date**: 2026-12-23 | **Author**: sivayerasi | **Status**: Complete

## Already Decided (constraints)
- Strands Agents + Amazon Bedrock AgentCore, Python, built from scratch with no eval frameworks.
- Rule checks + AI judge with a rubric. Calibration ≥ 80%. A `needs_review` state for unclear verdicts.
- 23 tests: 10 happy, 5 chaos, 4 adversarial, 4 ambiguous. Thresholds as in R7.1 / D13.
- Run time < 2 min, < $0.50 per run, < $5 per month, fake data only.

## Pending Decisions
| ID | Decision | Category | Priority | Door | Blocked by | Why it matters |
|---|---|---|---|---|---|---|
| D1 | Agent structure (one agent or several: generator, judge, reporter) | Boundaries | High | 🚪🚪 | none | Shapes all the code |
| D2 | Judge model (Nova Pro or another model family) | AI/ML | High | 🚪🚪 | D1 | Riskiest bet: wrong verdicts |
| D3 | Score style (pass/fail or 1–5 with a pass mark) | AI/ML | High | 🚪🚪 | D2 | Owner wanted a "moderate" grade |
| D4 | Test file format and schema | Data | High | 🚪🚪 | none | Fixed, reviewed test set (risk 5) |
| D5 | Trace source (AgentCore spans, with or without agent-reported fallback) | Observability | High | 🚪🚪 | none | ~1 min span delay vs the 2-minute target |
| D6 | Handling approval interrupts on AgentCore | Integration | Medium | 🚪🚪 | D5 | Approval tests must work in the cloud |
| D7 | Storing run history for regression checks (R7.3) | Data | Medium | 🚪🚪 | D4 | Needed to detect regressions |
| D8 | Parallel execution model | Compute | Medium | 🚪🚪 | D5 | 23 tests in < 2 min |
| D9 | Least-privilege IAM for Quality Gate | Security | Medium | 🚪🚪 | D5, D6 | No admin (CR-2) |
| D10 | Project layout and CLI command | Boundaries | Medium | 🚪🚪 | D1 | Demo needs one command |
| D11 | CI/CD integration (after v1) | Deployment | Low | 🚪🚪 | D10 | Out of scope for v1 |

## Order for Decide
D1 → D4 → D5 → D2 → D3 → D6 → D8 → D7 → D9 → D10 → (D11 later)
