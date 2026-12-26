"""Unit tests for the limited qg-runner role (ADR-009). Fake STS, no AWS."""
import json
from pathlib import Path

from quality_gate import aws
from quality_gate.config import load_config

ROOT = Path(__file__).resolve().parents[1]
CONFIG = load_config(ROOT / "qg.config.json")


class FakeSts:
    def __init__(self):
        self.assumed = []

    def get_caller_identity(self):
        return {"Account": "111122223333"}

    def assume_role(self, **kw):
        self.assumed.append(kw)
        return {"Credentials": {"AccessKeyId": "AK", "SecretAccessKey": "SK", "SessionToken": "ST"}}


class FakeSession:
    def __init__(self):
        self.sts = FakeSts()

    def client(self, name):
        return self.sts


def test_without_role_uses_the_profile_session():
    aws._cache.clear()
    cfg = CONFIG.model_copy(update={"runner_role_name": None})
    base = FakeSession()
    assert aws.get_session(cfg, base_session=base) is base


def test_with_role_assumes_qg_runner():
    aws._cache.clear()
    cfg = CONFIG.model_copy(update={"runner_role_name": "qg-runner"})
    base = FakeSession()
    s = aws.get_session(cfg, base_session=base)
    assert base.sts.assumed[0]["RoleArn"] == "arn:aws:iam::111122223333:role/qg-runner"
    assert s.get_credentials().access_key == "AK"
    aws._cache.clear()


def test_foundation_model_names():
    assert aws.foundation_model("us.amazon.nova-pro-v1:0") == "amazon.nova-pro-v1:0"
    assert aws.foundation_model("anthropic.claude-x") == "anthropic.claude-x"


def test_policy_files_render_and_have_no_account_id_in_git():
    for name in ["qg-runner-trust.json", "qg-runner-policy.json"]:
        raw = (ROOT / "iam" / name).read_text()
        assert "${ACCOUNT_ID}" in raw and "111122223333" not in raw
        rendered = json.loads(aws.render_policy(ROOT / "iam" / name, CONFIG, "111122223333"))
        assert rendered["Version"] == "2012-10-17"


def test_policy_has_no_wildcard_actions_and_no_write_actions():
    policy = json.loads(aws.render_policy(ROOT / "iam" / "qg-runner-policy.json", CONFIG, "111122223333"))
    actions = [a for s in policy["Statement"] for a in ([s["Action"]] if isinstance(s["Action"], str) else s["Action"])]
    assert all("*" not in a for a in actions)
    assert not any(word in a for a in actions for word in ("Delete", "Create", "Put", "Update"))
