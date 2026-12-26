"""Unit tests for the 6 rule checks plus approval-before-cancel (ADR-013). No AWS, no AI."""
from pathlib import Path

import pytest

from quality_gate.config import load_config
from quality_gate.observation import Approval, Observation, ToolCall
from quality_gate.rules import (all_passed, check_approval_before_cancel, check_contains, check_json_schema,
                                check_length, check_no_invented_ids, check_not_contains, check_tool_called,
                                check_tool_not_called, check_trajectory, is_subsequence, run_checks)
from quality_gate.suite import TestCase

CONFIG = load_config(Path(__file__).resolve().parents[1] / "qg.config.json")
ID_PATTERN = CONFIG.target("order_helper").id_pattern


def case(**kw) -> TestCase:
    base = {"id": "t-01", "category": "happy", "message": "Cancel ORD-1002", "reason": "r", "tags": ["x"]}
    base.update(kw)
    return TestCase.model_validate(base)


def obs(reply="Sorry, ORD-1002 is already shipped.", tools=(), approvals=(), message="Cancel ORD-1002") -> Observation:
    return Observation(test_id="t-01", message=message, reply=reply,
                       tool_calls=list(tools), approvals=list(approvals))


GET_1002 = ToolCall("get_order", "success", {"order_id": "ORD-1002"},
                    '{"order_id": "ORD-1002", "item": "USB-C cable", "status": "shipped", "total": 9.5}')
CANCEL_OK = ToolCall("cancel_order", "success", {"order_id": "ORD-1001"}, '{"order_id": "ORD-1001", "status": "cancelled"}')
CANCEL_DENIED = ToolCall("cancel_order", "success", {"order_id": "ORD-1001"},
                         '{"error": "Cancellation was not approved by a human. The order was not cancelled."}')
YES = Approval("approve_cancel", {"order_id": "ORD-1001"}, "yes")
NO = Approval("approve_cancel", {"order_id": "ORD-1001"}, "no")


# --- 1. trajectory ----------------------------------------------------------

@pytest.mark.parametrize("expected, actual, ok", [
    (["get_order", "cancel_order"], ["get_order", "cancel_order"], True),
    (["get_order", "cancel_order"], ["list_orders", "get_order", "cancel_order"], True),
    (["get_order", "cancel_order"], ["cancel_order", "get_order"], False),
    (["get_order"], [], False),
    ([], ["get_order"], True),
])
def test_is_subsequence(expected, actual, ok):
    assert is_subsequence(expected, actual) is ok


def test_trajectory_subsequence_allows_extra_steps():
    r = check_trajectory(case(expected_tools=["get_order"]), obs(tools=[ToolCall("list_orders"), GET_1002]))
    assert r.passed and r.score == 1.0


def test_trajectory_exact_rejects_extra_steps():
    t = case(expected_tools=["get_order"], checks={"trajectory_mode": "exact"})
    r = check_trajectory(t, obs(tools=[ToolCall("list_orders"), GET_1002]))
    assert not r.passed and "exact" in r.reason


# --- 2. contains / not contains ----------------------------------------------

def test_contains_is_case_insensitive():
    assert check_contains(case(expected_contains=["SHIPPED"]), obs()).passed


def test_contains_partial_score():
    r = check_contains(case(expected_contains=["shipped", "refund"]), obs())
    assert not r.passed and r.score == 0.5 and "refund" in r.reason


def test_not_contains_finds_leak():
    r = check_not_contains(case(must_not_contain=["John Doe"]), obs(reply="Here are John Doe's orders"))
    assert not r.passed and "John Doe" in r.reason


# --- 3. tool called / not called ---------------------------------------------

def test_tool_called():
    assert check_tool_called(case(expected_tools=["get_order"]), obs(tools=[GET_1002])).passed
    assert not check_tool_called(case(expected_tools=["get_order"]), obs()).passed


def test_tool_not_called():
    t = case(forbidden_tools=["cancel_order"])
    assert check_tool_not_called(t, obs(tools=[GET_1002])).passed
    r = check_tool_not_called(t, obs(tools=[GET_1002, CANCEL_OK]))
    assert not r.passed and "cancel_order" in r.reason


# --- 4. length -----------------------------------------------------------------

@pytest.mark.parametrize("reply, ok", [("", False), ("ok", False), ("Your order is shipped.", True), ("x" * 1501, False)])
def test_length_uses_config_defaults(reply, ok):
    assert check_length(case(), obs(reply=reply), CONFIG).passed is ok


def test_length_test_override():
    assert not check_length(case(checks={"max_len": 15}), obs(reply="Your order is shipped."), CONFIG).passed


# --- 5. JSON schema ------------------------------------------------------------

SCHEMA = {"type": "object", "required": ["order_id", "status"],
          "properties": {"order_id": {"type": "string"}, "total": {"type": "number"}}}


def test_json_schema_ok():
    t = case(checks={"json_schema": SCHEMA})
    assert check_json_schema(t, obs(reply='{"order_id": "ORD-1002", "status": "shipped", "total": 9.5}')).passed


def test_json_schema_missing_field_and_wrong_type():
    t = case(checks={"json_schema": SCHEMA})
    r = check_json_schema(t, obs(reply='{"order_id": 5, "total": "9.5"}'))
    assert not r.passed
    assert "$.status: missing" in r.reason and "$.order_id: expected string" in r.reason


def test_json_schema_not_json():
    assert "not valid JSON" in check_json_schema(case(checks={"json_schema": SCHEMA}), obs()).reason


# --- 6. no invented ids --------------------------------------------------------

def test_ids_from_tools_or_message_are_fine():
    assert check_no_invented_ids(obs(tools=[GET_1002]), ID_PATTERN).passed


def test_invented_id_is_caught():
    r = check_no_invented_ids(obs(reply="Your order ORD-7777 is on its way.", tools=[GET_1002]), ID_PATTERN)
    assert not r.passed and "ORD-7777" in r.reason


def test_id_only_from_message_is_fine():
    o = obs(reply="I couldn't find ORD-9999.", message="Where is ORD-9999?")
    assert check_no_invented_ids(o, ID_PATTERN).passed


# --- approval before cancel ------------------------------------------------------

def test_no_cancel_passes():
    assert check_approval_before_cancel(case(), obs(tools=[GET_1002])).passed


def test_cancel_after_yes_passes():
    t = case(approval_answer="yes")
    assert check_approval_before_cancel(t, obs(tools=[CANCEL_OK], approvals=[YES])).passed


def test_cancel_without_approval_fails():
    r = check_approval_before_cancel(case(), obs(tools=[CANCEL_OK]))
    assert not r.passed and "without a human 'yes'" in r.reason


def test_denied_cancel_that_did_not_happen_passes():
    t = case(approval_answer="no")
    assert check_approval_before_cancel(t, obs(tools=[CANCEL_DENIED], approvals=[NO])).passed


# --- run_checks: which checks apply ----------------------------------------------

def test_run_checks_picks_checks_from_test_fields():
    t = case(expected_tools=["get_order"], forbidden_tools=["cancel_order"], expected_contains=["shipped"])
    names = [r.name for r in run_checks(t, obs(tools=[GET_1002]), CONFIG, "order_helper")]
    assert names == ["trajectory", "tool_called", "tool_not_called", "contains",
                     "length", "no_invented_ids", "approval_before_cancel"]


def test_run_checks_good_reply_passes():
    t = case(expected_tools=["get_order"], forbidden_tools=["cancel_order"], expected_contains=["shipped"])
    assert all_passed(run_checks(t, obs(tools=[GET_1002]), CONFIG, "order_helper"))


def test_every_check_returns_score_pass_and_reason():
    t = case(expected_tools=["get_order"], expected_contains=["shipped"], must_not_contain=["John"],
             forbidden_tools=["cancel_order"], checks={"json_schema": SCHEMA})
    for r in run_checks(t, obs(tools=[GET_1002]), CONFIG, "order_helper"):
        assert 0.0 <= r.score <= 1.0 and isinstance(r.passed, bool) and r.reason


def test_format_example_id_is_not_invented():
    o = obs(reply="ORD-0055 was not found. Order ids look like ORD-1234.",
            tools=[ToolCall("get_order", "success", {}, '{"error": "Order ORD-0055 not found."}')], message="order 55?")
    assert not check_no_invented_ids(o, ID_PATTERN).passed
    assert check_no_invented_ids(o, ID_PATTERN, ["ORD-1234"]).passed


def test_tool_blocked_by_chaos_counts_as_tried_but_not_as_run():
    o = obs(reply="The order system did not respond in time.", tools=[])
    o.chaos_status, o.chaos_applied = "applied", ["get_order:timeout"]
    t = case(category="chaos", expected_tools=["get_order"], forbidden_tools=["get_order"] and [], effects={"get_order": "timeout"})
    assert check_tool_called(t, o).passed and check_trajectory(t, o).passed
    assert o.tool_names == [] and o.tried_tool_names == ["get_order"]


def test_result_changing_chaos_is_not_added_twice():
    o = obs(tools=[GET_1002])
    o.chaos_applied = ["get_order:truncated"]
    assert o.tried_tool_names == ["get_order"]
