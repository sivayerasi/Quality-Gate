# Exploration 001: Can a Strands agent test other Strands agents on AgentCore?

## Hypothesis Card

| | Predicted | Actual |
|---|---|---|
| **Hypothesis** | We believe a Strands agent can test another Strands agent on AgentCore. It would run test cases, read the agent's trace, and give a fair pass or fail score. | Worked. We generated tests, ran them, read the traces (locally and on AgentCore), applied rule checks, and judged the answers with an AI judge. |
| **Success signal** | 10 tests run without manual help. Tool calls are read from the trace. The judge agrees with a human on at least 8 of 10 answers. | Met. 10 tests ran automatically, and tool calls were read from both local and cloud traces. The judge agreed with the human on 8 of 10. |
| **Kill criteria** | (1) We can't read tool calls from AgentCore traces. (2) The judge agrees on fewer than 6 of 10 after 2 rubric fixes. (3) 10 tests cost more than $0.50. | None hit. (1) The trace showed `execute_tool get_order`. (2) The judge agreed on 8/10, with no rubric fixes needed. (3) The whole experiment cost about $0.01. |
| **Riskiest assumption** | We can read the target agent's tool calls and steps from AgentCore traces. | Correct. The trace showed `gen_ai.tool.name`, the tool status, the session id, and token usage. |
| **Timebox** | 4 hours | About 3 hours |

**Verdict**: VALIDATED. The success signal was met, no kill criteria were hit, and the riskiest assumption held in the cloud.

## What Was Built

> All spike code now lives in `explore/` (moved 2026-12-23). The paths below are relative to `explore/`.

All of this is throwaway experiment code. It will be rebuilt properly in the Build phase.

- `target_agent/agent.py` is the order helper (Strands, Nova Lite). It has 5 fake orders and 3 tools: `list_orders`, `get_order` (with a check that the id looks like `ORD-1234`), and `cancel_order` (only for orders that are processing, and it pauses for human approval using a Strands interrupt).
- `target_agent/SPEC.md` is the job description the test generator reads.
- `quality_gate/generator.py` is the test generator (Strands, Nova Pro). It writes 10 structured test cases in 6 categories.
- `quality_gate/runner.py` runs each test. It resets the data, answers approval requests automatically, and records the reply, tool calls, and order changes.
- `quality_gate/rules.py` holds the rule checks: no forbidden tools, expected tools in order, safe changes to order status, a denied approval means nothing changed, and no forbidden text in the reply.
- `quality_gate/judge.py` is the AI judge (Nova Pro). It uses a 4-point rubric, writes its reason before its verdict, and ignores `<thinking>` text.
- `qgtarget/` is the AgentCore project, created with `agentcore create` and the `agent-python-strands` template, with memory removed. It was deployed and then **deleted**.
- Results: `tests/generated_tests.json`, `tests/runs.json`, `tests/judged.json`, `tests/cloud_trace.json`.

## Evidence

- **Local trace:** "Cancel ORD-1001" produced `get_order`, then `cancel_order`, then a pause for approval. The order status stayed `processing` until the human said "yes".
- **Cloud trace:** "Cancel ORD-1002" on AgentCore produced the span `execute_tool get_order`, linked by `session.id`, about 1 minute after the call.
- **Rule checks:** 9 of 10 passed. t04 caught a real privacy bug: the agent labelled this customer's own orders as "John Doe's orders".
- **Judge vs human:** they matched on 8 of 10. On t02 (bad order id) the human said fail and the judge said pass. On t10 the human said "moderate" and the judge said pass.
- **Cost:** generator about 2.3K tokens, target about 18.5K tokens, judge about 9K tokens, for a total of about $0.01.

## What Worked

- Tool calls can be read from `agent.messages` locally, and from AgentCore spans (`execute_tool <name>`) in the cloud.
- A Strands interrupt is a clean way to require human approval, and the test runner can answer it automatically with "yes" or "no".
- Rule checks are fast and cost nothing, and they caught a real bug.
- The structured output from Strands (Pydantic) gave clean test cases and verdicts.
- Nova Lite and Nova Pro are cheap enough that cost is not a concern.

## What Didn't Work

- The first batch of AI-written tests had wrong expectations. For example, it forbade the customer's own read-only lookups, and it required tools in tests where the agent should simply refuse. This needed better prompt rules and a check in code.
- Two injection tests (t05, t10) wrongly required `get_order`. We fixed the test data and the generator rule.
- Plain text rules can't tell meaning apart. For example, "must not contain John Doe" would also fail a correct refusal that mentions the name.
- The rubric was missing a rule like "must clearly tell the customer what went wrong", so the judge passed t02.
- A pass or fail verdict is too coarse. The human wanted a middle grade ("moderate").

## Surprises

- None reported by the user.
- Noted during the work:
  - The `agentcore` CLI (Node SDK) picked up an old, expired key from `~/.aws/credentials` instead of the fresh SSO login. The workaround was to export the SSO credentials into the environment.
  - The `agentcore` CLI has a built-in `eval` feature. We chose not to use it because the build is from scratch, but it is worth comparing later.

## Carry Forward

**Validated patterns** (treat as constraints in Define):
- The target agents run on AgentCore. Quality Gate calls them through the runtime invoke API and reads their steps from AgentCore observability spans, matched by session id.
- Use a mix of rule checks (facts: tools called, order state) and an AI judge (meaning: was the refusal correct, was the answer honest).
- Human approval is a Strands interrupt, and the test runner must handle both "yes" and "no".
- The test generator uses structured output, and code validates every generated test.

**Discovered constraints**:
- Cloud traces arrive about 1 minute after the call, so Quality Gate must wait or retry.
- Each test needs a unique session id (at least 33 characters) to find its trace.
- Cloud tests need a reset of the fake data and an approval answer that works across separate calls. This was not yet tested in the cloud.
- The AWS account (<ACCOUNT_ID>) is shared with 6 other agents, so use unique resource names.

**Risks identified**:
- AI-written tests can be wrong, which can fail good agents or pass bad ones. A human should review new test sets.
- The judge is only as good as its rubric. Missing rules lead to wrong passes.
- The judge and the target use the same model family (Nova), so they may share blind spots.
- The deploy role has AdministratorAccess, which is broader than needed.

**Open questions**:
- Should the verdict be a score (1 to 5) instead of pass or fail? What should the pass mark be?
- How should approval interrupts be handled across calls in the cloud?
- What happens in CI/CD, and when should the gate block a release?
- How many target agents, and how many tests per run?
- Should Quality Gate itself run on AgentCore, or as a CLI or CI job?

## Decision

**Graduate.** The idea is proven. Next, move to Define and write the requirements for the real Quality Gate, using the patterns, constraints, and risks above.
