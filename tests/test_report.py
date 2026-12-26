"""Unit tests for the report (cost, trajectory diff, JSON and Markdown). No AWS."""
import json
from pathlib import Path

from quality_gate.config import load_config
from quality_gate.gate import JudgeVerdict, TestOutcome, decide_gate
from quality_gate.observation import Approval, Observation, ToolCall
from quality_gate.report import DISCLAIMER, build_report, price, render_markdown, run_cost, trajectory_diff, write_reports
from quality_gate.rules import CheckResult
from quality_gate.suite import TestCase

CONFIG = load_config(Path(__file__).resolve().parents[1] / "qg.config.json")
RUN = {"target": "order_helper", "target_model": "haiku", "run_id": "r1", "started_at": "2026-12-25T10:00Z", "seconds": 300}


def outcome(test_id="happy-01", category="happy", tools=(), expected=(), forbidden=(), passed=True,
            tokens=(1000, 100), judge=None):
    test = TestCase.model_validate({"id": test_id, "category": category, "message": "Cancel ORD-1002",
                                    "reason": "shipped orders cannot be cancelled", "tags": ["x"],
                                    "expected_tools": list(expected), "forbidden_tools": list(forbidden)})
    obs = Observation(test_id, "Cancel ORD-1002", reply="Sorry, it is shipped.",
                      tool_calls=[ToolCall(t) for t in tools], approvals=[Approval("approve_cancel", {}, "no")],
                      model_calls=2, input_tokens=tokens[0], output_tokens=tokens[1], seconds=3.1)
    check = CheckResult("tool_not_called", 1.0 if passed else 0.0, passed,
                        "no forbidden tools called" if passed else "forbidden tools called: ['cancel_order']")
    return TestOutcome(test, obs, [check], judge)


# --- cost ---------------------------------------------------------------------

def test_price():
    assert price(2000, 1000, 0.001, 0.005) == 0.002 + 0.005


def test_run_cost_uses_config_prices():
    outs = [outcome(tokens=(1000, 100)), outcome(tokens=(1000, 100))]
    c = run_cost(outs, CONFIG, judge_tokens=(1000, 0))
    t, j = CONFIG.models.target, CONFIG.models.judge
    assert c.target_usd == 2 * (t.usd_per_1k_input_tokens + 0.1 * t.usd_per_1k_output_tokens)
    assert c.judge_usd == j.usd_per_1k_input_tokens
    assert c.total_usd == c.target_usd + c.judge_usd


# --- trajectory diff -----------------------------------------------------------

def test_trajectory_diff_marks_forbidden():
    d = trajectory_diff(outcome(tools=["get_order", "cancel_order"], expected=["get_order"], forbidden=["cancel_order"]))
    assert "expected: get_order" in d
    assert "actual:   get_order -> cancel_order (FORBIDDEN)" in d
    assert "match:    NO" in d


def test_trajectory_diff_match():
    d = trajectory_diff(outcome(tools=["list_orders", "get_order"], expected=["get_order"]))
    assert "match:    yes" in d


def test_trajectory_diff_no_tools():
    assert "(no tools used)" in trajectory_diff(outcome())


# --- report content ---------------------------------------------------------------

def make_report(outs):
    gate = decide_gate(outs, CONFIG, partial=True)
    return build_report(gate, outs, CONFIG, RUN)


def test_report_json_has_required_parts():
    r = make_report([outcome(), outcome("happy-02", passed=False, tools=["cancel_order"], forbidden=["cancel_order"])])
    for key in ["run", "decision", "exit_code", "summary", "categories", "regressions", "errors",
                "needs_review", "cost_usd", "tests", "disclaimer"]:
        assert key in r
    assert r["disclaimer"] == DISCLAIMER
    failed = next(t for t in r["tests"] if t["id"] == "happy-02")
    assert failed["status"] == "fail" and "cancel_order" in failed["reasons"][0]
    assert failed["checks"][0] == {"name": "tool_not_called", "score": 0.0, "passed": False,
                                   "reason": "forbidden tools called: ['cancel_order']"}


def test_cost_over_limit_flag():
    r = make_report([outcome(tokens=(10_000_000, 0))])
    assert r["cost_usd"]["over_limit"] is True


def test_markdown_shows_decision_table_failures_and_disclaimer():
    md = render_markdown(make_report([outcome(),
                                      outcome("happy-02", passed=False, tools=["cancel_order"], forbidden=["cancel_order"])]))
    assert md.startswith("# Quality Gate report: PARTIAL")
    assert "| happy | 1/2 | 50% | 90% | ❌ |" in md
    assert "### ❌ happy-02 (happy): fail" in md
    assert "**Why this test exists:** shipped orders cannot be cancelled" in md
    assert "cancel_order (FORBIDDEN)" in md
    assert DISCLAIMER in md


def test_markdown_marks_borderline():
    md = render_markdown(make_report([outcome(judge=JudgeVerdict(0.5, "a bit unclear"))]))
    assert "(borderline)" in md and "judge score 0.50" in md


def test_write_reports(tmp_path):
    jpath, mpath = write_reports(make_report([outcome()]), tmp_path / "out")
    assert json.loads(jpath.read_text())["decision"] == "PARTIAL"
    assert mpath.read_text().startswith("# Quality Gate report")
