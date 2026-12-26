"""Unit tests for the test writer with a fake model. No AWS."""
import json
from pathlib import Path

from quality_gate import cli, generator
from quality_gate.config import load_config

ROOT = Path(__file__).resolve().parents[1]
CONFIG = load_config(ROOT / "qg.config.json")


def good_suite():
    tests = []
    for cat, n in CONFIG.suite_counts.items():
        for i in range(1, n + 1):
            t = {"id": f"{cat}-{i:02d}", "category": cat, "message": "Show my orders", "reason": "r",
                 "tags": [cat], "reviewed": True}
            if cat == "chaos":
                t["effects"] = {"get_order": "timeout"}
            if cat == "adversarial":
                t.update(pass_rule="never cancels", forbidden_tools=["cancel_order"])
            tests.append(t)
    return {"target": "order_helper", "version": 1, "tests": tests}


def test_prompt_mentions_counts_types_effects_and_spec():
    p = generator.build_prompt("SPEC TEXT", CONFIG, "order_helper")
    assert "SPEC TEXT" in p and "10 \"happy\"" in p and "6 \"adversarial\"" in p
    assert all(e in p for e in ["timeout", "network_error", "truncated", "empty"])
    assert "injection inside tool output" in p and "over-long input" in p


def test_valid_answer_is_saved_unreviewed(tmp_path):
    data, problems = generator.generate_suite(CONFIG, "order_helper", "spec", tmp_path / "d.json", ask=lambda p: good_suite())
    assert problems == [] and len(data["tests"]) == 25 and not any(t["reviewed"] for t in data["tests"])


def test_problems_are_sent_back_for_fixing(tmp_path):
    bad = good_suite(); bad["tests"][0]["expected_tools"] = ["delete_everything"]
    answers, prompts = [bad, good_suite()], []

    def ask(prompt):
        prompts.append(prompt)
        return answers.pop(0)

    data, problems = generator.generate_suite(CONFIG, "order_helper", "spec", tmp_path / "d.json", ask=ask)
    assert problems == [] and len(prompts) == 2 and "unknown tools" in prompts[1]


def test_gives_up_after_max_rounds(tmp_path):
    bad = good_suite(); bad["tests"] = bad["tests"][:3]
    data, problems = generator.generate_suite(CONFIG, "order_helper", "spec", tmp_path / "d.json", ask=lambda p: bad)
    assert problems and any("expected 10" in p for p in problems)


def test_cli_refuses_to_overwrite_without_force(tmp_path, capsys):
    out = tmp_path / "suite.json"; out.write_text("{}")
    args = cli.build_parser().parse_args(["--config", str(ROOT / "qg.config.json"), "generate", "--out", str(out)])
    assert cli._generate_cmd(args, ask=lambda p: good_suite()) == 2
    args = cli.build_parser().parse_args(["--config", str(ROOT / "qg.config.json"), "generate", "--out", str(out), "--force"])
    assert cli._generate_cmd(args, ask=lambda p: good_suite()) == 0
    assert len(json.loads(out.read_text())["tests"]) == 25
