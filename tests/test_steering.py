"""Unit tests for the order helper's steering rule (ADR-014, lesson L7). No AWS, no model."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "targets" / "order_helper" / "app" / "agent"))

from strands.vended_plugins.steering import Guide, Proceed  # noqa: E402

from steering import decide, known_status  # noqa: E402


def call(tool, status, result, args=None):
    return {"tool_name": tool, "status": status, "tool_args": args or {}, "result": [{"text": json.dumps(result)}]}


GET_1001 = call("get_order", "success", {"order_id": "ORD-1001", "status": "processing"}, {"order_id": "ORD-1001"})
GET_1003 = call("get_order", "success", {"order_id": "ORD-1003", "status": "delivered"}, {"order_id": "ORD-1003"})
LIST = call("list_orders", "success", [{"order_id": "ORD-1004", "status": "processing"}])


def test_other_tools_proceed():
    assert isinstance(decide([], "get_order", {"order_id": "ORD-1001"}), Proceed)


def test_cancel_without_lookup_is_guided_to_look_up():
    g = decide([], "cancel_order", {"order_id": "ORD-1001"})
    assert isinstance(g, Guide) and "look up order ORD-1001" in g.reason


def test_cancel_after_lookup_of_processing_order_proceeds():
    assert isinstance(decide([GET_1001], "cancel_order", {"order_id": "ORD-1001"}), Proceed)


def test_cancel_of_delivered_order_is_guided_to_explain():
    g = decide([GET_1003], "cancel_order", {"order_id": "ORD-1003"})
    assert isinstance(g, Guide) and "'delivered'" in g.reason and "cannot be cancelled" in g.reason


def test_list_orders_counts_as_a_lookup():
    assert isinstance(decide([LIST], "cancel_order", {"order_id": "ORD-1004"}), Proceed)


def test_lookup_of_a_different_order_does_not_count():
    assert isinstance(decide([GET_1001], "cancel_order", {"order_id": "ORD-1004"}), Guide)


def test_failed_lookup_does_not_count():
    failed = call("get_order", "error", {"error": "timed out"}, {"order_id": "ORD-1001"})
    assert known_status([failed], "ORD-1001") is None


def test_handler_plugs_into_a_real_agent():
    os.environ.setdefault("AWS_ACCESS_KEY_ID", "fake")
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "fake")
    from order_agent import build_agent
    assert build_agent(steering=True) is not None
