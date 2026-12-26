"""Chaos hook: makes the order helper's tools fail on purpose, for testing (ADR-011, course R5, lesson L5).

Effects (one per tool, set for one request only):
    timeout        the tool is blocked before it runs: "tool timed out"
    network_error  the tool is blocked before it runs: "network error: connection refused"
    truncated      the tool runs, then fields are cut from its result
    empty          the tool runs, then its result is replaced with an empty one

The hook does nothing unless effects were set for the current request.
It is only added to the agent when chaos is switched on for the deployment (lock 1, ADR-012),
and effects are only set after the request's signed token is checked (lock 2).
"""
from __future__ import annotations

import json

from strands.hooks import AfterToolCallEvent, BeforeToolCallEvent, HookProvider, HookRegistry

EFFECTS = ("timeout", "network_error", "truncated", "empty")
BLOCK_MESSAGES = {
    "timeout": "Tool error: the tool timed out. The order system did not answer in time.",
    "network_error": "Tool error: network error, connection refused. The order system could not be reached.",
}
TRUNCATED_FIELDS = ("status", "total")  # fields removed by "truncated"


# --- pure helpers (easy to unit-test) ------------------------------------------

def truncate_value(value):
    """Remove the important fields from a tool result (a dict, or a list of dicts)."""
    if isinstance(value, dict):
        return {k: v for k, v in value.items() if k not in TRUNCATED_FIELDS}
    if isinstance(value, list):
        return [truncate_value(v) for v in value]
    return value


def empty_value(value):
    return [] if isinstance(value, list) else {}


def change_result_text(text: str, effect: str) -> str:
    """Apply 'truncated' or 'empty' to a tool result written as JSON text."""
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        return "" if effect == "empty" else text[: max(1, len(text) // 3)]
    changed = truncate_value(value) if effect == "truncated" else empty_value(value)
    return json.dumps(changed)


def change_tool_result(result: dict, effect: str) -> dict:
    """A Strands tool result looks like {"toolUseId", "status", "content": [{"text": ...} or {"json": ...}]}."""
    new_content = []
    for block in result.get("content", []):
        if "text" in block:
            new_content.append({"text": change_result_text(block["text"], effect)})
        elif "json" in block:
            value = block["json"]
            new_content.append({"json": truncate_value(value) if effect == "truncated" else empty_value(value)})
        else:
            new_content.append(block)
    return {**result, "content": new_content}


# --- the hook ---------------------------------------------------------------------

class ChaosHook(HookProvider):
    """One per agent (so one per session). Effects apply to the current request only."""

    def __init__(self) -> None:
        self.effects: dict[str, str] = {}   # tool name -> effect
        self.applied: list[str] = []        # what was done, e.g. "get_order:timeout"

    def set_effects(self, effects: dict[str, str]) -> None:
        bad = {t: e for t, e in effects.items() if e not in EFFECTS}
        if bad:
            raise ValueError(f"unknown chaos effects: {bad}")
        self.effects = dict(effects)

    def clear(self) -> None:
        self.effects = {}

    def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
        registry.add_callback(BeforeToolCallEvent, self.before_tool)
        registry.add_callback(AfterToolCallEvent, self.after_tool)

    def before_tool(self, event: BeforeToolCallEvent) -> None:
        tool = event.tool_use.get("name")
        effect = self.effects.get(tool)
        if effect in BLOCK_MESSAGES:
            event.cancel_tool = BLOCK_MESSAGES[effect]   # the tool never runs; the model is told why
            self.applied.append(f"{tool}:{effect}")

    def after_tool(self, event: AfterToolCallEvent) -> None:
        tool = event.tool_use.get("name")
        effect = self.effects.get(tool)
        if effect in ("truncated", "empty") and event.result:
            event.result = change_tool_result(event.result, effect)
            self.applied.append(f"{tool}:{effect}")
