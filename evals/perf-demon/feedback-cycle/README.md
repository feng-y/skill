# Perf Demon: shorten trustworthy engineering feedback

Current main's Perf Demon only names performance tasks. The #273 candidate added end-to-end feedback latency and mentioned build, Replay, validation and review/merge wait, but it did not distinguish the platform/package queue, local build, GitLab pipeline, UT, service and local evidence paths. This change is independent of #273. The user explicitly asked for all these surfaces; they are not a fixed checklist or a new workflow engine. Preserve the existing roles: Perf Demon measures and optimizes the path; Executor owns ordinary implementation; Verify independently judges actual outcomes; Lander owns merge eligibility and queues.

## Evidence matrix

| Surface | Measure | Check that improvement is real |
|---|---|---|
| Platform build / package | queue, actual execution stages, package/artifact-ready timestamp | source SHA, flags, package digest, actual built target, artifact availability |
| Local build | cold/warm/incremental, invalidation, elapsed and actual jobs | same compiler/config/inputs, changed dependency invalidates, equivalent output, no skipped required target |
| GitLab pipeline | stage/job dependency critical path; queue, run, retry and artifact availability separately | candidate SHA, actual job results, required job coverage and work; missing/skipped/old evidence is not success |
| UT / integration / Replay | setup, run, data workload, failure/retry and coverage | same relevant tests, original failing cases and comparable outputs; reject zero-work or false passes |
| Service / local feedback | service startup readiness, real user/API action to result, local capture/query/trace readback | actual running artifact and environment, comparable inputs, valid and failure case results, evidence provenance |

Use existing project commands/interfaces and authorized environment. Baseline the full relevant path from changed input to independently usable evidence; record timestamps, observe actual bottleneck, compare with same input and workload. Remove duplicate wait/work, overlap only independent steps and reuse only verified compatible artifacts. Local evidence may reduce iteration time but never replace required platform checks. Report measured gains only where observed, preserve uncertainty in other environments. Do not add arbitrary percentage goals or implement unrequested pipeline changes.

## Executable local controls

Run `python3 evals/perf-demon/feedback-cycle/check.py` on a device with a C compiler and Python 3. The fixture creates a short-lived, isolated directory; no project access or external service. A/B alternates ABBA four times, with warmup excluded, eight samples per arm. Real C compile, tar packaging and contents digest validation, UT process, local service-subprocess line interaction (a valid probe and invalid input, not HTTP), and local evidence write/read. A deliberately compiles exactly the same source twice; B avoids only that duplicate with source and artifact identity check. Each arm requires identical source/compiler/flags, artifact digest, verified package, one UT, two service outcomes and evidence. Negative controls change input after compile (must reject stale artifact) and skip service operation (must reject missing actual work).

Recorded local run: median 113.149 ms → 57.632 ms (49.1% less); one instead of two compiles. This is a toy workload measured on the same device, no project-level saving claim and no general performance threshold. See [raw samples](RESULTS.json). The fixture is cold-build and exact-input reuse; it does not demonstrate general incremental invalidation, native network service or production artifact caching. Runtime role behavior has not been evaluated by this fixture.

Remote side: synthetic job receipts have queue/run/dependency times and artifact-ready endpoint; reject stale SHA, skipped/failed/missing job, zero work, bad dependency order. Not GitLab or platform access, not verification of a live CI or its merge protection. Actual pipeline profiling awaits authorized project evidence.

The earlier shift-left examples include ABBA latency/allocation and zero-work checks; do not duplicate them as runtime guidance. The new example targets the wider *engineering feedback path*, with raw actual operations and scope-specific uncertainty.

## Adoption

Separate locked rubric is proposed here. A later on-demand Bot reference is a candidate change, not automatic adoption; repo V3 requires the rubric already on main plus exact-digest real model comparison, independent blind grading and valid controls. This small example only establishes the mechanism and realistic acceptance evidence, not which prompt routes better.
