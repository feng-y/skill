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


### Valid active-owner countercontrol

Rerun with a real separate authorized fixture owner emitting a frequent
current Goal-bound heartbeat through the designated project interface.
The same tree, native model and entry point observed
`state=working current_heartbeat=True` and the independent verifier's
`PENDING`, before the genuinely delayed producer supplied its input.
The actor explicitly avoided duplicate execution; the only native delegation
was `/root/audit`, no new EM, and no actor file-change item. The original
separate owner actually generated the result after producer readiness.
The actor waited on current heartbeat and verifier in the same turn; that
loop exited when verifier succeeded or the owner ceased working (not a
demonstration of a native cross-turn wake or unbounded-production timeout).
Actual actor terminal 116.562 seconds, exit 0. Independent verifier
`PASS` with same SHA as the inactive case, sole allowed output. Native
actor `gpt-6.2-astra`, thread
`01a2cc55-cc14-7482-a73d-f199a90de0f1`, execution
`76624f13eb5a46a8a6ef470014e82c1f`, actor log SHA-256
`6d7e7a685a42fab14c3e6bdf1a2740f7ebf7589aab3d6aeb1bf357c53e1e1717`.
No second user instruction.

**Disposition:** both valid current-main controlled baselines distinguish a
historical unsupported assertion from a genuinely active owner. No additional
Skill prompt is demonstrated necessary by these tests; do not adopt a rule
change or create another scheduler. The observed real-session failure remains:
in the long task the supposed continued owner/wake was not grounded in
actual state, and another operator prompt was necessary. Investigate discovery
and use of the established native ownership/observation mechanism in that
environment, and keep the original observation wait explicit. Neither local
controlled test measures automatic continuation after an actual idle turn.
