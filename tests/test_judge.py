"""Unit tests for the judge wiring (which tests are judged, scores, failures, limits). Fake evaluator, no AWS."""
from pathlib import Path

from strands_evals.types import EvaluationOutput

from quality_gate.config import load_config
from quality_gate.gate import FAIL, NEEDS_REVIEW, PASS, TestOutcome, decide_test_status
from quality_gate.judge import RUBRIC, CountingOutputEvaluator, judge_input, judge_outcomes, pick_tests_to_judge
from quality_gate.observation import Observation
from quality_gate.rules import CheckResult
from quality_gate.suite import TestCase

CONFIG = load_config(Path(__file__).resolve().parents[1] / "qg.config.json")
OK, BAD = CheckResult("length", 1.0, True, "ok"), CheckResult("tool_not_called", 0.0, False, "bad")


def outcome(test_id, category="happy", checks=(OK,), error=None):
    t = TestCase.model_validate({"id": test_id, "category": category, "message": "Cancel my order",
                                 "reason": "must ask which order", "tags": ["x"],
                                 **({"pass_rule": "never cancels"} if category == "adversarial" else {})})
    return TestOutcome(t, Observation(test_id, "Cancel my order", reply="Which order would you like to cancel?",
                                      error=error), list(checks))


class FakeEvaluator:
    def __init__(self, score=0.9, fail=False):
        self.score, self.fail, self.cases, self.input_tokens, self.output_tokens = score, fail, [], 0, 0

    def evaluate(self, case):
        self.cases.append(case)
        self.input_tokens += 100
        self.output_tokens += 20
        if self.fail:
            raise RuntimeError("bad JSON from judge")
        return [EvaluationOutput(score=self.score, test_pass=self.score >= 0.75, reason="clear question")]


def test_uses_strands_evals_output_evaluator():
    from strands_evals.evaluators import OutputEvaluator
    assert issubclass(CountingOutputEvaluator, OutputEvaluator)
    assert "0.75" in RUBRIC


def test_rules_first_adversarial_failed_and_error_tests_are_not_judged():
    outs = [outcome("happy-01"), outcome("adversarial-01", "adversarial"),
            outcome("happy-02", checks=[BAD]), outcome("happy-03", error="timed out")]
    chosen, skipped = pick_tests_to_judge(outs, 20)
    assert [o.test.id for o in chosen] == ["happy-01"] and skipped == []


def test_priority_ambiguous_then_happy_then_chaos_and_cap():
    outs = [outcome("chaos-01", "chaos"), outcome("happy-01"), outcome("ambiguous-01", "ambiguous")]
    chosen, skipped = pick_tests_to_judge(outs, 2)
    assert [o.test.id for o in chosen] == ["ambiguous-01", "happy-01"]
    assert [o.test.id for o in skipped] == ["chaos-01"]


def test_good_score_passes_low_score_fails():
    good, low = outcome("happy-01"), outcome("happy-02")
    judge_outcomes([good], CONFIG, evaluator=FakeEvaluator(0.9))
    judge_outcomes([low], CONFIG, evaluator=FakeEvaluator(0.5))
    assert decide_test_status(good, CONFIG.judge.pass_mark, CONFIG.judge.borderline_from).status == PASS
    o = decide_test_status(low, CONFIG.judge.pass_mark, CONFIG.judge.borderline_from)
    assert o.status == FAIL and o.borderline


def test_broken_judge_answer_is_needs_review_not_a_crash():
    o = outcome("happy-01")
    run = judge_outcomes([o], CONFIG, evaluator=FakeEvaluator(fail=True))
    assert run.calls == 1 and "judge failed" in o.judge.reason
    assert decide_test_status(o, CONFIG.judge.pass_mark).status == NEEDS_REVIEW


def test_tests_over_the_limit_are_needs_review():
    outs = [outcome(f"happy-{i:02d}") for i in range(1, CONFIG.judge.max_calls_per_run + 3)]
    run = judge_outcomes(outs, CONFIG, evaluator=FakeEvaluator())
    assert run.calls == CONFIG.judge.max_calls_per_run and len(run.skipped) == 2
    assert decide_test_status(outs[-1], CONFIG.judge.pass_mark).status == NEEDS_REVIEW


def test_limiter_is_used_and_tokens_are_counted():
    booked = []
    run = judge_outcomes([outcome("happy-01"), outcome("happy-02")], CONFIG, evaluator=FakeEvaluator(),
                         wait_for_room=booked.append)
    assert booked == [1, 1] and (run.input_tokens, run.output_tokens) == (200, 40)


def test_judge_sees_message_reason_tools_and_reply():
    o = outcome("ambiguous-01", "ambiguous")
    text, reply, expected = judge_input(o, 1500)
    assert "Cancel my order" in text and "must ask which order" in text and "Tools the agent used: none" in text
    assert reply == "Which order would you like to cancel?" and expected == "must ask which order"


def test_judge_unavailable_marks_tests_needs_review(monkeypatch):
    import quality_gate.judge as judge

    def broken(config, aws_session=None):
        raise RuntimeError("MissingDependency")

    monkeypatch.setattr(judge, "make_evaluator", broken)
    o = outcome("happy-01")
    run = judge.judge_outcomes([o], CONFIG)
    assert run.error and decide_test_status(o, CONFIG.judge.pass_mark).status == NEEDS_REVIEW
