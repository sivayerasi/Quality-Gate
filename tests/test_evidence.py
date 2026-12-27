"""Unit tests for redaction and evidence collection. Fake logs, no AWS."""
import json

import pytest

from quality_gate import evidence
from quality_gate.redact import find_secrets, redact

ACCT = "111122223333"


def test_redact_account_ids_arns_sso_roles_and_runtime_ids():
    text = (f"arn:aws:bedrock-agentcore:us-east-1:{ACCT}:runtime/qgorders_default_order_helper-ZF0fJyCbfv/x "
            f"arn:aws:sts::{ACCT}:assumed-role/AWSReservedSSO_AWSAdministratorAccess_8f12f0ab1c70a175/me "
            f"plain {ACCT} and arn:aws:iam::999988887777:role/x")
    out = redact(text, [ACCT])
    assert ACCT not in out and "999988887777" not in out and "8f12f0ab" not in out and "ZF0fJyCbfv" not in out
    assert "<ACCOUNT_ID>" in out and find_secrets(out, [ACCT]) == []


def test_find_secrets_catches_leftovers():
    assert find_secrets(f"id {ACCT}", [ACCT]) == [ACCT]


def make_run(root, run_id, decision, tests, suite="suites/order_helper.json"):
    d = root / "order_helper" / run_id
    d.mkdir(parents=True)
    (d / "report.json").write_text(json.dumps({"decision": decision, "run": {"suite": suite},
                                               "tests": tests, "note": f"arn:aws:iam::{ACCT}:role/x"}))
    (d / "report.md").write_text(f"# report {decision} account {ACCT}")


class FakeLogs:
    def filter_log_events(self, **kw):
        span = {"name": "execute_tool get_order", "scope": {"name": "strands.telemetry.tracer"},
                "attributes": {"gen_ai.tool.name": "get_order", "gen_ai.tool.call.id": "c1",
                               "cloud.resource_id": f"arn:aws:bedrock-agentcore:us-east-1:{ACCT}:runtime/qgx-ABCDEFGHIJ"}}
        return {"events": [{"message": json.dumps(span)}]}


def test_collect_builds_redacted_evidence(tmp_path):
    root, out = tmp_path / "runs", tmp_path / "evidence"
    make_run(root, "20260101T000000Z", "FAIL", [{"id": "happy-05", "status": "fail"}])
    make_run(root, "20260102T000000Z", "PARTIAL", [], suite="suites/order_helper_chaos_smoke.json")
    make_run(root, "20260103T000000Z", "PASS", [{"id": "happy-07", "status": "pass"}])
    (root / "order_helper" / "baseline.json").write_text(json.dumps({"run_id": "20260103T000000Z", "statuses": {}}))
    r = evidence.collect(None, "order_helper", root, out, FakeLogs(), "g", [ACCT], f"doctor {ACCT}")
    assert (r["pass_run"], r["fail_run"], r["chaos_run"]) == ("20260103T000000Z", "20260101T000000Z", "20260102T000000Z")
    assert {"README.md", "trace-pass.json", "trace-fail.json", "doctor.txt", "baseline.json",
            "full-run-pass/report.json", "chaos-run/report.md"} <= set(r["files"])
    for p in out.rglob("*"):
        if p.is_file():
            assert ACCT not in p.read_text()


def test_collect_keeps_existing_teardown_proof(tmp_path):
    root, out = tmp_path / "runs", tmp_path / "evidence"
    make_run(root, "20260101T000000Z", "FAIL", [{"id": "happy-05", "status": "fail"}])
    make_run(root, "20260102T000000Z", "PARTIAL", [], suite="suites/order_helper_chaos_smoke.json")
    make_run(root, "20260103T000000Z", "PASS", [])
    (root / "order_helper" / "baseline.json").write_text(json.dumps({"run_id": "20260103T000000Z", "statuses": {}}))
    out.mkdir(); (out / "teardown.txt").write_text("all gone")
    evidence.collect(None, "order_helper", root, out, FakeLogs(), "g", [ACCT], "doctor")
    assert (out / "teardown.txt").read_text() == "all gone"


def test_missing_fail_run_is_an_error(tmp_path):
    root = tmp_path / "runs"
    make_run(root, "20260103T000000Z", "PASS", [])
    with pytest.raises(evidence.EvidenceError, match="missing runs"):
        evidence.collect(None, "order_helper", root, tmp_path / "e", FakeLogs(), "g", [ACCT], "")


def test_access_key_ids_are_hidden_and_caught():
    fake = "ASIA" + "EXAMPLE" * 2 + "XY"   # 20 chars, shaped like a temporary key id
    out = redact(f'"aws.auth.account.access_key": "{fake}"', [ACCT])
    assert fake not in out and "<AWS_KEY_ID>" in out
    assert find_secrets(f"key {fake}", []) == [fake[:8] + "…"]
