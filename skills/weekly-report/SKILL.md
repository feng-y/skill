---
name: weekly-report
description: Inspect Git history, diffs, current repository reality, and worktree state to produce concise Chinese weekly reports for one or more repositories in Markdown, plain text, 腾讯文档 paste-ready text, HTML or to-pages delivery. Use for “周报时间”, “整理这周工作”, a date-range work summary, or a report based on the user’s repository activity.
---

# Weekly Report

用中文写一份可以直接交的周报。用户明确给了核实过的材料、限定只做改写时，沿用材料里的范围和事实，不重新查仓库。

## Scope

Use the user’s explicit date range exactly (date-only endpoints include the whole day). Otherwise, resolve the range once in UTC+8:

- “这周” or “周报时间” means the most recent Friday 00:00 through now in UTC+8 (SGT).
- “上周” means the previous Friday 00:00 through Thursday 23:59:59 in UTC+8 (SGT).

State the resolved range in the title. Default to the Git repository containing the current working directory. If the user names repositories or a bounded workspace/repository list, resolve only that scope. For multiple repositories use the same time window, read each repository's applicable AGENTS.md and identity/context entrypoint, and verify facts independently before combining them. Identify repositories by their actual remote or Git common directory, not just their names. Count shared commits once across worktrees but inspect their distinct changes.

Accept local paths, Git remote URLs or unambiguous repository names. Reuse existing checkouts without switching branches or modifying worktrees. For remote-only repositories inspect the required history, refs, diffs and files through a temporary clone or authenticated GitLab/GitHub CLI/API. Use existing SSH keys/agent, Git credential helpers or authenticated glab/gh for the repository's host. GITLAB_TOKEN/GL_TOKEN and GH_TOKEN/GITHUB_TOKEN are for the corresponding CLI/API; do not assume Git HTTPS automatically consumes them. Never embed credentials in URLs, reports or repository files. Remove temporary checkouts when done. Check the relevant remote integration ref or merge records when claiming current delivery status; if only local refs are available, state that limitation. Report inaccessible or ambiguous repositories and missing evidence, not as no work.

Default to a combined report grouped by project or shared goal; identify the repository for each outcome and account for every selected repository (including those without material changes or with missing evidence); produce separate reports when requested. Never transfer facts or delivery status between repositories. When a repository has no commit in range, report evidenced progress and label unchanged work as 存量, not this week's result. Read available project report-format feedback; the current request and these rules take precedence.

## Author identity

Use each repository's Git author identity (git config user.name and git config user.email). Optional local aliases live in ~/.config/weekly-report/identities.json, with names and emails string arrays; these are identities of the same author. For remote-only repositories use the explicit or local Git identity and aliases. The user's explicit identity or repository identity rules take precedence. Do not attribute unrelated contributors' work to the user.

## Evidence pass

1. Inspect branch status, the current/default integration branch, and the worktree. Use the integration branch as the source for delivered work; inspect own commits not reachable from it and attributable worktree changes for `[进行中]` work.
2. De-duplicate rebases, cherry-picks, squash commits, branch copies, and merge commits. Do not count merging someone else’s work as personal output unless the evidence shows the user owned meaningful integration work.
3. For each candidate, inspect the commit body, diff/stat, and current owner files. Current code/config and acceptance records are authoritative. A commit subject alone is insufficient evidence; distinguish implementation merged from overall acceptance or rollout, and keep material negative or unresolved acceptance results.
4. Before grouping or ranking changes, restate in your own words the problem the work was meant to solve and the actual result, using the relevant task, MR/PR, plan or other evidence where available. Check the restatement against its evidence: preserve the original intent, what changed, its status and what is still unproven; do not invent a goal or benefit when the evidence is insufficient. Group and rank changes by the understood problem and evidenced result, not by commit wording or branch names. Classify design as design unless implemented; preserve verification and delivery boundaries.
5. Attribute time explicitly. Work merged in the window counts as this week's delivery, not new development, even if developed earlier. Unmerged work counts as this week's progress only when it has substantive changes in the window. A repository with no commit in the window is not a week without work: report worktree or acceptance progress this period can evidence, and call only work without such evidence `存量`, which is never this week's result. Determine integration in the window from merge records or changes in integration-branch reachability, not just author dates. Current dirty files alone do not establish when work occurred. For historical reports use evidence as of the end of the window; if past status cannot be recovered, say so rather than backfill today's state.

Do not rerun expensive builds or tests merely to write the report. Existing verification evidence may be summarized when it materially strengthens an outcome.

## 先决定这份周报值得说什么

读用户给的定稿、修改意见或项目里已知的周报样例。优先沿用本人改过的标题、惯用说法、句长和详略。旧稿只提供写法，事实、数字和承诺都从本期取。没有个人样稿就沿用下面的默认写法，不模仿聊天里的口误。

默认写一份，按项目或共同问题分组。先选对读者最有影响的结果、里程碑和阻塞，每条只讲一个结果。让只看每条前半句的人知道这周有什么变化，跟这件事有关的人再往下看，能判断自己要不要做什么。下面是选材时替读者想的问题，不写进标题，也不逐项回答。

- +2 关心哪件事值得继续、暂停或调整投入。优先写影响范围、结果、代价和改变方向的判断依据。
- +1 关心承诺到了哪一步，什么卡住下一步，有没有需要协调或拍板的事。
- 同级同事关心行为、接口或分工变在哪，自己是否要改，何时能联调。
- 产品关心谁在什么场景能用、还有谁用不了、看什么结果再决定。主要给产品时，先写用户变化和要产品定的事。工程项只说对可用性和放量的影响及原因。除非产品要据此做决定，整组压测数字和接入细节都删掉。
- 计算架构关心哪个环节在什么负载下变快或变贵，资源代价和容量约束会不会挡住上线。给他们看时先写这项，保留实测条件、对照和单位。

指定读者就改变首条和篇幅。同一成果只讲一次。跨团队需要对方决定什么，跟在对应进展后面。没有依据就不编收益、负责人、日期或协调诉求。

## 写成平时发给同事的话

- 默认标题 `# MM/DD—MM/DD 工作周报`，通常一屏、2–3 个主题、最多 6 条，每条约 50 字。材料少就少写，跨仓覆盖和关键限制优先。标题只写事情，不挂状态。用户的格式优先。
- 用项目里熟悉的词和具体动作。直接写谁能用、少做了什么、哪里还没过。省去“我”、过程旁白、开场总结和收尾表态。测试、监控、文档、分支副本和跟进修复只用来核对结果，本身没有独立影响就不写。内部类名、开关和阈值只在改变结论时写。必要的生词就地解释。
- 已合入但未验收或未上线的，在同一条说清。独立的未合入工作另起一条，用 `[进行中]` 加实际进展和下一步。方案写成方案。先判断读者是否需要看实验数字。引用时一起交代范围、对照、指标原名、单位、前后值和负面结果。口径不清就沿用原话。缺关键对照或验证直接说，局部数据不外推成用户收益。
- 交稿前读一遍。删掉换个项目也成立的评价，把“持续优化、全面赋能”换成底稿里的具体变化。长句拆开，别给每条套上同一组标签。删减后再查一遍时间、归属、数字、代价、没做完的部分和各仓覆盖。只交成稿。已核对底稿的日期直接写进标题，不附选材说明。

## 同一份正文，多种交付

Write the report once from verified facts, then render the requested format(s). Default to one fenced Markdown block. For several formats, save the final Markdown and derive each output from it without re-summarizing. Return the report itself, not the evidence-gathering process; put any missing repository coverage in one brief note, and omit author emails, commit IDs, branch names and unchanged drafts unless requested or essential.

- Markdown: copyable source, rendered Markdown or UTF-8 .md file as requested.
- Plain text / 腾讯文档: use headings, blank lines and “•” bullets, without fences or Markdown markers. For the standard report (headings, plain paragraphs and lists), run `python3 <skill-dir>/scripts/render_plain.py report.md > report.txt` on the final Markdown; deliver the UTF-8 text file or unfenced text. Keep inline formatting out of standard Markdown intended for this conversion; for custom templates use a suitable text conversion. Use rendered headings and lists for rich-text paste when supported, with plain text as fallback. Do not claim actual Tencent Docs paste fidelity or upload without verification.
- HTML / to-pages: save the same report as Markdown and reuse the existing to-pages Skill and its current instructions. HTML alone means local rendering; an explicit to-pages delivery request follows its publication and verification workflow. Return actual artifacts/links and failed steps, or keep the Markdown if the renderer is unavailable.

Every requested format must preserve the date range, repository scope, outcomes, numbers and status. Respect user-supplied templates.
