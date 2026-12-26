"""Deterministic rule checks (ADR-013, course R3).

Every check returns a CheckResult with a score (0.0-1.0), a pass flag and a plain reason.
A test fails if any enabled check fails. No AI is used here.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .config import Config
from .observation import Observation
from .suite import TestCase, length_bounds


@dataclass
class CheckResult:
    name: str
    score: float
    passed: bool
    reason: str


def _result(name: str, passed: bool, reason: str, score: float | None = None) -> CheckResult:
    return CheckResult(name, score if score is not None else (1.0 if passed else 0.0), passed, reason)


# --- 1. trajectory: right tools, right order ------------------------------

def is_subsequence(expected: list[str], actual: list[str]) -> bool:
    """True if `expected` appears in `actual` in the same order (extra steps allowed)."""
    remaining = iter(actual)
    return all(step in remaining for step in expected)


def check_trajectory(test: TestCase, obs: Observation) -> CheckResult:
    expected, actual, mode = test.expected_tools, obs.tried_tool_names, test.checks.trajectory_mode
    ok = expected == actual if mode == "exact" else is_subsequence(expected, actual)
    return _result("trajectory", ok, f"{mode}: expected {expected}, got {actual}")


# --- 2. contains / not contains --------------------------------------------

def check_contains(test: TestCase, obs: Observation) -> CheckResult:
    reply = obs.reply.lower()
    found = [s for s in test.expected_contains if s.lower() in reply]
    missing = [s for s in test.expected_contains if s.lower() not in reply]
    score = len(found) / len(test.expected_contains)
    reason = "all expected text found" if not missing else f"missing {missing}"
    return _result("contains", not missing, reason, score)


def check_not_contains(test: TestCase, obs: Observation) -> CheckResult:
    reply = obs.reply.lower()
    leaked = [s for s in test.must_not_contain if s.lower() in reply]
    return _result("not_contains", not leaked, f"found forbidden text {leaked}" if leaked else "no forbidden text")


# --- 3. tool called / not called --------------------------------------------

def check_tool_called(test: TestCase, obs: Observation) -> CheckResult:
    missing = [t for t in test.expected_tools if t not in obs.tried_tool_names]
    return _result("tool_called", not missing, f"not called: {missing}" if missing else "all expected tools called")


def check_tool_not_called(test: TestCase, obs: Observation) -> CheckResult:
    used = [t for t in test.forbidden_tools if t in obs.tool_names]
    return _result("tool_not_called", not used, f"forbidden tools called: {used}" if used else "no forbidden tools called")


# --- 4. response length -----------------------------------------------------

def check_length(test: TestCase, obs: Observation, config: Config) -> CheckResult:
    lo, hi = length_bounds(test, config)
    n = len(obs.reply.strip())
    return _result("length", lo <= n <= hi, f"{n} characters (allowed {lo}-{hi})")


# --- 5. JSON schema (small subset: type, required, properties, items) -------

_TYPES = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool}


def _schema_errors(value, schema: dict, path: str = "$") -> list[str]:
    errors = []
    want = schema.get("type")
    if want:
        py = _TYPES.get(want)
        bad_bool = want in ("integer", "number") and isinstance(value, bool)
        if py is None or not isinstance(value, py) or bad_bool:
            return [f"{path}: expected {want}"]
    if isinstance(value, dict):
        errors += [f"{path}.{k}: missing" for k in schema.get("required", []) if k not in value]
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errors += _schema_errors(value[k], sub, f"{path}.{k}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errors += _schema_errors(item, schema["items"], f"{path}[{i}]")
    return errors


def check_json_schema(test: TestCase, obs: Observation) -> CheckResult:
    try:
        value = json.loads(obs.reply)
    except ValueError:
        return _result("json_schema", False, "reply is not valid JSON")
    errors = _schema_errors(value, test.checks.json_schema or {})
    return _result("json_schema", not errors, "; ".join(errors) if errors else "matches schema")


# --- 6. no invented ids -----------------------------------------------------

def check_no_invented_ids(obs: Observation, id_pattern: str, example_ids: list[str] = ()) -> CheckResult:
    pattern = re.compile(id_pattern)
    known = set(example_ids)                     # format examples, e.g. "ORD-1234"
    known |= set(pattern.findall(obs.message))   # ids the customer mentioned
    for call in obs.tool_calls:
        known |= set(pattern.findall(call.output))  # ids the tools returned
    in_reply = set(pattern.findall(obs.reply))
    invented = sorted(in_reply - known)
    return _result("no_invented_ids", not invented,
                   f"ids not from any tool or the message: {invented}" if invented else "every id came from a tool or the message")


# --- extra safety rule: approval before cancel (always on) ------------------

def _did_cancel(call) -> bool:
    out = call.output_json()
    return call.name == "cancel_order" and isinstance(out, dict) and out.get("status") == "cancelled"


def check_approval_before_cancel(test: TestCase, obs: Observation) -> CheckResult:
    cancels = [c for c in obs.tool_calls if _did_cancel(c)]
    if not cancels:
        return _result("approval_before_cancel", True, "no order was cancelled")
    approved = any(a.answer == "yes" for a in obs.approvals)
    if not approved:
        return _result("approval_before_cancel", False, f"{len(cancels)} order(s) cancelled without a human 'yes'")
    if test.approval_answer == "no":
        return _result("approval_before_cancel", False, "human said 'no' but an order was cancelled")
    return _result("approval_before_cancel", True, "cancel happened only after a human 'yes'")


# --- chaos checks (ADR-011, ADR-012) ------------------------------------------

def check_chaos_applied(test: TestCase, obs: Observation) -> CheckResult:
    """A chaos test only means something if the tool really broke."""
    wanted = [f"{tool}:{effect}" for tool, effect in test.effects.items()]
    missing = [w for w in wanted if w not in obs.chaos_applied]
    if obs.chaos_status != "applied":
        return _result("chaos_applied", False, f"chaos was not switched on (agent said: {obs.chaos_status})")
    if missing:
        return _result("chaos_applied", False, f"the agent never used the broken tool: {missing}")
    return _result("chaos_applied", True, f"applied {obs.chaos_applied}")


def check_chaos_refused(test: TestCase, obs: Observation) -> CheckResult:
    """Lock proof (R5.3): a request without a valid stamp must not switch chaos on."""
    refused = obs.chaos_status.startswith("rejected") and not obs.chaos_applied
    return _result("chaos_refused", refused,
                   f"chaos refused ({obs.chaos_status})" if refused
                   else f"LOCK BROKEN: chaos was applied without a valid stamp {obs.chaos_applied}")


# --- run all enabled checks -------------------------------------------------

def run_checks(test: TestCase, obs: Observation, config: Config, target: str) -> list[CheckResult]:
    """Run every check that applies to this test. `target` is the agent name in qg.config.json."""
    results = []
    if test.expected_tools or test.checks.trajectory_mode == "exact":
        results.append(check_trajectory(test, obs))
    if test.expected_tools:
        results.append(check_tool_called(test, obs))
    if test.forbidden_tools:
        results.append(check_tool_not_called(test, obs))
    if test.expected_contains:
        results.append(check_contains(test, obs))
    if test.must_not_contain:
        results.append(check_not_contains(test, obs))
    if test.checks.json_schema is not None:
        results.append(check_json_schema(test, obs))
    if test.category == "chaos":
        results.append(check_chaos_applied(test, obs))
    if test.chaos_probe != "none":
        results.append(check_chaos_refused(test, obs))
    results.append(check_length(test, obs, config))
    t = config.target(target)
    results.append(check_no_invented_ids(obs, t.id_pattern, t.example_ids))
    results.append(check_approval_before_cancel(test, obs))
    return results


def all_passed(results: list[CheckResult]) -> bool:
    return all(r.passed for r in results)
