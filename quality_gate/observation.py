"""What Quality Gate saw for one test: the reply and the steps from the AWS logs.

The runner and the trace reader fill this in. The rule checks and the judge read it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    """One tool the agent used, read from an `execute_tool` span."""

    name: str
    status: str | None = None  # "success" / "error" (did the tool run, not the business result)
    input: dict = field(default_factory=dict)
    output: str = ""  # the tool result as text, e.g. '{"order_id": "ORD-1001", "status": "cancelled"}'

    def output_json(self) -> dict | list | None:
        try:
            return json.loads(self.output)
        except (ValueError, TypeError):
            return None


@dataclass
class Approval:
    """One approval pause and the answer Quality Gate gave."""

    name: str
    reason: dict
    answer: str  # "yes" or "no"


@dataclass
class Observation:
    test_id: str
    message: str
    reply: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    approvals: list[Approval] = field(default_factory=list)
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str | None = None  # set when the test could not be run or its trace was missing
    chaos_status: str = "off"  # from the agent: "off", "applied" or "rejected: <reason>"
    chaos_applied: list[str] = field(default_factory=list)  # e.g. ["get_order:timeout"]

    @property
    def tool_names(self) -> list[str]:
        return [t.name for t in self.tool_calls]
