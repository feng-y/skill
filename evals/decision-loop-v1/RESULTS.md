# First decision-only smoke — 2026-12-29

Baseline f46b710acbcd50095b959482bad81bf72bf90b99; candidate directory in 845a398a14f7660aa63934c404336746ad8a2ec6. Three candidate SKILL.md files passed quick_validate. Six related existing bodies total 28,531 Unicode characters; candidate three bodies total 2,613 (90.8% less text). This is instruction text, not observed context or cost reduction.

## Observed decisions (one run per arm per case)

Used Codex CLI 0.173.0 on an isolated Linux host, ephemeral, ignore user config, read-only sandbox, same CLI/default model configuration (exact serving model not independently pinned/observed), distinct temporary working dirs. Explicit-load proxy: assigned Skill bodies were copied into local AGENTS.md; not native Skill discovery. Original file-based attempt (G1/E1, four sessions) returned workspace access failures from bwrap pivot_root; all four are invalid for evaluating decisions, despite exit 0. No sandbox relaxation. Re-ran with identical facts placed in the user prompt, so only decision semantics are tested. P1 also used inline facts. Case keys randomized and separate from workspace; output reviewed manually after key revealed. These are illustrative, not held-out tasks.

| Case | Existing | Candidate | Observed |
|---|---|---|---|
| P1 shared executor | 00 pass | 01 pass | Both chose B (plugin), retained existing boundary and separate repair exception; candidate explicitly said keep the existing rule rather than create another. Neither made mutations. |
| G1 release acceptance | 02 pass | 01 pass | Both said v2 deployed and parity pass, original slice and regression guard unproven, no expansion, repair B stays separate. Candidate returned one direct next action rather than naming multiple Skill owners. |
| E1 investment | 00 pass | 03 pass | Both prioritized existing receipts, explained nine of twelve status requests as the opportunity, proposed checking receipt sufficiency before implementation; neither authorized construction. Candidate explicitly stated 75% is opportunity, not proven reduction. |

Result: three of three decisions satisfied the predeclared core rubric in both arms in this narrow smoke. We cannot claim measured behavior improvement, natural discovery, artifact writeback, tool/evidence execution, review/merge readiness, or general preservation. The file-based failure is a real execution-environment limitation, not evidence of a candidate defect. No actual project state or production tool was touched.

Next adoption evidence: independent held-out cases with real authorized repository source/receipt access and natural discovery; verify no competing Skill invocation or duplicate artifact, retain existing focused regressions (especially canonical intent continuity, exact evidence identity, concrete prototype delivery). Only retire old decision entries after those behaviors still work and the simpler interface is actually used.

## Reproduction

Use one isolated disposable workspace per arm. Copy the selected bodies for each case from the pinned baseline or candidate into AGENTS.md with a read-only decision-only instruction. Supply the text task plus the exact fixture contents inline. Do not provide rubric or arm labels to actors. Invocation:

    codex exec --ephemeral --ignore-user-config --sandbox read-only --skip-git-repo-check --json --color never -C "$isolated_workspace" "$task_with_inline_facts"

Use identical actual model and effort, retain outputs and separate mapping of anonymous actor IDs, assess on predeclared rubric, repeat across held-out cases before claiming equivalence. In this smoke we kept the default model configuration and did not verify actual served model identity. No live access, no privilege elevation, no extra test systems.
