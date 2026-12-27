# ADR-003: Trace Source — AgentCore Spans Only

**Date**: 2026-12-23
**Status**: Accepted (amended 2026-12-25: log location found in Build)
**Deciders**: sivayerasi (owner)
**Category**: Observability
**Reversibility**: 🚪🚪 Two-way door

## Context
Rule checks need to know which tools the target agent called, and in what order. Exploration 001 showed that the reply alone does not contain this. AgentCore spans (`execute_tool <name>`, `gen_ai.tool.name`, `session.id`) do contain it, and they arrive about 1 minute after the call. A run must take ≤ 4 minutes (sequential).

## Decision
- Quality Gate reads tool calls **only from AgentCore observability spans**, matched by a unique `session.id` for each test. **Correction (Build, Day 2):** the spans with tool inputs and outputs are in the runtime's own log group `/aws/bedrock-agentcore/runtimes/<runtime_name>-<id>-DEFAULT`, not in `aws/spans`. Quality Gate finds that group by the runtime name (`traces.find_agent_log_group`). Model calls are counted from the Strands `chat` spans only, because the AWS botocore recorder writes a duplicate for every call. Tools blocked by chaos (timeout, network_error) leave no tool span; they count as *tried* from the agent's chaos report (`Observation.tried_tool_names`). The botocore spans also carry `aws.auth.account.access_key` (a temporary key id), so evidence copies are redacted (see `docs/security-note-2026-12-27.md`). The id is at least 33 characters, e.g. `qg-<run_id>-<test_id>-<uuid>`.
- Traces are fetched **after the last test**. Quality Gate polls every 10 seconds for up to **60 seconds**.
- If no span arrives for a test, the test is marked **`error`**. An error is never counted as a pass. If any test errors, the gate result is "incomplete" (non-zero exit).
- Target agents need no extra code.

## Options Considered
### Option A: AgentCore spans only (chosen)
- Pros: AWS records what really happened, so the agent cannot fake it; no changes to targets; simplest.
- Cons: about 1 minute of delay; depends on Transaction Search being enabled.
### Option B: Agent self-reports its steps
- Pros: instant.
- Cons: Quality Gate must trust the target; needs extra code in every target.
### Option C: Both (self-report plus a cross-check against spans)
- Pros: fast and verified.
- Cons: the most code. Not needed while the delay fits within the time budget.

## Consequences
### Positive
- Trustworthy tool-call evidence. Targets stay unchanged.
### Negative
- Up to 60 seconds of each run is spent waiting.
- Needs IAM permission to read CloudWatch Logs (`aws/spans`). See D9.
### Follow-up Actions
- [ ] Measure the span delay in Build (owner)
- [ ] Confirm that Transaction Search stays enabled in the account (owner)

## Review Trigger
Revisit (consider Option C) if more than 5% of tests end in `error` because spans arrive late.

---

## Plain-Language Summary
**What we decided**: Quality Gate learns which tools the agent used by reading the AWS logs.
**What this means**: The evidence is reliable, and the agents need no changes.
**What this costs**: Up to 1 minute of waiting per run.
**What we're giving up**: Instant results.
**What would trigger a change**: Logs often arriving too late.
