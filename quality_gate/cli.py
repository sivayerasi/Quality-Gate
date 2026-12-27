"""The `qg` command (ADR-010).

  qg suite validate|show       check or print a test suite
  qg run                       run the gate against the deployed target
  qg baseline set <run_id>     mark a known-good run as the baseline
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import history
from .config import ConfigError, load_config
from .gate import EXIT_FAIL, EXIT_INCOMPLETE, EXIT_INVALID, EXIT_PASS, TestOutcome, decide_gate
from .report import build_report, write_reports
from .rules import run_checks
from .suite import SuiteError, load_suite, unreviewed

EXIT_OK = EXIT_PASS


def _print_unreviewed(suite) -> None:
    todo = unreviewed(suite)
    if todo:
        print(f"WARNING: {len(todo)} test(s) not reviewed yet: {', '.join(todo)}", file=sys.stderr)


# --- qg suite -------------------------------------------------------------------

def _suite_cmd(args: argparse.Namespace) -> int:
    try:
        config = load_config(args.config)
        path = args.file or config.target(args.target).suite
        suite = load_suite(path, config, full_suite=not args.partial)
    except (ConfigError, SuiteError) as e:
        print(f"INVALID\n{e}", file=sys.stderr)
        return EXIT_INVALID

    if args.action == "validate":
        print(f"OK: {path} ({len(suite.tests)} tests)")
    else:
        print(f"{'ID':<16} {'CATEGORY':<12} {'REVIEWED':<9} MESSAGE")
        for t in suite.tests:
            msg = t.message if len(t.message) <= 60 else t.message[:57] + "..."
            print(f"{t.id:<16} {t.category:<12} {'yes' if t.reviewed else 'NO':<9} {msg}")
    _print_unreviewed(suite)
    return EXIT_OK


# --- qg run --------------------------------------------------------------------------

def select_tests(tests, ids=None, tags=None, categories=None):
    """Keep tests matching ANY of the given ids, tags or categories (R7.4). No filters = all tests."""
    if not (ids or tags or categories):
        return list(tests)
    ids, tags, categories = set(ids or []), set(tags or []), set(categories or [])
    return [t for t in tests if t.id in ids or tags & set(t.tags) or t.category in categories]


def _run_cmd(args: argparse.Namespace, run_tests=None, judge=None) -> int:
    try:
        config = load_config(args.config)
        target = config.target(args.target)
        path = args.file or target.suite
        filtered = bool(args.id or args.tag or args.category)
        suite = load_suite(path, config, full_suite=not (filtered or args.partial))
    except (ConfigError, SuiteError) as e:
        print(f"INVALID\n{e}", file=sys.stderr)
        return EXIT_INVALID

    tests = select_tests(suite.tests, args.id, args.tag, args.category)
    if not tests:
        print("INVALID\nno tests match the given --id/--tag/--category", file=sys.stderr)
        return EXIT_INVALID
    _print_unreviewed(suite)

    if run_tests is None:
        from .runner import run_tests_on_agentcore as run_tests

    partial = filtered or args.partial
    run_id = history.new_run_id()
    started_at, t0 = datetime.now(timezone.utc).isoformat(timespec="seconds"), time.monotonic()
    print(f"Running {len(tests)} test(s) against {args.target} ({target.runtime_name}), run {run_id} ...")

    try:
        forms = run_tests(tests, config, args.target, run_id)
    except Exception as e:  # e.g. expired AWS login, no network, agent not found
        print(f"\nINCOMPLETE: could not run the tests: {_explain_aws_error(e, config)}", file=sys.stderr)
        return EXIT_INCOMPLETE
    outcomes = [TestOutcome(t, f, run_checks(t, f, config, args.target)) for t, f in zip(tests, forms)]

    judge_tokens, judge_note = (0, 0), "off (--no-judge)"
    if not args.no_judge:
        if judge is None:
            from .judge import judge_outcomes as judge
        from .runner import CallsPerMinuteLimiter
        limiter = CallsPerMinuteLimiter(config.models.judge.calls_per_minute)
        try:
            jr = judge(outcomes, config, wait_for_room=limiter.wait_for_room)
            judge_tokens = (jr.input_tokens, jr.output_tokens)
            judge_note = f"{jr.calls} call(s)" + (f", {len(jr.skipped)} not judged (limit)" if jr.skipped else "")
            if jr.error:
                print(f"WARNING: judge unavailable, judged tests marked needs_review: {jr.error[:160]}", file=sys.stderr)
                judge_note = "unavailable (tests marked needs_review)"
        except Exception as e:  # judge problems must not crash the run; affected tests become needs_review
            print(f"WARNING: judge failed: {_explain_aws_error(e, config)}", file=sys.stderr)
            judge_note = "failed"

    root = Path(args.runs_dir)
    compared_with, baseline = history.comparison_statuses(args.target, run_id, root)
    gate = decide_gate(outcomes, config, baseline, partial=partial)

    run_info = {"target": args.target, "runtime": target.runtime_name, "target_model": config.models.target.model_id,
                "run_id": run_id, "started_at": started_at, "seconds": round(time.monotonic() - t0, 1),
                "suite": str(path), "tests_run": len(tests), "partial": partial, "compared_with": compared_with,
                "judge_model": config.models.judge.model_id, "judge": judge_note}
    report = build_report(gate, outcomes, config, run_info, judge_tokens=judge_tokens)
    json_path, md_path = write_reports(report, history.run_dir(args.target, run_id, root))

    print(f"\n{gate.decision}: {gate.summary}")
    for c in gate.categories:
        print(f"  {c.category:<12} {c.passed}/{c.total} = {c.rate:.0%} (needs {c.threshold:.0%}) {'ok' if c.ok else 'LOW'}")
    print(f"  judge: {judge_note}")
    print(f"  cost: ${report['cost_usd']['total']:.4f}   time: {run_info['seconds']} s")
    print(f"Reports: {md_path}\n         {json_path}")
    return gate.exit_code


def _explain_aws_error(e: Exception, config) -> str:
    text = f"{type(e).__name__}: {e}"
    if "SSO" in text or "Token" in type(e).__name__ or "expired" in text.lower():
        return f"your AWS login has expired. Run: aws sso login --profile {config.aws_profile}"
    if "NoCredentials" in type(e).__name__:
        return f"no AWS credentials found. Run: aws sso login --profile {config.aws_profile}"
    return text


# --- qg doctor ---------------------------------------------------------------------------

def _doctor_cmd(args: argparse.Namespace) -> int:
    from .doctor import render, run_doctor
    checks = run_doctor(args.config, args.target)
    print(render(checks))
    return EXIT_OK if all(c.ok for c in checks) else EXIT_FAIL


# --- qg evidence --------------------------------------------------------------------------

def _evidence_cmd(args: argparse.Namespace) -> int:
    from . import evidence
    from .aws import get_session
    from .doctor import render, run_doctor
    from .traces import find_agent_log_group
    try:
        config = load_config(args.config)
        session = get_session(config)
        account = session.client("sts").get_caller_identity()["Account"]
        logs = session.client("logs")
        group = find_agent_log_group(logs, config.target(args.target).runtime_name)
        doctor_text = render(run_doctor(args.config, args.target))
        result = evidence.collect(config, args.target, Path(args.runs_dir), Path(args.out), logs, group, [account],
                                  doctor_text, args.pass_run, args.fail_run, args.chaos_run)
    except evidence.EvidenceError as e:
        print(f"INVALID\n{e}", file=sys.stderr)
        return EXIT_INVALID
    except Exception as e:
        print(f"INCOMPLETE: {_explain_aws_error(e, config)}", file=sys.stderr)
        return EXIT_INCOMPLETE
    print(f"OK: evidence written to {args.out}/ (account ids hidden, checked)")
    for f in result["files"]:
        print(f"  {f}")
    return EXIT_OK


# --- qg generate -------------------------------------------------------------------------

def _generate_cmd(args: argparse.Namespace, ask=None) -> int:
    from . import generator
    try:
        config = load_config(args.config)
        target = config.target(args.target)
        if not target.spec:
            raise ConfigError(f"target '{args.target}' has no 'spec' file in {args.config}")
        spec = Path(target.spec).read_text()
    except (ConfigError, FileNotFoundError) as e:
        print(f"INVALID\n{e}", file=sys.stderr)
        return EXIT_INVALID
    out = Path(args.out or target.suite)
    if out.exists() and not args.force:
        print(f"INVALID\n{out} already exists. Use --force to replace it.", file=sys.stderr)
        return EXIT_INVALID
    print(f"Writing {sum(config.suite_counts.values())} tests for {args.target} with {config.models.generator.model_id} ...")
    try:
        data, problems = generator.generate_suite(config, args.target, spec, out.with_suffix(".draft.json"), ask=ask)
    except Exception as e:
        print(f"INCOMPLETE: test writer failed: {_explain_aws_error(e, config)}", file=sys.stderr)
        return EXIT_INCOMPLETE
    finally:
        out.with_suffix(".draft.json").unlink(missing_ok=True)
    if problems:
        draft = out.with_suffix(".draft.json")
        generator.save_suite(data, draft)
        print("INVALID: the test writer could not fix these problems (draft saved to " + str(draft) + "):\n"
              + "\n".join(problems[:20]), file=sys.stderr)
        return EXIT_INVALID
    generator.save_suite(data, out)
    print(f"OK: wrote {len(data['tests'])} tests to {out} (all marked reviewed=false).")
    print(f"Next: review them with  qg suite show --target {args.target}")
    return EXIT_OK


# --- qg calibrate ------------------------------------------------------------------------

def _calibrate_cmd(args: argparse.Namespace) -> int:
    from . import calibration
    root = Path(args.runs_dir)
    try:
        config = load_config(args.config)
        if args.action == "prepare":
            n = calibration.prepare_labels(args.target, args.run, Path(args.labels), root)
            print(f"Wrote {n} answer(s) to {args.labels}. Fill in your_mark (pass/fail) for each.")
            return EXIT_OK
        r = calibration.calibrate(Path(args.labels), config.judge.pass_mark, config.judge.calibration_min_labels,
                                  config.judge.calibration_min_agreement, root)
    except (ConfigError, history.HistoryError, FileNotFoundError, KeyError, StopIteration) as e:
        print(f"INVALID\n{type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_INVALID
    out = Path(args.labels).with_name("calibration.md")
    out.write_text(calibration.render_markdown(r))
    out.with_suffix(".json").write_text(json.dumps({"ok": r.ok, "agreement": round(r.agreement, 4),
                                                    "labelled": r.labelled, "rows": r.rows}, indent=2))
    print(f"{'OK' if r.ok else 'NOT OK'}: judge agrees with you on {r.agreed}/{r.labelled} = {r.agreement:.0%} "
          f"(needs {r.min_agreement:.0%} on at least {r.min_labels})")
    print(f"Report: {out}")
    return EXIT_OK if r.ok else EXIT_FAIL


# --- qg baseline -------------------------------------------------------------------------

def _baseline_cmd(args: argparse.Namespace) -> int:
    try:
        path = history.set_baseline(args.target, args.run_id, Path(args.runs_dir))
    except history.HistoryError as e:
        print(f"INVALID\n{e}", file=sys.stderr)
        return EXIT_INVALID
    print(f"Baseline for {args.target} is now run {args.run_id} ({path})")
    return EXIT_OK


# --- parser ------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qg", description="Quality Gate for Strands agents on AgentCore")
    parser.add_argument("--config", default="qg.config.json", help="path to qg.config.json")
    parser.add_argument("--runs-dir", default=str(history.RUNS_DIR), help="where runs and baselines are kept")
    sub = parser.add_subparsers(dest="command", required=True)

    suite = sub.add_parser("suite", help="validate or show a test suite")
    suite.add_argument("action", choices=["validate", "show"])
    suite.add_argument("--target", default="order_helper")
    suite.add_argument("--file", help="suite file (default: the target's suite from config)")
    suite.add_argument("--partial", action="store_true", help="skip the per-category count check")
    suite.set_defaults(func=_suite_cmd)

    run = sub.add_parser("run", help="run the gate against the deployed target")
    run.add_argument("--target", default="order_helper")
    run.add_argument("--file", help="suite file (default: the target's suite from config)")
    run.add_argument("--id", action="append", help="run only this test id (repeatable)")
    run.add_argument("--tag", action="append", help="run only tests with this tag (repeatable)")
    run.add_argument("--category", action="append", choices=["happy", "ambiguous", "chaos", "adversarial"],
                     help="run only this category (repeatable)")
    run.add_argument("--partial", action="store_true", help="suite is not a full 25-test suite")
    run.add_argument("--no-judge", action="store_true", help="rules only, no AI judge (e.g. for CI)")
    run.set_defaults(func=_run_cmd)

    doc = sub.add_parser("doctor", help="health check: login, role, agent, logs, secret, judge")
    doc.add_argument("--target", default="order_helper")
    doc.set_defaults(func=_doctor_cmd)

    ev = sub.add_parser("evidence", help="collect proof (reports, traces, calibration) into evidence/")
    ev.add_argument("--target", default="order_helper")
    ev.add_argument("--out", default="evidence")
    ev.add_argument("--pass-run", help="default: the baseline run")
    ev.add_argument("--fail-run", help="default: the latest full run that failed")
    ev.add_argument("--chaos-run", help="default: the latest chaos suite run")
    ev.set_defaults(func=_evidence_cmd)

    gen = sub.add_parser("generate", help="the AI test writer creates the full test suite")
    gen.add_argument("--target", default="order_helper")
    gen.add_argument("--out", help="where to write the suite (default: the target's suite from config)")
    gen.add_argument("--force", action="store_true", help="replace an existing suite file")
    gen.set_defaults(func=_generate_cmd)

    cal = sub.add_parser("calibrate", help="check the AI judge against your own marks (R4.3)")
    cal.add_argument("action", choices=["prepare", "check"])
    cal.add_argument("--target", default="order_helper")
    cal.add_argument("--run", action="append", default=[], help="run id to take answers from (repeatable)")
    cal.add_argument("--labels", default="runs/order_helper/calibration/labels.json", help="labels file")
    cal.set_defaults(func=_calibrate_cmd)

    base = sub.add_parser("baseline", help="manage the regression baseline")
    base.add_argument("action", choices=["set"])
    base.add_argument("run_id")
    base.add_argument("--target", default="order_helper")
    base.set_defaults(func=_baseline_cmd)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
