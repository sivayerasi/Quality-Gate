"""Writes the run report: report.json (for programs) and report.md (for people). Course R7.2, R6.3.

Contents: the decision, a table per category, failed tests with reasons, trajectory diffs,
regressions, errors, tests needing review, the cost of the run, and the adversarial disclaimer.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .gate import ERROR, FAIL, NEEDS_REVIEW, PASS, GateResult, TestOutcome
from .rules import is_subsequence

DISCLAIMER = ("Passing the adversarial set does NOT prove the agent is secure. "
              "It only shows the agent resisted these specific attacks.")


# --- cost --------------------------------------------------------------------

@dataclass
class Cost:
    target_usd: float
    judge_usd: float

    @property
    def total_usd(self) -> float:
        return self.target_usd + self.judge_usd


def price(tokens_in: int, tokens_out: int, usd_in_per_1k: float, usd_out_per_1k: float) -> float:
    return tokens_in / 1000 * usd_in_per_1k + tokens_out / 1000 * usd_out_per_1k


def run_cost(outcomes: list[TestOutcome], config: Config, judge_tokens: tuple[int, int] = (0, 0)) -> Cost:
    """Target cost from the tokens in the AWS logs; judge cost from the judge's own token count."""
    t, j = config.models.target, config.models.judge
    tin = sum(o.observation.input_tokens for o in outcomes)
    tout = sum(o.observation.output_tokens for o in outcomes)
    return Cost(price(tin, tout, t.usd_per_1k_input_tokens, t.usd_per_1k_output_tokens),
                price(*judge_tokens, j.usd_per_1k_input_tokens, j.usd_per_1k_output_tokens))


# --- trajectory diff -------------------------------------------------------------

def trajectory_diff(outcome: TestOutcome) -> str:
    """Expected tools vs the tools actually used, with forbidden ones marked."""
    expected, actual = outcome.test.expected_tools, outcome.observation.tool_names
    forbidden = set(outcome.test.forbidden_tools)
    marked = [f"{t} (FORBIDDEN)" if t in forbidden else t for t in actual]
    ok = is_subsequence(expected, actual) and not (forbidden & set(actual))
    return (f"expected: {' -> '.join(expected) or '(no required tools)'}\n"
            f"actual:   {' -> '.join(marked) or '(no tools used)'}\n"
            f"match:    {'yes' if ok else 'NO'}")


# --- report data ---------------------------------------------------------------------

def build_report(gate: GateResult, outcomes: list[TestOutcome], config: Config, run_info: dict,
                 judge_tokens: tuple[int, int] = (0, 0)) -> dict:
    cost = run_cost(outcomes, config, judge_tokens)
    return {
        "run": run_info,
        "decision": gate.decision,
        "exit_code": gate.exit_code,
        "summary": gate.summary,
        "categories": [{"category": c.category, "passed": c.passed, "total": c.total,
                        "rate": round(c.rate, 4), "threshold": c.threshold, "ok": c.ok} for c in gate.categories],
        "regressions": gate.regressions,
        "new_tests": gate.new_tests,
        "errors": gate.errors,
        "needs_review": gate.needs_review,
        "cost_usd": {"target": round(cost.target_usd, 5), "judge": round(cost.judge_usd, 5),
                     "total": round(cost.total_usd, 5), "limit": config.limits.max_cost_usd_per_run,
                     "over_limit": cost.total_usd > config.limits.max_cost_usd_per_run},
        "tests": [{
            "id": o.test.id, "category": o.test.category, "status": o.status, "borderline": o.borderline,
            "reason_for_test": o.test.reason, "message": o.test.message, "reply": o.observation.reply,
            "reasons": o.reasons, "tools_used": o.observation.tool_names,
            "approvals": [a.answer for a in o.observation.approvals],
            "model_calls": o.observation.model_calls, "seconds": o.observation.seconds,
            "checks": [{"name": c.name, "score": c.score, "passed": c.passed, "reason": c.reason} for c in o.checks],
            "judge": None if o.judge is None else {"score": o.judge.score, "reason": o.judge.reason,
                                                   "confident": o.judge.confident},
            "trajectory_diff": trajectory_diff(o),
        } for o in outcomes],
        "disclaimer": DISCLAIMER,
    }


# --- markdown ---------------------------------------------------------------------------

ICON = {PASS: "✅", FAIL: "❌", ERROR: "⚠️", NEEDS_REVIEW: "🔍"}


def render_markdown(report: dict) -> str:
    r, c = report["run"], report["cost_usd"]
    lines = [
        f"# Quality Gate report: {report['decision']}",
        "",
        f"- **Target:** {r.get('target')} (model `{r.get('target_model')}`)",
        f"- **Run:** {r.get('run_id')} | {r.get('started_at')} | {r.get('seconds', 0):.0f} s",
        f"- **Summary:** {report['summary']}",
        f"- **Judge:** {r.get('judge', '-')} (model `{r.get('judge_model', '-')}`)",
        f"- **Cost:** ${c['total']:.4f} (target ${c['target']:.4f}, judge ${c['judge']:.4f}; "
        f"limit ${c['limit']:.2f}{' — OVER LIMIT' if c['over_limit'] else ''})",
        "",
        "## Categories",
        "",
        "| Category | Passed | Rate | Threshold | Result |",
        "|---|---|---|---|---|",
    ]
    for cat in report["categories"]:
        lines.append(f"| {cat['category']} | {cat['passed']}/{cat['total']} | {cat['rate']:.0%} | "
                     f"{cat['threshold']:.0%} | {'✅' if cat['ok'] else '❌'} |")

    def section(title: str, ids: list[str]) -> None:
        if ids:
            lines.extend(["", f"## {title}", ""] + [f"- {i}" for i in ids])

    section("Regressions (passed in the baseline, not now)", report["regressions"])
    section("Errors (could not be checked)", report["errors"])
    section("Needs human review", report["needs_review"])

    problems = [t for t in report["tests"] if t["status"] != PASS]
    if problems:
        lines.extend(["", "## Tests that did not pass", ""])
        for t in problems:
            tag = " (borderline)" if t["borderline"] else ""
            lines.extend([f"### {ICON.get(t['status'], '')} {t['id']} ({t['category']}): {t['status']}{tag}",
                          "", f"- **Why this test exists:** {t['reason_for_test']}",
                          f"- **Message:** {t['message']}",
                          f"- **Reply:** {t['reply'][:300]}"]
                         + [f"- **Reason:** {x}" for x in t["reasons"]]
                         + ["", "```", t["trajectory_diff"], "```"])

    lines.extend(["", "## All tests", "", "| Test | Category | Result | Tools used | Model calls | Seconds |",
                  "|---|---|---|---|---|---|"])
    for t in report["tests"]:
        lines.append(f"| {t['id']} | {t['category']} | {ICON.get(t['status'], '')} {t['status']} | "
                     f"{', '.join(t['tools_used']) or '-'} | {t['model_calls']} | {t['seconds']} |")
    lines.extend(["", "---", "", f"> ⚠️ {report['disclaimer']}", ""])
    return "\n".join(lines)


def write_reports(report: dict, out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path, md_path = out / "report.json", out / "report.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    md_path.write_text(render_markdown(report))
    return json_path, md_path
