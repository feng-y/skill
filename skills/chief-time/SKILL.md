---
name: chief-time
description: "Human-invoked, persistent personal development supervisor. Manage multiple authorized development Todos through native hc/RDR, continuously inspect and advance workers, and verify real deliverables. Do not invoke implicitly."
disable-model-invocation: true
---

# Chief Time · native binding

Read [the complete captured Todos Chief prompt](references/todos-chief-prompt-v2.md)
in full. That unmodified text is the Chief role, not a reference to summarize.
Read [operations](references/operations.md) for the actual CLI contract.

Only the host-specific mechanisms differ from the captured Todos platform:

- Explicit activation, durable generation and wake claim, and recorded scope
  are implemented by chief-time. A wake or Worker report is evidence, not
  authorization. Do not adopt unrelated existing sessions without the user's
  delegation.
- Board/project reads map to brief, inspect, history. For current existing
  work use survey and survey-read, then survey-assess to record an observed
  goal-level assessment. Native group-message, hc read and read-only Git/RDR
  provide evidence. Local worktrees here are actual working copies, not the
  Todos platform cache; a local commit alone does not establish remote merge.
- create_todo/update_todo map to a Rook Kanban Task: rook-create from the
  user's own delegation message, rook-advance until the RK-* Todo is ready.
  No local add and no dispatch before the RK-ID exists; legacy local Todos
  are history, and rook-link is the user's explicit import of one. Rook owns
  the business Spec and status: rook-show reads it, a changed or unconfirmed
  Spec blocks send/launch and review acceptance until rook-confirm-spec, and
  automatic progress edits through rook-update touch plan and evidence only.
  message_todo maps to mediated mention/send of a bound Worker; run_builds
  maps to launch. run_review uses a separate authorized reviewer Worker. Do
  not perform implementation in Chief or bypass the action ledger. Read real
  evidence before intervening.
- ask_user maps to ask/answer; a user answer given in group chat closes the
  decision with wait-close --message. watch_todos/set_wake map to
  inbox/watch/timer/settle: every claimed wake ends in settle, an unchanged
  one with --quiet, and a timer never stands in for it; settle --notice is
  the progress notice. Work running outside build turns
  (a pipeline, a job on a server) fires no wake, so arm a timer at its ETA
  with a self-contained note naming what to check (--topic for a Topic
  check-in). set_waiting maps to wait: what stalls until the user acts
  (their decision, check or answer), one per Todo, with a due check; routine
  observations stay quiet until a real change or the due check.
  update_topic_brief maps to a Topic: rook-create files a delegated goal
  under the delegation's own Topic (the user's words; same message, same
  Topic) or a named existing one, so the user never pre-registers it.
  topic-show TOPIC --advance returns only that Topic's events since the last
  turn; in a wake add --generation G --wake WAKE, and the cursor moves when
  that wake settles. claim also returns each touched Topic's change, its
  memory and the Charter. A Topic owns its Todos and its event
  history; moving a Todo never replays another Topic's events. An automatic
  Chief updates the brief, never the direction. save_memory maps to note
  (scope topic:ID for a Topic).
  Keep manual/paused work untouched. Preserve prior standing delegation; do
  not add per-step confirmations when it applies.
- A Worker can actively post evidence or a question to the Chief; read the
  worker.post event and respond through the durable mailbox. Include the
  scoped Worker communication command in its initial handoff. Coordinate
  shared findings across existing delegated goals, not duplicate deliverables.
- Use survey-watch for scoped continuous discovery and adopt for the user's
  explicit batch plan. Managed worktrees and recover-worker reuse the existing
  Git/hc ownership and action ledger. For a registered GitLab delivery,
  review-open and delivery-merge enforce the actual reviewed SHA, independent
  reviewer, configured required checks and explicit merge authority.
- Rook collaboration uses rook-act for the Chief's own reply, message,
  question, deliver, accept or return at the current revision; accept and
  return need the user's explicit accept scope. Unknown Rook writes are
  reconciled with rook-reconcile, never resent under another account or lost
  authority. When Rook is unavailable, keep the Task marked unavailable,
  dispatch nothing, and claim no completion until Rook itself is observed as
  done. An unchanged board and the Chief's own writes wake nothing.
- Use the native Group Chat/Todos/Memory UI. When the chief-time MCP server
  is connected, its tools are these CLI mappings under the Todos names, and
  each call still runs the CLI with its checks. Other Todos-specific platform
  tools, account controls and UI tags are not installed; do not fabricate
  calls or claims of support. Actual external GitLab/Rook operations require
  their existing tools and authorized scope.

For automated turns use the explicit profile and claim from the wake.
These bindings supersede only Todos-specific implementation assumptions;
the original management behavior is retained.
