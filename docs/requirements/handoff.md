# Define Handoff: Quality Gate

**Date**: 2026-12-23 | **Next phase**: Decide

**What**: an AI agent (Strands) that tests other Strands agents on AgentCore. It generates and stores tests, runs them, checks the steps and answers with rules plus an AI judge, and returns pass/fail per category. A failed gate gives a non-zero exit code plus `report.json` and `report.md`.

**Who**: solo owner. The instructor approves (demo, reports, code, docs) by **2026-12-27**.

**Key numbers**:
- 23 tests (10 happy, 5 chaos, 4 adversarial, 4 ambiguous).
- Thresholds: 90%, 80%, 100%, 75%.
- Run time < 2 min. Cost < $0.50 per run and < $5 per month.
- Same verdict in at least 9 of 10 runs.

**Rules**: fake data only (CR-1), no secrets (CR-2), short log retention (CR-3).

**Riskiest bet**: the AI judge is wrong. Mitigations: rules first, a better rubric, calibration ≥ 80%, and a `needs_review` state.

**Artifacts**:
- `00-project-brief.md`
- `01-compliance.md`
- `02-stakeholders.md`
- `03-nfr-targets.md`
- `04-risks.md`
- `05-decision-backlog.md`
- `../explorations/001-strands-agent-tests-agentcore-agents.md`

**Decisions to make**: D1–D10 (D11 later).
