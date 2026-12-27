# Evidence

Proof that Quality Gate ran against the deployed order helper on Amazon Bedrock AgentCore.
Account ids are replaced with `<ACCOUNT_ID>`.

| File | What it proves | Course |
|---|---|---|
| `full-run-pass/` | Full 25-test gate PASS after the steering fix (20261226T160542Z) | R7.1, R7.2 |
| `full-run-fail/` | Earlier full run FAIL: Quality Gate caught real problems (20261226T113744Z) | R7.2, demo |
| `chaos-run/` | Chaos tests (timeout, network error, truncated, empty) and the chaos-lock proof: requests with no stamp or a forged stamp are refused (20261226T120331Z) | R5.1–R5.3 |
| `trace-pass.json` | AgentCore trace of a passing test: happy-07 (get_order → cancel_order) | Section 5 |
| `trace-fail.json` | AgentCore trace of a failing test: happy-05 (cancel_order) | Section 5 |
| `calibration.md` / `.json` | Judge agreement with the owner's own marks | R4.3 |
| `baseline.json` | The regression baseline | R7.3 |
| `doctor.txt` | Health check output | — |
| `teardown.txt` | Proof that the AWS resources were removed (added at cleanup) | Definition of done |
