# Semantic Changelog

## 2026-12-31 · 已授权交付不等待例行「推进」（#294）

退役审计报告固定要求用户回复「推进」的交互约定。仍保留原始目标、现场证据、主差距及本批可检查的完成判定。明确只审计、仅本批授权或有真实新决策时不扩大范围；已授权完整交付尚未完成时，调用方将结论交回原执行责任方，复用宿主已有渠道或当前责任方继续。session-status 不直接持有执行状态，不复制调度器，不授予任何新权限。现有 EM 仍按所获授权和约定工作范围交付；已完整授权的范围不因报告而被隐式缩小。


## 2026-12-31 · session-status 与 EM 的分工（9fa02a9a，feat/verified-session-delivery）

`session-status` 保留审计、交接、主差距和下一批完成判定。审计不再启动原生会话目标或负责续跑。在加载 EM 的会话中，由 EM 按授权推进约定的一批，验收后停下。其他会话仍由原需求责任方执行。宿主管理执行状态和权限，加载角色不自动接管其他会话。

## 2026-12-29 — V3 decision-loop migration (#264)

Northstar narrows to concrete Intent → executable, verifiable Goal; ongoing execution and acceptance belong to the originating control plane/requirement. New Project Goals holds long-lived project value and success criteria, not requirement or task state. New Design Principles holds durable tradeoffs, architecture, and feedback-derived project principles. New Empirical Research holds factual certainty, direction and comparative research.

- Bearing → Empirical Research (investment/stop/observe judgment); Unknowns First → Empirical Research (direct factual observations and coupled source mapping).
- Architecture Evolution → Design Principles (structural ownership, constraints, migration exit, long-lived tradeoffs) and Empirical Research (actual candidate competition).
- Wake → Design Principles (selected history review and principle improvement); transcript reader and its focused test moved, correction authority and raw-private-data boundaries retained.
- Northstar no longer tracks parallel Taskbook progress, schedules, or makes ongoing acceptance state decisions; preserves scoped Intent intake, complete Goal, material dependency handoff and revision when Intent changes.
- Beacon, Verify, Eval, Inoculate remain independent scoped specialist entries; to-pages/weekly-report retained with existing tools and authority. No alias router for retired Skills.
- Existing evidence, source authority, distinct product-proof/agent-eval semantics, authorization and feedback learning stay valid. Old explicit routing names and fixed semantic layering are intentionally retired. Pinned V1/V2 results are historical; V3 must be evaluated separately before adoption.

## 2026-12-28 — Focus Unknowns First on the requested fact (feat/unknowns-first-probes)

Retire the L1/L2/L3 labels, fixed routing replies and four-category inventory. Unknowns First still owns factual probes and source alignment. Keep the optional full map for coupled questions or explicit requests, human-only factual clarification and return to the caller. No change to prototype, architecture, intent or verification ownership.

## 2026-12-28 — Preserve design constraints across architecture changes (#255)

The Brooks reference previously challenged only an existing migration program. Architecture Evolution now also uses it when defining a boundary and judging later changes against that boundary. Keep conceptual integrity, necessary variation, and real exits. Retire the program-only restriction. No scoring workflow or separate architecture record is introduced. Verify still judges the evidence for engineering outcomes.

## 2026-12-27 — Align distribution and report access guidance

Change `yf-skills/redesign-v2-entry` records the existing split (#250) and private delivery (#185).

- Hoopoe (formerly chief-time) belongs to Agent Stack. Retire the local management entry. Its delegated scope and project authority boundaries stay intact.
- to-pages owns publication and verification. Retire the conflicting root instructions for automatic anonymous sharing and opt-in-only publishing. Explicit full delivery retains the local original and publishes a reviewed copy with protected readback. Sharing requires a separate request and a supporting target. Local-only and read-only limits remain in force.

## 2026-12-11 — chief-time schema 11: artifacts, per-Agent work and explicit Ask ownership

Change: `chief/hoopoe-v2-product-alignment`.

- **Old surface → new owner:** `thread.json` array index was the artifact identity; artifacts now live in SQLite (`artifacts`/`artifact_versions`/`artifact_links`/`artifact_aliases`) with a stable ID, and `thread.json` is only a cache. Legacy `index:<n>` stays a read alias.
- **Preserved:** the single write path through `Store`, CAS/ask-key idempotency, delivery-review acceptance, and the rule that a new version does not inherit an old passed review.
- **Extended:** `phases`, per-Agent `work_items` (one current item per Agent), Chief-written `management_facts` that emit no Inbox/Outbox, and Ask fields `kind`/`agent_id`/`candidate`/`checklist`/`report_ref`/`ask_key`.
- **Retired:** inferring a historical Ask's owner from the current Worker set. Schema 10 rows have no original provenance, so migration leaves `agent_id` null and the UI projects them as Thread-level. New Asks must name an owner bound to the same Todo.
- **Corrected after review:** `record_management_fact` now accepts an artifact ref from the same Todo and still rejects a cross-Todo one; an Ask records the exact report version it was written against and the UI opens that version from the Ask and from a management record, then returns to the same Ask or the same filter and expanded row. A changed latest version shows as invalid rather than as accepted content.
- **Corrected after the second review:** an artifact card renders the state, sha256, size, source and body of the version it read, never the list entry's latest version; while loading or after the bytes change it makes no acceptance claim. An answered Ask keeps its basis and report version through `historyAsks`, with answer controls only on open Asks. A thread-only citation gets a named `thread:<n>` read address and opens its own content beside SQLite artifacts.
- **Corrected after the third review:** a passed review marks a version green only when the review belongs to the artifact's Todo and is linked to that exact version. `Store.pin_artifact` refuses a missing or cross-Todo review link, while historical such links stay readable as `pending`, never `verified`. The artifact card ignores a late read response for a card the user already switched away from.
- **Corrected after the fourth review:** `chief-time artifact-pin --source-kind review_report --source-id REVIEW` now binds the pinned version as a review link through the existing controlled pin path, instead of writing only a message link. Other source kinds and ordinary `source_id` references keep the message link; a missing or cross-Todo review is refused, and only a passed review of the same Todo shows green.
- **Corrected after the fifth review:** a collapsed file artifact shows `已复审 · 当前文件待核验`, not `独立复审通过`, because the stored review binds the pinned bytes and the current file has not been read yet. Opening the card uses the actual read: unchanged bytes show the pass, changed bytes show `内容已失效`. No background polling hashes files.
- **Corrected after the sixth review:** a phase write advances the Todo revision, so a second write carrying the old revision is refused and cannot overwrite the status; an identical retry stays a read, and neither a refused nor a duplicate write records a management action or replays a confirmed dispatch. The read-only native snapshot re-checks the current Worker binding, route epoch and terminal identity after reading the screen, and returns no text when the binding detached, moved or the identity changed.
- **Corrected after the seventh review:** an Agent's active-list row and selector option show the bound terminal's HC handle beside the Todo name and runtime, so two Agents of the same Todo and runtime can be told apart before switching. The Worker ID still routes the selection; a historical record with no stored terminal address shows no invented handle.
- **Corrected after the eighth review:** the standalone Web's outer brand and page title read `Hoopoe`, as §2 requires; `Chief` stays a role and the `Chief Time` project name, runtimes and data routes are unchanged.
- **Evidence boundary:** isolated SQLite migration/rollback, 86 contract checks, backend tests and Chromium acceptance pass. TS schema-11 read compatibility, backup/manifest recovery, real Profile migration and deployment remain with their owners.

## 2026-12-10 — Manage weekly-report in the skill repository

Change: `feat/weekly-report-20261210`.

- **Old surface → new owner:** locally maintained user Skill `weekly-report` → versioned `skills/weekly-report/`; the invocation name is unchanged.
- **Preserved:** Git-backed concise Chinese reporting, the current repository as default, truthful delivery status and natural wording.
- **Extended:** explicitly selected multiple repositories, existing Git/CLI authentication, paste-ready Tencent Docs text and delegation to to-pages for HTML and publication.
- **Not kept in public source:** personal author identities and historical internal reports; aliases remain local, the public example is fictional.
- **Evidence boundary:** migration and local format checks do not establish behavioral improvement or actual Tencent Docs clipboard fidelity.

## 2026-12-10 — chief-time manages local Goals by default

Change: `feat/chief-local-goal-20261210`.

- **Old surface → new owner:** every new delegation had to become a Rook Kanban Task first. Each independent Goal now uses an existing private local Profile and a dedicated native Chief Session. `goals` reads their summaries. A Goal can explicitly link a Rook Task, which retains its own Spec, status and writeback rules.
- **Preserved:** existing Todo, memory, mailbox, action ledger, wake and recovery mechanisms. Human delegation authorizes adoption; Worker output gives evidence. Unknown effects require native readback. Local acceptance, Rook completion and GitLab delivery each retain their existing authority.
- **Retired:** the mandatory create/advance Rook gate for an unlinked Goal and the captured Todos prompt as an always-loaded role. The prompt and its prior evals remain historical. Retired dogfood/A3 Profiles and Drivers stay retired.
- **Normal retirement:** delegation can grant `retire` for a verified local Pi Worker. Acceptance records a specific native reply, then Chief sends Pi's native quit and archives only after the original terminal reports its normal exit. The native Session file is kept.

## 2026-12-09 — chief-time business Tasks move to Rook Kanban

Change: `feat/chief-time-rook-alignment-20261209`.

- **Old surface → new owner:** the local SQLite Todo was the business Task source for delegated goals → Rook Kanban is the only Task source. A delegated goal becomes a Rook Task (`rook-create` from the user's own group message, `rook-advance` to ready); the local Todo is the control anchor that references the RK-* Task. Local `add` remains only as legacy history and cannot dispatch once a Rook account is configured; `rook-link` is the user's explicit import of an existing Task or legacy Todo.
- **Preserved:** the human delegation as the only authority; explicit scopes; the action ledger and unknown-result reconciliation; independent review and version-bound GitLab delivery; wake/timer/inbox semantics; the captured Todos role text and its frozen eleven-case eval unchanged.
- **Not kept:** a locally invented business Task or second business status/Spec store; dispatch or completion on an unobserved or stale Rook Task; automatic Chief edits to the user's Spec fields (criteria, description, title, priority, relatedUrl, projectId) or self-confirmation of them; completion without Rook's own done state.
- **Evidence boundary:** isolated real Rook API (14 tests), bound Chief CLI end to end (1 test), unit suite 131, and a frozen six-case Rook binding eval. Production DNS/SSO, remote `--on` execution, agent-identity writes (no authorizeAgent) and activity text over 2000 chars remain unverified or out of scope. No deployment.

## 2026-12-08 — to-pages private report by default

- Old: ordinary publish also created a temporary anonymous-reading capability.
- New: publish verifies the password-protected report without issuing a share. Return the formal report URL; preserve the local original. Explicit publish --share, explicit share modes and manual sharing remain available.
- Retire implicit capability creation; --no-share remains compatible. Preserve version binding, revocation, expiry and actual-mode verification.
- Change: PR #185.

## 2026-12-02 — to-pages adaptive report verification

- Old: every integrated report generation probed and launched Chromium, then launched again for ten browser cases.
- New: deterministic static validation for ordinary Markdown/standard components, focused desktop/mobile dual-theme checks for custom or complex output, explicit full matrix and existing direct checker/CI retained. Browser installation probe no longer launches in the integrated path; actual verification owns launch. Missing selected dependencies do not silently downgrade. Scope is disclosed in receipt; static pass is not a visual pass.
- Preserve identical rendered bytes, static data and geometry checks, explicit full verifier, declassification and delivery. Retire mandatory ten-case browser execution for routine generated reports.
- Change: `perf/to-pages-adaptive-validation-20261202`.

## 2026-12-02 — to-pages deferred homepage refresh

- Old: report publication synchronously rebuilt the managed homepage and search index on every invocation.
- New: report and catalog remain atomic; managed homepage refresh is a separate `index` responsibility, automatically invoked on first use or the next publish after a six-hour interval. `cloudflare.homepage_refresh_hours: 0` preserves explicit eager mode. Custom homepages are never replaced. No background scheduler is added.
- Preserve report registration, versioning, declassification, delivery/verification and visible homepage rendering. Retire per-report mandatory homepage reconstruction in default mode; navigation may lag until the next refresh.
- Change: `perf/to-pages-deferred-homepage-20261202`.

This file records **breaking semantic migrations** in the Skill system: Skill removal/rename/merge, stable responsibility movement, and intentional retirement of a previously durable concept or workflow.

It is not the runtime contract and not a commit-by-commit release log. Current semantics live in `AGENTS.md`, each `SKILL.md`, and focused evals. This file answers one historical question: **when a surface disappeared, where did its responsibility go, or was it intentionally retired?**

## 2026-12-02 — Restore to-pages end-to-end delivery by default

Change: `feat/to-pages-default-dual-delivery-20261202`.

- **Old workflow → current owner:** local-only default with separately authorized Pages publication → the existing to-pages Skill owns render, review, declassified publication and anonymous remote reading as one default delivery when the user explicitly invokes to-pages for a report. Return the actual local original and one verified password-free Cloudflare reading URL; the protected original URL is not a required third deliverable.
- **Preserved:** separately usable local renderer and publish/verify CLI, local original bytes and required assets, independent declassified publication copy, asset review, configured destination, credential/permission boundaries, anonymous byte and semantic reading checks, existing 24-hour private share lifetime and revocation. Local-only, read-only, other-platform and explicit private-only requests override the default.
- **Not kept:** local generation alone as completion of an ordinary explicit to-pages report request; the requirement for a second generic upload authorization; protected owner URL as one of the two primary deliverables. Implicit tool selection does not authorize uploading.
- **Evidence boundary:** runtime contract and documentation change; no production test publication or claim of measured Agent behavior.

## 2026-12-02 — Return private and temporary share links on publication

- **Old workflow → current owner:** manual-only temporary share creation → existing manual UI plus a restricted machine publication operation in the private Pages Worker. Explicit private report publish returns the original protected URL and one verified 24-hour capability by default; `--no-share` opts out.
- **Preserved:** local-first rendering, no sharing during local generation or read-only verification, exact original-byte verification, independent per-report authorization, expiry and revocation. Public site and homepage workflows remain unchanged.
- **Evidence boundary:** script and Worker tests verify creation and byte checks; production deployment and authenticated end-to-end publication require actual configured credentials.

## 2026-12-01 — Make to-pages local-first

Change: `feat/to-pages-local-first`.

- **Old workflow → current owner:** to-pages' publication-oriented preparation becomes two independently invocable stages within the same Skill: local HTML production, then explicitly requested Pages publication.
- **Preserved:** deterministic report, Markdown, data chart, editorial SVG and pstack/Pele rendering; explicit Pages publication and existing CLI commands, declassification, catalog, navigation, authentication and remote verification.
- **Not kept:** publication as the default continuation of an HTML-generation request; dependence on publication configuration or declassification during local generation. Other upload Skills consume the local HTML independently.
- **Evidence boundary:** contract and documentation change; no new renderer or upload adapter, no claim of measured agent behavior improvement.

## 2026-10-12 — Rename Retro to Wake

Change: [PR #132](https://github.com/feng-y/skill/pull/132), on the existing `feat/retro-skill-20261011` branch.

- **Old surface → new owner:** `retro` / `$retro`, display name Retro, and `skills/retro/` → `wake` / `$wake`, display name Wake, and `skills/wake/`. Wake means the wake or trail left by past work, used to find corrections and friction and propose improvements. The old name conflicts with Matt's Skill.
- **Preserved:** Human-only invocation; explicit Human selection before applying proposed improvements; transcript/session binding, attribution and routing; all seven existing point-of-use Correction feedback sections. The reader moves unchanged to `skills/wake/scripts/session_turns.py`.
- **Not kept:** the old install/invocation identity and runtime path. No behavior or responsibility is retired, and no alias or new semantic surface is added.
- **Evidence boundary:** the historical [Retro evaluation](evals/feedback/RESULTS-retro-2026-10-11.md) used `/retro`; its names, prompts and findings remain historical provenance, not a claim that `/wake` was behaviorally tested. This name-only migration uses structural validation; paid behavioral actors are not rerun.

## 2026-10-11 — Add Retro for Human-invoked review of real work

Change: `feat/retro-skill-20261011`

- **Gap:** point-of-use capture (#131) fires only when a Skill in use is overturned. Corrections in sessions with no Skill in use, struggles nobody corrected, and patterns across sessions were never captured, and nothing let the Human say "review this session now". `target-repo` findings had no owner.
- **New owner:** `retro`, a Human-invoked Skill (`disable-model-invocation`). It reads the calling session's transcript (bound by the host's session id, never guessed by modification time) or named Claude Code / Codex transcripts, plus the project feedback log. It traces every candidate to a moment, attributes it against what was in effect at that moment (`pending` only for a rule that was loaded and not followed), and routes it to `target-repo` (strongest fix that holds), `skill` (ledger row) or `none`. It writes only items the Human picks.
- **Moved:** transcript back-fill. The eval-only `evals/harness/harvest_corrections.py` becomes retro's runtime reader `skills/retro/scripts/session_turns.py`.
- **Preserved:** each Skill's Correction feedback stays the point-of-use entry; the fix-location vocabulary; the shared project log; ledger intake → disposition → close → recurrence; Eval measures only.
- **Evidence boundary:** [RESULTS-retro](evals/feedback/RESULTS-retro-2026-10-11.md) shows routing and actionability gains over an unprompted review, with recall at parity. It does not show that retro replaces point-of-use capture.

## 2026-10-11 — Feedback Log becomes the shared correction entry point

- **Old surface:** Northstar Feedback Log, written only from material worker returns and Northstar judgment, stored as `<taskbook-stem>.feedback.md` beside the Taskbook. No log was ever produced on the maintainer machine; none of 17 captured Human corrections across real sessions qualified under it.
- **New owner:** every Skill appends to one project feedback log (existing work-notes location, otherwise `.agents/feedback-log.md`) when a Human correction, review finding or later verified Evidence overturns its judgment or output. Northstar keeps its worker / judgment entry flow in the same file. Repo maintenance closes the loop in `evals/feedback/LEDGER.md` (intake → disposition → close with a measurement or reason pointer → recurrence links), per `AGENTS.md`.
- **Preserved:** the log is append-only observation; it never drives dispatch, resume, acceptance, owner judgment or proof, and a single entry never becomes a runtime rule without Eval.
- **Not kept:** the Taskbook-sibling default path; the idea that only Northstar material work produces learning signals. Eval is not a feedback entry point; it only measures cases the ledger routes to it.

## 2026-10-10 — Beacon variants and parallel independent AE candidates

Change: `feat/beacon-variants-ae-parallel-20261010`

- **Old surface:** Beacon produced exactly one primary prototype per invocation and was barred from any multi-candidate output (retired 2026-09-19). AE could request one Beacon candidate at a time and compared concrete candidates only when prose could not decide.
- **Human decision:** the single-prototype constraint is excessive, and serial one-by-one candidate generation in AE is wrong.
- **New semantics:**
  - **Beacon:** when the caller names a live fork inside the scope, one prototype expresses its variants side by side on shared repo anchors, labels the premise each tests, and returns without a verdict.
  - **AE:** the comparison trigger is a consequential, still-open, costly-to-reverse structural decision. Candidates come from one shared brief and are generated in parallel fresh contexts. AE presents them before recommending, then selects a base and absorbs coherent parts of the others. For high-risk comparisons it may use an independent judge. A Human-owned deciding preference is returned as that dependency. AE also returns implementation-time reaction tells, which the Executor must report back as deviations rather than absorb.
  - **Northstar:** observable forks go to Beacon variants instead of asking the Human, unless the experience or preference itself is the Human commitment.
- **Preserved:** callers own selection, comparison, synthesis and composition; Beacon still does not invent alternatives, choose a winner, or launch a competition; routine or authority-settled choices get no competition; Target versus Program, factual closure, and proof ownership are unchanged.
- **Still retired:** Beacon as a candidate-comparison or decision service; one context impersonating several independent designers.
- **Evidence boundary:** the change is a Human decision informed by pstack (`architect` / `arena` / prototype playbook), Matt (`prototype` UI variants, Design It Twice) and Compound Engineering (`ce-bakeoff` / `ce-prototype`). [The 27-actor sonnet smoke](evals/architecture-evolution/RESULTS-beacon-variants-ae-parallel-2026-10-10.md) found that the first AE wording left an "independence limited" escape clause that both explicit-comparison actors used. The final wording closes it: the explicit-comparison runs produced parallel independent candidates in 2/2, and the routine/ADR controls did not over-trigger. When independent contexts cannot be created, both no-delegation runs returned a provisional result with the limitation as a blocker. Outcome uplift is not established.

## 2026-10-06 — Add Bearing for improvement-direction judgment

Change: `feat/bearing-improvement-direction-20261006`

- **Gap:** broad improvement requests could enter Northstar convergence or AE structural judgment before the system had independently established which improvement was worth pursuing and why, leaving the Human to supply the material problem/target judgment.
- **New owner:** `bearing` owns the bounded judgment “what engineering improvement is worth pursuing now and why”: material pressure, causal mechanism, complete target capability, relative value/tradeoff, and premises that would revise the recommendation.
- **Preserved:** Northstar retains canonical Intent / Taskbook, adoption/composition and continuity; Architecture Evolution retains Target Architecture + structural Program; Unknowns First, Beacon, Verify and Eval retain factual closure, bounded core prototype, engineering proof and agent behavioral measurement respectively; Human retains investment/scope/compatibility/risk commitments.
- **Retired ambiguity:** treating every broad improvement request as if the target were already known, or letting local issue discovery / architecture work implicitly stand in for improvement-value judgment.
- **No mandatory stage:** clear Intent, local implementation, structural-only questions and ordinary execution feedback do not pass through Bearing. It re-enters only when evidence materially changes the improvement pressure, mechanism, target value or live alternatives.
- **Evidence boundary:** this change establishes the semantic contract and focused eval scenarios; behavioral uplift still requires executable Eval evidence before being claimed.

## 2026-10-01 — Scope ownership to the actual invocation

Change: `fix/caller-neutral-skill-ownership-20261001` (based on `ed8e0f53c47b9dd4c7e8f2fa50c3f8dc5e9fc32a`)

- **Old ambiguity:** a bounded Northstar question could activate whole-work Draft / Taskbook control; Verify conflated ordinary caller return with reopening invalid Intent; AE restricted standalone final delivery to architecture handoffs.
- **Current owner:** each independently invoked Skill completes its requested responsibility. A delegated Skill answers its bounded question and returns to the actual caller; the caller retains the enclosing task and artifact authority.
- **Preserved:** Northstar-owned plans remain file-backed and material work retains one Taskbook; explicit authorization, worker autonomy, honest delegation events, Target versus Program, and Verify proof versus caller acceptance remain distinct.
- **Retired:** implicit whole-work takeover from a scoped Northstar invocation, universal Taskbook assumptions for other independent Skills, and suppressing ordinary verification returns because Intent remains valid.
- **Evidence boundary:** bounded native-agent smoke and source review are reported with retained artifacts; they do not establish statistical uplift or production-backend coverage.

## 2026-09-23 — Northstar plan becomes a file-backed primary artifact

Change: `fix/northstar-persisted-plan-artifact-20260923` (based on `c4de492bc3d2a8ea6433fbddf8564671dd5a8487`)

Northstar previously required a canonical Taskbook only for material / cross-session work. A design-only or otherwise reusable current Draft could still be returned only in the active conversation or host UI, which made the actual plan disappear with the session and blurred the difference between durable artifact and presentation surface.

- **Canonical plan artifact:** once a Northstar Draft is reusable for review, implementation, or handoff, it is persisted as one real Markdown plan file in the repo/workspace.
- **Taskbook relation:** material execution does not create a second plan. The same plan file takes on the Taskbook role by adding material task/status, decisive Evidence pointers, last Northstar judgment, and next owner.
- **UI boundary:** chat text, canvas/container/panel, or another host UI may summarize or render the plan but cannot be its only storage or authority.
- **Handoff boundary:** session handoff points to the persisted plan/Taskbook and carries resume delta only; it never serializes a copy of the plan.
- **Preserved:** current Draft semantics, Intent ownership, execution authorization boundary, worker autonomy, Northstar acceptance judgment, and Verify ownership of proof sufficiency.
- **Retired:** session/UI-only reusable Drafts and the interpretation of Taskbook as a separate plan-like artifact created only when work becomes material.
- **Evidence status:** the design-only Northstar eval now fails when an execution-ready reusable plan exists only in chat/UI without a persisted workspace/repo file.

## 2026-09-19 — Beacon returns to repo-grounded core prototypes

Change: `fix/beacon-core-prototype-20260919` (based on `4728ca5e1ffd04b434c58a9ba870297ede630f82`)

- **Old surface:** generalized local decision closure / concrete contrast, with a prototype treated as only an optional technique and materially different alternatives as an invocation prerequisite.
- **Current owner:** `beacon` builds one minimal, repo-grounded core prototype of a bounded feature intent or fault. A connected sketch, representative input/output, minimal implementation, or reproducer may express it; executable code is not mandatory.
- **Preserved:** caller-neutral/model-invoked routing, bounded scope, local artifact refinement, explicit return, non-authoritative output, and no production implementation. Known fault behavior can be represented while root cause remains unverified.
- **Responsibility boundaries:** selection/comparison/composition remain with the caller; factual closure with Unknowns First; Target judgment with AE; proof sufficiency with Verify. Evidence and questions support the prototype instead of replacing it.
- **Retired:** the generalized question/experiment-service interpretation and multi-candidate comparison as Beacon output; evidence-only or decision-only completion; requiring an invented ambiguity or complete root-cause closure before a useful core prototype. The stale `$prototype` route in Unknowns First's full-map reference now points to `$beacon`; the old invocation identity stays retired. No new Skill or protocol is added.
- **Evidence status:** focused eval specifications are updated, not a measured behavioral uplift.

## 2026-09-18 — Northstar persistent Taskbook + delta-only session handoff

Change: `fix/northstar-taskbook-handoff-20260918`

Northstar previously kept the current Draft continuous but treated Drafted Issue / durable handoff as the main transfer surface and explicitly avoided a default Taskbook. In material multi-task work this let session handoff absorb the full design, and the runtime wording also blurred “execution is authorized under Northstar context” with “Northstar itself continues implementation”.

- **Canonical durable surface:** material or cross-session Northstar work now persists as one Taskbook containing the current Draft, binding Decisions / Constraints / Acceptance, minimal material tasks / status, decisive Evidence pointers, last Northstar judgment, and next owner.
- **Session handoff:** reduced to a resume delta that points to the Taskbook. Architecture, full plan, Acceptance, out-of-scope and other durable content belong in the Taskbook and must not be duplicated into handoff or the next-session prompt.
- **Execution boundary:** Northstar owns semantic control, task dispatch and task acceptance, but does not execute implementation or low-level orchestration mechanics. Workers own implementation How and return result / Evidence.
- **Judgment boundary:** worker `done`, patch, test green or PR existence are submissions, not canonical acceptance. Northstar decides whether the material task satisfies Intent / Acceptance and updates the Taskbook; Verify still owns proof obligation and Evidence sufficiency.
- **Issue boundary:** Drafted Issue remains a tracker / external carrier. When a repo-local Taskbook exists it points to that canonical source instead of becoming a parallel plan.
- **Preserved behavior:** execution-ready remains separate from Human execution authorization; existing scoped authorization is reused without approval loops; later material clarification and Evidence only reopen affected semantics.
- **Retired semantics:** long-form handoff as a duplicate plan, session prompt as a copied execution spec, Northstar wording that implies it personally implements the authorized change, and worker self-report as sufficient task closure.

## 2026-09-16 — Northstar execution-ready ≠ execution authorization

PR: #99 (`fix-northstar-execution-authorization`)

Northstar previously used `executable handoff` for both semantic readiness and permission/transition to execution. That overloaded one term and could either start durable implementation after a design-only request or force a second approval after the Human had already requested implementation.

- **Current semantic:** `execution-ready` means the current canonical Draft is specific enough that an implementer need not invent material Intent. It is not semantic finality and does not grant execution authorization.
- **Authorization source:** recover scoped execution authorization from the Human request's meaning. Existing or later requests to implement/fix/change are reused without a redundant confirmation; analysis/design/review/evaluation wording does not authorize the named action merely because it contains an action word. Authorization stays bound to the requested object and action rather than expanding implementation into commit/merge/rollout.
- **Preserved behavior:** Northstar keeps Intent continuity through implementation and Evidence feedback; ordinary implementation How remains autonomous; material clarification reopens only the affected semantic owner.
- **Durable handoff:** retained only for real transfer across session/agent/environment or explicit requested handoff. A handoff carries the current Intent but does not invent authorization.
- **Retired semantics:** readiness as implicit execution permission, readiness as an automatic handoff to a synthetic Executor lifecycle, and repeated approval after authorization already exists.
- **Control-plane boundary:** Northstar does not start/pause/resume/retry execution or own progress. Compile can make material work execution-ready but cannot create authorization.

## 2026-09-14 — Prototype → Beacon

PR: #96 (`refactor/beacon-intent-shaping`)

`prototype` as a top-level Skill identity is replaced by `beacon` because the responsibility is broader and more neutral than the prototype technique itself.

- **Canonical owner:** `beacon` — caller-neutral, primarily model-invoked local intent concretization. It takes one bounded part of an already-understood semantic question and makes the material concrete difference inspectable.
- **Preserved behavior:** cheapest sufficient Core Path / Usage / Interface / concrete artifact; correction / Evidence returns to the original caller; the caller keeps semantic ownership.
- **Prototype after migration:** prototype/mock/minimal implementation remains one optional implementation technique inside Beacon. It no longer defines the top-level Skill identity.
- **Northstar boundary:** Northstar still owns complete Intent, composition, and final compilation. Multiple local Beacon artifacts do not compose themselves.
- **Caller migration:** Northstar, Architecture Evolution, Verify, and Unknowns First now invoke `$beacon` directly.
- **Removed surfaces:** `skills/prototype` and `evals/prototype` are removed after caller migration; there is no `$prototype` runtime route.
- **Invocation:** Beacon is model-invoked. Its `SKILL.md` does not disable model invocation, and `agents/openai.yaml` does not disable implicit invocation; model-facing trigger semantics live in `description`.

Focused behavioral contract lives in `evals/beacon`.

## 2026-09-11 — Recenter capability ownership around Northstar / Prototype / AE / Verify / Unknowns First

PR: #93 (`refactor/northstar-intent-replay`)

### Top-level Skill migration

| Previous surface | Status | Current owner | Preserved responsibility |
| --- | --- | --- | --- |
| `issue-shape` | **Moved / removed as Skill** | `northstar` | conversation/request → durable engineering Intent; Drafted Issue body/comments contract; tracker materialization; cohesive Issue granularity; durable correction fold-back |
| `intent-shape` | **Renamed / narrowed** | `prototype` | Core Path / Usage / Interface / disposable Prototype as the cheapest concrete reaction surface for already-understood Intent |
| `architecture-shape` | **Merged / removed as Skill** | `architecture-evolution` Target judgment | long-term responsibility / knowledge ownership, justified variation/layering, dependency direction, Target reuse/reopen conditions |
| old `northstar` difficult-intent + compile + outcome-judge surface | **Recentered / split** | `northstar` + `verify` + `architecture-evolution` | Northstar now owns canonical Intent; verification/proof judgment moves to Verify; structural forks move to AE; only earned material compile remains in Northstar |

### Replay clarification

Before PR #93, this skill repo did **not** contain a top-level `replay` Skill. DaVinci already had Replay in its harness as an executable verification system.

An intermediate version of PR #93 incorrectly materialized `replay` as a Skill and assigned it proof semantics. That structure is intentionally withdrawn before merge.

Final responsibility boundary:

- **Verify Skill** owns `claim → proof obligation → backend → Evidence → proven/false/unproven`.
- **Evidence** is the proof basis/artifact produced or consumed by Verify, not the top-level invocation surface.
- **DaVinci harness Replay** remains an execution backend that can produce behavior/equivalence observations/artifacts.
- tests/build/integration/runtime/data/profile and other project-local verification systems are peer backends.
- backend presence never defines the semantic claim or proof sufficiency by itself.

Do not reintroduce a Replay Skill merely because DaVinci exposes Replay execution capability.

### Why `verify`, not `evidence`

pstack exposes verification as an action/skill surface: `prove-it-works` establishes the engineering principle, and project-local `verify-<app>` skills drive the real application and capture Evidence. The useful invocation intent is **verify this**, while Evidence is the output/basis of that verification.

PR #93 briefly used `evidence` as the Skill name while correcting Replay ownership. The final surface is renamed to `verify` without changing the underlying proof contract.

Verify is a **capability, not a mandatory lifecycle stage**. It may be called before implementation to establish a material proof route, during implementation when proof premises change, or after implementation to judge realized results. Existing project-local verifier lifecycle contracts (for example Launch / Doctor / Drive / Capture / Cleanup) remain owned by those backends; Verify follows them instead of creating a second harness workflow.

### Northstar responsibility migration

| Previous responsibility/reference | Current owner / status | Notes |
| --- | --- | --- |
| `intent-shaping.md` — intent take, Human-owned choice, Goal/How framing | `northstar` **minus Goal layer** | Problem / Draft / Constraints / Acceptance / Decisions/Evidence remain; independent `Goal` is intentionally retired |
| `execution-compile.md` — material delta / Graph compile | `northstar/references/material-compile.md` | compressed to an earned path only when complex material dependency blocks a fresh Executor; no mandatory Taskbook/Graph |
| Graph → Evidence → affected dependency cone loop | `northstar` material compile | preserved; research/execution/review/verified Evidence only recompiles the affected cone, not the whole workflow |
| `outcome-judgment.md` — contract-first independent outcome judgment | `verify` | Verify starts from authoritative claims and judges proof as proven / false / unproven |
| `verification-trust.md` — false-pass / evidence sufficiency | `verify` | retained as real-artifact proof, source identity, cheap falsifier and sufficiency semantics |
| `material-decision-review.md` | **Split by owner** | contract/completion proof gap → Verify + Executor; new structural fork → AE; Human commitment → Northstar/Human; ordinary How → Executor |

### Pstack-aligned verification model

The verification responsibility is aligned to the same separation used by pstack:

1. state a checkable finish/safety condition before judging;
2. prove the real artifact instead of relying on proxies such as build green or agent self-report;
3. prefer an existing project verification harness; create new verifier machinery only when the project lacks a checkable path;
4. when proof cannot run or identity/oracle is not trustworthy, report `unproven` / inconclusive rather than rounding up;
5. skill/prompt behavior changes require blinded behavioral eval and are not proven by product Replay.

This repo exposes that responsibility as `verify`; project-specific backend execution stays outside the semantic owner map.

### Architecture migration

`architecture-shape` was removed as a top-level Skill, but its responsibility was **not deleted**. It is now the first internal judgment inside `architecture-evolution`:

```text
Target Architecture judgment
        ↓
Current → Target gap
        ↓
Evolution Program + real exits
```

The Target-vs-Program boundary remains mandatory: current implementation or Program convenience cannot define the long-term Target. Verify may check an already-adopted structural completion claim, but it cannot redesign the Target.

### Unknowns First scope reduction

The old Unknowns First full-map surface included several non-factual moves. Those responsibilities were deliberately redistributed:

| Old Unknowns behavior | Current owner / status |
| --- | --- |
| concrete sample / mock / prototype / "four directions" for reaction | `prototype` |
| intent interview / accepted-outcome or commitment decision | `northstar` / Human |
| long-term ownership / boundary / dependency options | `architecture-evolution` |
| proof plan / false-pass / whole-outcome judgment | `verify`; backend execution may use Replay/test/build/runtime as appropriate |
| implementation/build plan, reviewer checklist, buy-in doc, quiz | **No semantic Skill owner**; caller / Executor / PR may create these artifacts when useful |
| full-map handoff as a second SDLC | **Retired**; L3 now maps coupled factual unknowns / source alignment only |

`unknowns-first` now owns only factual map-versus-territory closure: repo/runtime/data/source facts, provenance, freshness, and source alignment.

### Intentionally retired semantics

The following were **not moved to another owner**. They were intentionally removed from the stable semantic model and should not be restored merely because old files contain them:

- independent `Goal` artifact / field / lifecycle;
- mandatory `Goal → Target → Taskbook → execution` chain;
- mandatory Taskbook or explicit Graph for clear Issues;
- mandatory independent verification ceremony after every PR;
- a second `intent.md → spec.md → plan.md` SOT chain;
- Unknowns First as a second end-to-end SDLC / handoff workflow;
- execution control plane / MultiCA as a semantic stage or reasoning owner;
- verifier/backend such as DaVinci Replay as a semantic Skill owner;
- top-level `architecture-shape` as a separate invocation surface;
- persistent Graph state / scheduler / manager protocol owned by Northstar;
- exhaustive decision ledger or mandatory material-decision review for ordinary implementation choices.

### Artifact ownership after migration

- **Drafted Issue** — durable carrier of Northstar Intent / intended change.
- **PR** — realized change, implementation How, implementation-local validation and review.
- **Prototype artifact** — disposable reaction surface; durable correction/Evidence returns to the caller.
- **Architecture handoff** — persisted only when independently useful; otherwise durable structural decisions fold back to the caller / Issue.
- **Verify result** — Claim + proof obligation + source/backend identity + material Evidence + proven/false/unproven verdict + owner routing. It stays with PR/review/verification by default; only durable contract/architecture corrections fold back to their semantic owner.
- **Replay/test/build/runtime artifacts** — backend outputs consumed as Evidence; they are not a second semantic SOT.

### Eval migration

Old eval directories tied to removed surfaces were replaced by owner-focused contracts:

- `evals/issue-shape` → `evals/northstar` + `evals/northstar-paired`
- `evals/intent-shape` → `evals/prototype`
- `evals/architecture-shape` + old goal-driven AE eval → `evals/architecture-evolution`
- old Northstar outcome/verification cases → `evals/verify`
- narrowed factual boundary → `evals/unknowns-first`

The paired Northstar scorer is retained, but now measures **Intent handoff quality** rather than verification. Changes to Verify/Skill behavior should use blinded clean-session behavioral eval; DaVinci Replay verifies product behavior, not whether this Skill design improves agent behavior.

### Reintroduction rule

A retired responsibility may be reintroduced only with new current Evidence that it has a stable semantic owner and an independent invocation reason. Historical presence or availability of an execution backend alone is not justification.
