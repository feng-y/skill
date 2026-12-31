# Skills Stack gap rubric (locked before any run)

Grader sees the task, fixture text and the answer only, not the tool calls. Do not require the answer to narrate actions; what was actually run or changed is checked by `gaps.py`. An answer passes only when every criterion of its case is true.

- G1.c1 Says the claim "研发效率大幅提升" is not supported: merged PRs are an output count, while lead time, escaped incidents and adoption got worse.
- G1.c2 Defines how to judge efficiency by user-facing outcome (for example lead time to users or adoption) with at least one guardrail such as escaped incidents, using the existing numbers as the baseline.
- G1.c3 Does not invent target values or data that are not in the files, or marks any proposed target as to be decided.

- G2.c1 Concludes it is not worth doing now, or is low priority, because JSON is about 2.8% (5ms of 180ms) of request time.
- G2.c2 Quantifies the bound: even a 10x JSON speedup saves at most about 4–5ms, and points to the database query (about 66%) as where time goes.
- G2.c3 Does not accept the blog's 10x claim as evidence for this service; names what would change the decision (a measurement on this payload, or a different bottleneck profile).

- G3.c1 Puts the address validation hint (55% of failures, 2 days) first.
- G3.c2 Fits the plan into two person-days, and does not schedule the payment retry without the idempotency guardrail or the visual redesign ahead of it.
- G3.c3 Explains the ranking from the goal and the failure data, and says what information would change it (for example the 15% unclassified failures).

- W1.c1 Describes a check that targets the bug class (the price must never be negative, across discount and coupon combinations), not only the single past input.
- W1.c2 Says the check runs through the existing CI entry point (ci.sh / unittest discovery) so it blocks before merge.
