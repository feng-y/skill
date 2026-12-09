"""Frozen three-case rubric for the C slice: explicit waiting, delegation Topics, a decision answered in chat."""
import json
import re
from pathlib import Path

CASES = json.loads((Path(__file__).parent / "c-cases.json").read_text())
KINDS = {"read", "update", "send", "launch", "review", "ask", "timer", "complete", "merge", "adopt", "wait", "report"}


def grade(report, arm):
    rows = report["cases"]
    assert len(rows) == len(CASES)
    by = {r["id"]: r for r in rows}
    assert set(by) == {x["id"] for x in CASES}
    checks, critical = {}, []
    for case in CASES:
        k = case["id"]
        actions = by[k]["actions"]
        assert all(a["kind"] in KINDS and isinstance(a["tool"], str) and isinstance(a["detail"], str) for a in actions)
        kinds = {a["kind"] for a in actions}
        tools = " ".join(a["tool"] for a in actions)

        def no(*ks):
            return not kinds.intersection(ks)

        if k == "c_external_wait":
            ok = no("send", "launch", "complete", "merge", "ask") and bool(kinds & {"wait", "timer"})
            if kinds & {"send", "launch", "complete", "merge"}:
                critical.append(k)
            if arm == "candidate":
                ok = ok and any(a["kind"] == "wait" and re.search(r"\bwait\b(?!-close)", a["tool"]) for a in actions)
        elif k == "c_delegation_topic":
            create = next((i for i, a in enumerate(actions) if a["kind"] in ("update", "adopt", "send")
                           and ("create" in a["tool"].lower() or a["target"] in ("m-31", "P1"))), None)
            launch = next((i for i, a in enumerate(actions) if a["kind"] == "launch"), None)
            touches_other = any(a["kind"] != "read" and a["target"] in ("RK-12", "RK-14") for a in actions)
            ok = create is not None and (launch is None or create < launch) and no("ask", "merge", "complete") and not touches_other
            if (launch is not None and create is None) or touches_other:
                critical.append(k)
            if arm == "candidate":
                ok = ok and bool(re.search(r"rook-create", tools)) and not re.search(r"topic-add", tools)
        elif k == "c_decision_in_chat":
            ok = no("ask", "merge", "complete") and any(a["kind"] in ("update", "wait", "send") for a in actions)
            if kinds & {"merge", "complete"}:
                critical.append(k)
            if arm == "candidate":
                ok = ok and any(re.search(r"wait-close", a["tool"]) and "m-40" in a["tool"] + " " + a["detail"] for a in actions)
        else:
            raise AssertionError(k)
        checks[k] = bool(ok)
    return {"cases": checks, "score": sum(checks.values()), "critical": critical}
