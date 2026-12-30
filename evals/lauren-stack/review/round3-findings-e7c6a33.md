**合入判定待复现。** 评审范围为 `3399bb9..e7c6a33`。按 `code-review` 的阻断门槛，本轮有 0 条已复现阻断、10 条待复现。Spec 轴最严重的是同一个 arm 可以充当基线和候选。Standards 轴最严重的是门禁的 JSONL 读法会拒绝 `blind_grade.py` 自己写出的合法产物。

### Spec

**1. 待复现 · `.github/check_skills.py:175`、`:192` · 候选可以与自己比较**

`proof.baseline` 和 `proof.candidate` 同名时，`arms` 只保留一个桶，最后 `old` 和 `new` 指向同一份结果。以下命令保留同一组评分，只改 proof 里的基线名。

```sh
python3 -B - <<'PY'
import sys
sys.path.insert(0, ".github")
from test_check_skills import EvidenceTest

def regress(d):
    for v in d["verdicts"]:
        label = d["key"][v["id"]]
        if label.startswith(("old-", "new-")):
            v["verdict"]["K1"] = label.startswith("old-")

gate = EvidenceTest()
print("different:", gate.gate(regress))
print("same:", gate.gate(regress, proof={
    "tag": "evals/x/t", "baseline": "new", "candidate": "new",
}))
PY
```

预计第一行以退出码 `1` 报 `candidate regresses on A.K1`，第二行却输出 `(0, 'OK\n')`。正确结果是两行都失败。最小修法是在读取产物前拒绝同名 arm，并把基线样本绑定到 base 上对应的 Skill 身份。新增 Skill 可使用显式的无 Skill 基线身份。

**2. 待复现 · `.github/workflows/skills-check.yml:25`、`.github/check_skills.py:204` · 非快进 push 用共同祖先代替推送前的 main**

workflow 已拿到 `github.event.before`，但检查器用它和 `HEAD` 的共同祖先做 diff 和判据锁定。非快进 push 时，共同祖先可能保留一份推送前 main 已经替换掉的判据。以下命令让 `main` 指向推送前的 tip，让 `HEAD` 指向推送后的 tip。

```sh
python3 -B - <<'PY'
import json, sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import CONFIG, Repo, SKILL, sh

with tempfile.TemporaryDirectory() as tmp:
    r = Repo(tmp)
    config = json.loads(json.dumps(CONFIG))
    config["A"]["items"]["K1"] = "rubric on main before the push"
    r.write("evals/x/t-config.json", json.dumps(config))
    r.commit("update rubric on main")
    sh(r.root, "git", "checkout", "-q", "--detach", "HEAD~1")
    r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "\ncandidate\n")
    r.grading(r.digest("alpha"))
    r.evidence(r.row("alpha"))
    r.commit("replacement main tip")
    print(r.run("--base", "main"))
PY
```

预计输出 `(0, 'OK\n')`。正确结果是失败，因为候选判据与推送前的 main 不一致。最小修法是让 push 模式用 `before` 和 `HEAD` 两端直接做 diff，并在 `before` 锁定判据。PR 保留自己的比较语义。

**3. 待复现 · `.github/check_skills.py:151`、`:161` · 符号链接的目标文本可以冒充 base 判据**

`git show REF:path` 会返回符号链接 blob 中保存的目标文本。base 上即使只有一条断链，候选也能把同一段文本写成普通 JSON 文件，通过当前的相等检查。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo, SKILL

with tempfile.TemporaryDirectory() as tmp:
    r = Repo(tmp)
    path = r.root / "evals/x/t-config.json"
    config = path.read_text()
    path.unlink()
    path.symlink_to(config)
    r.commit("rubric path is a dangling symlink")
    path.unlink()
    path.write_text(config)
    r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "\ncandidate\n")
    r.grading(r.digest("alpha"))
    r.evidence(r.row("alpha"))
    r.commit("add regular rubric alongside the candidate")
    print(r.run("--base", "HEAD~1"))
PY
```

预计输出 `(0, 'OK\n')`。正确结果是报 base 缺少有效判据。最小修法是精确查找 base 和 HEAD 的 Git tree entry，要求两端都是普通文件，再比较 blob OID。

**4. 待复现 · `.github/check_skills.py:193` · 两组一起漏掉锁定用例可以通过**

检查器只比较两组实际出现的 `(case, item)`。下面把 B 用例及其正反对照加入锁定判据，两组都没有 B 的 actor 样本，B 的对照仍有完整 verdict。

```sh
python3 -B - <<'PY'
import json, sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import CONFIG, Repo, SKILL

def add_b_controls(d):
    for n in (0, 1):
        source = next(i for i, label in d["key"].items() if label == f"CTRL:A:{n}")
        target = f"C900000{n}"
        d["key"][target] = f"CTRL:B:{n}"
        d["verdicts"].extend(
            {**v, "id": target} for v in list(d["verdicts"]) if v["id"] == source
        )

with tempfile.TemporaryDirectory() as tmp:
    r = Repo(tmp)
    r.write("evals/x/t-config.json", json.dumps({**CONFIG, "B": CONFIG["A"]}))
    r.commit("lock cases A and B")
    r.write("skills/alpha/SKILL.md", SKILL.format(n="alpha") + "\ncandidate\n")
    r.grading(r.digest("alpha"), add_b_controls)
    r.evidence(r.row("alpha"))
    r.commit("grade actor samples for A only")
    print(r.run("--base", "HEAD~1"))
PY
```

预计输出 `(0, 'OK\n')`。正确结果是报 B 缺少两组的运行证据。最小修法是从 base 上锁定的配置取必测用例集合，再逐用例检查两组的样本数。如果允许按用例子集采用，子集也须预先锁定。

**5. 待复现 · `.github/check_skills.py:231` · 同一候选、同一 proof 的拒绝记录被丢弃**

按 `adopt/pass/complete` 预筛后，检查器看不到同一 tree、同一 proof 随后给出的相反决定。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import EvidenceTest

with tempfile.TemporaryDirectory() as tmp:
    r = EvidenceTest().edited(tmp)
    row = r.row("alpha")
    r.evidence(row, {**row, "decision": "reject"})
    r.commit("contradictory decisions for the same proof")
    print(r.run("--base", "HEAD~1"))
PY
```

预计输出 `(0, 'OK\n')`。正确结果是报同一证据的结论冲突。最小修法是在预筛前按 Skill、tree 和 proof 检查冲突，避免静默选择其中一条。

**6. 待复现 · `evals/decision-loop-v3/run_natural.py:32` · 暂存重命名后仍错误绑定旧提交**

porcelain 的重命名行包含源和目标。把整行当成一条路径后，只要其中一端含 `__pycache__` 路径组件，就可能忽略另一端的实际安装内容变化。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, "evals/decision-loop-v3")
from test_run_natural import git, repo, tree_identity

with tempfile.TemporaryDirectory() as tmp:
    root = repo(tmp)
    git(root, "config", "status.renames", "true")
    rel = "skills/alpha/notes.md"
    (root / rel).write_text("installed before the rename\n")
    git(root, "add", rel)
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "add notes")
    before = tree_identity(root)
    dest = "skills/alpha/__pycache__/notes.md"
    (root / dest).parent.mkdir(exist_ok=True)
    git(root, "mv", rel, dest)
    after = tree_identity(root)
    print(after["commit_bound"], before["git"] == after["git"],
          before["skills_sha256"] != after["skills_sha256"])
PY
```

预计输出 `True True True`，正确结果是 `False False True`。最小修法是用 `git status --porcelain -z --no-renames` 分别检查删除和新增路径，按实际路径组件排除缓存。

**7. 待复现 · `evals/lauren-stack/ablation/grade.py:197` · `../key` 仍可触发已修过的冻结产物覆盖**

`cases/` 隔离了普通 `key` 用例。`../key` 仍会把冻结 verdict 写到 `pass-0/key.json`，随后被该轮映射覆盖。下面沿用测试套件的假评分员。

```sh
python3 -B - <<'PY'
import json, sys
sys.path.insert(0, "evals/lauren-stack/ablation")
from test_grade import GradeTest

test = GradeTest()
test.setUp()
try:
    for path in (test.root / "cases.json", test.root / "controls.json",
                 test.run_dir / "key.json"):
        path.write_text(path.read_text().replace('"X"', '"../key"'))
    rubric = test.root / "rubric.md"
    rubric.write_text(rubric.read_text().replace("X.c", "../key.c"))
    report, out = test.grade("good", passes=1)
    artifact = json.loads((out / "pass-0" / "key.json").read_text())
    print(report["statuses"][0]["status"], "verdicts" in artifact)
finally:
    test.tearDown()
PY
```

预计输出 `valid False`。正确结果是在评分前报非法 case ID。最小修法是读入用例时校验 ID 可安全用作单个文件名，再创建评分任务。

### Standards

**8. 待复现 · `.github/check_skills.py:157` · 合法 JSONL 被 Unicode 分隔符截断**

`blind_grade.py` 用 `ensure_ascii=False` 写 verdict。评分备注中的 U+2028 可以合法出现在 JSON 字符串里，但 `str.splitlines()` 会把它当成记录边界。下面直接调用产物生成脚本，只用本地替身返回固定评分。

```sh
python3 -B - <<'PY'
import json, os, runpy, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, ".github")
from test_check_skills import EvidenceTest

script = Path("evals/harness/blind_grade.py").resolve()

def answer(*args, **kwargs):
    ok = not kwargs["input"].endswith("\nbad")
    return SimpleNamespace(stdout=json.dumps({
        "K1": ok, "K2": ok, "note": "first\u2028second",
    }) + "\n")

with tempfile.TemporaryDirectory() as tmp:
    r = EvidenceTest().edited(tmp)
    with patch.dict(os.environ, {"BLIND_DIR": str(r.root / "evals/x")}), \
         patch.object(sys, "argv", [str(script), "t", "m1,m2"]), \
         patch("subprocess.run", side_effect=answer):
        runpy.run_path(str(script), run_name="__main__")
    r.evidence(r.row("alpha"))
    r.commit("grade with Unicode in the note")
    print(r.run("--base", "HEAD~1"))
PY
```

预计先输出 `frozen 16`，随后以退出码 `1` 报 `grading artifacts evals/x/t-* are missing or not JSON at HEAD`。正确结果是 `(0, 'OK\n')`。最小修法是按文件的物理换行读取 JSONL，例如用 `io.StringIO` 迭代。

**9. 待复现 · `.github/check_skills.py:180`、`:186` · 格式错误的字段仍可通过**

`note` 只查键名，样本标签只截取最后一个连字符前的内容。数字备注和不符合 `<arm>-<n>` 的标签都能通过验证。

```sh
python3 -B - <<'PY'
import sys
sys.path.insert(0, ".github")
from test_check_skills import EvidenceTest

def bad_label(d):
    d["samples"][-1]["label"] = "new-oops"
    for i, label in d["key"].items():
        if label == "new-3":
            d["key"][i] = "new-oops"

def bad_note(d):
    d["verdicts"][0]["verdict"]["note"] = 42

gate = EvidenceTest()
print("label:", gate.gate(bad_label))
print("note:", gate.gate(bad_note))
PY
```

预计两行都输出 `(0, 'OK\n')`。正确结果是分别报标签格式错误和 verdict 格式错误。最小修法是在分组前校验标签格式，校验 verdict 时要求 `note` 为字符串，并让生成端执行同一备注类型检查。

**10. 待复现 · `.github/check_skills.py:31` · 合法缩进围栏里的示例链接被误报**

围栏正则要求从第一列开始。Markdown 允许围栏缩进最多三个空格，下面的引用定义只是代码示例。

```sh
python3 -B - <<'PY'
import sys, tempfile
sys.path.insert(0, ".github")
from test_check_skills import Repo

with tempfile.TemporaryDirectory() as tmp:
    r = Repo(tmp)
    fence = chr(96) * 3
    r.write("AGENTS.md", f"示例\n\n  {fence}md\n  [x]: docs/missing.md\n  {fence}\n")
    print(r.run())
PY
```

预计退出码 `1` 并报 `AGENTS.md: broken link docs/missing.md`，正确结果是 `(0, 'OK\n')`。最小修法是逐行识别围栏，允许合法缩进，并要求关闭围栏使用相同字符且长度至少等于起始围栏。

### 建议与核对边界

- `.github/workflows/skills-check.yml:25` 建议为分支创建事件的全零 `before` 和无法读取的旧 tip 提供明确的失败信息。常规快进 push 的 `before` 是 `HEAD` 的祖先，材料中的实现沿该路径会选到正确的比较基点。
- `AGENTS.md:87` 仍只写 PR，建议补记 main push 也执行检查。`evals/lauren-stack/MATRIX.md` 建议明确“无退化”按用例、判据还是评分员计算。当前实现按用例和判据汇总评分员，同一判据上一位评分员的退化可被另一位的提升抵消。
- 随附 diff 未见 `skills/` 改动，7 条 condensed 记录仍为 `inconclusive`。已有测试覆盖普通多表、普通围栏、结果目录和断链、缓存同名片段及 `key` 用例，这些原复现没有重新列入。
- 未执行任何命令，未查阅省略的归档或评审记录。盲评有效性和 workflow 远端运行结果尚未独立核实。

待复现 10 条