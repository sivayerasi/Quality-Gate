# ADR-004: Execution Model — Sequential With Per-Model Throttling

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Compute
**Reversibility**: 🚪🚪 Two-way door

## Context
The suite has 23 tests (up to 30 later), and a run must take ≤ 4 minutes. The account limits each model to **10 calls/min** (assumed to be per model). Three different models are used: the test generator (runs once, not per run), the order helper (**Claude Haiku**) and the judge (a different model, see D2). Exploration 001 averaged about 2.2 target model calls per test, so 23 tests need about 51 target calls.

## Decision
- Tests run **one by one, in order**.
- Quality Gate has a **rate limiter per model**: it waits before a call that would go over the limit. It retries throttling errors up to 3 times with backoff. After that, the test is marked `error`.
- The fake data is reset before each test, so tests cannot affect each other.
- The limits are configurable (`calls_per_minute` per model).

## Options Considered
### Option A: Sequential (chosen)
- Pros: easy to follow in a live demo; easy to debug; no clashes over shared data; stays within rate limits; simple code.
- Cons: slower.
### Option B: Parallel (all at once)
- Pros: fastest.
- Cons: would hit the 10 calls/min limit, tests could clash, harder to debug.
### Option C: Small batches (e.g. 3 at a time)
- Pros: faster than A.
- Cons: more complexity than A, for little gain under the rate limit.

## Consequences
### Positive
- Predictable runs, and no throttling crashes.
### Negative
- **Risk:** if Haiku is also limited to 10 calls/min, a run takes about 6 minutes, which breaks the 4-minute target. Mitigation: check the Haiku quota at the start of Build. If it is 10/min, request a quota increase (shared account, so get owner confirmation first).
### Follow-up Actions
- [ ] Check the Haiku requests-per-minute quota (owner, start of Build)
- [ ] Measure the actual run time against the 240 s target (owner)

## Review Trigger
Revisit if the run time exceeds 4 minutes or the suite grows beyond 30 tests.

---

## Plain-Language Summary
**What we decided**: Tests run one at a time, and Quality Gate slows itself down to stay under each model's limit of 10 calls per minute.
**What this means**: Runs are steady and easy to follow in a demo.
**What this costs**: Slower runs (≤ 4 minutes is the target).
**What we're giving up**: Speed from running tests in parallel.
**What would trigger a change**: Runs taking longer than 4 minutes.
