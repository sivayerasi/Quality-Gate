# Exploration 001: spike code (reference only)

This is throwaway code from the 4-hour experiment. See `docs/explorations/001-strands-agent-tests-agentcore-agents.md`.
It is **not** the production code. The real Quality Gate is rebuilt in the Build phase (ADR-010).

| Path | What it is |
|---|---|
| `target_agent/` | The order helper (local, Nova Lite) and its SPEC |
| `quality_gate/` | Spike generator, runner, rules, judge |
| `tests/` | Spike data: generated tests, runs, judge results, cloud trace |
| `qgtarget/` | AgentCore project used for the cloud trace test (deployment deleted) |
| `spike_trace_test.py`, `run_rules.py` | Spike scripts |

To re-run the spike scripts, run them from inside `explore/`, e.g. `cd explore && python -m quality_gate.judge`.
