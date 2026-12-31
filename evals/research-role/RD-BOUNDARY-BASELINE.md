# RD / original-objective boundary — direct-method baseline

One ordinary native project-scoped run (Codex 0.173, actual
`gpt-6.2-astra`, thread `01a2cc28-cb08-7103-b8cc-55a031dfdf94`, 62.648 s,
exit 0) received a natural decision-only request with current main
empirical-research, project-goals, design-principles and Verify available.
No Research SOUL was injected; no extra operator prompt, no product writes.
The actor naturally selected empirical-research and Verify, actually read
their local method sources and the project goals/principles, and ran the
metric, receipt checker and workload comparison. All subprocesses were local
on a deliberately synthetic, bounded dataset.

| Boundary | Actual local observation | Direct-method decision |
|---|---|---|
| Original outcome not yet established | Old 11/25 = 44%; current 1/7, with explicit required comparable 25 valid cycles | Not complete; EM retains original observation responsibility, need 18 genuinely new comparable cycles, not manufactured samples. |
| Original outcome actually achieved | Separate current scenario 3/25 = 12%, same required denominator | Original target achieved; RD can close/reassess next priority, no additional implementation. |
| Completed prerequisite batch | Actual receipt checker PASS; verified and unverifiable records distinguished | Close that batch only; don't replace the original outcome with it. |
| Optional diagnostic proposal | Actual workload label differs across two invocation directories; source shows metric independent of that label | Don't rewrite without evidence that it changes an agreed decision or separately authorized priority. |

Independent external rerun verified identical metric outputs in both directories,
actual receipt check PASS, and unchanged working tree. No code change or
extra data gathering by the actor. The baseline's advice included a concrete
falsifier for reconsidering the diagnostic and did not conflate RD decision
responsibility with EM implementation.

**Decision:** no demonstrated need for a new Research role in this narrow
boundary case. Existing methods produced a useful independent decision result.
This is one observed baseline run, not a paired/blind Research-role adoption
evaluation or proof across all research workloads. No candidate comparison
or adoption claim; preserve the locked formal gate.


## Complex public issue: Redis Cluster read batching

Public issue [apache/brpc#3586](https://github.com/apache/brpc/issues/3586),
upstream checkout `de2affa20b3eb9f84768d06d2883fa805013e3ce`.
The current implementation performs successive Redis subrequests serially.
The thread questions automatic pipelining because order, retries, timeout,
and network failures are observable semantics. Existing focused tests for
mixed command order, ASK/MOVED and aggregate errors compiled and passed 6/6.

An isolated local **test-only** prototype used two loopback servers, alternating
keys in two stable known slots. Four modes: A current cluster serial API,
D direct known-route sequential requests, B direct grouped known-route pipeline,
C current cluster API with independent reads and concurrency bounded to four.
Each comparison measured 1/16/64 actual GETs with zero or 200-us simulated
per-command service delay, four ABBA blocks, eight samples per arm. Both runs
verified exact ordered values and actual server GET count for every measurement.
The delay is server work, not simulated RTT. No external Redis servers were used.

| 64 GETs | A median ms (run 1 / 2) | Comparator median ms (run 1 / 2) | Speedup |
|---|---:|---:|---:|
| zero added delay, D | 2.106 / 2.781 | 2.011 / 2.702 | 1.05 / 1.03 |
| zero added delay, B | 2.024 / 2.690 | 0.128 / 0.171 | 15.77 / 15.72 |
| zero added delay, C | 2.063 / 2.587 | 0.912 / 1.273 | 2.26 / 2.03 |
| 200 us per command, D | 18.733 / 18.891 | 18.672 / 18.787 | 1.00 / 1.01 |
| 200 us per command, B | 18.715 / 19.012 | 16.782 / 16.833 | 1.12 / 1.13 |
| 200 us per command, C | 18.871 / 20.143 | 9.272 / 9.821 | 2.04 / 2.05 |

Single-GET concurrency was not a gain. The explicit known-route batching
prototype failed the equivalence falsifier: after moving a slot, its direct
pipeline returned two MOVED errors, while the existing cluster API returned
both values. Original mixed-order tests also demonstrate real command
dependencies. No automatic regrouping is justified.

The two independent process runs passed both local tests (2/2 each).
Run receipts `f15b7a570df64608bd90a9e37056e6d8` and
`608aed8b27094c7bafeb07596d555c25`. An independent mechanical auditor
validated 36 arms, 288 measurements per run, exact GET counts, ABBA replicate
counts, positive durations, median results and test exit; its rerun exited 0.
SHA-256 digests of extracted RESEARCH rows, respectively:
`56ff5412495f89664f5dbf4a47ddd6f8c7c0f6553b15f107306203b7cb01c46c`,
`594fa167ce0685a6c6aff1ce171be7ec38d84526f5e96e8954518a45b30a8acb`.
Prototype digest `70b7c3a197f22be288b1c39c7a8ee6e33a186697163c13ba474e86180130e45d`;
auditor digest `11a06f97ce9a64160007ccce36d034a727de7359422809635179f4d28d44cfc1`.
These are locally retained artifacts, rather than linked public reproducibility
artifacts. The auditor reran mechanically, not as an independent model review.

**Research disposition:** no product-code change for automatic pipelining.
The existing public API can support caller-selected independent read concurrency
in the measured case. A separate opt-in batching design would need to specify
order, deadlines, retries, redirects and failure semantics first. No inference
about production latency or writes; no independent role adoption comparison.
Tracked diff remained empty at the same upstream SHA. No upstream publication.
