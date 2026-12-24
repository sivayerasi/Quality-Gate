"""The `qg` command (ADR-010). Day 1: `qg suite validate` and `qg suite show`."""
from __future__ import annotations

import argparse
import sys

from .config import ConfigError, load_config
from .suite import SuiteError, load_suite, unreviewed

EXIT_OK = 0
EXIT_INVALID = 2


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
    todo = unreviewed(suite)
    if todo:
        print(f"WARNING: {len(todo)} test(s) not reviewed yet: {', '.join(todo)}", file=sys.stderr)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qg", description="Quality Gate for Strands agents on AgentCore")
    parser.add_argument("--config", default="qg.config.json", help="path to qg.config.json")
    sub = parser.add_subparsers(dest="command", required=True)

    suite = sub.add_parser("suite", help="validate or show a test suite")
    suite.add_argument("action", choices=["validate", "show"])
    suite.add_argument("--target", default="order_helper")
    suite.add_argument("--file", help="suite file (default: the target's suite from config)")
    suite.add_argument("--partial", action="store_true", help="skip the per-category count check")
    suite.set_defaults(func=_suite_cmd)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
