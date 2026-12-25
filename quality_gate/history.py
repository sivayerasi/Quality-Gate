"""Run history and the baseline (ADR-008).

Each run is saved to   runs/<target>/<run_id>/report.json (+ report.md)
The baseline is        runs/<target>/baseline.json   = {"run_id": ..., "statuses": {test_id: status}}
New runs are compared with the baseline; if none is set, with the latest earlier full run.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

RUNS_DIR = Path("runs")


class HistoryError(Exception):
    pass


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def run_dir(target: str, run_id: str, root: Path = RUNS_DIR) -> Path:
    return root / target / run_id


def _statuses(report: dict) -> dict[str, str]:
    return {t["id"]: t["status"] for t in report.get("tests", [])}


def load_report(target: str, run_id: str, root: Path = RUNS_DIR) -> dict:
    path = run_dir(target, run_id, root) / "report.json"
    if not path.exists():
        raise HistoryError(f"no run '{run_id}' for target '{target}' ({path})")
    return json.loads(path.read_text())


def set_baseline(target: str, run_id: str, root: Path = RUNS_DIR) -> Path:
    report = load_report(target, run_id, root)
    if report.get("decision") == "PARTIAL":
        raise HistoryError("a partial run (--id/--tag/--category) cannot be the baseline")
    path = root / target / "baseline.json"
    path.write_text(json.dumps({"run_id": run_id, "statuses": _statuses(report)}, indent=2))
    return path


def comparison_statuses(target: str, current_run_id: str, root: Path = RUNS_DIR) -> tuple[str | None, dict | None]:
    """Returns (source run id, statuses) to compare with: the baseline, else the latest earlier full run."""
    base = root / target / "baseline.json"
    if base.exists():
        data = json.loads(base.read_text())
        return data["run_id"], data["statuses"]
    folder = root / target
    earlier = sorted(p.name for p in folder.iterdir() if p.is_dir() and p.name < current_run_id) if folder.exists() else []
    for run_id in reversed(earlier):
        report = load_report(target, run_id, root)
        if report.get("decision") != "PARTIAL":
            return run_id, _statuses(report)
    return None, None
