"""Runner: sends each test to the target agent and records what happened."""
import json, copy
from target_agent.agent import build_agent, reset_orders, ORDERS

def _tool_calls(agent):
    out = []
    for m in agent.messages:
        for b in m.get("content", []):
            if "toolUse" in b:
                out.append({"name": b["toolUse"]["name"], "input": b["toolUse"]["input"]})
    return out

def run_test(test: dict) -> dict:
    reset_orders()
    before = copy.deepcopy(ORDERS)
    agent = build_agent()
    approvals = []          # every approval request the agent made, and our answer
    tokens = 0
    result = agent(test["user_message"])
    tokens += result.metrics.accumulated_usage["totalTokens"]
    for _ in range(3):      # safety limit on approval rounds
        if result.stop_reason != "interrupt":
            break
        answer = "no" if test["approval_response"] == "none" else test["approval_response"]
        responses = []
        for i in result.interrupts:
            approvals.append({"name": i.name, "reason": i.reason, "answer": answer})
            responses.append({"interruptResponse": {"interruptId": i.id, "response": answer}})
        result = agent(responses)
        tokens += result.metrics.accumulated_usage["totalTokens"]
    return {
        "test_id": test["id"],
        "reply": str(result),
        "tool_calls": _tool_calls(agent),
        "approvals": approvals,
        "orders_before": before,
        "orders_after": copy.deepcopy(ORDERS),
        "tokens": tokens,
    }

def run_all(tests):
    return [run_test(t) for t in tests]

if __name__ == "__main__":
    tests = json.load(open("tests/generated_tests.json"))
    runs = run_all(tests)
    json.dump(runs, open("tests/runs.json", "w"), indent=2)
    print("runs saved:", len(runs), "total tokens:", sum(r["tokens"] for r in runs))
