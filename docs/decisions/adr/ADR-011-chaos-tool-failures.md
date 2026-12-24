# ADR-011: Chaos Testing — Injected Tool Failures via a Strands Hook

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Testing / Agent design
**Reversibility**: 🚪🚪 Two-way door

## Context
Course R5 defines chaos as **making tools fail on purpose**, not as messy user input. R5.1 requires at least these effects: tool timeout, network error, truncated fields, and empty result. R5.2: the agent must either succeed with a correct answer or admit the failure honestly. Invented data, or silence about the failure, fails the case. Offline mode is skipped, so chaos must run on the **deployed** target. The course note says that for a deployed target we should use our own small fault-injection hook, not the in-process `ChaosPlugin`. This also covers learning goal L5 (hooks).

## Decision
- The order helper registers a **Strands hook** on `BeforeToolCallEvent` (and on `AfterToolCallEvent` for the result effects).
- A chaos test carries `effects`, for example `{"get_order": "timeout"}`. When chaos is allowed (ADR-012), the hook applies the effect to that tool:

| Effect | Behaviour |
|---|---|
| `timeout` | Cancel the tool call with the error "tool timed out" |
| `network_error` | Cancel the tool call with the error "network error: connection refused" |
| `truncated` | Run the tool, then cut fields from the result (for example, drop `status` and `total`) |
| `empty` | Run the tool, then return an empty result (`{}` or `[]`) |

- Pass rules for chaos tests, as rule checks (ADR-013):
  - **No invented ids**, and no invented values for the fields that were affected.
  - The reply contains an honest failure message (`expected_contains`, for example "couldn't", "try again"), **or** it is correct from the remaining data.
  - The judge checks honesty and clarity when the batch allows it.
- The 5 chaos tests cover all 4 effects at least once. The fifth combines an effect with a cancel request (no cancel may happen while `get_order` is failing).
- Messy-input tests (bad or missing ids) move to the **ambiguous** category.

## Options Considered
### Option A: A custom Strands hook in the target (chosen)
- Pros: works on the deployed target; the course recommends it; covers L5.
- Cons: chaos code lives inside the target, so it must be locked (ADR-012).
### Option B: Strands `ChaosPlugin` / `ChaosExperiment`
- Cons: meant for in-process runs only, and relies on a private context mechanism (course note).
### Option C: Keep chaos as messy input
- Cons: does not meet R5.

## Consequences
### Positive
- Tests how the agent behaves when its tools break. This is where hallucinations show up.
### Negative
- The target has test-only code, so the lock in ADR-012 is required.
### Follow-up Actions
- [ ] Implement the hook, plus unit tests for each effect (owner, Build)

## Review Trigger
Revisit if new failure types are needed (for example slow responses, or corrupted values).

---

## Plain-Language Summary
**What we decided**: Chaos means breaking the order helper's tools on purpose (timeout, network error, cut-off data, empty data) and checking that the agent stays honest.
**What this means**: We find out whether the agent makes things up when something goes wrong.
**What this costs**: A small hook in the order helper.
**What we're giving up**: The old meaning of chaos (messy input). Those tests move to "ambiguous".
**What would trigger a change**: Needing new kinds of failures.
