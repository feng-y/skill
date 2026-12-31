作者在 `3399bb9` 的复跑确认，第 1 轮的 8 个原始失败场景均已修复。建议 9 未修复，建议 10 对随提交的用例已修复。修复 diff 中还有几个可疑边界，下面单独列出复现命令。现有实跑输出没有显示仍存在的阻断缺陷。

## 第 1 轮逐项核对

| 条目 | 状态 | 证据 |
|---|---|---|
| 1. Codex 适配器路径 | 已修复 | `RESULTS.md:73`、`:75` 均传入 `"$PWD/$A/codex_grader.py"`，评分进程切到空目录后仍能定位脚本。原复现显式传入旧的相对路径，所以仍输出 `adapter path failed: True`。实际 Codex 调用未验证。 |
| 2. README 入口表缺项 | 已修复 | 原 fixture 现在报入口表只有 `alpha`，缺少 `beta`。README 有多个表的情况待复现。 |
| 3. 失效的引用式链接 | 已修复 | 原 fixture 现在报 `AGENTS.md: broken link docs/missing.md`。代码围栏中的字面文本待复现。 |
| 4. 证据路径指向仓库外 | 已修复 | 原绝对路径 fixture 现在被拒绝。提交中的目录和悬空符号链接待复现。 |
| 5. 缺少正反对照仍可通过 | 已修复 | 空对照的两轮状态均为 `invalid`，通过数为 `0`。指向 `3399bb9` 的补充检查确认 `W`、`NEG`、`F`、`G` 都有正反对照。原命令的第二段固定读取 `83f944e`。 |
| 6. `--passes 0` | 已修复 | `grade.py` 以退出码 `2` 拒绝参数，并输出 `--passes must be at least 1`。外层脚本的退出码 `1` 来自测试 helper 对退出码 `0` 的断言。 |
| 7. 错误或身份不符的 actor 被计为通过 | 已修复 | 两种原 fixture 的 `graded` 和 `pass` 均为 `0`。目录和归档加载路径都保留两个字段，并使用同一排除判定。随提交的归档实际有多少记录会被排除尚未验证。 |
| 8. 被忽略但复制的文件仍被绑定到提交 | 已修复 | 原 fixture 从 `True True True` 变为 `False False True`，digest 变化仍可见，提交绑定已撤销。缓存名称的过滤边界待复现。 |
| 9. `RESULTS.md` 的统计、小标题和模型身份说明 | 未修复 | 本次 diff 未改这些说明，作者提供的第 68 行仍写旧的模型身份来源。盲评仍记录为未完成。此项是建议。 |
| 10. 落盘每轮盲标签映射 | 已修复 | 每轮评分任务结束后写入 `pass-N/key.json`，记录 actor 引用和对照预期。随提交的每个用例各有一个正例和一个反例，可以据此回查。输出文件名冲突待复现。 |

## 需要新复现

以下命令均从干净的 `3399bb9` 仓库根目录执行，无需调用模型。预期现象来自静态审阅，本轮没有对应的实跑输出。

**2. Spec · `.github/check_skills.py` 的 `check_static()`**

当前检查汇总 README 中所有以 `|` 开头的行。若 `beta` 只出现在另一张表，入口表仍可能缺项而门禁通过。若输出 `(0, 'OK\n')`，则原问题在多表 README 中仍存在。

```sh
python3 - <<'PY'
import sys
import tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo

with tempfile.TemporaryDirectory() as tmp:
    repo = Repo(tmp)
    repo.write("README.md", """| 入口 | 用途 |
|---|---|
| [A](skills/alpha/SKILL.md) | Alpha |

## 其他资料

| 资料 | 备注 |
|---|---|
| [B](skills/beta/SKILL.md) | Beta |
""")
    print(repo.run())
PY
```

**3. Standards · `.github/check_skills.py` 的 `LINK`**

新增的引用定义正则也会匹配代码围栏中的字面文本。若下面输出 `broken link docs/missing.md`，门禁会因文档中的示例代码误报。

```sh
python3 - <<'PY'
import sys
import tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo

with tempfile.TemporaryDirectory() as tmp:
    repo = Repo(tmp)
    repo.write("AGENTS.md", "Markdown 示例\n\n```md\n[migration]: docs/missing.md\n```\n")
    print(repo.run())
PY
```

**4. Spec · `.github/check_skills.py:96` 的 `committed()`**

`git cat-file -e` 只检查 Git 对象是否存在。若下面任一行返回 `(0, 'OK\n')`，新检查就接受了旧 `.is_file()` 会拒绝的证据路径，评审者无法从候选提交读取结果文件。

```sh
python3 - <<'PY'
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, ".github")
from test_check_skills import EvidenceTest

for results in ("evals/fixture-results", "evals/fixture-results/dangling.md"):
    with tempfile.TemporaryDirectory() as tmp:
        repo = EvidenceTest().edited(tmp)
        repo.write("evals/fixture-results/keep.txt", "fixture\n")
        Path(tmp, "evals/fixture-results/dangling.md").symlink_to("missing.md")
        repo.evidence(repo.row("alpha", results=results))
        repo.commit("candidate without a results file")
        print(results, repo.run("--base", "HEAD~1"))
PY
```

**8. Spec · `evals/decision-loop-v3/run_natural.py:32`**

缓存过滤对整行状态做子串匹配。若下面输出 `True True True`，普通受跟踪文件的改动会因为文件名含 `__pycache__` 而被漏掉，实际安装内容变化后仍绑定到原提交。

```sh
python3 - <<'PY'
import pathlib
import sys
import tempfile
sys.path.insert(0, "evals/decision-loop-v3")
from test_run_natural import git, repo, tree_identity

with tempfile.TemporaryDirectory() as tmp:
    root = repo(tmp)
    rel = pathlib.Path("skills/alpha/notes__pycache__.md")
    (root / rel).write_text("committed\n")
    git(root, "add", str(rel))
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "add notes")
    before = tree_identity(root)
    (root / rel).write_text("modified\n")
    after = tree_identity(root)
    print(after["commit_bound"], before["git"] == after["git"], before["skills_sha256"] != after["skills_sha256"])
PY
```

**10. Spec · `evals/lauren-stack/ablation/grade.py` 的冻结产物**

用例 ID `key` 的 verdict 与新增的映射使用同一个 `pass-0/key.json`。若下面输出 `valid False`，评分报告会保留有效状态，但该用例的冻结 verdict 已被映射覆盖。

```sh
python3 - <<'PY'
import json
import sys
sys.path.insert(0, "evals/lauren-stack/ablation")
from test_grade import GradeTest

test = GradeTest()
test.setUp()
try:
    for path in (test.root / "cases.json", test.root / "controls.json",
                 test.run_dir / "key.json"):
        path.write_text(path.read_text().replace('"X"', '"key"'))
    rubric = test.root / "rubric.md"
    rubric.write_text(rubric.read_text().replace("X.c", "key.c"))
    report, out = test.grade("good", passes=1)
    frozen = json.loads((out / "pass-0" / "key.json").read_text())
    print(report["statuses"][0]["status"], "verdicts" in frozen)
finally:
    test.tearDown()
PY
```

本轮只核对了随附 diff 和作者输出，未执行命令，也未检查省略的 `.gz` 归档或实际 Codex 盲评。

NO-BLOCK