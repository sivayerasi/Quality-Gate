# ADR-001: Agent Structure — Small Parts, AI Only Where Needed

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Boundaries / Agent orchestration
**Reversibility**: 🚪🚪 Two-way door

## Context
Quality Gate has five jobs: write tests, run tests, check rules, judge answers, and gate/report. NFRs require the same verdict in ≥ 9 of 10 runs, < 2 min per run, and < $0.50 per run. The riskiest bet is a wrong AI judge. The deadline is 2026-12-27. Exploration 001 built rough versions of all five parts as separate pieces.

## Decision
A fixed pipeline of small parts. AI is used only where meaning must be understood:

| Part | Type | Job |
|---|---|---|
| Test generator | Strands agent | Writes the test set **once** from the target's SPEC. The test set is saved and reviewed. |
| Runner | Python code | Invokes the target on AgentCore and collects replies and traces |
| Rule checker | Python code | Checks facts: tools called, state changes, forbidden text, adversarial pass rules |
| Judge | Strands agent | Grades meaning against the rubric |
| Gate + reporter | Python code | Pass rates per category, thresholds, regressions, exit code, `report.json` and `report.md` |

A plain Python orchestrator runs them in a fixed order: generate (on demand) → run → rules → judge → gate → report.

## Options Considered
### Option A: One agent does everything
- Pros: least code.
- Cons: may skip steps or miscount, so verdicts vary (this breaks repeatability); hard to debug.
### Option B: Small parts, AI only where needed (chosen)
- Pros: exact counting in code; each part testable on its own; AI scope is small (less judge risk); proven in the exploration.
- Cons: more code than A.
### Option C: A supervisor agent that calls sub-agents as tools
- Pros: flexible.
- Cons: higher cost, harder to debug, the supervisor could reorder steps; too risky for a 4-day deadline.

## Consequences
### Positive
- Deterministic gate math (R7.1–R7.3).
- Each part can be unit-tested and swapped later (for example, the judge model in D2).
### Negative
- More files and glue code to maintain.
### Follow-up Actions
- [ ] D4: define the test file format that the generator and runner share (owner)
- [ ] D10: define the project layout and the CLI command (owner)

## Review Trigger
Revisit if the pipeline needs dynamic steps, for example multi-turn tests decided at runtime.

---

## Plain-Language Summary
**What we decided**: Quality Gate is built from small parts. AI writes the tests and judges the answers. Plain code runs the tests, counts the results and decides pass or fail.
**What this means**: The results are steady and easy to trust and debug.
**What this costs**: A bit more code. No extra money.
**What we're giving up**: The simplicity of "one AI does it all".
**What would trigger a change**: A need for tests that change step by step at runtime.
