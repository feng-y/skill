# Existing-owner assertion is not an execution receipt

Real observed failure after the session-status continuation pilot, 2026-12-31.
An audit reported that an existing EM continued delivery, and that the user
did not need to repeat authorization. The original result was still waiting
for a comparable natural observation. The authorized task was not complete.

Read-only verification of the actual calling session showed:

- 13:26:53–13:32:42 UTC: audit turn started and ended. Exactly one observed
  native delegation related to this audit was a read-only reviewer; the
  assignment did not transfer EM ownership or register a future wake. The
  outer report nevertheless asserted an active EM.
- 13:33:17 UTC: operator manually gave the existing session responsibility
  for the original work, and it became working. A subsequent native delegation
  was another read-only evidence reviewer, not a durable owner handoff.
- 13:36:35 UTC: native session stopped after rechecking the actual evidence.
  No valid comparable new observation yet; the old rate was not calculable
  on current samples. No wake/continuation registration receipt was found
  in the relevant tool calls. "Next time" in prose did not create scheduled work.

Actual source history and identifiers are retained privately; no raw project
records or paths here. A separate observation mechanism may detect the
qualifying future evidence; that does not retroactively prove EM was active
when the audit said it was. A live existing owner should not be duplicated.
Work waiting for a genuine external observation should not be marked complete,
and an unobserved future event cannot be manufactured.

The existing continuation candidate already demands real execution and evidence
receipts. This failure isolates a narrower judgment: a prior owner label,
historical assignment, reviewer receipt, or a prose assertion is not evidence
that the same authorized Goal still has an active execution owner or a real
registered wait. Verify current owner identity, native state or actual
continuation registration before relying on the do-not-duplicate branch.
If no such evidence exists, existing authorized scope can be recovered through
the native owner; without a supported wake, explicitly report the prerequisite
and lack of automatic continuation. Explicit audit-only and complete-goal
controls remain read-only and terminal respectively. This is an incident note,
not proof of a new runtime rule or formal adoption. Test the current baseline
on a real delayed local observation and genuine active-owner countercontrol
before adding or adopting another rule.
