# ADR-006: Judge Scoring — 1–5 Score, Pass at ≥ 4

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: AI/ML
**Reversibility**: 🚪🚪 Two-way door (the pass mark is config)

## Context
In Exploration 001 the owner graded one answer as "moderate" (t10). Pass/fail had no place for it. The judge is the riskiest bet, so its output must be easy to check and to calibrate.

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
- Calibration (ADR-005) compares the judge's pass/fail (score ≥ 4) with the owner's marks.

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

## Review Trigger
Revisit if more than 20% of tests score 3 (the scale may be unclear), or if calibration is < 80%.

---

## Plain-Language Summary
**What we decided**: The judge gives each answer a score from 1 to 5. A score of 4 or more passes. A 3 fails but is marked "borderline", so you can look at it.
**What this means**: Reports show how good each answer is, not just yes or no.
**What this costs**: Nothing extra.
**What we're giving up**: A little simplicity.
**What would trigger a change**: Too many answers scoring 3, or the judge disagreeing with you.
