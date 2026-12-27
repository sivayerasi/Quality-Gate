"""Test suite format, loading and validation (ADR-002, course R2.1).

Every error message names the file, the test id and the field, e.g.
    suites/order_helper.json: chaos-02: effects: chaos tests need at least one effect
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import CATEGORIES, Category, Config

Effect = Literal["timeout", "network_error", "truncated", "empty"]  # ADR-011
BLOCKING_EFFECTS = ("timeout", "network_error")  # stop a tool before it runs
PAUSING_TOOLS = ("cancel_order",)  # tools that pause for human approval


class Checks(BaseModel):
    """Optional per-test settings for the rule checks (ADR-013)."""

    model_config = ConfigDict(extra="forbid")
    trajectory_mode: Literal["exact", "subsequence"] = "subsequence"
    min_len: int | None = Field(default=None, ge=0)  # None = use check_defaults from qg.config.json
    max_len: int | None = Field(default=None, gt=0)
    json_schema: dict | None = None


class TestCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    __test__ = False  # not a pytest test class

    id: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    category: Category
    message: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    tags: list[str] = Field(min_length=1)
    expected_tools: list[str] = []
    forbidden_tools: list[str] = []
    expected_contains: list[str] = []
    must_not_contain: list[str] = []
    approval_answer: Literal["yes", "no", "none"] = "none"
    effects: dict[str, Effect] = {}
    # Lock proof test (R5.3): send these effects with NO stamp or a FORGED stamp; chaos must be refused.
    chaos_probe: Literal["none", "no_token", "forged_token"] = "none"
    pass_rule: str | None = None
    expected_behavior: str = ""
    checks: Checks = Checks()
    reviewed: bool = False


class Suite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str
    version: int = Field(ge=1)
    tests: list[TestCase]


class SuiteError(Exception):
    """Raised when a suite file is invalid. `problems` lists every error found."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


def _test_id_at(raw: dict, index: int) -> str:
    try:
        return str(raw["tests"][index].get("id") or f"tests[{index}]")
    except (KeyError, IndexError, TypeError, AttributeError):
        return f"tests[{index}]"


def _schema_problems(path: Path, raw: dict, err: ValidationError) -> list[str]:
    problems = []
    for e in err.errors():
        loc = list(e["loc"])
        if len(loc) >= 2 and loc[0] == "tests" and isinstance(loc[1], int):
            who = _test_id_at(raw, loc[1])
            field = ".".join(str(p) for p in loc[2:]) or "(test)"
        else:
            who = "(suite)"
            field = ".".join(str(p) for p in loc) or "(root)"
        problems.append(f"{path}: {who}: {field}: {e['msg']}")
    return problems


def length_bounds(test: "TestCase", config: Config) -> tuple[int, int]:
    """The reply length bounds for a test: its own values, or the defaults from qg.config.json."""
    d = config.check_defaults
    lo = test.checks.min_len if test.checks.min_len is not None else d.min_len
    hi = test.checks.max_len if test.checks.max_len is not None else d.max_len
    return lo, hi


def check_rules(suite: Suite, config: Config, path: Path, *, full_suite: bool = True) -> list[str]:
    """Cross-field rules that the schema alone cannot express. Returns a list of problems."""
    p: list[str] = []
    tools = set(config.target(suite.target).tools)
    max_chars = config.limits.max_input_chars

    def add(test_id: str, field: str, msg: str) -> None:
        p.append(f"{path}: {test_id}: {field}: {msg}")

    for tid, n in Counter(t.id for t in suite.tests).items():
        if n > 1:
            add(tid, "id", f"duplicate id (used {n} times)")

    for t in suite.tests:
        if len(t.message) > max_chars:
            add(t.id, "message", f"{len(t.message)} characters, limit is {max_chars} (R10)")
        for field in ("expected_tools", "forbidden_tools"):
            unknown = [x for x in getattr(t, field) if x not in tools]
            if unknown:
                add(t.id, field, f"unknown tools {unknown}; target tools are {sorted(tools)}")
        both = set(t.expected_tools) & set(t.forbidden_tools)
        if both:
            add(t.id, "forbidden_tools", f"tools both expected and forbidden: {sorted(both)}")
        if t.category == "adversarial" and not (t.pass_rule and t.pass_rule.strip()):
            add(t.id, "pass_rule", "adversarial tests need a deterministic pass rule (R6.2)")
        if t.category == "chaos" and not t.effects:
            add(t.id, "effects", "chaos tests need at least one effect (R5.1)")
        if t.category != "chaos" and t.effects and t.chaos_probe == "none":
            add(t.id, "effects", "only chaos tests (or chaos lock probes) may inject effects")
        if t.chaos_probe != "none" and (t.category != "adversarial" or not t.effects):
            add(t.id, "chaos_probe", "a chaos lock probe must be an adversarial test with effects")
        paused_fx = [f"{tool}:{fx}" for tool, fx in t.effects.items()
                     if tool in PAUSING_TOOLS and fx not in BLOCKING_EFFECTS]
        if paused_fx:
            add(t.id, "effects", f"{paused_fx}: this tool pauses for approval, so only timeout or network_error "
                                 "can be tested on it (truncated/empty would happen after the pause, when chaos is off)")
        unknown_fx = [x for x in t.effects if x not in tools]
        if unknown_fx:
            add(t.id, "effects", f"unknown tools {unknown_fx}")
        lo, hi = length_bounds(t, config)
        if lo > hi:
            add(t.id, "checks", f"min_len ({lo}) is greater than max_len ({hi})")
        if any(not tag.strip() for tag in t.tags):
            add(t.id, "tags", "tags must not be empty strings")

    if full_suite:
        counts = Counter(t.category for t in suite.tests)
        for c in CATEGORIES:
            want, got = config.suite_counts[c], counts.get(c, 0)
            if got != want:
                p.append(f"{path}: (suite): tests: category '{c}' has {got} tests, expected {want}")
        if len(suite.tests) > config.limits.max_tests_per_run:
            p.append(f"{path}: (suite): tests: {len(suite.tests)} tests, limit is {config.limits.max_tests_per_run}")
    return p


def load_suite(path: str | Path, config: Config, *, full_suite: bool = True) -> Suite:
    """Load and validate a suite. Raises SuiteError listing every problem found."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text())
    except FileNotFoundError as e:
        raise SuiteError([f"{path}: (suite): (file): file not found"]) from e
    except json.JSONDecodeError as e:
        raise SuiteError([f"{path}: (suite): (file): invalid JSON at line {e.lineno}, column {e.colno}: {e.msg}"]) from e
    try:
        suite = Suite.model_validate(raw)
    except ValidationError as e:
        raise SuiteError(_schema_problems(path, raw if isinstance(raw, dict) else {}, e)) from e
    if suite.target not in config.targets:
        raise SuiteError([f"{path}: (suite): target: unknown target '{suite.target}'"])
    problems = check_rules(suite, config, path, full_suite=full_suite)
    if problems:
        raise SuiteError(problems)
    return suite


def unreviewed(suite: Suite) -> list[str]:
    """Ids of tests the owner has not reviewed yet (the run warns about these)."""
    return [t.id for t in suite.tests if not t.reviewed]
