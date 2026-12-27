"""Isolate the suggested starter text from the Skill body and discovery."""

import json
import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run import MODEL, SOURCE, save

REF = "f1924369b1831218fc6b371ee9dae5da9b835e9f"
NEW = "使用 $northstar。我还没完全想清楚，先用一个具体场景帮我判断问题在哪，给个现在就能试的办法。已有草稿时，看看哪些工作能省掉、哪些承诺必须保留。"
TASKS = [
    "新同事入职第一周总卡住，想做个知识库。",
    "客户老说对账麻烦，我想做个一键对账。",
]


def main(out):
    out.mkdir(mode=0o700)
    repo = SOURCE.parents[2]

    def read(path):
        return subprocess.check_output(
            ["git", "show", f"{REF}:{path}"], cwd=repo, text=True
        )

    body = read("skills/northstar/SKILL.md")
    old = json.loads(
        read("skills/northstar/agents/openai.yaml").split("default_prompt: ", 1)[1]
    )
    cells = [(task, arm) for task in TASKS for arm in ("old", "new")] * 2
    secrets.SystemRandom().shuffle(cells)
    save(out / "key.json", cells)
    (out / "blind").mkdir()

    def trial(i):
        task, arm = cells[i]
        work = out / str(i)
        work.mkdir()
        result = subprocess.run(
            [
                os.getenv("CLAUDE_BIN", "claude"),
                "-p",
                "--model",
                MODEL,
                "--tools",
                "Read,Write,Edit",
                "--permission-mode",
                "acceptEdits",
                "--setting-sources",
                "",
                "--output-format",
                "json",
                "--append-system-prompt",
                body,
            ],
            cwd=work,
            timeout=360,
            capture_output=True,
            text=True,
            input=(NEW if arm == "new" else old) + "\n" + task,
        )
        (out / f"{i}.json").write_text(result.stdout)
        result.check_returncode()
        data = json.loads(result.stdout)
        final = data[-1] if isinstance(data, list) else data
        if final.get("is_error") or MODEL not in final["modelUsage"]:
            raise RuntimeError(i)
        (out / "blind" / str(i)).write_text(final["result"])

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(trial, range(len(cells))))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
