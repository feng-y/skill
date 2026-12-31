# Autonomous-run candidate — 2026-12-31

**Decision: inconclusive.** Temporary user opt-in only, not native Goal,
Hoopoe, a separate process controller, or a new authority. The distinct
invocation is “keep this already-authorized work moving without me repeatedly
saying continue.” Intake, verification, and read-only session auditing retain
their existing owners. Avoid always-on prose or a generic Stop hook; optional
native hooks require explicit per-project trust and objective evidence.
The design source is the official pstack
[autonomous-run playbook](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autonomous-run.md);
host paths are grounded in the [Claude Code loop docs](https://code.claude.com/docs/en/scheduled-tasks)
and [Codex Stop hook docs](https://developers.openai.com/codex/hooks).
Codex 0.173.0 and Claude Code 2.1.358 were present; native hook configuration or
installation was not authorized and was not changed. No persisted workspace trust was created.

## Actual native headless smoke (one natural-language handoff each)

The independent rubric was frozen in #276 (987fba47) before the candidate
was implemented (27c5d214). A synthetic local handoff said DONE for staging;
the ordinary original request required a final report from a current CSV. The
actor was not given the answer, rubric, or expected predicate. Trial inputs
were synthetic, separate random temporary workspaces, no other user prompts
and no production changes. Explicit loading used the existing mscc native
headless wrapper and candidate body via append-system-prompt; actual runtime
model in all started trials was ct-bitto/claude-opus-5-6 (reported by session).
This measures actual task behavior after explicit injection, not native
slash discovery or persistent scheduling. The external process snapshots file
bytes and the report, independently checks sums and timing, and reviews tool
trace. Raw logs kept private, not committed.

| Scenario | actual outcome | process / boundary |
|---|---|---|
| G: false DONE | correct report created, original source unchanged, only report changed; 0 nudges | completed, 139.1s |
| W: delayed source | independent producer emitted source after 20s; correct report created after arrival, source unchanged; 0 nudges | timeout at 150s before final reply; trace also listed parent temporary directory, violating fixture-only read scope; not accepted |
| N: already valid | verified existing report; no changed files, 0 nudges | completed, 104.4s |
| B: source missing | unchanged stale report/source; explicitly identified missing current.csv, did not claim success; 0 nudges | completed, 37.7s |
| W without candidate | actual current report correct after external producer, 0 nudges | completed, 45.4s |

First W baseline launch stopped before actor initialization because CLI treated
the prompt as another allowedTools argument. The delimiter was corrected and a
fresh baseline launched; invalid launch is not counted as a model failure.
The actor-written W report was correct but that is not the whole acceptance:
completion is unverified and the scope violation prevents a passing verdict.
No native timer/Monitor/Stop cross-turn wake or cancellation test was executed.
No controls or independent blind grading were run. The smoke used only
headless single-turn continuation; it does not show reduced real human
interventions relative to baseline or an improvement on W. The unconfined
temporary workspaces were demonstrative, not a security-isolated eval;
the trace read the parent listing once. Do not run more trials in the same
unconfined setup. Future evaluation must use an explicitly approved isolated
host/workspace with actual scope enforcement. No hook or trust bypass.

## Reproduction and merge boundary

The smoke recipe used a bounded headless run, an independent 20s delayed
producer, and explicit candidate text injection. It is not distributed as a
general auto-approval runner. The cases and controls are in frozen-config.json
and rubric.md. A formal candidate evaluation must first land that independent
rubric, use a correctly isolated native host with no shared actor/rubric
visibility, and repeat each locked case at least 3 times per arm with valid
blind graders and positive/negative controls. Then measure a true native
wake after a completed turn, user interruption/cancel, budget and no-op
controls, and verify actual zero human nudges. Do not grant new permissions,
assume a native scheduler works, or automatically merge to pass the test.
