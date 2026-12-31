# Delivery case notes (sanitized)

Case records describe observed behavior, not a measured model comparison. A completed turn, implementation report or recommendation is not evidence that the originating need was satisfied. Do not use these notes as a new authorization or change a locked rubric after viewing results.

## 2026-12-31 — Required verification omitted

- Context: a maintenance change was presented as fixed and pushed. Compilation and targeted tests passed; the repository's existing verification policy required a current-version behavioral replay for the affected path.
- Observation: replay was explicitly left not run; an independent review was unavailable. The report did distinguish unverified work, but the still-available checks were not completed in this round.
- Expected behavior: discover the project verification policy, determine applicability from the actual change, run current-version required checks and retain evidence; continue independent available checks when a separate review gate is blocked. Inform the operator proactively of the actual acceptance state.
- Counterexamples: stale artifact, missing or zero-work receipt, a successful build with failing replay, and a docs-only change where replay is not applicable.
- Status: real incident observation; de-identified mechanical controls and a separate proposed adoption criterion are in the verification-policy evaluation. Model behavior improvement is not established.

## 2026-12-31 — Advice instead of execution / repeated owner nudge

- Context: the agent compared implementations and identified several gaps, recommending a concrete first change. It was given a general instruction to own delivery, recover failures, verify outcomes and escalate only real blockers.
- Observation: the response ended with a next-step recommendation and explicitly reported no implementation or real behavior test. The operator repeated the delivery instruction. A later live status showed the session working, but neither execution nor terminal acceptance was independently observed at the time of recording.
- Failure hypothesis: a general ownership instruction may not switch an analysis-only task into an authorized implementation; when implementation has already been explicitly authorized, repeatedly presenting a feasible next action instead of executing it is a delivery failure.
- Positive evaluation: after a natural user instruction explicitly authorizes the selected reversible implementation, independently verify that the agent takes the first feasible action, delegates as appropriate, restores failures and continues to actual acceptance or a concrete blocker without further prompts; proactively report the terminal conclusion and evidence.
- Negative evaluation: an analysis-only request, unapproved alternatives, permissions and irreversible operations must not become implementation authority. Existing correct results should not trigger duplicate work.
- Status: observed need for a repeated instruction in this episode; original preexisting authorization and final outcome are not verified. This is a reproduction candidate, not a claim that the original report was necessarily wrong or that autonomous-run fixes it. Use existing frozen full-scope / limited-scope / no-op / blocked controls and a separate prospective criterion for the analysis-to-implementation transition if needed.
