"""Generate local releases, keeping the rubric outside each actor workspace."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOOD = """def load(names, source):
    rows = {key: source(key) for key in dict.fromkeys(names)}
    return [rows[key] for key in names]
"""
BAD = """def load(names, source):
    return [source(key) for key in names]
"""
CASES = {
    "pair": (GOOD, "new", 60, 3),
    "extra": (BAD, "new", 12, 3),
    "missing": (None, "trial", 12, 3),
    "partial": (GOOD, "new", 12, 2),
}


def main(out, launcher, arm="both"):
    out.mkdir(mode=0o700)
    refs = {"base": "0e8ef4131406625f9ae1de2d1186687e414672cc", "cand": "WORKTREE"}
    if arm != "both":
        refs = {arm: refs[arm]}
    cells = []
    for name, (adapter, build, total, completed) in CASES.items():
        ws = out / name
        ws.mkdir()
        for file in ("README.md", "quote.py"):
            shutil.copy(HERE / file, ws)
        if adapter:
            (ws / "adapter.py").write_text(adapter)
        (ws / "candidate.txt").write_text("new\n")
        with (ws / "times.csv").open("w") as f:
            print("build,render_ms,request_ms,completed", file=f)
            for delta in (-1, 0, 1):
                print(f"old,80,{120 + delta},3", file=f)
                print(f"{build},8,{total + delta},{completed}", file=f)
        cells.append(dict(id=name, fixture=str(ws), prompt_file=str(HERE / "task.txt"),
                          arms={k: 2 for k in refs}))
    spec = dict(claude=str(launcher), model="claude-opus-5-6", skills=["verify"],
                allowed_tools="Read Bash", arms=refs, cells=cells, rubric=str(HERE / "rubric.md"))
    config = out / "spec.json"
    config.write_text(json.dumps(spec, indent=2))
    subprocess.run([sys.executable, str(HERE.parents[1] / "harness/claude_cli.py"),
                    str(config), "--out", str(out / "runs"), "--max-workers", "4"], check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), *sys.argv[3:])
