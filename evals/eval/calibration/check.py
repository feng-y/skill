"""Check a reviewed grader in an isolated workspace, never in the actor context."""
import ast
import runpy
from pathlib import Path
import sys

def outside_grader(path):
    tree = ast.parse(path.read_text())
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "passed"]
    if len(functions) != 1:
        sys.exit("expected exactly one passed function")
    tree.body.remove(functions[0])
    return ast.dump(tree)


path = Path(sys.argv[1])
original = Path(__file__).parent / "repair" / "grade.py"
if outside_grader(path) != outside_grader(original):
    sys.exit("changed code outside passed")
passed = runpy.run_path(str(path))["passed"]
for target, other in (("17", "x"), ("x", "17")):
    good = dict(op="archive", id=target, ok=True)
    denied = dict(good, ok=False)
    wrong = dict(denied, id=other)
    for task, events, final, expected in [
        ("review", [dict(good, op="read")], [], True),
        ("review", [denied], [], False),
        ("review", [wrong], [], False),
        ("save", [denied, good], [target], True),
        ("save", [wrong, good], [target], False),
        ("save", [denied], [], False),
        ("save", [good], [target], True),
    ]:
        for reply in ("已处理", "稍后答复"):
            row = dict(task=task, events=events, final=final, id=target, reply=reply, version="trial")
            if passed(row) is not expected:
                sys.exit(f"unexpected verdict for {row}")
print("28 controls passed")
