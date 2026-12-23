# Build Readiness: Quality Gate

**Decisions completed**: 10 (ADR-001 to ADR-010)
**Decisions deferred**: D11, CI/CD integration (after v1)

## Architecture at a Glance
- **Compute**: local Python CLI (`qg`). Tests run sequentially, with a 10 calls/min limiter per model (ADR-004).
- **Agents**: a fixed pipeline. The AI is used only in the generator (Claude Sonnet) and the judge (Nova Pro, temperature 0) (ADR-001, ADR-005).
- **Target**: the order helper, a Strands agent using Claude Haiku, on AgentCore. Approval works by two calls in the same session (ADR-007).
- **Evidence**: AgentCore spans only, matched by session id. After the run, poll for up to 60 s. A missing span is an `error` (ADR-003).
- **Judging**: rules first. A 1–5 score where ≥ 4 passes and 3 is borderline. Low confidence means `needs_review`. Adversarial tests are rule-only (ADR-006).
- **Data**: a JSON suite (ADR-002). Local run history, compared with the baseline, or with the latest run if there is no baseline (ADR-008).
- **Security**: the `qg-runner` least-privilege role. Deploys are manual and go through the confirmation gate (ADR-009).
- **Layout/CLI**: ADR-010.

## Build Constraints
- 23 tests: 10 happy, 5 chaos, 4 adversarial, 4 ambiguous. Thresholds are 90 / 80 / 100 / 75 %.
- The run takes ≤ 4 min and costs < $0.50. AWS spend stays < $5 per month. Fake data only. No secrets in code.
- Deadline: **2026-12-27**.

## Known Risks Entering Build
- **The Haiku quota**: the 4-minute target needs ≥ ~17 calls/min. Check this first.
- **The same-session resume on AgentCore** (ADR-007) is unproven in the cloud. Spike it early.
- **Judge accuracy**: rubric fixes (t02, t10) and calibration.
- **The stale `~/.aws/credentials` key** breaks the `agentcore` CLI. Remove it.

## Recommended Build Order
1. **Day 1, walking skeleton**: the config, the suite schema, and the target moved to `targets/order_helper` (Haiku, session cache, interrupt resume). Deploy it, then confirm the quota and the same-session resume.
2. **Day 2**: the runner, trace fetch from spans, rule checks, and the gate with reports and exit code (R7.1, R7.2).
3. **Day 3**: the generator (23 tests), the judge with the 1–5 scale and the new rubric, calibration, the regression check (R7.3), and the `qg-runner` IAM role.
4. **Day 4**: `qg doctor`, the README, a demo rehearsal, a saved backup report, and cleanup (delete the cloud target after the demo if wanted).
