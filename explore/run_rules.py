import json
from quality_gate.rules import check
tests = {t["id"]: t for t in json.load(open("tests/generated_tests.json"))}
runs = json.load(open("tests/runs.json"))
passed = 0
for r in runs:
    t = tests[r["test_id"]]
    res = check(t, r)
    ok = all(p for _, p, _ in res)
    passed += ok
    print(("PASS" if ok else "FAIL"), t["id"], t["category"], "|", t["user_message"])
    for n, p, d in res:
        if not p: print("     x", n, "-", d)
    print("     tools:", [c["name"] for c in r["tool_calls"]], "approvals:", len(r["approvals"]))
print(f"\n{passed}/{len(runs)} passed")
