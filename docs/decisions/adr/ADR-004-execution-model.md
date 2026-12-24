# ADR-004: Execution Model — Sequential With Per-Model Throttling

**Date**: 2026-12-23
**Status**: Accepted (amended 2026-12-23: 10-minute run, R10 limits)
**Deciders**: sivayerasi (owner)
**Category**: Compute
**Reversibility**: 🚪🚪 Two-way door

## Context
The suite has 25 tests (the course max is 40). Course R10 sets ≤ 10 min per run and ≤ 60 s per test, ≤ 2 target model calls per test, and ≤ 3,000 characters of input. The account limits each model to **10 calls/min** (assumed to be per model). Three different models are used: the test generator (runs once, not per run), the order helper (**Claude Haiku**) and the judge (a different model, see D2). Exploration 001 averaged about 2.2 target model calls per test, so 25 tests need about 55 target calls, which is about 6 minutes at 10 calls/min.

## Decision
- Tests run **one by one, in order**.
- Quality Gate has a **rate limiter per model**: it waits before a call that would go over the limit. It retries throttling errors up to 3 times with backoff. After that, the test is marked `error`.
- Each test uses a fresh AgentCore session, which gives it fresh fake data (ADR-007, R8.3).
- **Per-test timeout: 60 s.** **Per-run timeout: 10 min.** A test that exceeds its timeout is marked `error`.
- **Target model calls per test: max 2.** Approval tests may use up to 4 (look up, ask for approval, resume, reply), because the approval round trip needs the extra calls. A test that exceeds its cap is marked `fail` with the reason "too many model calls". The count is read from the `chat` spans.
- **Input: ≤ 3,000 characters.** Longer messages are rejected when the suite loads. There are no exceptions; the over-long adversarial test stays within the limit.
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
- A run takes about 6 minutes. That is within the 10-minute limit even if Haiku is limited to 10 calls/min. A quota increase is not needed.
### Follow-up Actions
- [ ] Confirm whether the 10 calls/min limit is per model or per account (owner, Build)
- [ ] Measure the actual run time against the 600 s limit (owner)

## Review Trigger
Revisit if the run time exceeds 10 minutes or the suite grows beyond 40 tests.

---

## Plain-Language Summary
**What we decided**: Tests run one at a time, and Quality Gate slows itself down to stay under each model's limit of 10 calls per minute.
**What this means**: Runs are steady and easy to follow in a demo.
**What this costs**: Slower runs (about 6 minutes, with a 10-minute limit).
**What we're giving up**: Speed from running tests in parallel.
**What would trigger a change**: Runs taking longer than 10 minutes.
