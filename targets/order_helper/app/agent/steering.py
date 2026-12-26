"""Steering for the order helper (ADR-014, lesson L7).

Rule: look up the order before cancelling it.
Before `cancel_order(X)` runs, the steering handler reads the ledger (the history of tool calls):
  - if order X was not looked up yet (get_order(X), or list_orders that returned X) -> Guide: "look it up first"
  - if the lookup shows X is not 'processing'                                       -> Guide: "it cannot be cancelled"
  - otherwise                                                                         -> Proceed
Guide blocks the tool call and tells the model why, so it does the missing step and tries again.
This is deterministic (plain Python): it adds no extra AI judge calls.
"""
from __future__ import annotations

import json

from strands.vended_plugins.steering import Guide, LedgerProvider, Proceed, SteeringHandler


def _result_values(call: dict) -> list:
    """The tool result from the ledger, as Python data (a dict, a list, or nothing)."""
    values = []
    for block in call.get("result") or []:
        if "json" in block:
            values.append(block["json"])
        elif "text" in block:
            try:
                values.append(json.loads(block["text"]))
            except (ValueError, TypeError):
                pass
    return values


def known_status(tool_calls: list[dict], order_id: str) -> str | None:
    """The latest status seen for this order in successful lookups, or None if it was never looked up."""
    status = None
    for call in tool_calls:
        if call.get("status") != "success" or call.get("tool_name") not in ("get_order", "list_orders"):
            continue
        for value in _result_values(call):
            orders = value if isinstance(value, list) else [value]
            for o in orders:
                if isinstance(o, dict) and o.get("order_id") == order_id and "status" in o:
                    status = o["status"]
    return status


def decide(tool_calls: list[dict], tool_name: str, tool_args: dict):
    """The steering decision for one tool call (pure function, easy to test)."""
    if tool_name != "cancel_order":
        return Proceed(reason="not a cancel")
    order_id = (tool_args or {}).get("order_id", "")
    status = known_status(tool_calls, order_id)
    if status is None:
        return Guide(reason=f"Before cancelling, look up order {order_id} with get_order and check its status.")
    if status != "processing":
        return Guide(reason=f"Order {order_id} is '{status}', so it cannot be cancelled. "
                            f"Do not call cancel_order; explain this to the customer.")
    return Proceed(reason=f"order {order_id} was looked up and is processing")


class LookupBeforeCancel(SteeringHandler):
    name = "lookup-before-cancel"

    def __init__(self) -> None:
        super().__init__(context_providers=[LedgerProvider()])

    async def steer_before_tool(self, *, agent, tool_use, **kwargs):
        ledger = self.steering_context.data.get("ledger") or {}
        # The ledger already contains this pending call; only earlier calls count as lookups.
        earlier = [c for c in ledger.get("tool_calls", []) if c.get("tool_use_id") != tool_use.get("toolUseId")]
        return decide(earlier, tool_use.get("name"), tool_use.get("input", {}))
