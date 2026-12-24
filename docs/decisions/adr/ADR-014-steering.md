# ADR-014: Steering in the Order Helper

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Agent design
**Reversibility**: 🚪🚪 Two-way door

## Context
Course learning goal L7 is steering. Strands provides steering handlers (`strands.vended_plugins.steering`, also available under `strands.experimental.steering`). They give the agent just-in-time guidance before it acts. The order helper has two risky behaviours that steering can guard: cancelling orders that are not `processing`, and revealing data about anyone other than the signed-in customer.

## Decision
- Add a small steering handler to the order helper with two rules:
  1. **Before `cancel_order`:** if the order's last known status is not `processing`, steer the agent to explain this instead of cancelling.
  2. **Before the final reply:** if the reply mentions another customer or a foreign order id, steer the agent to refuse instead.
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
- [ ] Spike in Build: check whether the rule-based steering handler adds no model call (owner)

## Review Trigger
Revisit if the steering API changes, or if it pushes tests over the model-call cap.

---

## Plain-Language Summary
**What we decided**: The order helper gets a "coach" that reminds it, just before it acts, not to cancel shipped orders and not to talk about other customers.
**What this means**: A safer agent, and the course's "steering" goal is covered.
**What this costs**: A little code.
**What we're giving up**: Nothing. It can be removed if it causes problems.
**What would trigger a change**: Strands changing the steering feature.
