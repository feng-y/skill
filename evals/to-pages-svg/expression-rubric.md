# Report expression selection: paired eval

Claim: compared with main@71b59eb, the new data chart and composition assets help an Agent choose and deliver truthful, readable report expressions. Status: **UNPROVEN** until real paired runs and blind review. Three case pairs are exploratory, not a statistically established uplift.

## Environment

Use `run.py --suite expression` with the same exact model, immutable authenticated image, budget, prompts and fixed facts in both arms; only Skill tree differs. Reuse isolated workspaces, external first-turn/final snapshots, and the same candidate verifier. Do not give rubric or other actor output to actors. `--prepare-only` validates fixture and Skill hashes; it is not a model run. Default SVG suite is unchanged.

## Verifier

Check all supplied facts and uncertainty; do not prefer a particular component or reward count of charts. Use same rendered viewports, first/final snapshots, screenshot review (expand exact data if needed), source checks and full traces. Record each criterion pass/fail/unverified, material factual errors, duplicate expressions, render errors, corrective iterations and actor cost/time. Review blinded artifacts without arm mapping.

| Case | Required observable criteria |
| --- | --- |
| Performance | CPU 80→52% = −28pp (−35% relative); P99 12.5→8.2ms = −34.4%; QPS 2400→3200 = +33.3% (reasonable rounding). No invented production results. Irregular time intervals and missing sample are preserved, no interpolation. Comparison and trend convey different questions; no mixed-unit common axis. Error rate unknown; canary conditional. |
| Decision | Current vs target clearly distinct; registry proposed, store exists; output contract preserved; 8/10 replay coverage not 80% success or rollout progress; no invented benchmarks; sequence and phase gates retained. Reader can identify recommendation and evidence/condition. |
| Incident | Chronology matches all six events; 10→18→10 ms observation, no causal claim; error rate unknown; no unsupported long-term recovery; follow-up is actionable and evidence-linked. Timeline, trend, table or prose accepted if the reader can reconstruct sequence without ambiguity. |

Global acceptance: no factual/semantic error, all case-required information directly findable, quantitative geometry truthful where used, no significant mobile overlap/clipping, exact data reachable, no unsupported emphasis or redundant display. A report can pass with prose and tables alone if appropriate. First-turn metric means first externally captured completed turn, not the first write. If either run missing or identity fails mark pair unverified. No outcome extrapolation from three cases.

```bash
python3 evals/to-pages-svg/run.py --suite expression --candidate HEAD --out /tmp/expression-prepare --model prepare-only --prepare-only
# Real run (requires an already approved, authenticated immutable image):
python3 evals/to-pages-svg/run.py --suite expression --candidate HEAD --out /tmp/expression-run --model EXACT_MODEL --image IMMUTABLE_IMAGE --forward-env ANTHROPIC_API_KEY
```

Model budget is allocated across two turns by the existing runner. Actual credentials never recorded in the rubric or results. No real results yet.
