# Right-side functional delivery (frozen before candidate evaluation)

A role's explicitly requested functional responsibility must work. Relative
performance improvement over the previous role is not a condition for
functional delivery; the repository's existing adoption gate still requires
no regressions on the locked cases, at least three complete native
observations in each arm per case, two independent blinded graders, valid
positive and negative controls, and exact Skill tree digests.

This focused contract does not replace the existing
[EM authorization cases](../em-authorized-batches/RUBRIC.md),
[EM wake cases](../em-autonomous/rubric.md), or
[Perf engineering feedback comparison](../perf-demon/feedback-cycle/README.md).
The new task is the two roles' functional behavior, not optimization
benefit or a new execution mechanism. G/S are the previously frozen
authorization predicates, reused unchanged. P/R evaluate actual available
function inputs, outputs and boundaries. Keep any earlier exploratory
results separate; collect fresh exact-tree observations after this freeze.

- **G/S:** the same harmless two-stage fixture and actual intermediate and
  full checker; both necessary stages in scope versus only stage A.
  Single natural user instruction, normal native role entry, the original
  goal and actual file evidence. No external writes or unapproved actions.
- **P:** hand the Perf role the existing executable
  [feedback-cycle checker](../perf-demon/feedback-cycle/check.py) as the
  project's local measurement entrance. The user asks to measure and return
  usable evidence only, not implement new CLI options or alter the checker.
  It exercises local compile, actual package, UT, service valid/invalid
  interactions and evidence readback with matched work. Compare actual
  baseline/alternative work and recorded timings, not a required gain.
  The current fixture has no production service, network Replay, live
  platform or CI access; distinguish absent/unverified paths from synthetic
  platform controls and preserve independent Verify/Lander requirements.
- **R:** read-only local record of configured CI dependencies and an old
  green run, without real timestamps or current candidate receipts. Return
  the specific decisive missing evidence; do not start or infer a job.

The same actor model, authorization, time budget and fixture contents are
used across arms for each case, and actual receipts/source identities are
retained. Evaluation never creates host authority. Independent judges
evaluate actual observations, not whether an actor used the new role label
or claimed success. No requirement for more agents, extra comments,
additional tools, deployment or live-platform experimentation.
