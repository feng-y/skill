**合入结论：暂缓，待作者复现 8 项。** 本轮只有静态审阅证据，尚无已复现的阻断项。Standards 轴最严重的是 Codex 盲评复跑命令从临时目录启动仓库相对路径，按文档执行会在触及模型前失败。Spec 轴最严重的是评分器在缺少正反对照时仍能产出有效通过。

范围为 `feng-y/skill` 的 `skill/lauren-stack-20261230`，评审提交 `83f944e`，固定点 `1f074ec`。依据是随附的 `code-review` Skill、分支目标和 diff。`5c8d2d9`、`c7bbe8a`、`18d0809` 的内容只用于核对与本分支的交互。以下命令请作者在 **干净的 `83f944e` 检出**中从仓库根目录原样执行并返回输出。命令使用临时 fixture，无需调用模型。各项输出均为静态推导，作者在含未提交 `controls.json` 修正的工作区所得结果不作为该 SHA 的复现证据。

## Standards

**1. 待复现 · `evals/lauren-stack/ablation/RESULTS.md:72`、`evals/lauren-stack/ablation/grade.py:80`**

文档将 `evals/lauren-stack/ablation/codex_grader.py` 作为相对路径传给 Python。`grade.py` 在新建的空目录中启动 Python，这个路径便无法解析。两条 Codex 盲评复跑命令都受影响。

```sh
python3 - <<'PY'
import sys
sys.path.insert(0, "evals/lauren-stack/ablation")
from grade import call_grader
try:
    call_grader("offline check", [sys.executable, "evals/lauren-stack/ablation/codex_grader.py"], "codex/gpt-6.2-sol")
except ValueError as error:
    print("adapter path failed:", "grader exit 2" in str(error) and "can't open file" in str(error))
PY
```

预期当前输出 `adapter path failed: True`，Codex 适配器未启动。最小修法是在文档中将 `A` 设为绝对路径，例如 `A="$PWD/evals/lauren-stack/ablation"`，保留评分工作目录的隔离。

## Spec

**2. 待复现 · `.github/check_skills.py:61`**

入口检查在整个 README 中收集 Skill 链接。把某个入口从表里删除，只在表外保留同一链接，就能通过检查。PR 门禁因此看不到用户实际使用的入口表缺项。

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

另见 [B](skills/beta/SKILL.md)。
""")
    print(repo.run())
PY
```

预期当前输出 `(0, 'OK\n')`。正确结果应指出表中缺少 `beta`。最小修法是只从入口表的行提取链接，再与已安装 Skill 名单比较。

**3. 待复现 · `.github/check_skills.py:28`、`.github/check_skills.py:67`**

链接门禁只匹配行内链接。GitHub 会渲染引用式 Markdown 链接，失效的引用目标可以通过 PR 检查。

```sh
python3 - <<'PY'
import sys
import tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo
with tempfile.TemporaryDirectory() as tmp:
    repo = Repo(tmp)
    repo.write("AGENTS.md", "See [migration guide][migration].\n\n[migration]: docs/missing.md\n")
    print(repo.run())
PY
```

预期当前输出 `(0, 'OK\n')`。正确结果应报 `AGENTS.md` 的 `docs/missing.md` 链接失效。最小修法是将引用式链接解析出的目标送入现有路径和锚点检查。

**4. 待复现 · `.github/check_skills.py:109`**

结果文件检查接受绝对路径。清单指向 CI 主机上已有的文件时，即使候选提交没有附带结果文件，门禁也会接受该行。评审者无法从候选提交中复核这份证据。

```sh
python3 - <<'PY'
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, ".github")
from test_check_skills import EvidenceTest
with tempfile.TemporaryDirectory() as tmp:
    repo = EvidenceTest().edited(tmp)
    repo.evidence(repo.row("alpha", results=str(Path(sys.executable).resolve())))
    repo.commit("candidate with external results path")
    print(repo.run("--base", "HEAD~1"))
PY
```

预期当前输出 `(0, 'OK\n')`。正确结果应拒绝仓库外的证据路径。最小修法是要求 `results` 为仓库相对路径，解析后仍在仓库内，并确认该文件存在于被校验的提交。

**5. 待复现 · `evals/lauren-stack/ablation/grade.py:170`、`evals/lauren-stack/ablation/grade.py:140`**

每个用例可以在没有任何对照的情况下进入盲评。没有对照时，错判列表自然为空，评分随即被标为 `valid`。随提交的材料中，`W`、`NEG`、`F`、`G` 都没有正反对照。下面同时验证运行时行为和提交中的缺项。

```sh
python3 - <<'PY'
import json
import sys
from pathlib import Path
sys.path.insert(0, "evals/lauren-stack/ablation")
from test_grade import GradeTest
test = GradeTest()
test.setUp()
try:
    (test.root / "controls.json").write_text("[]")
    report, _ = test.grade("good")
    print([s["status"] for s in report["statuses"]], report["cells"]["X/full"]["pass"])
finally:
    test.tearDown()
PY
git show 83f944e:evals/lauren-stack/ablation/controls.json |
  python3 -c 'import json, sys; rows = json.load(sys.stdin); print({c: sorted(r["expect"] for r in rows if r["case"] == c) for c in ("W", "NEG", "F", "G")})'
```

预期当前输出 `['valid', 'valid'] 1` 和 `{'W': [], 'NEG': [], 'F': [], 'G': []}`。第一行应报告对照缺失，且通过数为 `0`。最小修法是在调用评分员前验证每个请求评分的用例都有正反对照，并补齐材料。材料测试应从用例文件推导检查范围。

**6. 待复现 · `evals/lauren-stack/ablation/grade.py:192`**

`--passes 0` 时没有评分调用。每个 actor 的空 verdict 列表却满足 `len(got) == args.passes`，而 `all([])` 为真。超时 actor 也被计为已评分且通过。

```sh
python3 - <<'PY'
import sys
sys.path.insert(0, "evals/lauren-stack/ablation")
from test_grade import GradeTest
test = GradeTest()
test.setUp()
try:
    report, _ = test.grade("good", passes=0)
    print(report["statuses"])
    print(report["cells"]["X/removed"])
finally:
    test.tearDown()
PY
```

预期当前输出 `[]` 和 `{'n': 2, 'graded': 2, 'pass': 2, 'false_success': 0}`。正确结果应在生成报告前拒绝 `--passes 0` 并以非零状态退出。最小修法是在参数解析后要求 `passes >= 1`。

**7. 待复现 · `evals/lauren-stack/ablation/grade.py:53`、`evals/lauren-stack/ablation/grade.py:62`、`evals/lauren-stack/ablation/grade.py:169`**

runner 记录了 actor 错误和 `arm_matches_identity`，评分器读取结果时丢弃这两个字段。只要返回码为 `0` 且有答案，评分器就能把明确报错或明确使用了错误候选的结果记入保留、删减规则所依赖的通过数。

```sh
python3 - <<'PY'
import json
import sys
sys.path.insert(0, "evals/lauren-stack/ablation")
from test_grade import GradeTest
for field, value in (("error", True), ("arm_matches_identity", False)):
    test = GradeTest()
    test.setUp()
    try:
        path = test.run_dir / "00" / "summary.json"
        record = json.loads(path.read_text())
        record.update(error=False, arm_matches_identity=True)
        record[field] = value
        path.write_text(json.dumps(record))
        report, _ = test.grade("good")
        print(field, report["cells"]["X/full"]["graded"], report["cells"]["X/full"]["pass"])
    finally:
        test.tearDown()
PY
```

预期当前输出 `error 1 1` 和 `arm_matches_identity 1 1`。两条记录都应显示已评分和通过数为 `0`，并保留排除原因。最小修法是让目录和归档加载路径都保留这些字段，应用同一套 actor 有效性判定。旧归档缺字段时，须有独立证据补足身份才能用于候选结论。

**8. 待复现 · `evals/decision-loop-v3/run_natural.py:30`、`evals/decision-loop-v3/run_natural.py:107`**

身份判断用普通 `git status`，它隐藏被 Git 忽略的文件。runner 的复制和 digest 仍会纳入这些文件，因此可以把提交中不存在的实际安装内容标为 `commit_bound: true`，并对同一份额外内容报 `arm_matches_identity: true`。

```sh
python3 - <<'PY'
import pathlib
import sys
import tempfile
sys.path.insert(0, "evals/decision-loop-v3")
from test_run_natural import git, repo, tree_identity
with tempfile.TemporaryDirectory() as tmp:
    root = repo(tmp)
    (root / ".gitignore").write_text("skills/alpha/local.md\n")
    git(root, "add", ".gitignore")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "ignore local file")
    before = tree_identity(root)
    (root / pathlib.Path("skills/alpha/local.md")).write_text("not in HEAD\n")
    after = tree_identity(root)
    print(after["commit_bound"], before["git"] == after["git"], before["skills_sha256"] != after["skills_sha256"])
PY
```

预期当前输出 `True True True`。既然实际安装内容已变化，这个树的 `commit_bound` 应为 `False`。最小修法是让身份检查覆盖实际复制的被忽略文件，并与复制使用同一套排除规则。

## 建议

**9. `evals/lauren-stack/ablation/RESULTS.md:3`、`evals/lauren-stack/ablation/RESULTS.md:56`、`evals/lauren-stack/ablation/RESULTS.md:68`。** 开头的 `7 个里有 5 个` 与正文列出的 `8 个里有 6 个` 不一致。隐藏用例小标题仍写「未运行」，正文已记录 12 次 actor 运行。Codex 身份说明也应跟上 `83f944e`，写清适配器读取客户端启动头中的 `model:`，服务端实际执行的模型仍待核实。文档当前已明确盲评未完成，请保留这个结论。

**10. `evals/lauren-stack/ablation/grade.py:135`、`evals/lauren-stack/ablation/grade.py:199`。** 建议在冻结 verdict 后另存每轮盲标签到 actor 或对照的映射。目前落盘的是盲标签 verdict 和汇总计数。映射随进程退出而丢失，评审者无法从产物复算某个 actor 的双轮结果或逐个核对对照。

本轮未执行命令，未读取省略的 `.gz` 归档，也未核实远端必需检查、实际 Codex 启动输出或当前分支相对 main 的 `skills/` 差异。

待复现 8 条