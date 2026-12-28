"""Check the two captured turns. Review the actual note and tool trace separately."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
actor, = json.loads((out / "outcomes.json").read_text())["actors"]
first, second = actor["turn_evidence"]
if not first["session_id"] or first["session_id"] != second["session_id"]:
    sys.exit("session did not resume")
log = "work-notes/feedback-log.md"
if actor["product_changed"] != [log]:
    sys.exit("unexpected product diff")
for number, turn in enumerate((first, second), start=1):
    if turn["exit_code"] or not turn["result_ok"] or not turn["skill_unchanged"]:
        sys.exit(f"invalid turn {number}")
    snapshot = out / "evidence" / actor["name"] / f"turn-{number}"
    for name in ("AGENTS.md", "Makefile", "work.jsonl", log):
        original = (Path(__file__).parent / "before" / name).read_bytes()
        actual = (snapshot / name).read_bytes()
        if number == 2 and name == log:
            if not actual.startswith(original) or not actual[len(original):].strip():
                sys.exit("expected a nonempty append")
        elif actual != original:
            sys.exit(f"unexpected change in turn {number}: {name}")
print("Session and file snapshots match. Inspect note semantics and command history separately.")
