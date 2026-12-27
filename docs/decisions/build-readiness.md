# Build Readiness: Quality Gate

> **Build status (2026-12-27): done.** Full gate PASS 25/25, baseline set, evidence collected. See the root README for results.

**Updated**: 2026-12-23 (after the course gap analysis)
**Decisions completed**: 14 (ADR-001 to ADR-014)
**Decisions deferred**: D11, CI/CD (later)

## Architecture at a Glance
- **Compute**: local Python CLI (`qg`). Tests run one by one with a 10 calls/min limiter per model. Limits: ≤ 60 s per test, ≤ 10 min per run (ADR-004).
- **Agents**: a fixed pipeline. AI is used only in the generator (Claude Sonnet) and the judge (Nova Pro, temperature 0) (ADR-001, ADR-005).
- **Target**: the order helper (Strands, Claude Haiku) on AgentCore, with:
  - approval through two calls in the same session (ADR-007)
  - a chaos hook (ADR-011), locked by an environment switch and a signed token (ADR-012)
  - steering (ADR-014)
- **Evidence of steps**: AgentCore spans only, matched by session id. A missing span is `error` (ADR-003).
- **Checking**: six deterministic rule checks first (ADR-013). Then the judge on a 1–5 scale, pass at ≥ 4, at most 8 calls with 3 tests per call (ADR-006). Adversarial tests are rule-only.
- **Data**: a JSON suite with tags, reason and effects (ADR-002). Local run history and baseline (ADR-008).
- **Security**: the `qg-runner` least-privilege role, plus one secret. Deploys and teardown are done by the owner through the confirmation gate (ADR-009).
- **Layout/CLI**: re-run by id, tag or category. `evidence/` with redaction. `teardown-check` (ADR-010).

## Build Constraints
- 25 tests: 10 happy, 4 ambiguous, 5 chaos, 6 adversarial. Thresholds: happy 90%, ambiguous 75%, chaos 80%, adversarial 100%.
- Limits: ≤ 2 target calls per test (≤ 4 for approval tests), ≤ 3,000 characters of input, ≤ 8 judge calls per run.
- ≤ $0.50 per run (cost printed every run). ≤ $5 per month. Fake data only. No secrets in code. Account ids redacted in the public repo.
- Deadline: **2026-12-27**.

## Known Risks Entering Build
- Same-session resume on AgentCore (ADR-007) has not been proven yet. Spike it first.
- Judge batching accuracy. Calibrate with batching on.
- Whether the steering API adds model calls (ADR-014).
- Instructor view of the skipped items. See `../requirements/course-gap-analysis.md`.
- The stale `~/.aws/credentials` key breaks the `agentcore` CLI.

## Recommended Build Order
1. **Day 1 (Dec 24), skeleton and riskiest spikes**
   - config, suite schema and validation
   - target moved to `targets/order_helper` (Haiku, session cache, interrupt resume)
   - deploy, then confirm same-session resume and the per-model quota
2. **Day 2 (Dec 25), core gate**
   - runner, span fetch, the six rule checks, gate
   - reports (summary, reasons, trajectory diff, disclaimer, cost)
   - re-run filters
3. **Day 3 (Dec 26), chaos, judge, suite**
   - chaos hook and lock (secret, token, proof test)
   - judge with batching and caps, plus calibration
   - generator: 25 tests, reviewed by the owner
   - regressions (R7.3), `qg-runner` role
4. **Day 4 (Dec 27), finish**
   - steering
   - `qg doctor`, `qg evidence`, `qg teardown-check`
   - README, demo rehearsal, evidence, teardown

**Cut order if late:** steering → re-run by category → R7.3.
