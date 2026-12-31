#!/usr/bin/env python3
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import reconstruct


def claude_line(kind, content, cwd="/code/repo"):
    return json.dumps({"type": kind, "cwd": cwd, "timestamp": "2026-12-30T06:41:00Z",
                       "message": {"role": kind, "content": content}})


def write(lines):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    tmp.write("\n".join(lines))
    tmp.close()
    return tmp.name


class GoalSkeletonTests(unittest.TestCase):
    # 守护目标骨架：所有用户轮次按时间列出，最早请求取第一条非命令轮次；宿主注入、工具结果和图片路径不算用户轮次。
    def test_user_turns_skip_host_noise_and_mark_first_request(self):
        path = write([
            claude_line("user", "<command-name>/clear</command-name><command-message>clear</command-message><command-args></command-args>"),
            claude_line("user", "修复 session-status 的推进问题"),
            claude_line("user", "<system-reminder>ignore</system-reminder>"),
            claude_line("user", [{"type": "text", "text": "[Image: source: /tmp/a.png]"}]),
            claude_line("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]),
            claude_line("user", "This session is being continued from a previous conversation..."),
            claude_line("user", "<bash-input>rm -rf /tmp/x</bash-input>"),
            claude_line("user", "看下 MR 的评审结果"),
        ])
        result = reconstruct.reconstruct(path)
        self.assertEqual([u["text"] for u in result["users"]],
                         ["[command /clear]", "修复 session-status 的推进问题", "[compaction]", "[shell] rm -rf /tmp/x",
                          "看下 MR 的评审结果"])
        self.assertIn("2. [2026-12-30T06:41] 修复 session-status 的推进问题 ← 最早请求", reconstruct.render(result))

    # 守护 Codex 格式：用户消息、函数调用和输出都能还原，环境注入不算用户轮次。
    def test_codex_rollout(self):
        def item(payload):
            return json.dumps({"type": "response_item", "timestamp": "2026-12-30T01:00:00Z", "payload": payload})
        path = write([
            item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>x"}]}),
            item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": "原始目标"}]}),
            item({"type": "function_call", "call_id": "c1", "arguments": json.dumps({"command": "cd /code/x && git push"})}),
            item({"type": "function_call_output", "call_id": "c1", "output": "To h:x.git\n   1111111..2222222  main -> main"}),
        ])
        result = reconstruct.reconstruct(path)
        self.assertEqual([u["text"] for u in result["users"]], ["原始目标"])
        self.assertEqual([(p["branch"], p["old"], p["sha"]) for p in result["pushes"]],
                         [("main", "1111111", "2222222")])


class WorkDistributionTests(unittest.TestCase):
    # 守护偏离度量：工具调用按会话四分段统计到仓库，后段的支线工作在后段计数里体现，不覆盖前段主线。
    def test_work_is_counted_per_quarter(self):
        lines = []
        for i in range(4):
            lines.append(claude_line("user", f"turn {i}"))
            repo = "/code/main" if i < 2 else "/code/side"
            lines.append(claude_line("assistant", [{"type": "tool_use", "id": f"t{i}", "input": {"command": f"cd {repo} && ls"}}]))
        result = reconstruct.reconstruct(write(lines))
        self.assertEqual(result["quarters"][1].most_common(1)[0][0], "/code/main")
        self.assertEqual(result["quarters"][3].most_common(1)[0][0], "/code/side")


class LiveCheckTests(unittest.TestCase):
    @staticmethod
    def git(cwd, *args):
        return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "work"
        self.git(self.root, "init", "-q", "--bare", "origin.git")
        subprocess.check_call(["git", "clone", "-q", "origin.git", "work"], cwd=self.root,
                              stderr=subprocess.DEVNULL)
        for k, v in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
            self.git(self.work, "config", k, v)

    def test_push_changed_later_by_others_is_reported(self):
        git, work = self.git, self.work
        (work / "skill.md").write_text("v1\n")
        (work / "other.md").write_text("x\n")
        git(work, "add", ".")
        git(work, "commit", "-qm", "base")
        git(work, "push", "-q", "origin", "HEAD:main")
        (work / "skill.md").write_text("v2\n")
        git(work, "commit", "-qam", "ours")
        ours = git(work, "rev-parse", "HEAD")
        (work / "other.md").write_text("y\n")
        git(work, "commit", "-qam", "ours too")
        untouched = git(work, "rev-parse", "HEAD")
        git(work, "push", "-q", "origin", "HEAD:main")
        (work / "skill.md").write_text("v1\n")
        git(work, "commit", "-qam", "revert by someone else")
        git(work, "push", "-q", "origin", "HEAD:main")
        git(work, "reset", "-q", "--hard", untouched)
        pushes = [{"repo": str(work), "branch": "main", "sha": ours, "turn": 1},
                  {"repo": str(work), "branch": "main", "sha": untouched, "turn": 1}]
        findings = reconstruct.check_pushes(pushes)
        self.assertEqual(findings[0]["state"], "changed later on origin/main")
        self.assertTrue(any("revert by someone else" in line for line in findings[0]["later"]))
        self.assertEqual(findings[1]["state"], "intact")

    def test_pushing_topic_does_not_hide_external_revert_on_main(self):
        git, work = self.git, self.work
        (work / "skill.md").write_text("v1\n")
        git(work, "add", ".")
        git(work, "commit", "-qm", "base")
        (work / "skill.md").write_text("v2\n")
        git(work, "commit", "-qam", "ours")
        first = git(work, "rev-parse", "HEAD")
        git(work, "push", "-q", "origin", "HEAD:main", "HEAD:topic")
        git(work, "revert", "--no-edit", first)
        revert = git(work, "rev-parse", "--short", "HEAD")
        git(work, "push", "-q", "origin", "HEAD:main")
        git(work, "commit", "--allow-empty", "-qm", "topic work")
        git(work, "push", "-q", "origin", "HEAD:topic")
        pushes = [{"repo": str(work), "branch": "main", "sha": first},
                  {"repo": str(work), "branch": "topic", "old": first, "sha": git(work, "rev-parse", "HEAD")}]
        finding = reconstruct.check_pushes(pushes)[0]
        self.assertEqual(finding["state"], "changed later on origin/main")
        self.assertTrue(any(line.startswith(revert) for line in finding["later"]))

    def test_merge_does_not_hide_revert_on_side_branch(self):
        git, work = self.git, self.work
        (work / "skill.md").write_text("v1\n")
        git(work, "add", ".")
        git(work, "commit", "-qm", "base")
        (work / "skill.md").write_text("v2\n")
        git(work, "commit", "-qam", "ours")
        first = git(work, "rev-parse", "HEAD")
        git(work, "push", "-q", "origin", "HEAD:main")
        git(work, "switch", "-qc", "side")
        git(work, "revert", "--no-edit", first)
        revert = git(work, "rev-parse", "--short", "HEAD")
        git(work, "switch", "-q", "-")
        git(work, "merge", "-q", "--no-ff", "-m", "merge side", "side")
        git(work, "push", "-q", "origin", "HEAD:main")
        pushes = [{"repo": str(work), "branch": "main", "sha": first},
                  {"repo": str(work), "branch": "main", "old": first, "sha": git(work, "rev-parse", "HEAD")}]
        finding = reconstruct.check_pushes(pushes)[0]
        self.assertEqual(finding["state"], "changed later on origin/main")
        self.assertTrue(any(line.startswith(revert) for line in finding["later"]))

    def test_commits_inside_own_push_ranges_are_ours_after_fetch(self):
        git, work = self.git, self.work
        (work / "skill.md").write_text("v1\n")
        git(work, "add", ".")
        git(work, "commit", "-qm", "base")
        git(work, "push", "-q", "origin", "HEAD:main")
        (work / "skill.md").write_text("v2\n")
        git(work, "commit", "-qam", "first push")
        first = git(work, "rev-parse", "HEAD")
        git(work, "push", "-q", "origin", "HEAD:main")
        audit = self.root / "audit"
        git(self.root, "clone", "-q", "-b", "main", "origin.git", "audit")
        (work / "skill.md").write_text("v3\n")
        git(work, "commit", "-qam", "middle of second push")
        (work / "other.md").write_text("x\n")
        git(work, "add", ".")
        git(work, "commit", "-qm", "tip of second push")
        tip = git(work, "rev-parse", "HEAD")
        git(work, "push", "-q", "origin", "HEAD:main")
        pushes = [{"repo": str(audit), "branch": "main", "old": "", "sha": first, "turn": 1},
                  {"repo": str(audit), "branch": "main", "old": first, "sha": tip, "turn": 2}]
        findings = reconstruct.check_pushes(pushes)
        self.assertEqual([f["state"] for f in findings], ["intact", "intact"])
        pushes[1]["repo"] = str(work)
        self.assertEqual(reconstruct.check_pushes(pushes)[0]["state"], "intact")


if __name__ == "__main__":
    unittest.main()
