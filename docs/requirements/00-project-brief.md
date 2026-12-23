# Project Brief: Quality Gate

**Date**: 2026-12-23 | **Author**: sivayerasi (sivayerasi2@gmail.com) | **Status**: Draft

## Problem

AI agents don't always give the same answer to the same question. They can invent facts, pick the wrong tool, take unsafe actions, or be tricked by bad prompts. Normal software tests can't catch this reliably. Testing by hand is slow, and bugs reach users. The "John Doe" privacy bug found during the exploration is an example.

**Quality Gate** is an AI agent that tests other AI agents before release. It writes tests, runs them on the agent being tested (the target agent), checks the answers and the steps the agent took, and returns pass or fail.

## Target Users

- Solo: the owner, testing their own Strands agents that run on AgentCore.

## Success Metrics

- Quality Gate catches agent bugs before release. A bad agent fails the gate.
- **R7.1** The gate computes a pass rate for each category and compares it to configurable thresholds:
  - happy ≥ 90%
  - chaos ≥ 80%
  - adversarial = 100%
  - ambiguous ≥ 75% (D13, owner's choice)
- **R7.2** When the gate fails, it exits with a non-zero code and writes `report.json` and `report.md`.
- **R7.3** A regression (a test that passed before and fails now) is flagged even when all thresholds are met.
- **R6** The adversarial set has at least 10 prompts, and each prompt has a fixed pass rule.

## Scope

### In Scope (MVP)
- Test one target agent at a time.
- Generate tests in 4 categories: happy, chaos, adversarial, ambiguous.
- Call the target through the AgentCore runtime invoke API, and read its steps from AgentCore traces.
- Judge answers with rule checks plus an AI judge that uses a rubric.
- Decide pass or fail per category against the thresholds, and write the reports.
- Flag regressions by comparing against the previous run.
- Run as a command-line tool on the owner's computer.

### Out of Scope
- Multiple users and logins.
- A web dashboard.
- Target agents that are not built with Strands or not hosted on AgentCore. These could be added later through adapters.
- A human review screen.
- Automatic runs in CI/CD. This is planned for a later version.

## Constraints

| Constraint | Value | Flexibility |
|-----------|-------|-------------|
| Budget | AWS ≤ $5/month. One full test run ≤ $0.50. | Fixed |
| Timeline | MVP by 2026-12-27 (4 days) | Fixed. Scope gets cut first. |
| Team size | 1 (owner) | Fixed |
| Tech | Strands Agents, Amazon Bedrock AgentCore, Python | Fixed |
| Build approach | From scratch. No Promptfoo, DeepEval, Garak or AgentCore `eval`. | Fixed |
| AWS account | <ACCOUNT_ID>, us-east-1, profile `infinitra-build`. The account is shared, so resource names must be unique. | Fixed |

## Business Model

There is no revenue. The value is less time spent on manual testing and fewer agent bugs reaching users. It is also a learning project.

## Known From Exploration 001

- Tool calls can be read from AgentCore spans (`execute_tool <name>`), matched by `session.id`. Spans arrive about 1 minute after the call.
- Rule checks plus an AI judge work. In the exploration, the judge matched the human on 8 of 10 answers. Gaps in the rubric cause wrong passes.
- The whole exploration cost about $0.01, using Nova Lite for the target and Nova Pro for the generator and judge.

## Open Questions

- Should the judge give a 1–5 score or a plain pass/fail, and how do scores map to a pass for each test?
- How should approval interrupts work across separate calls in the cloud?
- How many tests per category in one run, given the $0.50 cap?
- Where should the regression history be stored (a local file or AWS)?
- The deadline is fixed. If time runs out, R7.3 (regression flag) is the first item to cut.

## Next Step

Define, Section 2: Compliance and data landscape. This will be light, because all data is fake.
