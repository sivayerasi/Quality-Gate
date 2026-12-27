# ADR-014: Steering in the Order Helper

**Date**: 2026-12-23
**Status**: Accepted (amended 2026-12-26: built and proven in AWS)
**Deciders**: sivayerasi (owner)
**Category**: Agent design
**Reversibility**: 🚪🚪 Two-way door

## Context
Course learning goal L7 is steering. Strands provides steering handlers (`strands.vended_plugins.steering`, also available under `strands.experimental.steering`). They give the agent just-in-time guidance before it acts. The order helper has two risky behaviours that steering can guard: cancelling orders that are not `processing`, and revealing data about anyone other than the signed-in customer.

## Decision
- A deterministic `SteeringHandler` (`targets/order_helper/app/agent/steering.py`, `LookupBeforeCancel`) with the
  `LedgerProvider` and two rules:
  1. **Before `cancel_order(X)` (`steer_before_tool`):** if X was not looked up yet (get_order or list_orders) → **Guide**
     "look it up first"; if the lookup shows X is not `processing` → **Guide** "it cannot be cancelled, explain"; else **Proceed**.
  2. **After the model's final reply (`steer_after_model`):** if the reply contains an order id that came from no tool
     result and not from the customer (except the format example ORD-1234) → **Guide** "rewrite without made-up ids" (at most twice).
- Why (Build finding): the first full run FAILED because the agent sometimes called `cancel_order` without a lookup
  (happy-05, happy-07) and invented an example id `ORD-5678` (ambiguous-03). Instructions alone did not fix the invented id.
- Turned on with `"steering_enabled": true` in `settings.json`. Both rules are plain Python, so no extra judge calls.
- Steering is guidance. The tool checks (status check, approval interrupt) stay in place as the hard guard.
- Pin the Strands version. If the steering API breaks, remove steering. It is the second item to cut under deadline pressure (risk 2).
- Quality Gate tests the agent **with** steering on. The adversarial and business-rule tests show whether it helps.

## Options Considered
- **Add steering (chosen):** covers L7, and makes the target safer.
- **Skip it:** L7 would not be covered.

## Consequences
### Positive
- Covers L7. Better behaviour on adversarial tests.
### Negative
- An experimental API (risk 7). It may add a model call, which counts toward the 2-call cap. Use a rule-based (non-LLM) handler where possible.
### Follow-up Actions
- [x] Built and proven: after steering, the full gate went from **FAIL** to **PASS 25/25** with no regressions (`evidence/full-run-fail`, `evidence/full-run-pass`).
- Note: a Guide makes the model try again, so it can add one model call to a test.

## Review Trigger
Revisit if the steering API changes, or if it pushes tests over the model-call cap.

---

## Plain-Language Summary
**What we decided**: The order helper gets a "coach" that reminds it, just before it acts, not to cancel shipped orders and not to talk about other customers.
**What this means**: A safer agent, and the course's "steering" goal is covered.
**What this costs**: A little code.
**What we're giving up**: Nothing. It can be removed if it causes problems.
**What would trigger a change**: Strands changing the steering feature.
