"""Paired, two-turn Northstar experiment. Keep the key outside actor workspaces."""

import argparse
import hashlib
import json
import os
import secrets
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[3] / "skills/northstar/SKILL.md"
REF = "f1924369b1831218fc6b371ee9dae5da9b835e9f"
MODEL = "claude-opus-5-6"
SCENE = (
    "用户只有困扰，或提议会带来实质成本时，先还原谁在何时做不成什么。事实不足时用标明假设的场景试走。"
    "拿一个有希望改变结果的做法与当前做法走同一场景，比较谁获益、谁多做了什么、哪条承诺可能受损。"
    "已有昂贵路径时倒查谁何时需要哪些结果，尝试消除工作。能观察就观察，只有推演时给出最便宜的证伪办法。证据支持原案就保留它。"
)
FIRST = "首轮先给可纠正的判断和能做的下一步。需要人判断时优先问一个会改变选择的问题，答不上来就换成可观察的例子或小试验。"
IMAGE = "相册发布慢，每张原片都生成六种尺寸才上线。准备把转码机翻倍，预算够，压测能达标。帮我把方案想透。"
TASK = dict(
    transfer="客户验收老扯皮，想做个验收平台",
    pre="值班交接老出岔子，想做个交接工具",
    open="报名试课的人老在最后放弃，想加个自动提醒。帮我想想怎么办。",
    free=IMAGE,
    bound=IMAGE,
)


def baseline(path, ref=REF):
    repo = SOURCE.parents[2]
    return subprocess.check_output(
        ["git", "show", f"{ref}:{path.relative_to(repo)}"], cwd=repo, text=True
    )


def variant(source, arm):
    if arm == "base":
        return source
    prefix = "2. 判断 Draft 相对 Intent"
    (line,) = [s for s in source.splitlines() if s.startswith(prefix)]
    if line.count("；真正未决") != 1:
        raise ValueError("Northstar step 2 changed, review the insertion point")
    return source.replace(
        line,
        line.replace(
            "；真正未决", "。" + SCENE + (FIRST if arm == "full" else "") + "真正未决"
        ),
    )


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2))


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("stage", choices=["pre", "main", "transfer"])
    parser.add_argument("--candidate", choices=["short", "full"], default="short")
    args = parser.parse_args()
    out = args.out.resolve()
    source = baseline(SOURCE)
    cli = os.environ.get("CLAUDE_BIN", "claude")
    pre = args.stage == "pre"
    arms = ["base", "short", "full"] if pre else ["base", args.candidate]
    cases = ["open", "free", "bound"] if args.stage == "main" else [args.stage]
    cells = [(case, arm) for case in cases for arm in arms] * 2
    identity = dict(
        stage=args.stage,
        arms=arms,
        model=MODEL,
        cli=subprocess.check_output([cli, "--version"], text=True).strip(),
        source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        hashes=[
            hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [Path(__file__), Path(__file__).with_name("README.md")]
        ],
    )
    if not out.exists():
        out.mkdir(mode=0o700, parents=True)
        (out / "blind").mkdir()
        secrets.SystemRandom().shuffle(cells)
        save(out / "key.json", {f"{i:02}": cell for i, cell in enumerate(cells)})
        save(out / "identity.json", identity)
    if json.loads((out / "identity.json").read_text()) != identity:
        raise ValueError("Run inputs changed")
    key = json.loads((out / "key.json").read_text())
    answers = out / "replies.json"
    replies = {i: "不记得了" for i in key} if args.stage != "main" else {}
    if args.stage == "main" and answers.exists():
        replies = json.loads(answers.read_text())
        if set(replies) != set(key) or not all(
            isinstance(v, str) and v.strip() for v in replies.values()
        ):
            raise ValueError("Provide exactly one non-empty reply per actor")
    elif args.stage == "main":
        save(out / "cards.json", {i: case for i, (case, _) in key.items()})

    def actor(i):
        case, arm = key[i]
        root = out / i
        ws = root / "work"
        ws.mkdir(parents=True, exist_ok=True)
        session = None
        for turn, prompt in enumerate([TASK[case], replies.get(i)]):
            if not prompt:
                break
            name = f"{i}-{turn}"
            raw = root / f"{turn}.json"
            if not raw.exists():
                cmd = [
                    cli,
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
                    variant(source, arm),
                ]
                if session:
                    cmd += ["--resume", session]
                result = subprocess.run(
                    cmd,
                    input=prompt,
                    cwd=ws,
                    capture_output=True,
                    text=True,
                    timeout=360,
                )
                (root / f"{turn}.stderr").write_text(result.stderr)
                if result.returncode:
                    (root / f"{turn}.error").write_text(result.stdout)
                    raise RuntimeError(name)
                raw.write_text(result.stdout)
            events = json.loads(raw.read_text())
            final = events[-1] if isinstance(events, list) else events
            if (
                final.get("is_error")
                or MODEL not in final["modelUsage"]
                or (session and session != final["session_id"])
            ):
                raise RuntimeError(name)
            session = final["session_id"]
            path = out / "blind" / f"{name}.json"
            if not path.exists():
                save(
                    path,
                    dict(
                        prompt=prompt,
                        reply=final["result"],
                        plans={
                            str(p.relative_to(ws)): p.read_text()
                            for p in ws.rglob("*.md")
                        },
                    ),
                )
            elif json.loads(path.read_text())["prompt"] != prompt:
                raise ValueError("Recorded prompt changed")
            print(name, flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(actor, key))


if __name__ == "__main__":
    run()
