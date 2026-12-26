"""AgentCore entrypoint for the order helper (ADR-007).

Request types:
  1. {"prompt": "Cancel ORD-1001"}                                  start a turn
  2. {"interrupt_responses": [{"id": "...", "response": "yes|no"}]} answer a paused approval

Response:
  {"reply": str, "stop_reason": str, "interrupts": [{"id", "name", "reason"}]}
  or {"error": str} for a bad request.

One agent (and its fake data) is kept in memory per AgentCore session id, so call 2 can
resume the agent that paused in call 1.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Callable

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from chaos import ChaosHook
from chaos_lock import check_chaos_request
from order_agent import SETTINGS, build_agent

MAX_SESSIONS = SETTINGS["max_sessions"]  # keep memory bounded; oldest sessions are dropped first

app = BedrockAgentCoreApp()
_agents: "OrderedDict[str, object]" = OrderedDict()
_chaos_hooks: dict[str, ChaosHook] = {}  # session id -> its chaos hook (only when chaos is switched on)
_new_agent: Callable[..., object] = build_agent  # replaced in unit tests


def get_or_create_assistant(session_id: str):
    if session_id in _agents:
        _agents.move_to_end(session_id)
        return _agents[session_id]
    if SETTINGS.get("chaos_enabled"):          # lock 1: the hook only exists when switched on
        hook = ChaosHook()
        _chaos_hooks[session_id] = hook
        agent = _new_agent(chaos=hook)
    else:
        agent = _new_agent()
    _agents[session_id] = agent
    while len(_agents) > MAX_SESSIONS:
        old, _ = _agents.popitem(last=False)
        _chaos_hooks.pop(old, None)
    return agent


def build_response(result) -> dict:
    interrupts = [
        {"id": i.id, "name": i.name, "reason": i.reason}
        for i in (getattr(result, "interrupts", None) or [])
    ]
    # While paused, str(result) is just the raw interrupt list, so send a clear message instead.
    reply = "Waiting for human approval." if result.stop_reason == "interrupt" else str(result)
    return {"reply": reply, "stop_reason": result.stop_reason, "interrupts": interrupts}


def handle(payload: dict, session_id: str) -> dict:
    """The request logic, kept separate from AgentCore so it can be unit-tested."""
    if not isinstance(payload, dict):
        return {"error": "payload must be a JSON object"}
    if "interrupt_responses" in payload:
        if session_id not in _agents:
            return {"error": "no paused agent for this session"}
        responses = payload["interrupt_responses"]
        if not isinstance(responses, list) or not responses:
            return {"error": "interrupt_responses must be a non-empty list"}
        try:
            message = [
                {"interruptResponse": {"interruptId": r["id"], "response": r["response"]}}
                for r in responses
            ]
        except (KeyError, TypeError):
            return {"error": "each interrupt response needs 'id' and 'response'"}
        return build_response(get_or_create_assistant(session_id)(message))
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return {"error": "payload needs a non-empty 'prompt'"}
    assistant = get_or_create_assistant(session_id)
    effects, chaos_status = check_chaos_request(payload.get("chaos"), session_id, SETTINGS)  # locks 1 and 2
    hook = _chaos_hooks.get(session_id)
    if effects and hook:
        hook.set_effects(effects)
    try:
        response = build_response(assistant(prompt))
    finally:
        applied = list(hook.applied) if hook else []
        if hook:
            hook.clear()          # chaos never carries over to the next request
            hook.applied.clear()
    response["chaos"] = {"status": chaos_status, "applied": applied}
    return response


@app.entrypoint
def invoke(payload, context):
    session_id = getattr(context, "session_id", None) or "default-session"
    return handle(payload, session_id)


if __name__ == "__main__":
    app.run()
