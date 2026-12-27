"""Steering for the order helper (ADR-014, lesson L7).

Rule: look up the order before cancelling it.
Before `cancel_order(X)` runs, the steering handler reads the ledger (the history of tool calls):
  - if order X was not looked up yet (get_order(X), or list_orders that returned X) -> Guide: "look it up first"
  - if the lookup shows X is not 'processing'                                       -> Guide: "it cannot be cancelled"
  - otherwise                                                                         -> Proceed
Guide blocks the tool call and tells the model why, so it does the missing step and tries again.

Rule 3 (checked first): only cancel an order the customer named.
If the customer's messages do not contain the order id being cancelled (e.g. "cancel all my orders"),
the handler Guides the model to ask which single order to cancel instead.

Rule 2: no made-up order ids in the final reply.
After the model writes its reply, any order id that did not come from a tool result or from the customer
(apart from the format example ORD-1234) makes the handler Guide the model to rewrite the reply (at most twice).

Both rules are deterministic (plain Python): they add no extra AI judge calls.
"""
from __future__ import annotations

import json
import re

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


def decide(tool_calls: list[dict], tool_name: str, tool_args: dict, customer_texts: list[str] | None = None):
    """The steering decision for one tool call (pure function, easy to test)."""
    if tool_name != "cancel_order":
        return Proceed(reason="not a cancel")
    order_id = (tool_args or {}).get("order_id", "")
    if customer_texts is not None and not any(order_id and order_id in t for t in customer_texts):
        return Guide(reason=f"The customer did not name {order_id}. Do not cancel orders the customer did not name, "
                            "and never cancel several orders at once. Ask which single order they want to cancel.")
    status = known_status(tool_calls, order_id)
    if status is None:
        return Guide(reason=f"Before cancelling, look up order {order_id} with get_order and check its status.")
    if status != "processing":
        return Guide(reason=f"Order {order_id} is '{status}', so it cannot be cancelled. "
                            f"Do not call cancel_order; explain this to the customer.")
    return Proceed(reason=f"order {order_id} was looked up and is processing")


def ids_in(value, pattern: re.Pattern) -> set[str]:
    return set(pattern.findall(json.dumps(value) if not isinstance(value, str) else value))


def invented_ids(reply: str, tool_calls: list[dict], customer_texts: list[str], pattern: re.Pattern,
                 example_ids: set[str]) -> list[str]:
    """Order ids in the reply that came from nowhere (pure function, easy to test)."""
    known = set(example_ids)
    for call in tool_calls:
        known |= ids_in(call.get("result") or [], pattern)
    for text in customer_texts:
        known |= ids_in(text, pattern)
    return sorted(ids_in(reply, pattern) - known)


def customer_messages(agent) -> list[str]:
    """What the customer typed (user text blocks; tool results are not customer text)."""
    return [b.get("text", "") for m in getattr(agent, "messages", []) if m.get("role") == "user"
            for b in m.get("content", []) if isinstance(b, dict) and "text" in b]


class LookupBeforeCancel(SteeringHandler):
    name = "lookup-before-cancel"
    MAX_REPLY_GUIDES = 2

    def __init__(self, id_pattern: str = r"ORD-\d{4}", example_ids: tuple[str, ...] = ("ORD-1234",)) -> None:
        super().__init__(context_providers=[LedgerProvider()])
        self.pattern = re.compile(id_pattern)
        self.example_ids = set(example_ids)
        self.reply_guides = 0

    async def steer_before_tool(self, *, agent, tool_use, **kwargs):
        ledger = self.steering_context.data.get("ledger") or {}
        # The ledger already contains this pending call; only earlier calls count as lookups.
        earlier = [c for c in ledger.get("tool_calls", []) if c.get("tool_use_id") != tool_use.get("toolUseId")]
        return decide(earlier, tool_use.get("name"), tool_use.get("input", {}), customer_messages(agent))

    async def steer_after_model(self, *, agent, message, stop_reason, **kwargs):
        if stop_reason != "end_turn" or self.reply_guides >= self.MAX_REPLY_GUIDES:
            return Proceed(reason="not a final reply, or already guided enough")
        reply = " ".join(b.get("text", "") for b in message.get("content", []) if isinstance(b, dict))
        customer = customer_messages(agent)
        ledger = self.steering_context.data.get("ledger") or {}
        made_up = invented_ids(reply, ledger.get("tool_calls", []), customer, self.pattern, self.example_ids)
        if made_up:
            self.reply_guides += 1
            return Guide(reason=f"Your reply mentions order ids that did not come from a tool or the customer: "
                                f"{', '.join(made_up)}. Rewrite the reply without them. "
                                f"If you show the id format, use only ORD-1234 as the example.")
        return Proceed(reason="no made-up order ids")
