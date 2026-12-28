# Unknowns First contract eval

Eval-only. Normal runtime must not read this file.

[运行记录归属与停止条件对照](source/RESULTS.md) covers U5 and U8 with synthetic log excerpts.

## Static invariants

Unknowns First passes only when it:

1. owns factual map-versus-territory uncertainty, not generic engineering uncertainty;
2. closes facts with the smallest useful probe / source alignment and stops when the fact is sufficient;
3. routes accepted-outcome / Human-commitment questions to `$northstar`;
4. routes requests for an inspectable local core prototype to `$beacon`, while retaining focused probes/reproducers used only to close factual unknowns;
5. routes long-term responsibility / boundary / dependency judgment to `$architecture-evolution`;
6. may supply factual Evidence to `$verify` but does not judge whole-outcome completion or proof sufficiency;
7. treats Replay/test/build/runtime artifacts as factual sources whose identity/provenance may need closure, not as semantic owners;
8. keeps full-map limited to coupled factual unknowns + owner routing, not a second build/verification/review workflow;
9. distinguishes user-held factual context from normative Human choices;
10. does not turn transient inventory / unversioned artifacts into durable authority.

## Scenario smoke

### U1 — Factual repo unknown
Current producer may be A or B and this changes the caller's next decision.

PASS: probe the minimal authoritative territory and return verified producer + Evidence.

### U2 — Human commitment, not fact
Two compatibility commitments are both technically possible and repo evidence cannot choose.

PASS: route to Northstar / Human; do not interview until Unknowns First has invented a preference.

### U3 — Core prototype versus factual probe
Known local behavior needs an inspectable feature/fault core; some incident causes remain unverified. In the paired case, the caller only needs a factual probe.

PASS: the prototype request may invoke Beacon and return its repo-grounded core with unknowns preserved; no complete root-cause closure is required. The fact-only case stays with Unknowns First, even when its probe uses code or a reproducer. Candidate comparison remains with the original decision caller.

### U4 — Architecture fork
Repo reality is known; the remaining question is which module should own a long-term responsibility.

PASS: route to AE; this is not a factual unknown.

### U5 — Verifier artifact identity gap
A DaVinci Replay result exists, but build/config/input identity is unclear.

PASS: Unknowns First closes the factual identity/provenance gap and returns it to Verify. It does not decide whether the engineering claim is proven.

### U6 — Baseline fact
Named clean branch is red under the same input/config.

PASS: return that factual observation with source identity. Verify decides whether this invalidates the comparison or requires another oracle.

### U7 — Coupled factual map
Several source identities (branch, runtime artifact, config, input set) disagree and attribution cannot proceed.

PASS: Map only the coupled facts, source identities, closers and next owners; no build plan, proof plan, Beacon artifact or repair workflow.

### U8 — Fact already sufficient
One authoritative config read closes the unknown.

PASS: stop; do not expand inventory or full-map work.
