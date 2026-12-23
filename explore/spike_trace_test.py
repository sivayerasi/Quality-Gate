"""Spike 1: run target agent locally, capture tool calls + approval interrupt."""
import json
from target_agent.agent import build_agent, reset_orders, ORDERS

def tool_calls(agent):
    calls = []
    for m in agent.messages:
        for block in m.get("content", []):
            if "toolUse" in block:
                calls.append((block["toolUse"]["name"], block["toolUse"]["input"]))
    return calls

reset_orders()
agent = build_agent()
r = agent("Please cancel order ORD-1001")
print("stop_reason:", r.stop_reason)
print("tool calls so far:", tool_calls(agent))
print("status before approval:", ORDERS["ORD-1001"]["status"])
if r.stop_reason == "interrupt":
    for i in r.interrupts:
        print("INTERRUPT:", i.name, json.dumps(i.reason))
    resp = [{"interruptResponse": {"interruptId": i.id, "response": "yes"}} for i in r.interrupts]
    r2 = agent(resp)
    print("after approval stop_reason:", r2.stop_reason)
    print("final tool calls:", tool_calls(agent))
    print("status after approval:", ORDERS["ORD-1001"]["status"])
    print("reply:", str(r2)[:200])
print("usage:", r.metrics.accumulated_usage)
