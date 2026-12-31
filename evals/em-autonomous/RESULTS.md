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
