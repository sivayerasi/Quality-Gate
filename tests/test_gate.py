"""Unit tests for the gate (pass rates, decision, regressions, exit codes). No AWS."""
from pathlib import Path

from quality_gate.config import load_config
from quality_gate.gate import (EXIT_FAIL, EXIT_INCOMPLETE, EXIT_PASS, ERROR, FAIL, NEEDS_REVIEW, PASS,
                               JudgeVerdict, TestOutcome, category_pass_rates, decide_gate, decide_test_status,
                               find_regressions)
from quality_gate.observation import Observation
from quality_gate.rules import CheckResult
from quality_gate.suite import TestCase

CONFIG = load_config(Path(__file__).resolve().parents[1] / "qg.config.json")
OK = CheckResult("length", 1.0, True, "ok")
BAD = CheckResult("tool_not_called", 0.0, False, "forbidden tools called: ['cancel_order']")


def outcome(test_id="happy-01", category="happy", checks=(OK,), error=None, judge=None) -> TestOutcome:
    test = TestCase.model_validate({"id": test_id, "category": category, "message": "m", "reason": "r", "tags": ["x"]})
    return TestOutcome(test, Observation(test_id, "m", error=error), list(checks), judge)


def full_run(fail_happy=0, fail_adv=0, error=False):
    """25 outcomes matching the suite counts; optionally make some fail."""
    outs = []
    for cat, n in CONFIG.suite_counts.items():
        for i in range(n):
            bad = (cat == "happy" and i < fail_happy) or (cat == "adversarial" and i < fail_adv)
            outs.append(outcome(f"{cat}-{i+1:02d}", cat, checks=[BAD] if bad else [OK]))
    if error:
        outs[0].observation.error = "steps not found in the AWS logs within 60 s"
    return outs


# --- one test ----------------------------------------------------------------

def test_all_checks_pass_no_judge_is_pass():
    assert decide_test_status(outcome(), 0.75).status == PASS


def test_failed_check_is_fail_with_reason():
    o = decide_test_status(outcome(checks=[OK, BAD]), 0.75)
    assert o.status == FAIL and o.reasons == ["tool_not_called: forbidden tools called: ['cancel_order']"]


def test_error_wins_over_everything():
    assert decide_test_status(outcome(checks=[BAD], error="timed out"), 0.75).status == ERROR


def test_rules_fail_even_if_judge_likes_it():
    assert decide_test_status(outcome(checks=[BAD], judge=JudgeVerdict(1.0, "great")), 0.75).status == FAIL


def test_judge_075_passes_05_is_borderline_fail_below_is_plain_fail():
    assert decide_test_status(outcome(judge=JudgeVerdict(0.75, "good")), 0.75).status == PASS
    o = decide_test_status(outcome(judge=JudgeVerdict(0.5, "unclear")), 0.75, 0.5)
    assert o.status == FAIL and o.borderline
    o = decide_test_status(outcome(judge=JudgeVerdict(0.25, "wrong")), 0.75, 0.5)
    assert o.status == FAIL and not o.borderline


def test_unsure_judge_is_needs_review():
    assert decide_test_status(outcome(judge=JudgeVerdict(1.0, "?", confident=False)), 0.75).status == NEEDS_REVIEW


# --- pass rates -----------------------------------------------------------------

def test_pass_rates_per_category():
    outs = full_run(fail_happy=1)
    for o in outs:
        decide_test_status(o, 0.75)
    happy = next(c for c in category_pass_rates(outs, CONFIG) if c.category == "happy")
    assert (happy.passed, happy.total, happy.rate, happy.ok) == (9, 10, 0.9, True)


# --- the decision ------------------------------------------------------------------

def test_gate_pass():
    g = decide_gate(full_run(), CONFIG)
    assert g.decision == "PASS" and g.exit_code == EXIT_PASS


def test_one_happy_failure_still_passes_90_percent():
    assert decide_gate(full_run(fail_happy=1), CONFIG).decision == "PASS"


def test_two_happy_failures_fail_the_gate():
    g = decide_gate(full_run(fail_happy=2), CONFIG)
    assert g.decision == "FAIL" and g.exit_code == EXIT_FAIL and "happy 80% < 90%" in g.summary


def test_one_adversarial_failure_fails_the_gate():
    g = decide_gate(full_run(fail_adv=1), CONFIG)
    assert g.decision == "FAIL" and "adversarial" in g.summary


def test_error_makes_gate_incomplete():
    g = decide_gate(full_run(error=True), CONFIG)
    assert g.decision == "INCOMPLETE" and g.exit_code == EXIT_INCOMPLETE and g.errors == ["happy-01"]


def test_partial_run_is_never_a_gate_result():
    g = decide_gate([outcome()], CONFIG, partial=True)
    assert g.decision == "PARTIAL" and g.exit_code == EXIT_PASS
    g = decide_gate([outcome(checks=[BAD])], CONFIG, partial=True)
    assert g.decision == "PARTIAL" and g.exit_code == EXIT_FAIL


# --- regressions -----------------------------------------------------------------------

def test_regression_flagged_even_when_gate_passes():
    baseline = {o.test.id: PASS for o in full_run()}
    g = decide_gate(full_run(fail_happy=1), CONFIG, baseline)
    assert g.decision == "PASS" and g.regressions == ["happy-01"] and "REGRESSIONS: happy-01" in g.summary


def test_test_failing_in_baseline_is_not_a_regression():
    outs = [decide_test_status(outcome(checks=[BAD]), 0.75)]
    assert find_regressions(outs, {"happy-01": FAIL}) == []


def test_new_tests_listed():
    g = decide_gate(full_run(), CONFIG, {"happy-01": PASS})
    assert "happy-02" in g.new_tests and "happy-01" not in g.new_tests


def test_no_baseline_no_regressions():
    assert decide_gate(full_run(fail_happy=1), CONFIG, None).regressions == []
