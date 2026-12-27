"""`qg evidence`: collect proof for the instructor into evidence/ (course "definition of done", section 5).

Everything is redacted (account ids hidden) and checked again before the command finishes.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from . import history
from .redact import find_secrets, redact

README = """# Evidence

Proof that Quality Gate ran against the deployed order helper on Amazon Bedrock AgentCore.
Account ids are replaced with `<ACCOUNT_ID>`.

| File | What it proves | Course |
|---|---|---|
| `full-run-pass/` | Full 25-test gate PASS after the steering fix ({pass_run}) | R7.1, R7.2 |
| `full-run-fail/` | Earlier full run FAIL: Quality Gate caught real problems ({fail_run}) | R7.2, demo |
| `chaos-run/` | Chaos tests (timeout, network error, truncated, empty) and the chaos-lock proof: requests with no stamp or a forged stamp are refused ({chaos_run}) | R5.1–R5.3 |
| `trace-pass.json` | AgentCore trace of a passing test: {pass_test} ({pass_tools}) | Section 5 |
| `trace-fail.json` | AgentCore trace of a failing test: {fail_test} ({fail_tools}) | Section 5 |
| `calibration.md` / `.json` | Judge agreement with the owner's own marks | R4.3 |
| `baseline.json` | The regression baseline | R7.3 |
| `doctor.txt` | Health check output | — |
| `teardown.txt` | Proof that the AWS resources were removed (added at cleanup) | Definition of done |
"""


class EvidenceError(Exception):
    pass


def latest_run(target: str, root: Path, want) -> str | None:
    folder = root / target
    for run_id in sorted((p.name for p in folder.iterdir() if p.is_dir() and (p / "report.json").exists()), reverse=True):
        if want(history.load_report(target, run_id, root)):
            return run_id
    return None


def _write(path: Path, text: str, accounts: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(redact(text, accounts))


def copy_run(target: str, run_id: str, root: Path, dest: Path, accounts: list[str]) -> None:
    src = history.run_dir(target, run_id, root)
    for name in ("report.md", "report.json"):
        _write(dest / name, (src / name).read_text(), accounts)


def trace_file(logs, log_group: str, run_id: str, test_id: str, dest: Path, accounts: list[str]) -> list[str]:
    from .traces import fetch_test_records, summarize_records
    records = fetch_test_records(logs, log_group, f"qg-{run_id}-{test_id}-", int((time.time() - 30 * 86400) * 1000))
    if not records:
        raise EvidenceError(f"no AWS trace found for {test_id} in run {run_id}")
    spans = [json.loads(r["message"]) if isinstance(r.get("message"), str) else r for r in records]
    _write(dest, json.dumps({"run_id": run_id, "test_id": test_id, "spans": spans}, indent=2), accounts)
    return [t.name for t in summarize_records(records).tool_calls]


def collect(config, target: str, root: Path, out: Path, logs, log_group: str, accounts: list[str],
            doctor_text: str, pass_run=None, fail_run=None, chaos_run=None,
            pass_test="happy-07", fail_test=None) -> dict:
    base = root / target / "baseline.json"
    pass_run = pass_run or (json.loads(base.read_text())["run_id"] if base.exists() else None)
    fail_run = fail_run or latest_run(target, root, lambda r: r.get("decision") == "FAIL")
    chaos_run = chaos_run or latest_run(target, root, lambda r: "chaos" in r.get("run", {}).get("suite", ""))
    if not (pass_run and fail_run and chaos_run):
        raise EvidenceError(f"missing runs: pass={pass_run} fail={fail_run} chaos={chaos_run}")
    if fail_test is None:
        failed = [t["id"] for t in history.load_report(target, fail_run, root)["tests"] if t["status"] != "pass"]
        fail_test = failed[0] if failed else None
    if fail_test is None:
        raise EvidenceError(f"run {fail_run} has no failing test")

    if out.exists():
        teardown = (out / "teardown.txt").read_text() if (out / "teardown.txt").exists() else None
        shutil.rmtree(out)
        if teardown:
            _write(out / "teardown.txt", teardown, accounts)
    copy_run(target, pass_run, root, out / "full-run-pass", accounts)
    copy_run(target, fail_run, root, out / "full-run-fail", accounts)
    copy_run(target, chaos_run, root, out / "chaos-run", accounts)
    pass_tools = trace_file(logs, log_group, pass_run, pass_test, out / "trace-pass.json", accounts)
    fail_tools = trace_file(logs, log_group, fail_run, fail_test, out / "trace-fail.json", accounts)
    cal = root / target / "calibration"
    for name in ("calibration.md", "calibration.json"):
        if (cal / name).exists():
            _write(out / name, (cal / name).read_text(), accounts)
    if base.exists():
        _write(out / "baseline.json", base.read_text(), accounts)
    _write(out / "doctor.txt", doctor_text, accounts)
    _write(out / "README.md", README.format(pass_run=pass_run, fail_run=fail_run, chaos_run=chaos_run,
                                            pass_test=pass_test, pass_tools=" → ".join(pass_tools),
                                            fail_test=fail_test, fail_tools=" → ".join(fail_tools)), accounts)

    leaks = {str(p.relative_to(out)): find_secrets(p.read_text(), accounts) for p in out.rglob("*") if p.is_file()}
    leaks = {k: v for k, v in leaks.items() if v}
    if leaks:
        raise EvidenceError(f"account ids still present after redaction: {leaks}")
    return {"pass_run": pass_run, "fail_run": fail_run, "chaos_run": chaos_run,
            "files": sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())}
