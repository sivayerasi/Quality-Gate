"""Unit tests for the log reader (traces.py) using fake span records. No AWS."""
import json

import pytest

from quality_gate.traces import TraceError, fetch_test_records, find_agent_log_group, summarize_records, wait_for_all_test_logs

STRANDS = {"name": "strands.telemetry.tracer"}
AWS_RECORDER = {"name": "opentelemetry.instrumentation.botocore.bedrock-runtime"}


def rec(span: dict) -> dict:
    """Wrap a span the way FilterLogEvents returns it."""
    return {"message": json.dumps(span)}


def chat(t, inp=100, out=10, scope=STRANDS, name="chat"):
    return rec({"name": name, "scope": scope, "startTimeUnixNano": t,
                "attributes": {"gen_ai.usage.input_tokens": inp, "gen_ai.usage.output_tokens": out}})


def tool(t, name, call_id, status="success", inp=None, out=None):
    events = [{"name": "gen_ai.tool.message", "attributes": {"content": json.dumps(inp or {})}}]
    if out is not None:
        events.append({"name": "gen_ai.choice", "attributes": {"message": json.dumps([{"text": json.dumps(out)}])}})
    attrs = {"gen_ai.tool.name": name, "gen_ai.tool.call.id": call_id}
    if status:
        attrs["gen_ai.tool.status"] = status
    return rec({"name": f"execute_tool {name}", "scope": STRANDS, "startTimeUnixNano": t,
                "attributes": attrs, "events": events})


def invoke(t):
    return rec({"name": "invoke_agent Strands Agents", "scope": STRANDS, "startTimeUnixNano": t, "attributes": {}})


# --- summarize_records --------------------------------------------------------------

def test_model_calls_counted_once_not_twice():
    records = [chat(1), chat(2, name="chat us.anthropic.claude-haiku", scope=AWS_RECORDER),
               chat(3), chat(4, name="chat us.anthropic.claude-haiku", scope=AWS_RECORDER)]
    s = summarize_records(records)
    assert s.model_calls == 2
    assert (s.input_tokens, s.output_tokens) == (200, 20)


def test_tool_calls_in_time_order_with_input_and_output():
    records = [tool(20, "cancel_order", "c2", inp={"order_id": "ORD-1001"}, out={"status": "cancelled"}),
               tool(10, "get_order", "c1", inp={"order_id": "ORD-1001"}, out={"status": "processing"})]
    s = summarize_records(records)
    assert [t.name for t in s.tool_calls] == ["get_order", "cancel_order"]
    assert s.tool_calls[0].input == {"order_id": "ORD-1001"}
    assert json.loads(s.tool_calls[1].output) == {"status": "cancelled"}


def test_paused_then_resumed_tool_counted_once_with_final_result():
    records = [tool(10, "get_order", "c1", out={"status": "processing"}),
               tool(20, "cancel_order", "c2", status=None),                      # paused, no result
               tool(30, "cancel_order", "c2", out={"status": "cancelled"})]      # resumed
    s = summarize_records(records)
    assert [t.name for t in s.tool_calls] == ["get_order", "cancel_order"]
    assert s.tool_calls[1].status == "success"
    assert json.loads(s.tool_calls[1].output)["status"] == "cancelled"


def test_invocations_counted():
    assert summarize_records([invoke(1), chat(2), invoke(3)]).invocations == 2


def test_bad_records_are_ignored():
    s = summarize_records([{"message": "not json"}, {"message": "[1, 2]"}, {}, chat(1)])
    assert s.model_calls == 1


def test_at_message_format_also_works():
    span = {"name": "chat", "scope": STRANDS, "attributes": {"gen_ai.usage.input_tokens": 5}}
    assert summarize_records([{"@message": span}]).input_tokens == 5


# --- fake CloudWatch Logs client ------------------------------------------------

class FakeLogs:
    def __init__(self, groups=(), pages_by_session=None):
        self.groups = list(groups)
        self.pages = pages_by_session or {}
        self.filter_calls = 0

    def describe_log_groups(self, logGroupNamePrefix):
        return {"logGroups": [{"logGroupName": g} for g in self.groups if g.startswith(logGroupNamePrefix)]}

    def filter_log_events(self, logGroupName, filterPattern, startTime, nextToken=None):
        self.filter_calls += 1
        sid = filterPattern.strip('"')
        pages = self.pages.get(sid, [[]])
        if callable(pages):
            pages = pages()
        i = int(nextToken or 0)
        out = {"events": pages[i]}
        if i + 1 < len(pages):
            out["nextToken"] = str(i + 1)
        return out


def test_find_log_group():
    logs = FakeLogs(["/aws/bedrock-agentcore/runtimes/qg_x-AB12-DEFAULT", "/aws/bedrock-agentcore/runtimes/other-1-DEFAULT"])
    assert find_agent_log_group(logs, "qg_x") == "/aws/bedrock-agentcore/runtimes/qg_x-AB12-DEFAULT"


def test_find_log_group_missing():
    with pytest.raises(TraceError, match="no log group"):
        find_agent_log_group(FakeLogs(), "qg_x")


def test_fetch_records_follows_pages():
    logs = FakeLogs(pages_by_session={"s1": [[chat(1)], [chat(2)], [chat(3)]]})
    assert len(fetch_test_records(logs, "g", "s1", 0)) == 3


# --- wait_for_all_test_logs ----------------------------------------------------------------

def test_wait_returns_when_all_sessions_complete():
    logs = FakeLogs(pages_by_session={"s1": [[invoke(1), chat(2)]], "s2": [[invoke(1), invoke(5)]]})
    out = wait_for_all_test_logs(logs, "g", {"s1": 1, "s2": 2}, 0, poll_seconds=10, max_wait_seconds=60, sleep=lambda s: None)
    assert out["s1"].model_calls == 1 and out["s2"].invocations == 2


def test_wait_polls_until_logs_arrive():
    arrivals = iter([[[]], [[]], [[invoke(1)]]])  # empty, empty, then the span arrives
    logs = FakeLogs(pages_by_session={"s1": lambda: next(arrivals)})
    slept = []
    out = wait_for_all_test_logs(logs, "g", {"s1": 1}, 0, poll_seconds=10, max_wait_seconds=60, sleep=slept.append)
    assert out["s1"] is not None and slept == [10, 10]


def test_wait_gives_up_and_returns_none():
    logs = FakeLogs(pages_by_session={"s1": [[]]})
    slept = []
    out = wait_for_all_test_logs(logs, "g", {"s1": 1}, 0, poll_seconds=10, max_wait_seconds=30, sleep=slept.append)
    assert out["s1"] is None and sum(slept) == 30


def test_wait_waits_for_second_invocation_of_approval_tests():
    arrivals = iter([[[invoke(1)]], [[invoke(1), invoke(2)]]])
    logs = FakeLogs(pages_by_session={"s1": lambda: next(arrivals)})
    out = wait_for_all_test_logs(logs, "g", {"s1": 2}, 0, poll_seconds=10, max_wait_seconds=60, sleep=lambda s: None)
    assert out["s1"].invocations == 2
