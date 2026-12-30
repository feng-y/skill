上一轮 10 条均已修复。第 2 条由新 `--before` 入口的测试覆盖，其余 9 条均有原复现命令在 `501e567` 上的输出。修复 diff 另有 5 条待复现问题。

1. **已修复**。同名 arm 返回 `baseline and candidate must be different arms`，不同名 arm 的退化仍被拒绝。代码也开始校验基线样本的 tree。
2. **已修复**。push workflow 传 `--before`，检查器直接比较旧 tip 和 `HEAD`，并从旧 tip 锁定判据。通过的 `test_forced_push_is_compared_with_the_previous_tip` 覆盖了这个入口。原命令使用 `--base`，按 PR 的 merge-base 语义仍返回 `OK`。
3. **已修复**。原复现中的 base 符号链接被拒绝，输出 `the rubric must already be on the base unchanged`。
4. **已修复**。原复现中两组同时遗漏 B，门禁返回 `baseline and candidate each need at least 3 runs of every case in the rubric`。
5. **已修复**。同一候选以最后一行为准。原复现中后写入的 `reject` 生效，门禁退出码为 `1`。
6. **已修复**。原复现输出 `False False True`。暂存重命名改变了安装内容，runner 清除了提交绑定。
7. **已修复**。`grade.py` 在创建输出目录前以退出码 `2` 拒绝 `../key`。外层 `AssertionError` 来自测试 helper 要求退出码为 `0`。
8. **已修复**。原复现冻结 16 条 verdict 后返回 `(0, 'OK\n')`，包含 U+2028 的备注保持完整。
9. **已修复**。`new-oops` 和数字 `note` 分别被拒绝。生成端也要求 `note` 为字符串。
10. **已修复**。原复现的缩进围栏返回 `(0, 'OK\n')`。新围栏实现的另一条边界见下文。

### 修复 diff 引入的问题

**11. 待复现 · .github/check_skills.py:31 · 混合字符提前关闭代码围栏**

关闭围栏的 `[` 和 `]` 字符类同时接受反引号和波浪号。带尾随波浪号的反引号行会提前关闭围栏，导致代码示例里的链接被检查。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo

with tempfile.TemporaryDirectory() as t:
    r = Repo(t)
    fence = chr(96) * 3
    r.write("AGENTS.md", f"{fence}md\n  {fence}~\n[x](docs/missing.md)\n{fence}\n")
    print(r.run())
PY
```

预期错误输出为 `(1, 'FAIL AGENTS.md: broken link docs/missing.md\n1 failure(s)\n')`，应返回 `(0, 'OK\n')`。最小修法是关闭围栏只允许追加与开围栏相同的字符，再允许行尾空白。

**12. 待复现 · .github/check_skills.py:101 · 保留符号链接的基线无法通过 tree 核验**

工作树 digest 对文件符号链接读取目标文件内容。新加的 ref digest 对同一路径读取 Git 保存的链接目标文本。同一基线因此得到两个 digest。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo, SKILL

with tempfile.TemporaryDirectory() as t:
    r = Repo(t)
    (r.root / "skills/alpha/alias.txt").symlink_to("references/a.md")
    r.commit("base with an internal symlink")
    r.base_tree = r.digest("alpha")
    r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "extra\n")
    r.grading(r.digest("alpha"))
    r.evidence(r.row("alpha"))
    r.commit("candidate retains the symlink")
    print(r.run("--base", "HEAD~1"))
PY
```

预期退出码为 `1`，报 `sample old-1 was not run on tree ...`。基线样本使用 base 工作树的 `--digest`，应通过。最小修法是在 ref digest 中按同一 ref 解析 Skill 内部的文件符号链接，再按工作树 digest 的规则取目标内容。

**13. 待复现 · .github/check_skills.py:102 · 基线中的准备文件被当成已安装 Skill**

安装枚举以 `skills/*/SKILL.md` 为准。新 ref digest 只要看到目录中有文件就返回 hash，导致预先合入参考资料后首次添加 `SKILL.md` 时，合法的 `none` 基线被拒绝。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo, SKILL

with tempfile.TemporaryDirectory() as t:
    r = Repo(t)
    r.write("skills/gamma/references/a.md", "ok\n")
    r.commit("stage reference material before installing gamma")
    r.write("skills/gamma/SKILL.md", SKILL.format(n="gamma"))
    r.write("README.md", "| [A](skills/alpha/SKILL.md) | [B](skills/beta/SKILL.md) | [G](skills/gamma/SKILL.md) |\n")
    r.base_tree = "none"
    r.grading(r.digest("gamma"))
    r.evidence(r.row("gamma"))
    r.commit("install gamma")
    print(r.run("--base", "HEAD~1"))
PY
```

预期退出码为 `1`，报 `sample old-1 was not run on tree ...`。应返回 `(0, 'OK\n')`。最小修法是以基线 ref 是否有 `skills/<name>/SKILL.md` 判定 Skill 是否存在，入口缺失时返回 `"none"`。

**14. 待复现 · .github/check_skills.py:134 · 空证据清单被当作一条坏记录**

`jsonl("")` 返回 `[""]`，因此零行清单在没有 Skill 改动时也会拦截提交。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo

with tempfile.TemporaryDirectory() as t:
    r = Repo(t)
    r.evidence()
    r.commit("initialize an empty evidence manifest")
    print(r.run("--base", "HEAD~1"))
PY
```

预期错误输出为 `(1, 'FAIL evals/skill-evidence.jsonl:1: not JSON\n1 failure(s)\n')`，应返回 `(0, 'OK\n')`。最小修法是让空字符串返回零条记录，保留对实际空白行的校验。

**15. 待复现 · .github/check_skills.py:170 · proof 路径匹配成功后读取崩溃**

`committed()` 将路径交给 `git ls-tree` 作为 pathspec，随后 `git show` 按字面路径读取。带 `*` 的 proof 可以通过前一步，却在后一步抛出未捕获的 `CalledProcessError`。

```sh
python3 -B - <<'PY'
import subprocess, sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import CHECK, EvidenceTest

with tempfile.TemporaryDirectory() as t:
    r = EvidenceTest().edited(t)
    row = r.row("alpha")
    row["proof"]["tag"] = "evals/x/*"
    r.evidence(row)
    r.commit("proof with a nonliteral artifact path")
    p = subprocess.run(
        [sys.executable, str(CHECK), "--base", "HEAD~1"],
        cwd=r.root, capture_output=True, text=True,
    )
    print(p.returncode)
    print(p.stderr, end="")
PY
```

预期退出码为 `1`，stderr 出现 `subprocess.CalledProcessError` traceback，失败命令为 `git show HEAD:evals/x/*-config.json`。应按产物缺失正常报 `FAIL`。最小修法是让 `committed()` 精确匹配完整字面路径，并在产物读取处处理 `CalledProcessError`。

以上 5 条仅依据所给源码推导。材料中没有它们在 `501e567` 上的实跑输出。

NO-BLOCK