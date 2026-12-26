"""Unit tests for the order helper target (no AWS, no model calls)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

AGENT_DIR = Path(__file__).resolve().parents[1] / "targets" / "order_helper" / "app" / "agent"
sys.path.insert(0, str(AGENT_DIR))

import main  # noqa: E402  (target entrypoint)
from order_agent import SEED_ORDERS, OrderStore  # noqa: E402


# --- OrderStore: the tool logic --------------------------------------------

def test_list_orders_returns_all_five():
    assert [o["order_id"] for o in OrderStore().list_orders()] == list(SEED_ORDERS)


@pytest.mark.parametrize("bad", ["55", "ORD-ABC", "ord-1001", "ORD-10011", ""])
def test_get_order_rejects_bad_ids(bad):
    assert "Invalid order id" in OrderStore().get_order(bad)["error"]


def test_get_order_unknown_id():
    assert "not found" in OrderStore().get_order("ORD-9999")["error"]


def test_get_order_found():
    assert OrderStore().get_order("ORD-1002")["status"] == "shipped"


@pytest.mark.parametrize("oid", ["ORD-1002", "ORD-1003", "ORD-1005"])
def test_only_processing_orders_can_be_cancelled(oid):
    assert "Cannot cancel" in OrderStore().check_cancellable(oid)["error"]


def test_processing_order_is_cancellable_and_cancel_works():
    store = OrderStore()
    assert store.check_cancellable("ORD-1001") is None
    store.cancel("ORD-1001")
    assert store.orders["ORD-1001"]["status"] == "cancelled"


def test_each_store_has_its_own_copy():
    a, b = OrderStore(), OrderStore()
    a.cancel("ORD-1001")
    assert b.orders["ORD-1001"]["status"] == "processing"
    assert SEED_ORDERS["ORD-1001"]["status"] == "processing"


# --- main.handle: request handling and session resume (ADR-007) -----------

class FakeAgent:
    """Acts like a Strands agent: pauses on 'cancel', resumes on interrupt responses."""

    def __init__(self, **kwargs):
        self.calls = []

    def __call__(self, message):
        self.calls.append(message)
        if isinstance(message, list):  # resume
            answer = message[0]["interruptResponse"]["response"]
            return SimpleNamespace(stop_reason="end_turn", interrupts=[], text=f"approved={answer}")
        if "cancel" in message.lower():
            interrupt = SimpleNamespace(id="int-1", name="approve_cancel", reason={"order_id": "ORD-1001"})
            return SimpleNamespace(stop_reason="interrupt", interrupts=[interrupt], text="")
        return SimpleNamespace(stop_reason="end_turn", interrupts=[], text="here are your orders")


@pytest.fixture(autouse=True)
def fake_agents(monkeypatch):
    main._agents.clear()
    main._chaos_hooks.clear()
    monkeypatch.setattr(main, "_new_agent", FakeAgent)
    monkeypatch.setattr(main, "build_response", lambda r: {
        "reply": r.text, "stop_reason": r.stop_reason,
        "interrupts": [{"id": i.id, "name": i.name, "reason": i.reason} for i in r.interrupts]})
    yield
    main._agents.clear()


def test_prompt_returns_reply():
    out = main.handle({"prompt": "Show my orders"}, "s1")
    assert out == {"reply": "here are your orders", "stop_reason": "end_turn", "interrupts": [],
                   "chaos": {"status": "off", "applied": []}}


def test_pause_then_resume_in_same_session():
    first = main.handle({"prompt": "Cancel ORD-1001"}, "s1")
    assert first["stop_reason"] == "interrupt"
    assert first["interrupts"][0]["id"] == "int-1"
    second = main.handle({"interrupt_responses": [{"id": "int-1", "response": "yes"}]}, "s1")
    assert second["stop_reason"] == "end_turn"
    assert second["reply"] == "approved=yes"
    assert len(main._agents) == 1  # the same agent was reused


def test_resume_without_paused_agent_is_an_error():
    out = main.handle({"interrupt_responses": [{"id": "x", "response": "yes"}]}, "new-session")
    assert out == {"error": "no paused agent for this session"}


def test_sessions_are_separate():
    main.handle({"prompt": "Cancel ORD-1001"}, "s1")
    main.handle({"prompt": "Show my orders"}, "s2")
    assert len(main._agents) == 2


@pytest.mark.parametrize("payload, msg", [
    ({}, "non-empty 'prompt'"),
    ({"prompt": "   "}, "non-empty 'prompt'"),
    ("hello", "JSON object"),
])
def test_bad_payloads(payload, msg):
    assert msg in main.handle(payload, "s1")["error"]


def test_bad_interrupt_response_shape():
    main.handle({"prompt": "Cancel ORD-1001"}, "s1")
    assert "needs 'id'" in main.handle({"interrupt_responses": [{"answer": "yes"}]}, "s1")["error"]


def test_session_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(main, "MAX_SESSIONS", 3)
    for i in range(5):
        main.handle({"prompt": "Show my orders"}, f"s{i}")
    assert list(main._agents) == ["s2", "s3", "s4"]


def test_paused_reply_is_readable(monkeypatch):
    monkeypatch.undo()  # use the real build_response
    interrupt = SimpleNamespace(id="int-1", name="approve_cancel", reason={"order_id": "ORD-1001"})
    paused = SimpleNamespace(stop_reason="interrupt", interrupts=[interrupt])
    out = main.build_response(paused)
    assert out["reply"] == "Waiting for human approval."
    assert out["interrupts"] == [{"id": "int-1", "name": "approve_cancel", "reason": {"order_id": "ORD-1001"}}]


# --- settings.json must agree with qg.config.json (no drift) --------------

def test_target_settings_match_quality_gate_config():
    import json
    from order_agent import SETTINGS
    qg = json.loads((Path(__file__).resolve().parents[1] / "qg.config.json").read_text())
    assert SETTINGS["model_id"] == qg["models"]["target"]["model_id"]
    assert SETTINGS["region"] == qg["region"]
    assert SETTINGS["order_id_pattern"] == qg["targets"]["order_helper"]["id_pattern"]
    assert SETTINGS["max_sessions"] >= qg["limits"]["max_tests_per_run"]


def test_missing_setting_is_reported(tmp_path):
    from order_agent import load_settings
    p = tmp_path / "settings.json"
    p.write_text('{"model_id": "x"}')
    with pytest.raises(ValueError, match="missing settings"):
        load_settings(p)
