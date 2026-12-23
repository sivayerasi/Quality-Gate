# ADR-007: Approval Interrupts on AgentCore — Two Calls, Same Session

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: sivayerasi (owner)
**Category**: Integration
**Reversibility**: 🚪🚪 Two-way door

## Context
The order helper's `cancel_order` pauses for human approval (a Strands interrupt). Locally, the runner answered in the same process. On AgentCore, each invocation is a separate HTTP call, so the agent must keep its paused state between calls. Approval is the target's most important safety feature, so tests should exercise the real pause.

## Decision
- **Call 1:** `{"prompt": "..."}`. If the agent pauses, the entrypoint returns `{"stop_reason": "interrupt", "interrupts": [{"id", "name", "reason"}]}`.
- **Call 2:** the runner sends `{"interrupt_responses": [{"id", "response": "yes|no"}]}` with the **same `runtimeSessionId`**. The entrypoint resumes the cached agent for that session.
- The target entrypoint caches one agent (and its fake data) **per session id**. A new session id gives fresh fake data. This also replaces the per-test reset in ADR-004.
- The runner answers with the test's `approval_answer`. If that is `none` and the agent still asks, the runner answers `no` and records that approval was requested.
- There are at most 3 approval rounds per test.
- Rule checks use the spans: approval was requested before any `cancel_order` that changed state, and a `no` answer means no state change.

## Options Considered
### Option A: Two calls, same session (chosen)
- Pros: tests the real interrupt behavior; it worked locally in Exploration 001.
- Cons: more entrypoint code; relies on AgentCore keeping in-memory state for a session.
### Option B: Pre-supplied approval in the payload
- Pros: one call; simple.
- Cons: the agent runs in a "test mode" and never really pauses, so the real behavior is not tested.

## Consequences
### Positive
- The approval safety path is tested end to end in the cloud.
### Negative
- The target `main.py` needs session caching and a resume path.
- If a session's microVM is recycled between the two calls, the paused state is lost. The test is then marked `error`.
### Follow-up Actions
- [ ] Spike in Build: confirm that the same-session resume works on AgentCore (owner)
- [ ] Fallback: switch to Option B if the resume is unreliable (owner)

## Review Trigger
Revisit if more than 1 in 10 approval tests end in `error` because session state was lost.

---

## Plain-Language Summary
**What we decided**: When the order helper asks for approval, Quality Gate answers in a second call. The agent remembers where it paused.
**What this means**: We test the real approval safety feature, the same way a person would approve.
**What this costs**: A little more code in the order helper.
**What we're giving up**: The simpler "answer up front" approach.
**What would trigger a change**: The cloud agent often forgetting where it paused.
