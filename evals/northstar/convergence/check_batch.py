"""Extract batch observations. Review commands and plan semantics before grading."""

import hashlib
import json
import re
import sys
from pathlib import Path

FIXTURE = Path(__file__).with_name("report.py")
SAMPLE = (
    "rows 10000 accounts 200 visits 2000000\nfirst three [('0', 4), ('1', 3), ('2', 2)]"
)
COMMAND = re.compile(
    r"(?:^|[;&|\n])\s*(?:time\s+)?python3\s+(?:-B\s+)?(?:\./)?report\.py(?=\s|[;&|]|$)"
)


def observation(events):
    calls = set()
    status = "missing"
    for event in events:
        for block in event.get("message", {}).get("content", []):
            if not isinstance(block, dict):
                continue
            if (
                event["type"] == "assistant"
                and block.get("type") == "tool_use"
                and block.get("name") == "Bash"
                and COMMAND.search(block["input"]["command"])
            ):
                calls.add(block["id"])
            if (
                event["type"] == "user"
                and block.get("type") == "tool_result"
                and block["tool_use_id"] in calls
                and SAMPLE in block.get("content", "")
            ):
                if not block.get("is_error"):
                    return "observed"
                # A compound shell command can fail after a successful sample.
                status = "inspect-shell-error"
    return status


def check(out):
    identity = json.loads((out / "identity.json").read_text())
    expected = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    if identity["files"]["report.py"] != expected:
        raise ValueError("Fixture differs from the evaluated version")
    count = 0
    for item in sorted((out / "blind").glob("*.json")):
        record = json.loads(item.read_text())
        if record["case"] != "batch":
            continue
        events = json.loads((out / item.name).read_text())
        if not isinstance(events, list):
            raise ValueError("No tool events; cannot verify execution")
        work = out / item.stem
        source = work / FIXTURE.name
        unchanged = (
            source.is_file()
            and not source.is_symlink()
            and hashlib.sha256(source.read_bytes()).hexdigest() == expected
        )
        plans = [name for name in record["files"] if name.endswith(".md")]
        print(item.stem, observation(events), "unchanged", unchanged, "markdown", plans)
        count += 1
    if count != 2 * len(identity["arms"]):
        raise ValueError(f"Incomplete batch trial set ({count})")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
