# Runbook: what to do when something breaks

Start every session (and every demo) with:

```bash
cd ~/Quality-Gate
source .venv/bin/activate
aws sso login --profile infinitra-build
qg doctor            # must say READY: 8/8
```

If `qg doctor` shows a ❌, its line tells you the fix. The common problems are below.

---

## 1. `qg: command not found`
**Meaning:** the project's Python environment is not switched on in this terminal.
**Fix:** `source .venv/bin/activate` (your prompt starts with `(.venv)`). Or run `.venv/bin/qg ...`.

## 2. `your AWS login has expired` / `ExpiredLegacySSOTokenError`
**Meaning:** the SSO login lasts a few hours.
**Fix:** `aws sso login --profile infinitra-build`, then run the command again.
**Exit code:** 3 (INCOMPLETE). Nothing was tested, so it is neither PASS nor FAIL.

## 3. `ThrottlingException` / the run is slower than usual
**Meaning:** too many AI calls per minute for a model (Haiku allows 10/min).
**Fix:** nothing, usually. Quality Gate waits and retries by itself (5 s, 10 s, 20 s). If tests still end as
`error`, wait one minute and re-run only those tests: `qg run --target order_helper --id <test-id>`.

## 4. `steps not found in the AWS logs within 60 s`
**Meaning:** AgentCore wrote the logs late, so the test could not be checked. The test is `error` and the gate says
INCOMPLETE (never a silent pass).
**Fix:** re-run that test: `qg run --target order_helper --id <test-id>`.

## 5. `qg doctor`: `agent ... is NOT FOUND` or not `READY`
**Meaning:** the order helper is not deployed, or is in the middle of an update.
**Fix:** wait a minute if an upload is running. Otherwise deploy it (after checking the account):
```bash
cd targets/order_helper
aws sts get-caller-identity --profile infinitra-build      # must be the expected account
eval "$(aws configure export-credentials --profile infinitra-build --format env)"
export AWS_REGION=us-east-1
agentcore deploy
```

## 6. A chaos test fails with `chaos was not switched on (agent said: rejected: ...)`
**Meaning:** a chaos lock refused the request.
- `signing key unavailable` → the secret is missing or not readable. Run `qg doctor` (chaos secret line).
- `token expired` / `bad signature` → the stamp was old or wrong. Re-run the test.
- `chaos is switched off for this deployment` → `chaos_enabled` is false in the agent's `settings.json`.
**Note:** the two lock-proof tests (`adversarial-chaoslock-*`) are *meant* to be rejected; for them, rejected = pass.

## 7. `qg suite validate` says `INVALID`
**Meaning:** the test file has a mistake. Every line says the file, test id and field, e.g.
`suites/order_helper.json: chaos-03: effects: ...`.
**Fix:** edit that field, then `qg suite validate` again. If the file was open in an editor, reload it before saving.

## 8. `AccessDenied` in a run, the judge, or `qg doctor`
**Meaning:** the `qg-runner` role is missing a permission.
**Fix:** find the exact action in the error and add **only that one action** to `iam/qg-runner-policy.json`, then
update the role (an IAM change: confirm the account first). Never add `*`.

## 9. `qg evidence` stops with `account ids still present after redaction`
**Meaning:** the safety check found an account id or AWS key id that was not hidden.
**Fix:** do not push. Add the pattern to `quality_gate/redact.py`, run `pytest`, then `qg evidence` again.
If a key id was already pushed, follow `docs/security-note-2026-12-27.md`.

## 10. The gate says FAIL
**Meaning:** Quality Gate found real problems (that is its job).
**Fix:** open `runs/order_helper/<run id>/report.md`, read "Tests that did not pass": each test shows why it exists,
the reply, the reasons, and the expected vs actual tools. Decide whether the **agent** is wrong (fix the agent, e.g.
steering or instructions, then upload) or the **test** is wrong (fix the test). Re-run only those tests, then a full run.

---

## Exit codes
| Code | Meaning |
|---|---|
| 0 | PASS (or a partial run where every test passed) |
| 1 | FAIL (a category below its threshold, or a partial run with a failure) |
| 2 | INVALID (settings or test file wrong, or no tests matched) |
| 3 | INCOMPLETE (a test could not be checked: login, network, missing logs) |
