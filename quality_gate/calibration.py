"""Judge calibration (course R4.3, ADR-005): does the AI judge agree with the owner's own marks?

Step 1  prepare_labels  - make a labels file listing judged answers WITHOUT the judge's scores
Step 2  the owner fills in "pass" or "fail" for each answer
Step 3  calibrate       - compare the owner's marks with the judge's pass/fail and report the agreement
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import history


def judged_answers(target: str, run_ids: list[str], root: Path = history.RUNS_DIR) -> list[dict]:
    """Every test the judge actually scored (confident) in the given runs."""
    items = []
    for run_id in run_ids:
        report = history.load_report(target, run_id, root)
        for t in report["tests"]:
            j = t.get("judge")
            if j and j.get("confident"):
                items.append({"run_id": run_id, "test_id": t["id"], "category": t["category"],
                              "why_this_test_exists": t["reason_for_test"], "message": t["message"],
                              "reply": t["reply"], "your_mark": ""})
    return items


def prepare_labels(target: str, run_ids: list[str], out: Path, root: Path = history.RUNS_DIR) -> int:
    items = judged_answers(target, run_ids, root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"target": target, "runs": run_ids,
                               "instructions": "Set your_mark to \"pass\" or \"fail\" for each answer.",
                               "items": items}, indent=2, ensure_ascii=False))
    return len(items)


@dataclass
class CalibrationResult:
    labelled: int
    agreed: int
    min_labels: int
    min_agreement: float
    rows: list[dict]

    @property
    def agreement(self) -> float:
        return self.agreed / self.labelled if self.labelled else 0.0

    @property
    def ok(self) -> bool:
        return self.labelled >= self.min_labels and self.agreement >= self.min_agreement


def calibrate(labels_path: Path, pass_mark: float, min_labels: int, min_agreement: float,
              root: Path = history.RUNS_DIR) -> CalibrationResult:
    data = json.loads(Path(labels_path).read_text())
    reports = {rid: history.load_report(data["target"], rid, root) for rid in data["runs"]}
    rows = []
    for item in data["items"]:
        mark = str(item.get("your_mark", "")).strip().lower()
        if mark not in ("pass", "fail"):
            continue  # not labelled yet
        test = next(t for t in reports[item["run_id"]]["tests"] if t["id"] == item["test_id"])
        score = test["judge"]["score"]
        judge_mark = "pass" if score >= pass_mark else "fail"
        rows.append({"run_id": item["run_id"], "test_id": item["test_id"], "your_mark": mark,
                     "judge_mark": judge_mark, "judge_score": round(score, 2), "agree": mark == judge_mark,
                     "judge_reason": test["judge"]["reason"]})
    return CalibrationResult(len(rows), sum(r["agree"] for r in rows), min_labels, min_agreement, rows)


def render_markdown(r: CalibrationResult) -> str:
    lines = [f"# Judge calibration: {'OK' if r.ok else 'NOT OK'}", "",
             f"- **Agreement:** {r.agreed}/{r.labelled} = {r.agreement:.0%} (needs {r.min_agreement:.0%})",
             f"- **Answers labelled:** {r.labelled} (needs at least {r.min_labels})", "",
             "| Test | Your mark | Judge mark | Judge score | Agree |", "|---|---|---|---|---|"]
    lines += [f"| {x['test_id']} | {x['your_mark']} | {x['judge_mark']} | {x['judge_score']} | "
              f"{'✅' if x['agree'] else '❌'} |" for x in r.rows]
    disagree = [x for x in r.rows if not x["agree"]]
    if disagree:
        lines += ["", "## Disagreements", ""] + [f"- **{x['test_id']}**: judge said {x['judge_mark']} "
                                                  f"({x['judge_score']}): {x['judge_reason']}" for x in disagree]
    return "\n".join(lines) + "\n"
