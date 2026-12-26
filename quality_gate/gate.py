"""The gate: decides PASS or FAIL for a run (course R7.1, R7.3; ADR-006, ADR-008).

1. decide_test_status   - one test: pass / fail / error / needs_review
2. category_pass_rates  - pass rate per category vs its threshold
3. find_regressions     - tests that passed in the baseline but not now
4. decide_gate          - the final result and the exit code
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import CATEGORIES, Config
from .observation import Observation
from .rules import CheckResult
from .suite import TestCase

PASS, FAIL, ERROR, NEEDS_REVIEW = "pass", "fail", "error", "needs_review"

# Exit codes for the `qg run` command (R7.2: non-zero when the gate does not pass)
EXIT_PASS, EXIT_FAIL, EXIT_INVALID, EXIT_INCOMPLETE = 0, 1, 2, 3


@dataclass
class JudgeVerdict:
    """The AI judge's grade for one test (filled in on Day 3)."""

    score: float          # 0.0-1.0 (Strands Evals OutputEvaluator)
    reason: str
    confident: bool = True


@dataclass
class TestOutcome:
    __test__ = False  # not a pytest test class

    test: TestCase
    observation: Observation
    checks: list[CheckResult]
    judge: JudgeVerdict | None = None
    status: str = ""
    reasons: list[str] = field(default_factory=list)
    borderline: bool = False


# --- 1. one test -------------------------------------------------------------

def decide_test_status(outcome: TestOutcome, pass_mark: float, borderline_from: float = 0.5) -> TestOutcome:
    """Rules first, then the judge (ADR-006)."""
    failed = [c for c in outcome.checks if not c.passed]
    if outcome.observation.error:
        outcome.status, outcome.reasons = ERROR, [outcome.observation.error]
    elif failed:
        outcome.status, outcome.reasons = FAIL, [f"{c.name}: {c.reason}" for c in failed]
    elif outcome.judge is None:
        outcome.status = PASS  # rule-only test, or judge not used
    elif not outcome.judge.confident:
        outcome.status, outcome.reasons = NEEDS_REVIEW, [f"judge unsure: {outcome.judge.reason}"]
    elif outcome.judge.score >= pass_mark:
        outcome.status = PASS
    else:
        outcome.status = FAIL
        outcome.borderline = outcome.judge.score >= borderline_from
        outcome.reasons = [f"judge score {outcome.judge.score:.2f}: {outcome.judge.reason}"]
    return outcome


# --- 2. pass rate per category ---------------------------------------------------

@dataclass
class CategoryResult:
    category: str
    total: int
    passed: int
    threshold: float

    @property
    def rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    @property
    def ok(self) -> bool:
        return self.rate >= self.threshold


def category_pass_rates(outcomes: list[TestOutcome], config: Config) -> list[CategoryResult]:
    results = []
    for c in CATEGORIES:
        in_cat = [o for o in outcomes if o.test.category == c]
        if in_cat:  # a partial run may skip some categories
            results.append(CategoryResult(c, len(in_cat), sum(o.status == PASS for o in in_cat), config.thresholds[c]))
    return results


# --- 3. regressions ---------------------------------------------------------------

def find_regressions(outcomes: list[TestOutcome], baseline_status: dict[str, str] | None) -> list[str]:
    """Test ids that were `pass` in the baseline and are anything else now (R7.3)."""
    if not baseline_status:
        return []
    return [o.test.id for o in outcomes if baseline_status.get(o.test.id) == PASS and o.status != PASS]


def new_tests(outcomes: list[TestOutcome], baseline_status: dict[str, str] | None) -> list[str]:
    if not baseline_status:
        return []
    return [o.test.id for o in outcomes if o.test.id not in baseline_status]


# --- 4. the final decision ----------------------------------------------------------

@dataclass
class GateResult:
    decision: str              # PASS / FAIL / INCOMPLETE / PARTIAL
    exit_code: int
    categories: list[CategoryResult]
    regressions: list[str]
    new_tests: list[str]
    errors: list[str]
    needs_review: list[str]
    summary: str


def decide_gate(outcomes: list[TestOutcome], config: Config, baseline_status: dict[str, str] | None = None,
                partial: bool = False) -> GateResult:
    for o in outcomes:
        if not o.status:
            decide_test_status(o, config.judge.pass_mark, config.judge.borderline_from)

    cats = category_pass_rates(outcomes, config)
    regressions = find_regressions(outcomes, baseline_status)
    errors = [o.test.id for o in outcomes if o.status == ERROR]
    review = [o.test.id for o in outcomes if o.status == NEEDS_REVIEW]
    low = [f"{c.category} {c.rate:.0%} < {c.threshold:.0%}" for c in cats if not c.ok]

    if partial:
        # A subset run (--id / --tag / --category) is never a gate result (ADR-010).
        all_ok = all(o.status == PASS for o in outcomes)
        decision, code = "PARTIAL", (EXIT_PASS if all_ok else EXIT_FAIL)
        summary = f"partial run: {sum(o.status == PASS for o in outcomes)}/{len(outcomes)} tests passed"
    elif errors:
        decision, code = "INCOMPLETE", EXIT_INCOMPLETE
        summary = f"{len(errors)} test(s) could not be checked: {', '.join(errors)}"
    elif low:
        decision, code = "FAIL", EXIT_FAIL
        summary = "below threshold: " + "; ".join(low)
    else:
        decision, code = "PASS", EXIT_PASS
        summary = "all categories meet their thresholds"
    if regressions:
        summary += f" | REGRESSIONS: {', '.join(regressions)}"
    return GateResult(decision, code, cats, regressions, new_tests(outcomes, baseline_status), errors, review, summary)
