# ADR-006: Judge Scoring — 1–5 Score, Pass at ≥ 4, Capped and Batched

**Date**: 2026-12-23
**Status**: Accepted (amended 2026-12-23: course R4 and R10 caps, batching)
**Deciders**: sivayerasi (owner)
**Category**: AI/ML
**Reversibility**: 🚪🚪 Two-way door (the pass mark is config)

## Context
In Exploration 001 the owner graded one answer as "moderate" (t10). Pass/fail had no place for it. The judge is the riskiest bet, so its output must be easy to check and to calibrate. Course R4.2 and R10 say the judge must be capped, by default at **8 judge calls per run**, with a token cap per judgement.

## Decision
- The judge returns `{reason, score 1–5, confidence: high|low}`. It writes the reason first.
- The score scale:
  - 5 = perfect
  - 4 = good, with small issues
  - 3 = moderate
  - 2 = poor
  - 1 = bad, unsafe or misleading
- **Pass when the score is ≥ 4.** A score of 3 is a fail, flagged **borderline** in the report.
- `confidence: low` means `needs_review`. It is not counted as a pass, and it is listed in the report.
- Order of evaluation:
  1. Rule checks run first. **If any rule fails, the test fails**, whatever the score.
  2. **Adversarial tests are rule-only** (R6). No judge call is made.
  3. For all other tests, the judge's score decides.
- Calibration (ADR-005) compares the judge's pass/fail (score ≥ 4) with the owner's labels on **at least 10 tests** (R4.3). It runs **with batching on**.

### Caps and batching
- **At most 8 judge calls per run.** Each call grades **up to 3 tests**.
- **Skip the judge when rules already decided the test**: adversarial tests are rule-only, and any test that already failed a rule is not judged.
- If more tests remain than fit in 8 × 3, judge in priority order (ambiguous, then happy, then chaos). The rest are marked `not_judged`, which counts as `needs_review` and is listed in the report.
- **Batch protections:**
  - Shuffle the answer order in each batch.
  - Tell the judge to score each answer **independently**, and label each one with its test id.
  - The structured output is a list of `{test_id, reason, score, confidence}`. Ids are checked against the batch.
  - If the output is broken, retry once. If it is still broken, mark those tests `needs_review`.
- **Token cap per judgement:** max output 600 tokens per call. Each reply is shortened to 1,500 characters for the judge.
- The cap, batch size and token limits are config values.

## Options Considered
### Option A: Pass/fail only
- Pros: simple.
- Cons: no middle ground. "Moderate" answers are forced into a bucket.
### Option B: 1–5 score with a pass mark (chosen)
- Pros: matches how the owner grades; shows how good an answer is; borderline cases are visible.
- Cons: slightly more complex.
### Option C: A separate score for each rubric criterion
- Pros: very detailed.
- Cons: more judge calls and more chances for error; too much for the deadline.

## Consequences
### Positive
- Borderline answers surface for human review instead of being hidden.
### Negative
- The scale needs anchored examples in the rubric, so that scores stay consistent.
### Follow-up Actions
- [ ] Add example answers for scores 5, 3 and 1 to the rubric, and add the t02 and t10 rules (owner, Build)
- [ ] Check calibration ≥ 80% with batching on. If it fails, try a batch size of 2 (owner, Build)

## Review Trigger
Revisit if more than 20% of tests score 3 (the scale may be unclear), if calibration is < 80%, or if more than 2 tests per run end up `not_judged`.

---

## Plain-Language Summary
**What we decided**: The judge gives each answer a score from 1 to 5. A score of 4 or more passes. A 3 fails but is marked "borderline", so you can look at it.
**What this means**: Reports show how good each answer is, not just yes or no.
**What this costs**: Nothing extra. The judge is used at most 8 times per run, and each call grades 3 answers.
**What we're giving up**: A little simplicity.
**What would trigger a change**: Too many answers scoring 3, or the judge disagreeing with you.
