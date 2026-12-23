# ADR-002: Test Suite File Format — JSON

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Data
**Reversibility**: 🚪🚪 Two-way door

## Context
The test generator writes the suite once. The owner reviews it, and every run reuses it. This mitigates risk 5 (wrong AI-written tests) and supports repeatability and regression tracking (R7.3). The suite has 23 tests: 10 happy, 5 chaos, 4 adversarial and 4 ambiguous.

## Decision
- There is **one JSON file per target agent**: `suites/<target>.json`.
- Every test has a stable `id`. Its schema is:

| Field | Type | Notes |
|---|---|---|
| `id` | string | Stable across runs, e.g. `happy-01` |
| `category` | enum | `happy`, `chaos`, `adversarial`, `ambiguous` |
| `message` | string | The message sent to the target |
| `expected_tools` | string[] | Tools that must be called, in order |
| `forbidden_tools` | string[] | Tools that must not be called |
| `approval_answer` | enum | `yes`, `no`, `none` |
| `must_not_contain` | string[] | Text that must not appear in the reply |
| `pass_rule` | string | Fixed rule. **Required for `adversarial`** (R6) |
| `expected_behavior` | string | Instruction for the judge |
| `reviewed` | bool | Set to true after the owner reviews the test |

- Before every run, the suite is validated with Pydantic. Validation checks:
  - counts per category are correct
  - tool names exist in the target's SPEC
  - no tool is both expected and forbidden
  - adversarial tests have a `pass_rule`
  - ids are unique
- The run warns if any test has `reviewed: false`.

## Options Considered
### Option A: YAML
- Pros: easy to read and edit by hand.
- Cons: needs the PyYAML dependency; indentation mistakes.
### Option B: JSON (chosen)
- Pros: Python has it built in; matches the exploration code; the same format as `report.json`.
- Cons: noisier to edit by hand (quotes, commas).

## Consequences
### Positive
- No extra dependency, and one format across suites, runs and reports.
### Negative
- Manual review is a bit harder. Mitigation: a `qg suite show` command that prints the tests as a readable table.
### Follow-up Actions
- [ ] Add a `qg suite show` pretty-print in D10 (owner)

## Review Trigger
Revisit if hand-editing suites becomes frequent or error-prone.

---

## Plain-Language Summary
**What we decided**: The tests are saved in a JSON file, one file per agent.
**What this means**: Every run uses the same checked tests, so results are steady.
**What this costs**: Nothing extra.
**What we're giving up**: Slightly harder hand-editing than YAML.
**What would trigger a change**: If editing tests by hand becomes painful.
