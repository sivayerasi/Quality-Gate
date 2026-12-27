# ADR-005: Model Choices — Judge, Test Generator, Order Helper

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: AI/ML
**Reversibility**: 🚪🚪 Two-way door (model IDs are config values)

## Context
The riskiest bet is a wrong judge. The judge must not share blind spots with the target (risk 9). Each model is limited to 10 calls/min (assumed per model), and the owner wants a different model for each role. In Exploration 001, Nova Pro as judge agreed with the owner on 8/10 answers, and its miss (t02) was caused by a gap in the rubric.

## Decision
| Role | Model | Calls per run |
|---|---|---|
| Order helper (target) | **Claude Haiku** | ~51 |
| Judge | **Amazon Nova Pro** (temperature 0) via Strands Evals `OutputEvaluator` | ~19 (adversarial tests are rule-only) |
| Test generator | **Claude Sonnet** | 0 per run (runs once, on demand) |

- All model IDs live in config, not in code.
- The judge must pass **calibration** (≥ 80% agreement with the owner's marks) before its verdicts are trusted.
- If calibration fails, switch the judge to Claude Sonnet and re-check.

## Options Considered
### Option A: Nova Pro judge, Claude Sonnet generator (chosen)
- Pros: the judge comes from a different family than the Haiku target; proven in the exploration; cheap; Sonnet writes strong tests.
- Cons: Nova Pro is medium strength and missed t02 (mitigated by the improved rubric and calibration).
### Option B: Claude Sonnet judge, Nova Pro generator
- Pros: a strong judge.
- Cons: same family as the Haiku target, so it may share its blind spots.
### Option C: Llama or Mistral judge
- Pros: a different family.
- Cons: untested here; structured output may be weaker.

## Consequences
### Positive
- Three different models, so no single model grades itself.
- Cost per run is about cents, well under $0.50.
### Negative
- Haiku and Sonnet are both Claude. That is acceptable because the generator's output is reviewed by a human.
### Follow-up Actions
- [ ] Confirm the exact Haiku, Sonnet and Nova Pro inference profile IDs and their quotas in us-east-1 (owner, start of Build; needs a fresh SSO login)
- [ ] Run calibration on the first full run (owner)

## Review Trigger
Revisit if judge calibration is < 80%, or if a model is not available or is throttled.

---

## Plain-Language Summary
**What we decided**: Three different AI models. Claude Haiku is the order helper, Nova Pro is the judge, and Claude Sonnet is the test writer.
**What this means**: The judge does not share the order helper's blind spots.
**What this costs**: A few cents per run.
**What we're giving up**: The strongest possible judge (Sonnet). We can switch if needed.
**What would trigger a change**: The judge agreeing with your marks less than 80% of the time.
