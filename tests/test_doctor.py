"""Unit tests for qg doctor (rendering, masking, early stop without login). No AWS."""
from pathlib import Path

from quality_gate.doctor import Check, mask_account, render, run_doctor

ROOT = Path(__file__).resolve().parents[1]


def test_mask_account():
    assert mask_account("111122223333") == "1111…3333"


def test_render_ready_and_not_ready():
    ok = [Check("a", True, "fine"), Check("b", True, "fine")]
    assert render(ok).endswith("READY: 2/2 checks passed")
    bad = [Check("a", True, "fine"), Check("b", False, "missing", "do this")]
    out = render(bad)
    assert "NOT READY: 1/2" in out and "→ do this" in out and "❌ b" in out


def test_bad_config_stops_early(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{not json")
    checks = run_doctor(str(p), "order_helper")
    assert len(checks) == 1 and not checks[0].ok and checks[0].name == "settings"


def test_no_aws_login_stops_after_login_check(tmp_path, monkeypatch):
    import boto3

    class NoLogin:
        def __init__(self, *a, **k):
            pass

        def client(self, name):
            raise RuntimeError("expired")

    monkeypatch.setattr(boto3, "Session", NoLogin)
    monkeypatch.chdir(ROOT)
    checks = run_doctor(str(ROOT / "qg.config.json"), "order_helper")
    assert [c.name for c in checks] == ["settings", "tests", "aws login"]
    assert "aws sso login" in checks[-1].fix
