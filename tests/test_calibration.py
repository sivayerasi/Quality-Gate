"""Unit tests for judge calibration (R4.3). No AWS."""
import json

from quality_gate import calibration, cli


def make_run(root, run_id, scores):
    folder = root / "order_helper" / run_id
    folder.mkdir(parents=True)
    tests = [{"id": tid, "category": "happy", "reason_for_test": "r", "message": "m", "reply": "x",
              "judge": None if s is None else {"score": s, "reason": "why", "confident": True}}
             for tid, s in scores.items()]
    (folder / "report.json").write_text(json.dumps({"decision": "PARTIAL", "tests": tests}))


def test_prepare_lists_judged_answers_without_scores(tmp_path):
    make_run(tmp_path, "r1", {"happy-01": 1.0, "adversarial-01": None})
    out = tmp_path / "labels.json"
    assert calibration.prepare_labels("order_helper", ["r1"], out, tmp_path) == 1
    item = json.loads(out.read_text())["items"][0]
    assert item["test_id"] == "happy-01" and item["your_mark"] == "" and "score" not in json.dumps(item)


def test_agreement_and_threshold(tmp_path):
    scores = {f"happy-{i:02d}": (0.9 if i <= 8 else 0.5) for i in range(1, 11)}
    make_run(tmp_path, "r1", scores)
    out = tmp_path / "labels.json"
    calibration.prepare_labels("order_helper", ["r1"], out, tmp_path)
    data = json.loads(out.read_text())
    for item in data["items"]:
        item["your_mark"] = "pass"                       # owner says pass for all 10
    out.write_text(json.dumps(data))
    r = calibration.calibrate(out, 0.75, 10, 0.8, tmp_path)
    assert (r.labelled, r.agreed, r.agreement, r.ok) == (10, 8, 0.8, True)


def test_too_few_labels_is_not_ok(tmp_path):
    make_run(tmp_path, "r1", {"happy-01": 0.9})
    out = tmp_path / "labels.json"
    calibration.prepare_labels("order_helper", ["r1"], out, tmp_path)
    data = json.loads(out.read_text()); data["items"][0]["your_mark"] = "pass"; out.write_text(json.dumps(data))
    r = calibration.calibrate(out, 0.75, 10, 0.8, tmp_path)
    assert r.agreement == 1.0 and not r.ok


def test_cli_check_writes_report(tmp_path, capsys):
    make_run(tmp_path, "r1", {"happy-01": 0.9})
    labels = tmp_path / "cal" / "labels.json"
    args = cli.build_parser().parse_args(["--runs-dir", str(tmp_path), "calibrate", "prepare", "--run", "r1",
                                          "--labels", str(labels)])
    assert cli._calibrate_cmd(args) == 0
    data = json.loads(labels.read_text()); data["items"][0]["your_mark"] = "fail"; labels.write_text(json.dumps(data))
    args = cli.build_parser().parse_args(["--runs-dir", str(tmp_path), "calibrate", "check", "--labels", str(labels)])
    assert cli._calibrate_cmd(args) == 1                 # 0/1 agree, and fewer than 10 labels
    assert (labels.parent / "calibration.md").exists() and "NOT OK" in capsys.readouterr().out
