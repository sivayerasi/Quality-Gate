# Quality Gate

An AI agent that tests other AI agents (Strands agents on Amazon Bedrock AgentCore) before release. It runs a saved test suite against a target agent, checks the replies and tool steps with deterministic rules and a capped AI judge, injects tool failures (chaos), replays adversarial prompts, and returns pass or fail.

> Status: **Build, Day 1**. Work in progress.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Commands (so far)

```bash
qg suite validate --target order_helper   # check the test suite file
qg suite show --target order_helper       # print the tests as a table
pytest                                    # unit tests for Quality Gate itself
```

## Docs

See [`docs/README.md`](docs/README.md): requirements, design decisions (ADRs) and the course gap analysis.
