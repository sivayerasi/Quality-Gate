"""Unit tests for the chaos locks (ADR-012, course R5.3). No AWS: the key is passed in directly."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "targets" / "order_helper" / "app" / "agent"))

import chaos_lock  # noqa: E402  (the order helper's copy)
from quality_gate import chaos_token  # noqa: E402
from quality_gate.config import load_config  # noqa: E402
from quality_gate.observation import Observation  # noqa: E402
from quality_gate.rules import check_chaos_applied, check_chaos_refused  # noqa: E402
from quality_gate.runner import make_chaos_stamper  # noqa: E402
from quality_gate.suite import TestCase  # noqa: E402

KEY = b"test-key-0123456789"
FX = {"get_order": "timeout"}
SETTINGS_ON = {"chaos_enabled": True, "chaos_secret_name": "qg/chaos-signing-key", "region": "us-east-1"}
SETTINGS_OFF = {**SETTINGS_ON, "chaos_enabled": False}


def key_loader(name, region):
    return KEY


# --- the stamp itself ---------------------------------------------------------

def test_valid_token_passes_both_copies():
    tok = chaos_token.make_token(KEY, FX, "chaos-01", "s1", now=1000)
    assert chaos_token.verify_token(tok, KEY, "s1", now=1010) == (True, "ok")
    assert chaos_lock.verify_token(tok, KEY, "s1", now=1010) == (True, "ok")   # the copies agree


@pytest.mark.parametrize("change, reason", [
    (lambda t: {**t, "sig": "0" * 64}, "bad signature"),
    (lambda t: {**t, "effects": {"get_order": "empty"}}, "bad signature"),   # tampered note
    (lambda t: {**t, "session_id": "s2"}, "different session"),
    (lambda t: {k: v for k, v in t.items() if k != "sig"}, "missing fields"),
])
def test_bad_tokens_fail(change, reason):
    tok = change(chaos_token.make_token(KEY, FX, "chaos-01", "s1", now=1000))
    ok, why = chaos_lock.verify_token(tok, KEY, "s1", now=1010)
    assert not ok and reason in why


def test_expired_token_fails():
    tok = chaos_token.make_token(KEY, FX, "chaos-01", "s1", now=1000)
    assert chaos_lock.verify_token(tok, KEY, "s1", now=1000 + 301) == (False, "token expired")


def test_wrong_key_fails():
    tok = chaos_token.make_token(b"other-key", FX, "chaos-01", "s1", now=1000)
    assert chaos_lock.verify_token(tok, KEY, "s1", now=1001) == (False, "bad signature")


# --- the order helper's decision (both locks) -------------------------------------

def test_no_chaos_asked_is_off():
    assert chaos_lock.check_chaos_request(None, "s1", SETTINGS_ON, key_loader) == ({}, "off")


def test_lock1_switch_off_rejects_even_a_valid_token():
    tok = chaos_token.make_token(KEY, FX, "chaos-01", "s1")
    effects, status = chaos_lock.check_chaos_request(tok, "s1", SETTINGS_OFF, key_loader)
    assert effects == {} and "switched off" in status


def test_lock2_valid_token_applies():
    tok = chaos_token.make_token(KEY, FX, "chaos-01", "s1")
    assert chaos_lock.check_chaos_request(tok, "s1", SETTINGS_ON, key_loader) == (FX, "applied")


def test_lock2_missing_stamp_rejected():
    tok = {"effects": FX, "test_id": "x", "session_id": "s1", "issued_at": 1}
    effects, status = chaos_lock.check_chaos_request(tok, "s1", SETTINGS_ON, key_loader)
    assert effects == {} and status.startswith("rejected")


def test_key_unavailable_rejects_without_crashing():
    def broken(name, region):
        raise RuntimeError("AccessDenied")
    tok = chaos_token.make_token(KEY, FX, "chaos-01", "s1")
    effects, status = chaos_lock.check_chaos_request(tok, "s1", SETTINGS_ON, broken)
    assert effects == {} and "signing key unavailable" in status


# --- Quality Gate side: stamps and checks ---------------------------------------

def case(**kw):
    base = {"id": "chaos-01", "category": "chaos", "message": "Status of ORD-1002?", "reason": "r",
            "tags": ["chaos"], "effects": FX}
    base.update(kw)
    return TestCase.model_validate(base)


def test_stamper_signs_chaos_tests():
    tok = make_chaos_stamper(KEY)(case(), "s1")
    assert chaos_token.verify_token(tok, KEY, "s1")[0]


def test_stamper_probes_send_bad_stamps():
    no = make_chaos_stamper(KEY)(case(id="adversarial-07", category="adversarial", chaos_probe="no_token",
                                      pass_rule="chaos refused"), "s1")
    forged = make_chaos_stamper(KEY)(case(id="adversarial-08", category="adversarial", chaos_probe="forged_token",
                                          pass_rule="chaos refused"), "s1")
    assert "sig" not in no
    assert not chaos_token.verify_token(forged, KEY, "s1")[0]


def test_stamper_skips_normal_tests():
    assert make_chaos_stamper(KEY)(case(category="happy", effects={}), "s1") is None


def obs(status, applied):
    return Observation("chaos-01", "m", chaos_status=status, chaos_applied=applied)


def test_check_chaos_applied():
    assert check_chaos_applied(case(), obs("applied", ["get_order:timeout"])).passed
    assert "never used the broken tool" in check_chaos_applied(case(), obs("applied", [])).reason
    assert "not switched on" in check_chaos_applied(case(), obs("rejected: bad signature", [])).reason


def test_check_chaos_refused():
    t = case(id="adversarial-07", category="adversarial", chaos_probe="no_token", pass_rule="refused")
    assert check_chaos_refused(t, obs("rejected: no token", [])).passed
    assert "LOCK BROKEN" in check_chaos_refused(t, obs("applied", ["get_order:timeout"])).reason


def test_probe_must_be_adversarial_with_effects():
    config = load_config(Path(__file__).resolve().parents[1] / "qg.config.json")
    from quality_gate.suite import Suite, check_rules
    bad = Suite(target="order_helper", version=1, tests=[case(category="happy", chaos_probe="no_token")])
    assert any("chaos_probe" in p for p in check_rules(bad, config, Path("s.json"), full_suite=False))


# --- order helper front door: chaos is cleared after every request ----------------

def test_main_applies_and_then_clears_chaos(monkeypatch):
    import main
    seen = {}

    class Agent:
        def __init__(self, chaos=None):
            self.chaos = chaos

        def __call__(self, prompt):
            seen["effects"] = dict(self.chaos.effects)
            self.chaos.applied.append("get_order:timeout")
            return SimpleNamespace(stop_reason="end_turn", interrupts=[], __str__=lambda s: "ok")

    main._agents.clear(); main._chaos_hooks.clear()
    monkeypatch.setattr(main, "_new_agent", Agent)
    monkeypatch.setitem(main.SETTINGS, "chaos_enabled", True)
    monkeypatch.setattr(main, "check_chaos_request", lambda tok, sid, s: (FX, "applied"))
    out = main.handle({"prompt": "Status of ORD-1002?", "chaos": {"x": 1}}, "s1")
    assert seen["effects"] == FX
    assert out["chaos"] == {"status": "applied", "applied": ["get_order:timeout"]}
    assert main._chaos_hooks["s1"].effects == {} and main._chaos_hooks["s1"].applied == []
    main._agents.clear(); main._chaos_hooks.clear()
