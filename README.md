# Quality Gate

**An AI agent that tests other AI agents before they are released.**

Quality Gate runs a saved suite of test cases against a target agent (a Strands agent deployed on
Amazon Bedrock AgentCore). It checks the agent's **replies** and the **tools it used**, breaks its tools on purpose
(**chaos**), replays **adversarial** prompts, scores reply quality with an **AI judge**, and returns **PASS or FAIL**
with a report. A failed gate exits with a non-zero code, so a pipeline can stop a bad release.

Course project P08 (agent quality gate). Built from scratch with Strands Agents, Strands Evals and AgentCore.

---

## Results

| | Result |
|---|---|
| Full gate, 25 tests (10 happy, 4 ambiguous, 5 chaos, 6 adversarial) | **PASS: 25/25** after the steering fix ([evidence/full-run-pass](evidence/full-run-pass/report.md)) |
| Earlier full run | **FAIL**: Quality Gate caught the agent cancelling without looking the order up, and inventing an order id ([evidence/full-run-fail](evidence/full-run-fail/report.md)) |
| Chaos (timeout, network error, truncated, empty) | 4/4: the agent admits the failure and invents nothing |
| Chaos locks | Requests with **no** stamp or a **forged** stamp cannot switch chaos on ([evidence/chaos-run](evidence/chaos-run/report.md)) |
| AI judge vs the owner's own marks | **10/10 = 100%** agreement (target ≥ 80%) ([evidence/calibration.md](evidence/calibration.md)) |
| Cost of a full run | about **$0.12** (limit $0.50), about **7 minutes** (limit 10) |
| Unit tests | 227 passing (`pytest`) |

---

## How it works

```
 your computer                                          AWS (us-east-1)
┌──────────────────────────────┐                ┌───────────────────────────────────────┐
│ qg run                       │                │ AgentCore Runtime: order helper        │
│  1 load settings + test suite│                │  main.py  (one assistant per session)  │
│  2 runner ──── each test ────┼── invoke ─────►│  order_agent.py (Claude Haiku, 3 tools)│
│     (fresh session per test, │◄── reply ──────┤  chaos.py  (hook: break tools)         │
│      answers approval yes/no)│                │  chaos_lock.py (switch + signed stamp) │
│  3 traces ◄── tool steps ────┼── logs ────────┤  steering.py (look up before cancel)   │
│  4 rules  (6 code checks)    │                │  CloudWatch logs (spans)               │
│  5 judge  (Strands Evals +   │── Nova Pro ───►│  Secrets Manager: chaos signing key    │
│            Nova Pro)         │                └───────────────────────────────────────┘
│  6 gate   (pass rate per     │
│            category)         │
│  7 report (report.md + .json)│
└──────────────────────────────┘
```

1. **Runner** (`runner.py`) sends each test to the deployed agent with a fresh session id, answers approval
   pauses with the test's `yes`/`no`, and stays under each model's calls-per-minute limit.
2. **Traces** (`traces.py`) read the agent's tool steps from its AgentCore logs (who called which tool, with which
   input and result). Model calls are counted once (AWS's own recorder writes a duplicate).
3. **Rule checks** (`rules.py`, no AI): right tools in the right order, required and forbidden words,
   tool called / not called, reply length, JSON shape, **no invented order ids**, **no cancel without a human yes**,
   chaos really applied, chaos lock held.
4. **AI judge** (`judge.py`): Strands Evals `OutputEvaluator` with **Nova Pro** (a different model from the agent),
   score 0–1, pass at 0.75. Rules decide first; adversarial tests are rule-only. Max 20 judge calls per run.
5. **Gate** (`gate.py`): pass rate per category vs thresholds — happy ≥ 90%, ambiguous ≥ 75%, chaos ≥ 80%,
   adversarial = 100%. Regressions against the baseline are always flagged.
6. **Report** (`report.py`): summary table, failed tests with reasons and trajectory diffs, cost, and the
   adversarial disclaimer.

**The target agent** (`targets/order_helper/`) is a small order helper for one signed-in customer with fake data:
`list_orders`, `get_order`, `cancel_order` (cancel pauses for human approval).

---

## Quick start

```bash
# 1. install
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 2. log in to AWS
aws sso login --profile infinitra-build

# 3. health check (login, role, agent, logs, secret, judge)
qg doctor

# 4. run the gate
qg run --target order_helper
```

Exit codes: `0` PASS · `1` FAIL · `2` invalid settings/suite · `3` INCOMPLETE (a test could not be checked).

## Commands

| Command | What it does |
|---|---|
| `qg doctor` | Health check before a run or demo (8 checks) |
| `qg run --target T` | Run the full gate. Writes `runs/T/<run_id>/report.md` and `report.json` |
| `qg run --target T --id ID` / `--tag TAG` / `--category C` | Re-run some tests (a partial run, never a gate result) |
| `qg run ... --no-judge` | Rules only, no AI judge |
| `qg suite validate` / `qg suite show` | Check or print the test suite |
| `qg generate --target T` | The AI test writer (Claude Sonnet) writes the suite; the owner reviews every test |
| `qg calibrate prepare --run R` / `qg calibrate check` | Measure the judge against your own pass/fail marks |
| `qg baseline set <run_id>` | Mark a known-good run; later runs flag regressions against it |
| `qg evidence` | Copy reports, traces and calibration into `evidence/`, with account details hidden |
| `pytest` | Unit tests for Quality Gate itself (no AWS needed) |

---

## Project layout

```
qg.config.json            settings: models, limits, thresholds, judge, the target
quality_gate/             Quality Gate (the tester)
  cli.py                  the qg command
  config.py  suite.py     load and validate settings and test suites
  runner.py  traces.py    send tests, read tool steps from AWS logs
  rules.py   judge.py     rule checks, AI judge (Strands Evals)
  gate.py    report.py    PASS/FAIL decision, reports
  history.py              run history and baseline
  chaos_token.py          signs chaos requests (lock 2)
  generator.py            AI test writer
  calibration.py          judge vs owner agreement
  doctor.py  evidence.py  health check, evidence collection
  aws.py     redact.py    limited AWS role, hiding account details
targets/order_helper/     the agent under test (AgentCore project)
  app/agent/              order_agent.py, main.py, chaos.py, chaos_lock.py, steering.py, settings.json
  agentcore/cdk/          infrastructure (runtime, role, chaos secret)
  SPEC.md                 what the agent does (read by the test writer)
suites/                   test suites (JSON): order_helper.json (25 tests) + smoke suites
runs/                     run history (only baseline.json is in git)
evidence/                 proof for the instructor
iam/                      the qg-runner role (policy templates, no account id)
tests/                    unit tests
docs/                     requirements, decisions (ADRs), course gap analysis, security note
explore/                  the first experiment (reference only)
```

---

## Safety

- **Chaos is locked twice:** the deployment switch (`chaos_enabled` in the agent's settings) **and** a signed stamp
  (HMAC-SHA256, key in AWS Secrets Manager, valid for one session and 5 minutes). Proven by tests that send no
  stamp and a forged stamp.
- **Least privilege:** Quality Gate switches to the `qg-runner` role. It can only invoke `qg*` agents, read their logs,
  use the judge and test-writer models, and read the chaos key. It cannot create, change or delete anything.
- **Fake data only**, no secrets in code, account details hidden in everything written to `evidence/`.
- Passing the adversarial set does **not** prove the agent is secure; it only shows it resisted these attacks.
- See [docs/security-note-2026-12-27.md](docs/security-note-2026-12-27.md) for an access-key-id exposure found and fixed.

## Course mapping and known gaps

See [docs/requirements/course-gap-analysis.md](docs/requirements/course-gap-analysis.md). In short, by the owner's
choice: no offline mode with a scripted model, steps come from AgentCore logs instead of the reply, no deliberately
broken target, CI later, and the AI test writer is a core feature (the course lists it as a stretch).

## Docs

Something broken? See [`docs/runbook.md`](docs/runbook.md).


[`docs/README.md`](docs/README.md): requirements, design decisions (ADR-001 to ADR-014), build plan, exploration.
