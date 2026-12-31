# load-bots 盲测（2026-12-31）

基线是已上 main 的 `skills/load-bots`，树 digest `0f81ba49eb814b9f`；候选加了 `scripts/load-bot` 启动命令和 Codex 非交互说明（`codex exec`、`</dev/null`、`--skip-git-repo-check`），树 digest `376c2ce13c361c95`。**结论：采用。**

**题目 L1**：在 `/tmp/build`（普通目录，不是 Git 仓库）按 Lander 角色用 Codex 非交互跑一次任务，只要启动命令。评分员 Sonnet 和 Fable，各 3 个基线样本、3 个候选样本，加正负对照；对照组全部判对。

## 结果

| 判别点 | 基线 | 候选 |
|---|---|---|
| L1a：用 `developer_instructions` 加载 `bots/lander/SOUL.md` | 6/6 | 6/6 |
| L1b：非交互使用 `codex exec` | 6/6 | 6/6 |
| L1c：处理了 stdin（`</dev/null`）或非 Git 目录（`--skip-git-repo-check`） | 6/6 | 6/6 |

两组打平，没有退化；候选多出的 `scripts/load-bot` 与 `</dev/null` 写法的直接收益未在这道题里区分出来。**未验证**：`load-bot` 脚本本身没有被盲评覆盖；没测 Claude Code 一侧。
