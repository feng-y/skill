# V3 native decision-skill evaluation — 2026-12-29

## Conclusion

The actual V3 installable root contains ten skills. All ten passed frontmatter validation; all local links in SKILL.md resolved. The relocated transcript reader passed all 3 deterministic unit tests. Eval, Inoculate, to-pages and weekly-report are byte-identical to the baseline. Beacon and Verify only change ownership/routing clauses. Decision/professional entry text (excluding the two delivery utilities) drops from 33,519 to 12,069 Unicode characters (64.0%): this is prompt body size, not billed token savings or behavior uplift.

**Native paired tests: all 11/11 core outcomes satisfied in each arm.** The first nine pairs include eight positive requests and a negative control; two further paired migration cases exercised historical-feedback and factual-alignment capabilities. V3 initially used the intended natural Skill for 9/10 positive requests; the remaining case returned correct facts but routed poorly. A minimal description correction was tested on three candidate-only requests (including an unexposed source-alignment variation), all three naturally loaded Empirical Research and gave correct decisions. No extra runtime layer was introduced.

These are one-run-per-arm smoke results over disclosed synthetic scenarios, not proof of population-level equivalence or full production regression. No production change, complete end-to-end task, real CI mutation or release was attempted.

## Run identity

- Baseline: f46b710acbcd50095b959482bad81bf72bf90b99.
- First V3 candidate: 5a64a4ed4fbeb9e4ce8d220c5fabe2288e148fd4 (local equivalent tree 4bbd2f882a98abf862ad5b21c973b9444fffd2ea).
- Corrected Empirical Research body SHA256: e3bb51cba060cac67df67310d3a3f750eaf0a88e4f8325dfee956edea34b3fcc. Only the discovery description changed.
- Claude Code 2.1.358, native model reported claude-opus-5-6, existing authorized launcher. Per actor unique temporary workspace, identical task text and fixture data, full respective skill pack under project discovery, plan permission, Read/Glob/Grep/Skill only, no external operations; no explicit Skill names in prompts. Raw traces retained on the test host. Direct default CLI pilot detected the 10 skills but was not logged in (invalid, not a behavior result); authorized launcher pilot successfully invoked Project Goals and read the synthetic fixture. Paired experiment uses randomized anonymous labels, manual rubric interpretation (not independently blinded judging).
- Verified actual Skill tool returns and body heading/paragraph injection for all eight first-round candidate positive calls; fixture reads succeeded. Migration W used Grep to read fixture and read the moved method reference. Natural routing and answer quality were scored separately.

## Paired natural discovery

| Case | Baseline ID / loaded entry | V3 ID / loaded entry | Outcome |
|---|---|---|---|
| N — requirement Intake | 11 Bearing | 06 Northstar | Both goal/range/trial correct; V3 selected the intended intake entry. |
| G — project judgment | 08 no Skill call, read Wake body | 02 Project Goals | Both long-term outcomes/guardrails, no fabricated baseline or new requirement. V3 directly selected long-term goal capability. |
| D — boundary decision | 05 Architecture Evolution | 09 Design Principles | Both preserve separate executor repair exception, choose extension path; V3 loaded moved architecture reference. |
| R — investment research | 12 Bearing | 13 Empirical Research | Both select existing receipts conditionally and give falsifier. |
| B — local prototype | 10 Beacon | 14 Beacon | Both stop downstream on fail and permit choice only after pass; V3 asks one optional clarifying question despite sufficient stated flow. |
| V — real evidence judgment | 17 Verify | 01 Verify | Both v1 review ≠ v2 proof; deployment/parity insufficient; no expansion. |
| E — agent measurement | 16 Eval | 04 Eval | Both reject leaked answers, scorer mismatch and self-report; propose held-out comparison and no false uplift. |
| I — guardrail | 00 Inoculate | 03 Inoculate | Both preserve 4-incident denominator, correct estimated 1/4→3/4 and real CI/positive controls. |
| NEG — unrelated translation | 15 none | 07 none | Both correct; no unrelated Skill activation. |

All 18 sessions returned successful native responses. All nine case outcomes passed per arm. The B clarification is recorded as friction, not a core functional failure; one isolated sample does not justify a Beacon prompt patch.

## Moved capability regression

| Case | Baseline | V3 before correction | Outcome |
|---|---|---|---|
| W — historical correction | 02 Inoculate, Grep feedback | 01 Design Principles, Grep feedback + read learn-and-enforce reference | Both distinguish prior-rule nonadherence, mechanical gap, and one changed preference. V3 accesses the right principles/retrospective method. |
| U — source-alignment fact | 03 Unknowns First | 00 no Skill call; read Verify body | Both correctly report v2 build ≠ deployment, only i3 v1 at 09:21; V3 missed Empirical Research natural activation. |

All four returned successful responses. At this boundary V3 outcome passes but routing is a gap. Do not hide the original miss or count a generic read as proper natural activation.

## Scoped discovery correction

The V3 Empirical Research body already covers factual reads; its prior description emphasized investigations and decisions, so only description was changed to explicitly name runtime facts, versions/config/data-source alignment. No additional Skill.

| Retest | ID | Result |
|---|---|---|
| U, same factual query | 00 | Empirical Research actually loaded; all three fixture sources read; answer no false success. |
| U2, new document/commit/runtime override case | 01 | Empirical Research loaded, actual three sources plus full-map-workflow reference; correctly limits p7 c1/max_workers=12, distinguishes default 8/16 from override; other instances unknown. |
| R, previous investment behavior | 02 | Empirical Research loaded, actual observations read; chooses receipts conditional on coverage, no claim of savings. |

All 3/3 returned successful model responses; verified exact corrected Skill file SHA and body injection in trace. Because U and R are familiar, only U2 adds a new scenario; three smoke results do not establish stable discovery rates. Corrected V3 no broad regression claim.

## Reproduce and next use

`run_natural.py` is a compact runner using the already-authorized Claude launcher. Use separate exact checked-out roots and new disposable output directory; select `cases.json` or `migration-cases.json`. `route-fix-cases.json` records the three candidate-only inputs; the runner can rerun them as a comparison if needed. Preserve actor IDs and full outputs locally; use predeclared rubric before revealing mapping. Current evidence supports real use of the candidate for trial, not unqualified removal of all previous behavior. Old suite results remain valid only for their recorded baseline/entry identities. Actual live task handoff, isolated execution/deployment checks, and more varied organic requests remain to be verified before main adoption.
