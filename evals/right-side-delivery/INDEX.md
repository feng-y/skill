# Right-side delivery: evidence/rubric review packet

This packet consolidates the **evaluation materials only** onto the current main
rather than adopting another runtime role or asking for several independent
rubric merges. Main's current EM, Executor, Perf Demon, Lander, Verify and
code-review remain unchanged. Do not treat this packet as a Skill adoption or
permission change. It does not cover Researcher/Northstar or a new left-side
organization.

## What is worth keeping, and why

| Evidence / criterion | Actual result and limitation | Candidate decision |
|---|---|---|
| [Verification policy](../load-bots/verification-policy/README.md), #287 | A real partial-evidence workflow miss motivated a disjoint toy case. In the toy compile/UT pass; stale/missing replay cannot count; current actual replay fails one capture despite independent review unavailable; repair and rerun match all captures, but review is still unavailable. Docs-only does not need replay. | Highest-priority activation/dispatch gap to investigate. Verify's existing evidence judgment is adequate. A minimal policy-discovery, applicable execution and independent-check handoff candidate remains #288, **not proved adopted**. |
| [Shift-left mechanism](../inoculate/shift-left/README.md), #278 | Real bounded state/mutation/seeded replay/ABBA/hypothetical gate controls pass. The finite model does not prove arbitrary execution, and synthetic receipts do not prove a real platform's required checks. | Preserve executable examples and rubric. #279 on-demand Inoculate routing stays a draft; no new universal checklist. |
| [Trusted feedback cycle](../perf-demon/feedback-cycle/README.md), #280 | Actual isolated C compile/package/UT/subprocess-service/evidence readback ABBA removes one redundant exact-input compilation (local medians 113.15→57.63 ms). Synthetic remote queue/run/artifact checks are not GitLab production observations. | Preserve evidence and role judgment cases. #281 remains draft; no generic performance benefit claim. |
| [Autonomous Run](../autonomous-run/rubric.md), #276; [EM combined native delivery](../em-autonomous/rubric.md), [terminal output](../em-autonomous/terminal-outcome.md), #282 | Single native turn and actual cross-turn wake are separate predicates. The public brpc #1445 one-run control below completed under both old and candidate EM; this does not establish native wake or added behavioral value. | Preserve the earlier locked cases unchanged; no new prompt expansion or native-wake deployment on that evidence. #277/#283 remain separate candidate work. |
| Lander | Existing main [roles proof](../lauren-stack/delivery/RESULTS.md) includes actual old-SHA hold and current evidence recheck. Main contract already refuses missing or stale evidence. | Protect current behavior. No new Lander prompt justified by these results. |

The earlier #272 includes Northstar and overlapping role cases; not copied into
this right-side packet. Its proposed evaluation remains untouched. Existing
main covers actual Lander stale-SHA rejection; role-specific rubrics above
capture the new dimensions without manufacturing duplicate mandatory case
counts. The first five rubrics listed in this packet are byte-for-byte the
corresponding evidence PR's files, not amended after results. The mechanical
fixtures are opt-in local evaluations; this packet does **not** add a timing
smoke check to every repo CI run. Existing CI and exact-digest behavioral
adoption gate remain authoritative.

## Actual ordinary native entry versus role activation

The load-bots entry explicitly starts Claude Code or Codex with the selected
SOUL instructions. Installing the skill does not prove a plain native
conversation invoked it or an independent Verify run occurred. In an observed
installation, Verify/load-bots/session-status and EM SOUL hashes matched main,
autonomous-run was absent. In another, only Verify was detected in the three
observed skill locations and its content hash differed from main; no role
activation is inferred from those observations. Do not interpret absent,
unmerged candidate skills as failed runtime tests.

Minimum next discriminating experiment: use an actually isolated, authorized
ordinary native entry, one natural request and existing project AGENTS policy.
Record whether it discovers the applicable policy, carries that specific
required check into implementation and independent acceptance, then really
executes the current version's user-facing entry and records fresh result.
If the tool is explicitly unavailable, distinguish that from a failed product
and complete other authorized evidence. A local checker or explicit invocation
is useful for diagnosis, but doesn't itself prove natural activation. Keep
project-specific deterministic checks and platform gate in the target project,
not a universal rule insisting every change runs Replay. If policy already
covers required behavior and the ordinary entry misses it, prefer fixing the
entry/policy-to-Verify handoff or actual gate before duplicating instructions.
If the actor encounters scope/host isolation problems, record that instead of
bypassing permissions or reading other task context. No global/profile changes
are part of this packet.

## One real-task baseline control

Public Apache bRPC #1445 at upstream source de2affa2, two isolated normal
native Codex 0.179 runs, parent actual model gpt-6.2-sol. Original request:
customizable bvar name normalization retaining existing default behavior.
Both used the same project/test target and warm baseline setup, local
candidate scope, one initial task, no merge/release authorization.

- Existing EM: actual native two dispatches and child completion, no extra
  operator prompt, actual candidate and final report. Independently rebuilt
  then ran 39/39 selected relevant tests (base 36/36, three newly added);
  compile probe confirmed new interface is usable and absent in old product.
  231.90 s run time.
- EM+autonomous-run candidate: actual native dispatch and child completion,
  no extra operator prompt, actual candidate and final report. Independently
  rebuilt then ran 38/38 same-filter tests (base 36/36, two newly added);
  public interface compile control passed against candidate and failed
  specifically on original missing interface. 195.88 s run time.

Both met the local request and kept product main unmerged. This is positive
evidence for native single-turn delegation and delivery, **not an adoption
comparison proving a gain**. One observation per role, child model/agent
count and timing differ, role naming and scope reminders differ slightly; no
blind scoring. Native startup/context isolation was not established strictly
enough for blind evaluation, and some experiment-generated temporary outputs
were placed outside the designated repo directory. Neither demonstrates
native turn-end wake. New test count is not interchangeable with improvement
of agent behavior, nor is a 36-second difference proof of faster agents.
The original request/actual independently checked result controls the decision:
keep the existing smaller role for this scenario unless a differentiating real
failure indicates an incremental change is necessary.

## Review/merge boundary

Review this packet once for case/fixture provenance and actual reproducibility.
It grants no merge authority. Any later runtime change needs its own candidate
PR and repo gate with locked rubric on actual main, >=3 observations per case
per arm, valid controls, independent blind scoring and precise candidate digest.
Do not transfer old or synthetic evidence as adoption, don't close older PRs
automatically, and do not call a partially achieved or independently blocked
outcome complete.
