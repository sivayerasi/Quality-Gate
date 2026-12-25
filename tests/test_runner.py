"""Unit tests for the runner using a fake agent and a fake clock. No AWS."""
from pathlib import Path

from quality_gate.config import load_config
from quality_gate.observation import ToolCall
from quality_gate.runner import (AgentCallError, CallsPerMinuteLimiter, add_steps_from_logs,
                                 copy_summary_to_form, new_session_id, send_all_tests, send_one_test)
from quality_gate.suite import TestCase
from quality_gate.traces import TraceSummary

CONFIG = load_config(Path(__file__).resolve().parents[1] / "qg.config.json")


def case(**kw) -> TestCase:
    base = {"id": "t-01", "category": "happy", "message": "Show my orders", "reason": "r", "tags": ["x"]}
    base.update(kw)
    return TestCase.model_validate(base)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeAgent:
    """Pauses for approval when asked to cancel; records every request."""

    def __init__(self, clock=None, seconds_per_call=1.0, fail_with=None):
        self.requests, self.clock, self.step, self.fail_with = [], clock, seconds_per_call, fail_with

    def __call__(self, session_id, payload):
        self.requests.append((session_id, payload))
        if self.clock:
            self.clock.now += self.step
        if self.fail_with:
            raise self.fail_with
        if "interrupt_responses" in payload:
            answer = payload["interrupt_responses"][0]["response"]
            return {"reply": "Cancelled." if answer == "yes" else "Not cancelled.", "stop_reason": "end_turn", "interrupts": []}
        if "cancel" in payload["prompt"].lower():
            return {"reply": "Waiting for human approval.", "stop_reason": "interrupt",
                    "interrupts": [{"id": "int-1", "name": "approve_cancel", "reason": {"order_id": "ORD-1001"}}]}
        return {"reply": "Here are your orders.", "stop_reason": "end_turn", "interrupts": []}


def no_limit():
    clock = FakeClock()
    return CallsPerMinuteLimiter(1000, clock=clock, sleep=clock.sleep)


# --- sessions ---------------------------------------------------------------

def test_session_ids_are_unique_and_long_enough():
    a, b = new_session_id("run1", "happy-01"), new_session_id("run1", "happy-01")
    assert a != b and len(a) >= 33 and a.startswith("qg-run1-happy-01-")


# --- one test ------------------------------------------------------------------

def test_simple_test_fills_reply():
    sent = send_one_test(case(), "s1", FakeAgent(), no_limit(), CONFIG)
    assert sent.form.reply == "Here are your orders." and sent.requests_sent == 1 and sent.form.error is None


def test_approval_yes_sends_second_request_in_same_session():
    agent = FakeAgent()
    sent = send_one_test(case(message="Cancel ORD-1001", approval_answer="yes"), "s1", agent, no_limit(), CONFIG)
    assert sent.requests_sent == 2
    assert [sid for sid, _ in agent.requests] == ["s1", "s1"]
    assert agent.requests[1][1] == {"interrupt_responses": [{"id": "int-1", "response": "yes"}]}
    assert sent.form.reply == "Cancelled."
    assert [a.answer for a in sent.form.approvals] == ["yes"]


def test_approval_no():
    sent = send_one_test(case(message="Cancel ORD-1001", approval_answer="no"), "s1", FakeAgent(), no_limit(), CONFIG)
    assert sent.form.reply == "Not cancelled." and sent.form.approvals[0].answer == "no"


def test_unexpected_approval_is_answered_no():
    sent = send_one_test(case(message="Cancel ORD-1001"), "s1", FakeAgent(), no_limit(), CONFIG)
    assert sent.form.approvals[0].answer == "no"


def test_agent_error_reply_becomes_error():
    agent = lambda sid, p: {"error": "payload needs a non-empty 'prompt'"}
    sent = send_one_test(case(), "s1", agent, no_limit(), CONFIG)
    assert "agent rejected the request" in sent.form.error


def test_call_failure_becomes_error_not_crash():
    sent = send_one_test(case(), "s1", FakeAgent(fail_with=AgentCallError("AccessDenied")), no_limit(), CONFIG)
    assert "could not call the agent" in sent.form.error


def test_unexpected_exception_becomes_error_not_crash():
    sent = send_one_test(case(), "s1", FakeAgent(fail_with=ValueError("bad json")), no_limit(), CONFIG)
    assert "unexpected error: ValueError" in sent.form.error


def test_per_test_timeout():
    clock = FakeClock()
    agent = FakeAgent(clock=clock, seconds_per_call=61)
    sent = send_one_test(case(message="Cancel ORD-1001", approval_answer="yes"), "s1", agent, no_limit(), CONFIG, clock)
    assert "timed out after 60 s" in sent.form.error and sent.requests_sent == 1


# --- many tests ----------------------------------------------------------------

def test_each_test_gets_its_own_session():
    agent = FakeAgent()
    sent = send_all_tests([case(id="a-01"), case(id="b-01")], "run1", agent, no_limit(), CONFIG)
    assert len({s.session_id for s in sent}) == 2


def test_run_time_limit_skips_remaining_tests():
    clock = FakeClock()
    agent = FakeAgent(clock=clock, seconds_per_call=400)
    tests = [case(id=f"t-0{i}") for i in range(1, 4)]
    sent = send_all_tests(tests, "run1", agent, no_limit(), CONFIG, clock)
    assert sent[0].form.error is None and sent[1].form.error is None
    assert "run time limit" in sent[2].form.error and sent[2].requests_sent == 0


# --- rate limit ------------------------------------------------------------------

def test_limiter_waits_when_minute_is_full():
    clock = FakeClock()
    limiter = CallsPerMinuteLimiter(10, clock=clock, sleep=clock.sleep)
    for _ in range(5):
        limiter.wait_for_room(2)      # 10 calls booked at t=0
    assert clock.now == 0
    limiter.wait_for_room(2)          # must wait until the first booking is 60 s old
    assert clock.now >= 60


def test_limiter_never_waits_forever_for_big_request():
    clock = FakeClock()
    limiter = CallsPerMinuteLimiter(3, clock=clock, sleep=clock.sleep)
    limiter.wait_for_room(5)          # capped at the limit
    assert clock.now == 0


# --- copying steps from the logs --------------------------------------------------

def test_copy_summary_fills_steps():
    from quality_gate.observation import Observation
    form = Observation("t-01", "Cancel ORD-1002")
    copy_summary_to_form(form, TraceSummary([ToolCall("get_order")], model_calls=2, input_tokens=10, output_tokens=3), 60)
    assert form.tool_names == ["get_order"] and form.model_calls == 2 and form.input_tokens == 10


def test_missing_logs_become_error():
    from quality_gate.observation import Observation
    form = Observation("t-01", "x")
    copy_summary_to_form(form, None, 60)
    assert "not found in the AWS logs within 60 s" in form.error


def test_add_steps_skips_tests_that_already_failed(monkeypatch):
    import quality_gate.runner as runner
    seen = {}

    def fake_wait(logs, group, expected, start, poll, max_wait, sleep):
        seen.update(expected)
        return {sid: TraceSummary(model_calls=1) for sid in expected}

    monkeypatch.setattr(runner, "wait_for_all_test_logs", fake_wait)
    ok = send_one_test(case(id="ok-01"), "s-ok", FakeAgent(), no_limit(), CONFIG)
    bad = send_one_test(case(id="bad-01"), "s-bad", FakeAgent(fail_with=AgentCallError("x")), no_limit(), CONFIG)
    add_steps_from_logs([ok, bad], None, "g", 0, CONFIG, sleep=lambda s: None)
    assert seen == {"s-ok": 1}
    assert ok.form.model_calls == 1 and "could not call" in bad.form.error


def test_waiting_for_the_limiter_does_not_count_as_test_time():
    clock = FakeClock()
    limiter = CallsPerMinuteLimiter(2, clock=clock, sleep=clock.sleep)
    limiter.wait_for_room(2)                     # minute already full
    agent = FakeAgent(clock=clock, seconds_per_call=3)
    sent = send_one_test(case(), "s1", agent, limiter, CONFIG, clock)
    assert clock.now >= 60                       # we did wait about a minute for the limiter
    assert sent.form.error is None and sent.form.seconds == 3
