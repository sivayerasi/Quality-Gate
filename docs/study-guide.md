# Quality Gate: Study Guide

A simple guide to the whole project: what it does, how the modules connect, and what calls what.

---

## 1. The project in one minute

**Problem:** AI agents do not always behave the same way. They can pick the wrong tool, invent facts, break when a
tool fails, or be tricked by a bad prompt. Normal tests cannot check this.

**Solution:** **Quality Gate**, an AI agent that **tests another AI agent** before release and says **PASS or FAIL**.

**What it tests:** the **order helper**, a small shop assistant built with **Strands**, running on **AWS AgentCore**,
using **Claude Haiku**, with 3 tools (`list_orders`, `get_order`, `cancel_order`) and fake data.

**How it judges:**
- **rules** (plain code) for facts
- an **AI judge** (Strands Evals with **Nova Pro**) for reply quality
- a **gate** with a pass mark for each group of tests

**Result:** the first full run **FAILED**, because Quality Gate caught real problems. **Steering** fixed them, and the
next run **PASSED 25/25**. The judge agreed with a human **10/10**.

---

## 2. The two halves

```
YOUR COMPUTER                                  AWS
┌─────────────────────────┐          ┌──────────────────────────────────────────┐
│ QUALITY GATE (tester)   │          │ ORDER HELPER (agent under test)          │
│ folder: quality_gate/   │  invoke  │ folder: targets/order_helper/app/agent/  │
│ command: qg ...         │ ───────► │ AgentCore Runtime                        │
│                         │ ◄─────── │ main.py → order_agent.py (Haiku + tools) │
│                         │  reply   │ chaos.py, chaos_lock.py, steering.py     │
│                         │ ◄─logs── │ CloudWatch logs (every step recorded)    │
│                         │ ─judge─► │ Bedrock: Nova Pro (judge), Sonnet (writer)│
│                         │ ─secret─►│ Secrets Manager: chaos signing key       │
└─────────────────────────┘          └──────────────────────────────────────────┘
       uses role qg-runner (limited permissions)
```

- **Quality Gate** runs on your computer. **The order helper** runs in AWS.
- They are **separate programs**. They talk only through **AWS calls**.

---

## 3. The main flow: what happens when you type `qg run`

Each line is **"file → function"**.

### Step 0: Start
```
qg run --target order_helper
  pyproject.toml:  qg = quality_gate.cli:main
  cli.py → main()            reads the words "run", "--target order_helper"
  cli.py → _run_cmd()        the manager of the whole run
```

### Step 1: Load the settings and the tests
```
config.py → load_config()        reads qg.config.json, checks it → Config object
suite.py  → load_suite()         reads suites/order_helper.json, checks every rule → Suite (25 TestCase)
cli.py    → select_tests()       all tests, or only --id/--tag/--category
```

### Step 2: Send the tests to the agent (the runner)
```
runner.py → run_tests_on_agentcore()
  aws.py → get_session()                 log in with your profile, switch to role qg-runner
  runner.py → make_agentcore_invoker()   the "phone line": finds the agent's address (ARN)
  runner.py → CallsPerMinuteLimiter()    speed limiter: max 10 Haiku calls per minute
  runner.py → load_signing_key()         reads the chaos key from Secrets Manager (only for chaos tests)
  runner.py → make_chaos_stamper()       makes the signed stamp for chaos tests (chaos_token.make_token)
  runner.py → send_all_tests()
      for each test:
        runner.py → new_session_id()     unique "room number" per test
        runner.py → send_one_test()
            observation.py → Observation()        blank form
            limiter.wait_for_room()               wait if the minute is full
            invoke_agent(session_id, payload)     ──► AWS (see section 4)
            write the reply on the form
            if the agent paused for approval:
               write an Approval on the form, send "yes"/"no" in the SAME session
```

### Step 3: Read the steps from the AWS logs
```
runner.py → add_steps_from_logs()
  traces.py → find_agent_log_group()       finds the agent's log folder by name
  traces.py → wait_for_all_test_logs()     every 10 s, up to 60 s:
      traces.py → fetch_test_records()     records for one session (all pages)
      traces.py → summarize_records()      Strands records only → tools, AI calls, tokens
  runner.py → copy_summary_to_form()       copy the steps onto each form (or "error" if none)
```

### Step 4: Rule checks (no AI)
```
rules.py → run_checks(test, form)
   check_trajectory, check_tool_called, check_tool_not_called,
   check_contains, check_not_contains, check_length, check_json_schema,
   check_no_invented_ids, check_approval_before_cancel,
   check_chaos_applied (chaos tests), check_chaos_refused (lock-proof tests)
   → list of CheckResult (name, score, pass, reason)
cli.py → TestOutcome(test, form, checks)   one folder per test
```

### Step 5: The AI judge
```
judge.py → judge_outcomes()
  judge.py → pick_tests_to_judge()     only tests that passed every rule; never adversarial; max 20
  judge.py → make_evaluator()          Strands Evals OutputEvaluator + Nova Pro + RUBRIC
  for each chosen test:
     judge.py → judge_input()          message + why the test exists + tools + reply
     evaluator.evaluate()              one AI call → score 0–1 + reason
     judge.py → verdict_from()         → JudgeVerdict on the test
```

### Step 6: Compare with the baseline
```
history.py → comparison_statuses()     the baseline (or the last full run)
```

### Step 7: The gate decides
```
gate.py → decide_gate()
  gate.py → decide_test_status()       each test: error → failed rule → judge score → pass/fail/needs_review
  gate.py → category_pass_rates()      happy ≥90%, ambiguous ≥75%, chaos ≥80%, adversarial 100%
  gate.py → find_regressions()         passed in the baseline, not now
  → GateResult: PASS / FAIL / INCOMPLETE / PARTIAL + exit code
```

### Step 8: The report
```
report.py → build_report()         everything as data (+ run_cost, trajectory_diff, disclaimer)
report.py → write_reports()        runs/order_helper/<run id>/report.md + report.json
cli.py prints the summary and returns the exit code (0 / 1 / 2 / 3)
```

---

## 4. Inside the order helper: what happens when a request arrives

```
AgentCore receives the request (payload + session id)
  main.py → invoke(payload, context)              the front door; takes session_id from context
  main.py → handle(payload, session_id)           the receptionist
      if "interrupt_responses" → resume the SAME paused assistant with yes/no
      else (a new question):
        main.py → get_or_create_assistant(session_id)
             order_agent.py → build_agent()
                 BedrockModel (Claude Haiku, from settings.json)
                 make_tools(OrderStore())         3 tools + a fresh copy of the 5 fake orders
                 hooks:   ChaosHook (chaos.py)               ← only if chaos_enabled (lock 1)
                 plugins: LookupBeforeCancel (steering.py)   ← only if steering_enabled
        chaos_lock.py → check_chaos_request()     lock 1 (switch) + lock 2 (verify_token stamp)
             if OK → ChaosHook.set_effects()
        assistant(prompt)                         the Strands agent loop:
             Haiku chooses a tool →
               steering.steer_before_tool()       look up before cancel; only cancel named orders
               ChaosHook.before_tool()            timeout / network_error → block the tool
               the tool runs (OrderStore)         cancel_order → interrupt (pause for approval)
               ChaosHook.after_tool()             truncated / empty → change the result
             Haiku writes the reply →
               steering.steer_after_model()       no made-up order ids → rewrite if needed
        ChaosHook.clear()                         chaos never carries over
      main.py → build_response()                  {reply, stop_reason, interrupts, chaos}
Strands + AWS write every step to CloudWatch logs  → read later by traces.py
```

---

## 5. The other commands: what calls what

| Command | Call chain |
|---|---|
| `qg doctor` | `cli._doctor_cmd` → `doctor.run_doctor` → `load_config`, `load_suite`, STS (login), `aws.get_session` (role), list runtimes (agent), `find_agent_log_group` (logs), Secrets Manager (secret), 1 tiny Nova call (judge) → `doctor.render` |
| `qg suite validate` / `show` | `cli._suite_cmd` → `load_config` → `load_suite` → print OK or a table |
| `qg generate` | `cli._generate_cmd` → `generator.generate_suite` → `build_prompt` (SPEC.md + counts + types) → Sonnet (`make_asker`) → `suite_problems` (same checks as validate) → it asks Sonnet to fix problems, up to 2 times → `save_suite` |
| `qg calibrate prepare` | `cli._calibrate_cmd` → `calibration.prepare_labels` → `labels.json` (no judge scores) |
| `qg calibrate check` | `calibration.calibrate` → compares your marks with the judge's → `calibration.md` |
| `qg baseline set <id>` | `cli._baseline_cmd` → `history.set_baseline` → `runs/order_helper/baseline.json` |
| `qg evidence` | `cli._evidence_cmd` → `doctor.run_doctor` + `evidence.collect` → copies the reports, fetches 2 traces (`trace_file`), and runs `redact.redact` on everything, then `redact.find_secrets` as a final check |

---

## 6. The "forms" (data objects) passed between modules

| Object | Made by | Holds | Used by |
|---|---|---|---|
| `Config` | `config.load_config` | all settings | everyone |
| `Suite` / `TestCase` | `suite.load_suite` | the tests: what **should** happen | runner, rules, judge, gate |
| `Observation` (+ `ToolCall`, `Approval`) | runner + traces | what **did** happen | rules, judge, report |
| `TraceSummary` | `traces.summarize_records` | tools, AI calls, tokens from the logs | the runner copies it to `Observation` |
| `CheckResult` | `rules.run_checks` | name, score, pass, reason | gate, report |
| `JudgeVerdict` | `judge.verdict_from` | score 0–1, reason, confident | gate |
| `TestOutcome` | `cli._run_cmd` | test + observation + checks + judge + status | gate, report |
| `GateResult` | `gate.decide_gate` | decision, exit code, categories, regressions | report, cli |

**Example:** `TestCase` is the **question paper**, `Observation` is the **student's answers**, `CheckResult` is the
**teacher's ticks**, `JudgeVerdict` is the **essay mark**, and `GateResult` is the **report card**.

---

## 7. Every file in one line

**Quality Gate (`quality_gate/`)**

| File | Job |
|---|---|
| `cli.py` | The `qg` command, the front desk |
| `config.py` | Reads and checks `qg.config.json` |
| `suite.py` | Reads and checks the test files |
| `runner.py` | Sends tests, answers approvals, speed limit, chaos stamps |
| `traces.py` | Reads the tool steps from the AWS logs |
| `observation.py` | The "what happened" form |
| `rules.py` | The plain-code checks |
| `judge.py` | The AI judge (Strands Evals + Nova Pro) |
| `gate.py` | Pass rates, PASS or FAIL, regressions, exit codes |
| `report.py` | `report.md` and `.json`, the cost, the trajectory diff |
| `history.py` | Run folders and the baseline |
| `chaos_token.py` | Makes and checks the signed chaos stamp |
| `generator.py` | The AI test writer (Sonnet) |
| `calibration.py` | Judge vs human agreement |
| `doctor.py` | The health check |
| `evidence.py` | Collects the proof |
| `aws.py` | Login and switching to the `qg-runner` role |
| `redact.py` | Hides account numbers and keys |

**The order helper (`targets/order_helper/app/agent/`)**

| File | Job |
|---|---|
| `main.py` | The front door: sessions, approval resume, chaos locks, replies |
| `order_agent.py` | The assistant: Haiku, 3 tools, fake orders, the rule sheet |
| `chaos.py` | The hook that breaks tools on purpose (lesson L5) |
| `chaos_lock.py` | Lock 1 (the switch) and lock 2 (checking the stamp) |
| `steering.py` | 3 steering rules (lesson L7) |
| `settings.json` | The model, region, limits, and the chaos and steering switches |

**Other folders:** `suites/` (tests), `runs/` (results), `evidence/` (proof), `iam/` (the role's permissions),
`tests/` (unit tests), `docs/` (requirements, ADRs, gap analysis, security note),
`targets/order_helper/agentcore/cdk/` (the AWS infrastructure: agent, role, secret).

---

## 8. Safety layers

1. **Rules first, judge second.** The AI judge cannot override a failed fact.
2. **Never a silent pass.** Missing logs, a broken judge, or anything over the limit becomes **error** or **needs review**.
3. **Two chaos locks:** the switch plus the HMAC stamp (key in Secrets Manager, 5 minutes, one session),
   **proven** by the no-stamp and forged-stamp tests.
4. **Approval:** `cancel_order` always pauses for a human. Rules check that nothing is cancelled without a "yes".
5. **Steering:** look up before cancelling, only cancel orders the customer named, no made-up ids.
6. **Least privilege:** Quality Gate uses the `qg-runner` role, which cannot create, change or delete anything.
7. **Privacy:** fake data only; account details and keys are hidden from `evidence/`
   (see `security-note-2026-12-27.md` for the key-id leak that was found and fixed).

---

## 9. Questions your instructor might ask

**Q: Why not just use the AI judge for everything?**
A: AI can be wrong or tricked. Facts like "which tool was used" are checked exactly by code. The judge only scores
quality, and adversarial tests are rule-only.

**Q: How do you know which tools the agent used?**
A: AgentCore records every step in CloudWatch logs. `traces.py` reads them by session id, and keeps only Strands'
records so AI calls are not counted twice.

**Q: How does approval work across two calls?**
A: `cancel_order` pauses with an interrupt. `main.py` keeps the paused assistant in memory per session id. The runner
sends "yes" or "no" with the same session id, and the same assistant continues.

**Q: What is chaos testing and how is it protected?**
A: A Strands hook breaks tools on purpose (timeout, network error, cut-off, empty) to check that the agent stays honest.
It needs the deployment switch **and** a signed HMAC stamp; tests prove that no stamp or a forged stamp is refused.

**Q: Why is the judge a different model?**
A: So it does not share the agent's blind spots: Haiku is the agent, Nova Pro is the judge (course R4.1).

**Q: How do you know the judge is right?**
A: Calibration: the owner marked 10 answers, and the judge agreed 10/10 = 100% (needs 80%).

**Q: What is the difference between a rule failing and the judge failing a test?**
A: Rules decide first. If a rule fails, the test fails whatever the judge says. The judge only scores tests that
passed every rule.

**Q: What is a regression?**
A: A test that passed in the baseline but fails now. It is always flagged, even if the gate passes.

**Q: What did Quality Gate actually find?**
A: The agent sometimes cancelled without looking the order up, invented an example id, and tried bulk cancels.
Steering fixed these, and the gate went from FAIL to PASS.

**Q: What does steering do?**
A: It checks just before the agent acts or replies. If a rule is broken, it Guides the agent: the action is blocked,
and the AI is told why and tries again. It is deterministic plain code (lesson L7).

**Q: How do you stay under AWS limits and time limits?**
A: A speed limiter per model, 60 s per test, 10 minutes per run, and retries with backoff on throttling.

**Q: Where do the settings live?**
A: `qg.config.json` for Quality Gate, and the order helper's `settings.json` (uploaded with its code). A unit test
checks that the shared values match.

**Q: What would you do differently or next?**
A: Offline mode with a scripted model and a CI workflow, a 5th chaos effect for real tool-output injection, and a
deliberately broken target for the demo (listed in the course gap analysis).

**Q: What went wrong during the build?**
A: A temporary AWS key id was pushed inside evidence logs. GitHub's alert caught it. Key ids are now hidden by
redaction, the old sessions were revoked, and a security note records it.
