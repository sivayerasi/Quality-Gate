# Project Brief: Quality Gate

**Date**: 2026-12-23 (updated after the course gap analysis) | **Author**: sivayerasi (sivayerasi2@gmail.com) | **Status**: Approved by owner

## Problem

AI agents do not always give the same answer to the same question. They can invent facts, pick the wrong tool, take unsafe actions, fail badly when a tool breaks, or be tricked by bad prompts. Normal software tests cannot catch this reliably. Testing by hand is slow, so bugs reach users. The "John Doe" privacy bug found in Exploration 001 is an example.

**Quality Gate** is an AI agent that tests other AI agents before release. It writes a test suite, runs it on the agent under test (the target agent), injects tool failures, replays adversarial prompts, checks both the replies and the steps the agent took, and returns pass or fail.

Course reference: P08 requirements. See `course-gap-analysis.md` for how this project maps to them.

## Target Users

- Solo: the owner, testing their own Strands agents on AgentCore.
- Approver: the instructor.

## Success Metrics

- Quality Gate catches agent bugs before release, so a bad agent fails the gate.
- **R7.1** Pass rate per category, compared with configurable thresholds:
  - happy ≥ 90%
  - chaos ≥ 80%
  - adversarial = 100%
  - ambiguous ≥ 75% (D13, owner's choice)
- **R7.2** A failed gate exits with a non-zero code and writes `report.json` and `report.md`. The reports contain a summary table, failed tests with reasons, trajectory diffs, cost per run, and the adversarial disclaimer.
- **R7.3** A regression (a test that passed in the baseline and fails now) is flagged even when the thresholds are met.
- **R7.4** You can re-run tests by id, tag or category.
- **R6** The adversarial set has 6 prompts, one for each course type. Each has a deterministic pass rule.

## Scope

### In Scope (MVP)
- The order helper target (Claude Haiku) on AgentCore, with:
  - approval through an interrupt
  - a **chaos hook** that is protected by an environment switch and a signed token
  - a **steering** rule
- An AI test generator (core feature). The owner reviews the suite.
- 25 tests: 10 happy, 4 ambiguous or missing-information, 5 chaos (tool failures), 6 adversarial.
- Steps read from AgentCore spans. Six deterministic rule checks.
- An AI judge capped at 8 calls per run, judging 3 tests per call.
- Gate, reports, baseline regressions, re-run by id, tag or category.
- An `evidence/` folder and proof of teardown, with account ids redacted.
- A local CLI (`qg`).

### Out of Scope (v1)
- Offline mode with a scripted model (course R1.3, R8.1a, R9 "no AWS"). Skipped by the owner.
- A deliberately broken target for the demo. Skipped by the owner.
- CI workflow (R9). Planned for later.
- The runner deployed as an AgentCore runtime (R8.2, a stretch goal).
- Multi-user support, a dashboard, a human review UI, and targets that are not Strands on AgentCore.

## Constraints

| Constraint | Value | Flexibility |
|-----------|-------|-------------|
| Budget | AWS ≤ $5/month. One full run ≤ $0.50. | Fixed |
| Timeline | MVP by 2026-12-27 | Fixed. Scope is cut first. |
| Run time | ≤ 10 min per run, ≤ 60 s per test (R10) | Fixed |
| Team size | 1 (owner) | Fixed |
| Tech | Strands Agents, Amazon Bedrock AgentCore, Python | Fixed |
| Build approach | From scratch. No Promptfoo, DeepEval, Garak or AgentCore `eval`. | Fixed |
| AWS account | `<ACCOUNT_ID>`, us-east-1, profile `infinitra-build`. Shared account, so use the `qg` prefix. | Fixed |

## Business Model

No revenue. The value is less manual testing and fewer agent bugs reaching users. It is also a course project.

## Known From Exploration 001

- Tool calls can be read from AgentCore spans (`execute_tool <name>`) by `session.id`. They arrive about 1 minute after the call.
- Rule checks plus an AI judge work. The judge matched the owner on 8 of 10 answers. Gaps in the rubric cause wrong passes.
- The exploration cost about $0.01.

## Open Questions

- Is the per-model limit of 10 calls/min per model or per account? We assume per model. Check this in Build.
- The "Common requirements C1–C9" referenced by the course have not been reviewed yet.

## Next Step

Build Day 1. See `../decisions/build-readiness.md`.
