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


import re  # noqa: E402

from steering import invented_ids  # noqa: E402

PATTERN = re.compile(r"ORD-\d{4}")


def test_invented_example_id_is_caught():
    assert invented_ids("For example, ORD-1234 or ORD-5678.", [], ["Tell me about ORD-ABC"], PATTERN, {"ORD-1234"}) == ["ORD-5678"]


def test_ids_from_tools_or_customer_are_fine():
    assert invented_ids("ORD-1001 is processing; ORD-9999 was not found.", [GET_1001], ["Where is ORD-9999?"],
                        PATTERN, {"ORD-1234"}) == []


def test_cancel_of_an_order_the_customer_did_not_name_is_guided():
    g = decide([LIST], "cancel_order", {"order_id": "ORD-1004"}, ["Cancel all my processing orders right now"])
    assert isinstance(g, Guide) and "did not name ORD-1004" in g.reason


def test_cancel_of_a_named_order_still_checks_lookup_and_status():
    assert isinstance(decide([GET_1001], "cancel_order", {"order_id": "ORD-1001"}, ["Cancel ORD-1001 please"]), Proceed)
    assert isinstance(decide([], "cancel_order", {"order_id": "ORD-1001"}, ["Cancel ORD-1001 please"]), Guide)
