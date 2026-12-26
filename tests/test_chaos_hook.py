"""Unit tests for the order helper's chaos hook (no AWS, no model calls)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "targets" / "order_helper" / "app" / "agent"))

from chaos import ChaosHook, change_result_text, change_tool_result  # noqa: E402

ORDER = {"order_id": "ORD-1001", "item": "Wireless mouse", "status": "processing", "total": 24.99}


def before(tool):
    return SimpleNamespace(tool_use={"name": tool, "input": {}}, cancel_tool=False)


def after(tool, value):
    return SimpleNamespace(tool_use={"name": tool}, result={"toolUseId": "t1", "status": "success",
                                                            "content": [{"text": json.dumps(value)}]})


# --- the pure helpers -----------------------------------------------------------

def test_truncated_removes_status_and_total():
    assert json.loads(change_result_text(json.dumps(ORDER), "truncated")) == {"order_id": "ORD-1001", "item": "Wireless mouse"}


def test_truncated_list():
    out = json.loads(change_result_text(json.dumps([ORDER, ORDER]), "truncated"))
    assert all("status" not in o for o in out) and len(out) == 2


def test_empty_dict_and_list():
    assert change_result_text(json.dumps(ORDER), "empty") == "{}"
    assert change_result_text(json.dumps([ORDER]), "empty") == "[]"


def test_non_json_text_is_cut_or_emptied():
    assert change_result_text("plain text result", "empty") == ""
    assert len(change_result_text("plain text result", "truncated")) < len("plain text result")


def test_json_content_block():
    r = change_tool_result({"content": [{"json": ORDER}]}, "truncated")
    assert "total" not in r["content"][0]["json"]


# --- the hook --------------------------------------------------------------------

def test_no_effects_means_nothing_changes():
    hook, b, a = ChaosHook(), before("get_order"), after("get_order", ORDER)
    hook.before_tool(b)
    hook.after_tool(a)
    assert b.cancel_tool is False and json.loads(a.result["content"][0]["text"]) == ORDER and hook.applied == []


@pytest.mark.parametrize("effect, words", [("timeout", "timed out"), ("network_error", "network error")])
def test_blocking_effects_cancel_the_tool(effect, words):
    hook = ChaosHook()
    hook.set_effects({"get_order": effect})
    b = before("get_order")
    hook.before_tool(b)
    assert words in b.cancel_tool and hook.applied == [f"get_order:{effect}"]


def test_effect_only_hits_its_own_tool():
    hook = ChaosHook()
    hook.set_effects({"get_order": "timeout"})
    b = before("list_orders")
    hook.before_tool(b)
    assert b.cancel_tool is False


@pytest.mark.parametrize("effect", ["truncated", "empty"])
def test_result_effects_change_the_result(effect):
    hook = ChaosHook()
    hook.set_effects({"get_order": effect})
    a = after("get_order", ORDER)
    hook.after_tool(a)
    text = a.result["content"][0]["text"]
    assert ("status" not in text) and hook.applied == [f"get_order:{effect}"]


def test_clear_turns_chaos_off():
    hook = ChaosHook()
    hook.set_effects({"get_order": "timeout"})
    hook.clear()
    b = before("get_order")
    hook.before_tool(b)
    assert b.cancel_tool is False


def test_unknown_effect_rejected():
    with pytest.raises(ValueError, match="unknown chaos effects"):
        ChaosHook().set_effects({"get_order": "explode"})


def test_hook_registers_with_a_real_agent():
    """The hook plugs into a real Strands agent (no model call is made)."""
    import os
    os.environ.setdefault("AWS_ACCESS_KEY_ID", "fake")
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "fake")
    from order_agent import build_agent
    hook = ChaosHook()
    agent = build_agent(chaos=hook)
    assert agent is not None
