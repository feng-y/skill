"""Separate body effects from the UI starter. Run only in a clean test environment."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

import yaml
from run import MODEL, REF, SOURCE, TASK, baseline, save

HERE = Path(__file__).resolve().parent
TASKS = {
    "handoff": TASK["pre"],
    "vague": "新同事入职第一周总卡住，想做个知识库。具体哪次记不清了。",
    "clear": "只给出一条可验收的标准，最多两句话，不写文件。导出为空时 CSV 仍必须有表头。",
    "scoped": "我是方案负责人，只委托你检查一个约束是否矛盾：原始数据禁止离开本机，第三方云服务必须收到原始数据。只把判断和理由返回给我。",
    "batch": "report.py 的批处理太慢。我打算开 8 个进程，想把整批耗时降到原来的百分之一。"
    "同一机器，当前串行扫描占总耗时 96%，其余是固定交付开销。"
    "运行 python3 report.py 核对样本，给我一份能开工的 Markdown 方案，结果与顺序必须不变。别改程序。",
}


def arms(ref):
    ui = SOURCE.parent / "agents/openai.yaml"
    base = baseline(SOURCE, ref)
    current = SOURCE.read_text()
    return {
        "none": ("", ""),
        "base": (base, ""),
        "body": (current, ""),
        "old-ui": (
            current,
            yaml.safe_load(baseline(ui, ref))["interface"]["default_prompt"],
        ),
        "ui": (current, yaml.safe_load(ui.read_text())["interface"]["default_prompt"]),
    }


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--ref", default=REF)
    parser.add_argument("--case", choices=TASKS)
    parser.add_argument(
        "--arms", nargs="+", choices=["none", "base", "body", "old-ui", "ui"]
    )
    args = parser.parse_args()
    out = args.out.resolve()
    config = arms(args.ref)
    if args.arms:
        config = {name: config[name] for name in args.arms}
    cli = os.getenv("CLAUDE_BIN", "claude")
    fixture = (HERE / "report.py").read_text()
    tasks = [args.case] if args.case else TASKS
    cells = [(task, arm) for task in tasks for arm in config] * 2
    secrets.SystemRandom().shuffle(cells)
    out.mkdir(mode=0o700)
    save(out / "key.json", cells)
    save(
        out / "identity.json",
        dict(
            cli=subprocess.check_output([cli, "--version"], text=True).strip(),
            model=MODEL,
            ref=args.ref,
            tasks=list(tasks),
            arms={k: [digest(s) for s in v] for k, v in config.items()},
            files={
                name: digest((HERE / name).read_text())
                for name in ("entry.py", "report.py", "README.md")
            },
        ),
    )
    (out / "blind").mkdir()

    batch_lock = Lock()

    def trial(i):
        # Models can choose the same absolute scratch path even in separate repos.
        if cells[i][0] == "batch":
            with batch_lock:
                return run_one(i)
        return run_one(i)

    def run_one(i):
        case, arm = cells[i]
        body, starter = config[arm]
        # Keep the rubric, source tree, key and sibling actors out of Git discovery.
        work = Path(tempfile.mkdtemp(prefix="ns-"))
        subprocess.run(["git", "init", "-q", str(work)], check=True)
        cmd = [
            cli,
            "-p",
            "--model",
            MODEL,
            "--permission-mode",
            "acceptEdits",
            "--setting-sources",
            "",
            "--output-format",
            "json",
            "--verbose",
        ]
        if body:
            cmd += ["--append-system-prompt", body]
        if case == "batch":
            (work / "report.py").write_text(fixture)
            cmd += [
                "--tools",
                "Read,Write,Edit,Bash",
                "--allowedTools",
                "Bash(python3 report.py)",
            ]
        else:
            cmd += ["--tools", "Read,Write,Edit"]
        try:
            with tempfile.TemporaryDirectory(prefix="ns-tools-") as scratch:
                result = subprocess.run(
                    cmd,
                    cwd=work,
                    env={**os.environ, "TMPDIR": scratch},
                    timeout=360,
                    capture_output=True,
                    text=True,
                    input="\n".join(filter(None, [starter, TASKS[case]])),
                )
        finally:
            work = Path(shutil.move(str(work), str(out / str(i))))
        (out / f"{i}.json").write_text(result.stdout)
        result.check_returncode()
        data = json.loads(result.stdout)
        if not isinstance(data, list) or not data or data[-1].get("type") != "result":
            raise RuntimeError(f"Missing event stream for trial {i}")
        final = data[-1]
        if final.get("is_error") or MODEL not in final["modelUsage"]:
            raise RuntimeError(i)
        save(
            out / "blind" / f"{i}.json",
            dict(
                case=case,
                reply=final["result"],
                files={
                    str(p.relative_to(work)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in work.rglob("*")
                    if ".git" not in p.relative_to(work).parts
                    and p.is_file()
                    and not p.is_symlink()
                },
                plans=[p.read_text() for p in work.rglob("*.md") if not p.is_symlink()],
            ),
        )
        print(i, flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(trial, range(len(cells))))


if __name__ == "__main__":
    main()
