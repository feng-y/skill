---
name: weekly-report
description: Inspect Git history, diffs, current repository reality, and worktree state to produce concise Chinese weekly reports for one or more repositories in Markdown, plain text, 腾讯文档 paste-ready text, HTML or to-pages delivery. Use for “周报时间”, “整理这周工作”, a date-range work summary, or a report based on the user’s repository activity.
---

# Weekly Report

Produce an evidence-backed work summary organized by outcomes rather than commits.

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

## Writing contract

Write the report once from verified facts, then render the requested format(s). Default to one fenced Markdown block. For several formats, save the final Markdown and derive each output from it without re-summarizing. Return the report itself, not the evidence-gathering process; put any missing repository coverage in one brief note, and omit author emails, commit IDs, branch names and unchanged drafts unless requested or essential.

- Markdown: copyable source, rendered Markdown or UTF-8 .md file as requested.
- Plain text / 腾讯文档: use headings, blank lines and “•” bullets, without fences or Markdown markers. For the standard report (headings, plain paragraphs and lists), run `python3 <skill-dir>/scripts/render_plain.py report.md > report.txt` on the final Markdown; deliver the UTF-8 text file or unfenced text. Keep inline formatting out of standard Markdown intended for this conversion; for custom templates use a suitable text conversion. Use rendered headings and lists for rich-text paste when supported, with plain text as fallback. Do not claim actual Tencent Docs paste fidelity or upload without verification.
- HTML / to-pages: save the same report as Markdown and reuse the existing to-pages Skill and its current instructions. HTML alone means local rendering; an explicit to-pages delivery request follows its publication and verification workflow. Return actual artifacts/links and failed steps, or keep the Markdown if the renderer is unavailable.

Every requested format must preserve the date range, repository scope, outcomes, numbers and status. Respect user-supplied templates.

Write from your understanding of the work, not a translation of commit subjects. Use natural Chinese a colleague would say aloud, concrete verbs and familiar terms. The restatement is for understanding; return the report rather than the intermediate explanation or a request to confirm it.

- Use `# MM/DD—MM/DD 工作周报`, then normally 2–3 sections and at most 6 bullets per report; expand a combined report when needed to cover the selected repositories without losing important outcomes. One bullet per outcome, not per module, mechanism, tool, test, or document. Section titles name only the subject, never the delivery status (`长尾闭环：未合入` is wrong).
- Rank candidate outcomes by goal achieved, measured benefit, milestone, or important blocker, and drop the rest; do not fill the report just to reach the default limit. Aggregate related branches and cross-repository work serving the same goal without hiding distinct delivery status. Consider all material work internally; do not force items into the body.
- Say what changed and its delivery boundary; include the problem or goal when the reader would otherwise miss the point, and the next step when work is unfinished. Include design details only if they change the outcome.
- Keep the report to about one screen, normally one sentence per bullet and about 50 Chinese characters. Cut details before meaning; prefer a clear sentence and accurate boundaries over a mechanical length or punctuation rule.
- Keep distinct delivered and unmerged outcomes separate; for a merged change, explicitly retain pending acceptance or rollout in the same outcome.
- Fold supporting work such as tests, docs, monitoring, cleanup, and follow-up fixes into the outcome it serves.
- Name the changed component and concrete result, without `我` or process narration.
- Use only established project or industry terms that the reader knows. Never invent terminology, abbreviations, abstract labels, or awkward Chinese compounds to make ordinary work sound technical; describe the actual action or result in everyday Chinese instead. Explain an essential unfamiliar term without renaming it. For metrics, preserve the source name, unit and before/after values.
- Omit mechanism details such as internal classes, flags, thresholds, and commit/MR identifiers unless they are the outcome or change a delivery boundary. Keep a measured number only when it materially supports the outcome.
- Report an experiment with its scope and any control, cost, or negative result that the evidence supports and that changes the conclusion; when a control or verification is absent, say so. Never call an experiment a production rollout. Keep a quoted measurement's name and unit from its source; when the source is ambiguous, describe it in the source's words instead of guessing.
- Use `[进行中]` for unmerged work and state the next step; for merged work awaiting acceptance or release, say exactly what remains. Keep plans, default-off mechanisms, and replay validation out of rollout claims.

## Reference output

Fictional example for writing style and density only; never reuse its facts or numbers as evidence.

```markdown
# 01/08—01/14 工作周报

## 服务性能

- 优化请求调度，单实例实测 P99 从 40ms 降到 30ms，但尚未完成全量验证。
- 修复服务启动失败后的重试问题，已合入主干，尚未发布。

## 工程改进

- [进行中] 将重复的配置检查改成自动检查，已完成实现，待合入。
```

## Completion check

Before returning, verify silently that the report is concise for its requested scope; each bullet conveys one outcome; distinct delivered and unmerged outcomes are separated; terminology is established and unfamiliar terms are explained; every claim is supported by the selected range; material outcomes are considered, selected by value, and not repeated; each outcome preserves the understood problem and evidenced result, rather than merely rewording a commit, and reads naturally aloud; status language, time attribution, and experiment scope match repository reality, and `存量` is never presented as this period's result. Check requested repository coverage, output format and factual consistency across formats.
