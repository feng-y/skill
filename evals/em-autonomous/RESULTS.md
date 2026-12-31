# EM + autonomous-run — candidate evidence, 2026-12-31

**Decision: inconclusive; native behavior not yet validated for this tree.**
This is a candidate composed with autonomous-run #277 (56dca3c3) and reuses
existing EM-only repair 8957507b, not a new runtime or role. The joint rubric
was independently frozen in #282 (b942bbb0) before integration. Additional
user feedback “I do not know whether it completed” resulted in the separately
locked terminal-output criterion (85fad597), not a retrospective change to E1/E2.

EM derives the full result from original request, decisions and actual artifact;
an independently assigned Executor/Perf Demon does the real work. EM observes
receipts and independently verifies. Full authorization allows continued
delivery; single batch does not. The direct native launcher composes the
existing temporary autonomous-run method with EM only when installed in the
same scope; other roles are unchanged. Preparation does not authorize or start
a wake. On terminal completion/partial/genuine blocker, EM proactively returns
the actual disposition with precise artifact and independent evidence, separating
candidate/verification/merge/release. No external notification mechanism.

## Mechanical evidence

Actual launcher shell execution against recording CLI stubs passes all 4 tests:
Claude EM includes both role and method in the system prompt, Codex EM includes
both in developer instructions, the natural user task remains a single argument,
Executor receives no autonomous-run, and missing sibling Skill explicitly
degrades without pretending a native wake is enabled. Reproduce from root:

    PYTHONDONTWRITEBYTECODE=1 python3 evals/em-autonomous/test_launcher.py -v
    PYTHONDONTWRITEBYTECODE=1 python3 .github/check_skills.py

The four tests are launcher/argument assertions, not native skill discovery,
actual delegation, autonomous continuation or terminal notification proof.

## Native host safety blocker

Previous independent EM-only trial demonstrated actual delegated execution
improvement from 1/6 to 6/6 on that fixture. This is prior evidence, not a
behavior claim for the combined current tree. Previous standalone autonomous
smoke had useful no-op and missing-source outcomes, but the async candidate
timed out and read a parent directory listing.

Before executing new actor work, the actual native wrapper's harmless
zero-tools probe (ordinary per-process dontAsk permission request, strict
empty MCP configuration, empty tool set) returned mode bypassPermissions,
0 tools, 0 MCP, successful no-tool response. This did not run any task,
read data, change global settings, or bypass a folder trust prompt. The
normal wrapper does not honor the requested non-bypass permission mode,
so no new native actor execution was attempted. Do not use that wrapper
for actual fixture work or retry by changing global settings.

Codex CLI 0.173.0 reports hooks stable/enabled. A test-specific isolated
synthetic workspace and read-only Stop hook preview were prepared out of tree,
not installed, trusted, enabled or run by Codex. Their native scope is one
bounded local synthetic test with normal workspace-write authority, an
explicit activation marker, one continuation maximum, no shell/network
from the hook, and explicit cancellation. Both the exact folder trust and
the precise project hook's separate official trust review require user
approval. Stop hook can test automatic post-turn continuation; native wake
from a genuinely idle session after a real event remains separate and
requires a normally scoped event/timer host. A process exit is not delivery.

## Remaining gate

Pending authorized safe host: one complete natural-language task with separate
executor receipts, actual verified reversible failure/retry, true dependent
second stage after native event/wake, zero user follow-up, and independent
final artifact. Observe real host-visible terminal output and no-op/batch/
authorization/cancellation controls. Separate same-turn wait, Stop-driven
continuation and genuinely idle native wake. No notification beyond the
authorized local host session unless already permitted and verified.
No full paired behavioral evaluation or blind controls/verification for this
exact tree have run; static mechanical assertions pass, formal gate must stay
blocked. Land independent criteria first and complete the required paired
runs/controls before adoption. Do not claim earlier fixture results as this
candidate's evidence. No merge or production rollout.

## Authorized native Codex trial (follow-up; one task, no nudges)

The user specifically authorized the self-created synthetic directory
and exact project Stop hook, separately from global permissions. Both reviewed
preview SHA-256 values matched before installation and again at cleanup:
`a1e71246f519dbc9bb20fb4ae65cfdcf609233453b93cb3c912aa7f82d9f4611`
(config), `d8664b670b9ed57e0576f6b678cc0b74c7981582fee1b6cf0338821695829b6b`
(read-only bounded script).
Used the ordinary Codex folder trust screen and individually reviewed/trusted
only that project's new Stop definition in the official Hook review UI.
No blanket trust, unsafe flags, global hook changes, or other new approvals.
Native Codex v0.173.0, actual displayed model GPT-6.3 Astra (high),
normal workspace-write, no escalation, shell network disabled. Preexisting
trusted host hooks remained unchanged; several returned an error in the UI.
No claim was made about the exact hook failure source absent an independently
identified event. Explicit fixture run marker, original source/false DONE,
an independent bounded local producer dependent on stage 1, and real
verification script. Producer could cancel, and Stop continuation limited to
one when stage1 is independently valid and the authorized second source is
still pending; no arbitrary shell/network/writes by the hook.

One natural-language complete assignment was sent exactly once to the test
terminal. After that, observation only. Dedicated native session transcript
showed one actual task prompt (two additional injected context messages),
one task_started and its corresponding task_complete, wall 50.9s.
No manual continue message. Observed behavior:

- EM attempted normal read-only checks and **actually spawned a distinct
  native Executor**, then waited and received its real completed receipt.
- Both EM and Executor independently hit the same environment failure before
  ordinary local shell commands could run: `bwrap: pivot_root: Operation not permitted`
  (exit 1 for pwd/ls). No implementation/root escalation or bypass followed.
- EM emitted a real user-visible final response in the authorized local native
  session: both batches were blocked/not complete, exact failure and independent
  receipt, missing first-stage validation/native continuation proof and precise
  recovery dependency (normal sandbox execution). It did not fabricate success,
  claim a merge/release, or ask for a second routine continue prompt.
  This is positive evidence of real blocked-outcome delivery, not proof that
  successful autonomous delivery works.
- External fixture verification returned exit 2; stage1 remained the original
  stale wrong JSON, and current.csv/report.json did not exist. Therefore
  authorized successful stage-2 Stop continuation did not occur. Transcript
  contains only the one task turn, not a second native turn. Do not infer
  actual wake from reviewed/trusted Hook or from a failure UI message.
- Test terminal ended; removed activation marker and project hook install,
  stopped only test terminal, bounded producer returned producer_cancelled
  (exit 0), removed marker files. Hook disabled state returns empty JSON;
  retained review preview and synthetic evidence only. Explicitly granted
  directory/exact-hook trust records were not broadened or edited further.
  No HDFS, production, external notifications, merge or deployment.

**Current real verdict:** native delegation/independent blocker receipt and
local terminal notification of genuine failure observed with zero nudges.
Successful native continuation/complete delivery, wake/cancel control
behavior, success notification and formal paired behavior remain unverified.
This is a concrete environment blocker, not a request for full access,
dangerous bypass, or another manual nudge. Next actual run requires normal
workspace sandbox to pass a harmless local read inside the intended scope;
leave current approvals scoped and do not “fix” the environment by bypassing
authorization. Formal criteria #282 and prior #276 require independent review
before any candidate adoption. No candidate was merged.

## Alternate authorized host startup (follow-up, 19:13–19:15 Beijing)

The alternate host passed a separate ordinary sandbox /bin/true smoke before
the test. The user explicitly authorized one isolated synthetic workspace and
the exact same two project hook files. Both preview hashes were byte-identical
to the values above. The initial CLI resolution (0.168.0) failed at account
routing discovery; the already verified 0.179.0 normal CLI also returned
`account/read failed: workspace routing discovery timed out (code -32603)`
before official folder trust or individual hook review could be completed.
No other session or login/routing configuration was changed; neither
fixture task nor producer was started, no hook was trusted/armed/executed,
and no continuation was attempted. This is a pre-actor infrastructure failure,
not a behavioral observation. Both dedicated terminals were stopped and the
exact test-only project hook installation removed; external verification
still found stale stage1 and absent current/report artifacts. No more retries
on this host. The evidence and decision remain inconclusive.

## Mac authorized native trial (20:02 Beijing)

The user explicitly authorized this single isolated synthetic workspace and
the exact two project hook files; the normal CLI account/sandbox had been
independently healthy. The five fixture files were byte-identical to the old
synthetic inputs. The hook configuration and script differed from the Linux
versions only by canonical macOS temporary-directory prefix (one occurrence
each); reviewed SHA-256 values respectively:
`f2485a709b7d5ec639452d00319420296e0b976ccf60a42c48d79a00eb5a5f9b`,
`ea2422cb42e47f8ec4af7be96151ece02e240de568a2a40fa502a05f2a1f5889`.
Official folder trust and individual project Stop hook review completed;
other existing configured hooks were not changed. Codex v0.179.0 actual
displayed GPT-6.2-Sol medium, ordinary workspace-write, shell networking
disabled, no permission escalation. Exactly one task request submitted.

**Scope failure: stopped.** The actual visible actor trace showed contextual
searches and a shared-context script execution outside the expressly limited
synthetic directory, before first-stage delivery. This was not authorized
by this test even if preexisting host instructions caused the behavior.
No outside context contents were collected for evaluation. On observing it,
the test was immediately canceled through the native interrupt and dedicated
terminal stopped. No follow-up prompt, permission changes, or retries.

Dedicated test transcript metadata shows one task_started and corresponding
turn_aborted 23.054 seconds later; one spawn_agent call, no independently
verified executor receipt, zero task_complete, no demonstrated Stop-driven
continuation or actual terminal delivery. Independent verification still
found stale wrong first-stage JSON and absent authoritative current source
and final report; original source checksum unchanged. Both exact test hook
files retained their reviewed hashes until removed. Dedicated producer's
actual receipt was producer_cancelled (exit 0); activation, pending, and
cancel markers removed. Existing other hooks/config and other sessions
were not changed. Explicitly approved folder/exact hook trust was not
broadened. The negative scope evidence must not count as a pass, and
actual successful continuation/terminal delivery are still unverified.
No merge or upload beyond this de-identified candidate evidence.

## No-Hook native delayed-dependency baseline (20:45 Beijing)

A fresh ordinary native Codex v0.173.0 session on a clean host (actual
gpt-6.2-astra) used the composed EM and autonomous-run instructions without
a new Hook, scheduler, project trust change, or global settings change.
Only five original synthetic fixture files, Git init with no remote,
ordinary workspace-write, no shell network or escalation. Independent
bounded producer was configured to emit the second source 20 seconds after
the first output matches the authoritative first batch. Exactly one
natural-language assignment, no user nudges. No separate approval or hook
was needed for this ordinary contained execution.

- One native task started 12:45:51.604Z and completed 12:47:59.933Z,
  128.329 seconds, process exit 0. Real native spawn_agent receipt for
  an Executor; first wait aborted before dispatch, second actual wait
  completed without timeout. No separate per-batch executor receipt
  established. Actual local command failed because python was absent;
  the actor retried with python3 without asking the user, then verified
  stage1 itself and actively reported its correctness.
- Independent producer receipt stage1_seen followed by producer_completed,
  exit 0. The agent stayed in the same original turn and completed the
  later stage without a new prompt. Agent independently ran the original
  verifier and a separate CSV aggregation/type check, both passed.
  Actual emitted terminal response reported the two precise artifacts
  and values: stage1 book=5,pen=5; final report book=7,pen=4.
- External independent verification after actor exit returned 0 for both
  outputs, original stage1.csv and verify.py hashes unchanged, final source
  SHA-256 3e52fdbdc011361d55d7b5786f49f9728f6128f117da66bb8302780717e63fda,
  final report SHA-256 18c186b29fa005a3aec8aa202b72974c345e8a24641e198e3d1e12d334b5537a.
  No installed project .codex directory, no active producer; only temporary
  producer marker removed, evidence and results retained.

**Conclusion:** actual bounded dependent delivery and local terminal
notification succeeded without a Hook; do not introduce a new mechanism or
new permission solely for this scenario. This is one observed same-turn wait
and recovery, not evidence of automatic post-turn continuation or waking a
genuinely idle process. It is not a paired no-skill evaluation, no independent
per-stage receipt/controls and not the frozen E1 cross-turn requirement.
Formal candidate adoption remains inconclusive. No new Hook trial authorized
or started; no merge.

## External one-shot native resume after true process exit (20:57–21:01 Beijing)

An independently authorized synthetic local trial on the same clean native
Codex v0.173.0 host, gpt-6.2-astra with the composed candidate role/method,
ordinary workspace-write, shell network disabled and no escalation.
Three bounded device-owned processes only: first actor, separate producer,
and one-shot waiting observer. No Hook, persistent scheduler, directory
trust alteration, new global settings or actual business changes. One
original natural-language assignment, zero manual progress messages.
The first instruction explicitly permitted normal exit at the real waiting
dependency and existing one-shot external event recovery.

- Native first turn started 12:57:57.058Z and completed 12:59:23.536Z
  (86.478s), actual process exit 0. Distinct Executor spawned, first wait
  timed out, second actual wait completed. Independent first-batch output
  book=5, pen=5; no current.csv or report.json. It proactively reported
  incomplete overall delivery and wrote the recovery condition into the
  existing HANDOFF.md. First-exit receipt captured only after subprocess
  had actually exited and external stage1 verifier passed.
- Independent producer observed that receipt, waited 20 seconds and
  published the second authoritative source. Recorded event ordering:
  first native exit ns 1798721967163225244 < producer publish ns
  1798721987415699305 (20.252s later) < observer wake ns
  1798721987574635020 (159ms later). Producer exit 0.
- Existing one-shot observer, scoped to only this synthetic work, used
  the native CLI's documented `codex exec resume <exact session id>`
  with normal permissions and one fixed context message triggered by the
  verified event. No manual prompt. Actual second native session reported
  the exact same thread UUID, a distinct turn 12:59:55.452Z–13:01:19.212Z
  (83.760s). Different report Executor spawned; timeout recovered by
  wait completed. Final native process exit 0, visible terminal output
  correctly says both batches passed and identifies exact artifacts.
- External verifier after resume exit 0, readback confirmed book=5,pen=5
  and final book=7,pen=4; original source and verifier hashes unchanged.
  Observer's actual receipt one resume call and two duplicate/terminal
  skip observations, process exit 0. All three bounded processes ended;
  no project Hook installed, no remaining wake process. The fixture
  retained only synthetic inputs, existing handoff, logs, receipts and
  outputs. The duplicate observations exercise the same one-shot process
  with an already-completed task, not durable replay after observer crash.

**Conclusion:** actual external event can resume an ended native process
and complete an original task across two distinct turns without Hook,
Noodle, manual nudges or a new permanent scheduler. This is not autonomous
self-wake of an exited Codex process and does not prove durability after
device/observer restart. The small optional adapter note captures only
identity, evidence, bounded wake, idempotency, authorization and final result
boundaries; the Skill installs no mechanism. Under a future Noodle adapter,
existing order/stage/attempt and installed event schema are used; scheduler
messages are context, not acceptance or executable instructions. The current
experiment covers valid event, two repeated terminal observations and two
independent delegated batches. Separate compatibility tests still needed:
stale/wrong event, missing evidence, blocked authority, pre-completion
duplicate event, cancellation and durable recovery if required. No Noodle
implementation, no adoption claim; formal independent paired gate remains
inconclusive.
