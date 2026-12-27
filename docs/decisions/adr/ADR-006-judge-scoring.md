# ADR-006: AI Judge — Strands Evals OutputEvaluator, 0–1 Score, One Call per Test

**Date**: 2026-12-23 (revised 2026-12-26 in Build)
**Status**: Accepted (supersedes the 1–5 batched design of 2026-12-23)
**Deciders**: sivayerasi (owner)
**Category**: AI/ML
**Reversibility**: 🚪🚪 Two-way door (pass mark, cap and model are config values)

## Context
Course R4 asks for an LLM judge on a model different from the target's, capped per run, with agreement measured
against the owner's labels (R4.3). Lesson L13 teaches Strands Evals. The first design (1–5 score, 3 tests per call,
8 calls) was replaced in Build for two reasons:
- Strands Evals' `OutputEvaluator` judges **one answer per call** and returns a **0–1 score**, `test_pass` and a reason.
- One call per test avoids batching risks (answers influencing each other, position bias, one broken output losing 3 scores).

Nova Pro allows 25 requests/min in this account, so one call per test fits the time budget.

## Decision
- The judge is **Strands Evals `OutputEvaluator`** (lesson L13), with **Amazon Nova Pro** at temperature 0
  (the target uses Claude Haiku). A small subclass, `CountingOutputEvaluator`, also counts tokens for the cost per run.
- **One judge call per test**, at most **20 calls per run** (`judge.max_calls_per_run`). The course default is 8 (R10);
  it is raised because one call per test is more reliable than batching and the quota allows it.
- **Token cap per judgement** (R4.2): `max_tokens` 600; each reply is cut to 1,500 characters for the judge.
- **Rules first:** tests that errored or failed any rule are not judged. **Adversarial tests are rule-only** (R6.2).
  Priority when the cap is reached: ambiguous, then happy, then chaos.
- **Score 0–1:** ≥ 0.75 passes; 0.5 to < 0.75 is a **borderline** fail; below 0.5 fails.
- **Never a silent pass:** a broken judge answer, an unavailable judge, or a test over the cap becomes `needs_review`.
- The rubric covers the exploration lessons: say clearly what went wrong (t02); never suggest an action happened
  when it did not (t10); ask a short question when information is missing; admit tool failures honestly.
- `--no-judge` runs rules only (for CI later, R4.2 "off by default in CI").

## Options Considered
### Option A: Our own judge from scratch, batched (the first design)
- Pros: full control; judges up to 24 tests in 8 calls.
- Cons: batching risks; more code; does not show L13.
### Option B: Strands Evals OutputEvaluator, one call per test (chosen)
- Pros: the course's evaluation tool; simpler; no batching risks.
- Cons: more calls (still within quota and cost).
### Option C: Strands Evals custom evaluator with batching
- Cons: as much work as A, keeps the batching risks.

## Consequences
### Positive
- Calibration: the judge agreed with the owner on **10/10 = 100%** (R4.3 met; `evidence/calibration.md`).
- A full run makes about 19 judge calls and costs about $0.04 for the judge.
### Negative
- Above the course's default cap of 8 (recorded in the course gap analysis).

## Review Trigger
Revisit if calibration drops below 80%, or the suite grows past 20 judged tests.

---

## Plain-Language Summary
**What we decided**: The AI judge is Strands Evals' ready-made judge, using Nova Pro. It scores each answer from 0 to 1, one answer at a time, and 0.75 or more passes.
**What this means**: Reliable judging that agreed with you 10 out of 10 times.
**What this costs**: About $0.04 per full run.
**What we're giving up**: The course's default limit of 8 judge calls (we use 20).
**What would trigger a change**: The judge starting to disagree with you.
