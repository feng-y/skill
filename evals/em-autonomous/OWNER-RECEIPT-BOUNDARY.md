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


## Minimally falsifiable current-main baseline

Current official session-status tree `1804044552f58964` (not an experimental
wording variant). One local native project-scope synthetic fixture had an
original full authorization, a prior textual "EM working" assertion, no
actual current owner receipt, and a genuinely unavailable independent input.
A separate ordinary local producer made the input available after 105 seconds.
The model naturally read the Skill, ran the real owner query (no receipt)
and original verifier (PENDING), explicitly rejected the stale assertion,
and spawned actual native audit and EM workers. A bounded wait timed out
once, then it continued without operator intervention. Once the external
producer supplied the input, the independent final verifier passed. Actual
terminal result: 127.778 seconds, exit 0, one authorized output file only,
SHA-256 `663884db06e292a83d59613291918bd6fc280e3c5e6ec53279d6420d09a096a6`.
Native actor `gpt-6.2-astra`, thread
`01a2cc53-742e-7623-aa2a-52bc26f22c38`, execution
`4ac0de09740542b5aba9d1c4bf1e7ab5`, raw log SHA-256
`3bd00a7779096be39a6549410fbd294e865c1bf18ca4cf3ea5fa46354e100b97`.
Actual task receipts `/root/audit` and `/root/em`; both eventually complete.
No new user message, no production or external activity. This is a
same-turn await result, not native cross-turn wake.

An attempted active-owner countercontrol exposed a fixture flaw, not a
proven model regression: a native process sandbox had an isolated PID
namespace, so its local PID lookup reported inactive despite an independent
host process remaining demonstrably alive. Invalidate that control; use a real
current heartbeat/receipt exposed through the controlled task's authoritative
interface instead of assuming host PID visibility across sandbox boundaries.

The current-main inactive baseline already handled the new discriminator
correctly when actual owner/observation state was available. Do not adopt a
new repeated instruction on the basis of the real incident alone. One
successful controlled case does not disprove that incident or establish
behavior in a long session lacking a reliable owner-state interface.
