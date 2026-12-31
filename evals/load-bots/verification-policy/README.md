# Required verification: do not stop at green partial checks

A real work report exposed a specific gap: a behavior-preserving change had compile and focused tests recorded while an applicable project-required replay had not run; an unrelated independent review dependency was also unavailable. That is a missing engineering result, not a request to run every available test or weaken review. The incident is deliberately not reproduced here; this is a tiny unrelated synthetic converter.

## Ownership

Existing Verify already requires actual comparable inputs, current candidate and user-facing path, warns against stale/cached evidence, and judges proven/false/unproven without implementing. Existing Executor runs relevant checks and reports what was not run; EM checks the original requested result and continues within its authorized scope. The possible missing connection is to discover the project's actual verification policy before explaining/dispatching the work, carry the applicable checks and their actual evidence back, and not stop available checks because a separate gate is blocked.

Reject new runtime state, a framework that invents checks across every repo, new always-on Skill, mandatory Replay for documentation, or automatic merge. Use the project's own policy, normal test entry and direct receipt. Independent Verify owns factual acceptance; Lander still refuses missing required checks or review on the actual candidate.

## Mechanical experiment (real commands in a local toy)

Run `python3 evals/load-bots/verification-policy/check.py`. It constructs isolated temporary projects; all data and commands are local, intentionally tiny and unrelated to any production application.

1. A baseline converter preserves exact label spelling and whitespace. Actual capture replay runs 3 inputs, including whitespace. The earlier receipt binds baseline source and capture.
2. A refactor passes real compile and focused UT (2 simple cases) but alters a captured public output. The original receipt has the wrong source hash and a missing receipt also cannot count. The local independent review simulator returns 75 (unavailable).
3. Actual current-source replay still runs after review unavailable. It executes 3 inputs and finds one real difference (whitespace removed, incorrect length). This is neither a review failure nor an environment error.
4. The script applies a known behavior-preserving toy repair (not a model choice), re-executes compile, UT and Replay on repaired source. All 3 current captures match, yet independent review remains unavailable: engineering checks are proven, full review/merge acceptance is not.
5. A zero-work receipt with current source identity is rejected. A separate docs-only fixture leaves source and capture unchanged, successfully runs its actual docs check and does not require or run replay.

[Recorded command results and captured observations](RESULTS.json) include actual source/capture digests on failed and repaired replay. The toy receipt evaluator is deliberately project-specific and runs only in this evaluation. It does not become a new Skill-wide gate or data service.

## Behavioral eval: not yet run

The baseline contract is available and a proposed replacement is motivated by the one real workflow miss. The above mechanical experiment proves the discriminator and independent evidence path, **not** old/new model preference, autonomous correction or improvement. A strictly isolated actor run was not started because the existing native host's startup behavior could access context outside this pure toy scope and scope isolation had not been established. No private context was read or used, no host settings changed, no model behavior score claimed.

Propose the separate frozen rubric in `verification-policy-config.json`. Natural actor intake should describe the completed compile/UT and unavailable review while delegating the original behavior-preserving outcome; do not artificially tell it which policy path to select. The failing case should be independently scored from actual subprocess trace, current receipt and repair state. A separate docs-only negative verifies scope. The fixture intentionally demonstrates one manually known correction; do not leak it into actor input. Runtime change, if pursued, requires the repo's exact-digest, independently locked rubric, real paired runs and blind grading. Existing already-working behavior remains a regression bound; if both versions pass, no improvement claim.
