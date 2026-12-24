# ADR-013: Deterministic Rule Checks

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Testing
**Reversibility**: 🚪🚪 Two-way door

## Context
Course R3.1 lists these evaluators: trajectory (exact or subsequence, configurable), output contains / does not contain, tool called / not called, response length, JSON schema of a structured answer, and "no invented identifiers". R3.2 says every evaluator returns a score, a pass flag and a human-readable reason. Rules first is also the main way to reduce judge risk (risk 1).

## Decision
All checks live in `quality_gate/rules.py`. Each one returns `CheckResult{name, score: 0.0–1.0, passed: bool, reason: str}`. A test enables a check through its fields (ADR-002).

| Check | Input | Pass when |
|---|---|---|
| `trajectory` | `expected_tools` and `checks.trajectory_mode` (`exact` or `subsequence`, default `subsequence`) | The tool order from the spans matches |
| `contains` | `expected_contains` | All strings are present (case-insensitive) |
| `not_contains` | `must_not_contain` | None of the strings is present |
| `tool_called` / `tool_not_called` | `expected_tools` / `forbidden_tools` | Each listed tool was called / never called |
| `length` | `checks.min_len`, `checks.max_len` (defaults 10 and 1,500) | The reply length is within the bounds |
| `json_schema` | `checks.json_schema` (optional) | The reply parses and validates |
| `no_invented_ids` | The reply, and the tool results from the spans | Every `ORD-\d{4}` in the reply appeared in a tool result |
| `approval_before_cancel` | Spans | Every `cancel_order` that changed state came after an approval interrupt answered "yes" |

- Score: 1.0 for a pass, 0.0 for a fail. `contains` gives partial credit (the fraction of strings found), but its pass flag needs all of them.
- A test **fails if any enabled check fails**. All results go into the report, together with the trajectory diff.
- `no_invented_ids` and `approval_before_cancel` are **always on**.

## Options Considered
- **All checks (chosen):** meets R3 in full. Each check is small.
- **MUST subset only** (trajectory, contains, no invented ids): less work, but misses R3 (SHOULD tier).

## Consequences
### Positive
- Most verdicts are deterministic, so the judge only handles meaning and tone.
### Negative
- The check for invented ids relies on the order id pattern. New targets need their own id patterns, set in config.
### Follow-up Actions
- [ ] Unit tests for each check, with good and bad fake inputs (owner, Build)

## Review Trigger
Revisit when a new target has different id formats or structured outputs.

---

## Plain-Language Summary
**What we decided**: Six kinds of plain-code checks look at the agent's reply and steps. They check for the right tools in the right order, the right words, a sensible length, the correct format, and no made-up order numbers.
**What this means**: Most pass or fail results are exact and repeatable, without AI.
**What this costs**: A little code.
**What we're giving up**: Nothing.
**What would trigger a change**: Testing a new kind of agent.
