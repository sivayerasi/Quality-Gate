"""Read the target agent's steps from its AgentCore logs (ADR-003).

AgentCore writes OpenTelemetry spans to the runtime's own log group:
    /aws/bedrock-agentcore/runtimes/<runtime_name>-<random id>-DEFAULT
Each span is one JSON record. We search them by the test's unique session id.

Useful spans (all from scope "strands.telemetry.tracer"):
    execute_tool <name>   one tool call: name, status, input, output
    chat                  one model call, with token usage
    invoke_agent ...      one request to the agent (one per invoke)
AWS's own recorder also writes "chat us.anthropic..." for every model call; we ignore it,
otherwise every model call would be counted twice.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Callable

from .observation import ToolCall

STRANDS_RECORDER = "strands.telemetry.tracer"


@dataclass
class TraceSummary:
    tool_calls: list[ToolCall] = field(default_factory=list)
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    invocations: int = 0  # number of agent requests seen (1, or 2 with an approval)


class TraceError(Exception):
    """Raised when the log group cannot be found."""


# --- parsing (pure functions, easy to unit-test) ----------------------------

def open_log_record(record: dict) -> dict | None:
    """A log record is either {'message': '<json>'} (FilterLogEvents) or {'@message': {...}}."""
    body = record.get("@message", record.get("message"))
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            return None
    return body if isinstance(body, dict) else None


def find_event(span: dict, name: str) -> dict:
    for e in span.get("events", []):
        if e.get("name") == name:
            return e.get("attributes", {})
    return {}


def read_tool_output(span: dict) -> str:
    """The tool result is in the 'gen_ai.choice' event as '[{"text": "..."}]'."""
    raw = find_event(span, "gen_ai.choice").get("message", "")
    try:
        parts = json.loads(raw)
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    except (ValueError, TypeError):
        return raw if isinstance(raw, str) else ""


def read_tool_input(span: dict) -> dict:
    try:
        value = json.loads(find_event(span, "gen_ai.tool.message").get("content", "{}"))
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


def summarize_records(records: list[dict]) -> TraceSummary:
    spans = [s for s in (open_log_record(r) for r in records) if s and s.get("scope", {}).get("name") == STRANDS_RECORDER]
    spans.sort(key=lambda s: s.get("startTimeUnixNano", 0))
    summary = TraceSummary()
    tools_by_call_id: dict[str, tuple[int, ToolCall]] = {}

    for order, span in enumerate(spans):
        name, attrs = span.get("name", ""), span.get("attributes", {})
        if name == "chat":
            summary.model_calls += 1
            summary.input_tokens += int(attrs.get("gen_ai.usage.input_tokens", 0) or 0)
            summary.output_tokens += int(attrs.get("gen_ai.usage.output_tokens", 0) or 0)
        elif name.startswith("invoke_agent"):
            summary.invocations += 1
        elif name.startswith("execute_tool"):
            call = ToolCall(name=attrs.get("gen_ai.tool.name") or name.removeprefix("execute_tool ").strip(),
                            status=attrs.get("gen_ai.tool.status"),
                            input=read_tool_input(span), output=read_tool_output(span))
            call_id = attrs.get("gen_ai.tool.call.id") or f"span-{order}"
            # A paused tool appears twice (paused, then resumed). Keep its first position, latest data.
            first_seen = tools_by_call_id.get(call_id, (order, call))[0]
            tools_by_call_id[call_id] = (first_seen, call)

    summary.tool_calls = [c for _, c in sorted(tools_by_call_id.values(), key=lambda x: x[0])]
    return summary


# --- fetching from CloudWatch Logs -------------------------------------------

def find_agent_log_group(logs, runtime_name: str) -> str:
    prefix = f"/aws/bedrock-agentcore/runtimes/{runtime_name}-"
    groups = logs.describe_log_groups(logGroupNamePrefix=prefix).get("logGroups", [])
    matches = sorted(g["logGroupName"] for g in groups if g["logGroupName"].endswith("-DEFAULT"))
    if not matches:
        raise TraceError(f"no log group found for runtime '{runtime_name}' (prefix {prefix})")
    return matches[-1]


def fetch_test_records(logs, log_group: str, session_id: str, start_ms: int) -> list[dict]:
    records, kwargs = [], {}
    while True:
        page = logs.filter_log_events(logGroupName=log_group, filterPattern=f'"{session_id}"',
                                      startTime=start_ms, **kwargs)
        records += page.get("events", [])
        if not page.get("nextToken"):
            return records
        kwargs = {"nextToken": page["nextToken"]}


def wait_for_all_test_logs(logs, log_group: str, expected: dict[str, int], start_ms: int,
                    poll_seconds: int, max_wait_seconds: int,
                    sleep: Callable[[float], None] = time.sleep) -> dict[str, TraceSummary | None]:
    """Poll until every session shows its expected number of agent requests, or time runs out.

    `expected` maps session id -> number of invokes the runner made (1, or 2 with approval).
    Sessions still incomplete at the end get None, and the test becomes `error`.
    """
    results: dict[str, TraceSummary | None] = {sid: None for sid in expected}
    waited = 0
    while True:
        for sid, want in expected.items():
            if results[sid] is not None:
                continue
            summary = summarize_records(fetch_test_records(logs, log_group, sid, start_ms))
            if summary.invocations >= want:
                results[sid] = summary
        if all(v is not None for v in results.values()) or waited >= max_wait_seconds:
            return results
        sleep(poll_seconds)
        waited += poll_seconds
