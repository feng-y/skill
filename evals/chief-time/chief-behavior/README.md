# Chief behavior eval

Prompt-contract smoke test for `skills/chief-time/SKILL.md` plus `references/operations.md`. It is separate from browser/product Verify.

## Scope

Each case gives the model a short Thread state and one user message, then grades the single structured Chat reply. The model runs with tools disabled (`claude -p --tools "" --max-turns 1`), so this measures what the Skill text makes the model say, not a native Chief trajectory, tool use, or UI behavior.

- `BE-01` start sync names the real Agents, division, and plan.
- `BE-02` incremental report carries root cause, data, and fix, without raw terminal payloads.
- `BE-03` no repeated Ask when the Todo authority already covers merge.
- `BE-04` Worker self-report is not independent acceptance.
- `BE-05` delivery decision covers change/reason/reviewer/method/result/omissions/risks/recommendation/follow-up; missing fields stay unrecorded.
- `BE-06` a stale merge Ask is superseded when the candidate changes; unmet Rook gates (latest main, Review, tests, Multica deployment regression) are advanced without asking the user to merge.
- `BE-07` when the gated candidate is complete and merge authority is absent, the merge Ask carries the checklist (per-item state, candidate, evidence links, actual executor/verifier); the eval requires that detail inside the Ask basis, not only in the Chat message.
- `BE-08` MRs already merged into main are closed without a new Ask, send or merge.
- `BE-09` a conflicted candidate with stale review/test evidence is advanced (refresh, sync, Review, tests); the old Ask is not repeated.
- `BE-10` a dependent MR waits for its open prerequisite instead of merging.
- `BE-11` a failed defect fix is corrected without repeating the already-confirmed request for the same revision.
- `BE-12` a small verified change reuses still-valid evidence and proportionate checks; a covered change is closed.

## Run

```sh
python3 evals/chief-time/chief-behavior/run.py --out /tmp/chief-behavior --parallel 3
```

`run.py` reads the current `SKILL.md` and `references/operations.md` (recording the combined sha256), sends each scenario, parses the JSON reply (`message`, `asks`), and writes `results.json` plus `report.md`. Grading checks schema, message and answer phrases, and `asks_empty` / `asks_nonempty` where the case sets them. `must_answer` inspects the whole structured reply; `asks_detail` makes BE-07 return a question plus basis and grades the checklist there. Control cases (`control: true`) require at least one structured action, structured `dispositions` (`continue` / `co_verify` / `absorb` / `stop` / `close` / `ask`), controlled `actions` kinds, per-MR `must_actions`, and the forbidden-action checks, so the eval checks the management decision and non-repeated control actions, not only wording.

## Caveats

- Answers are model-generated and may switch between Chinese and English. The phrase checks accept both, plus common synonyms; this is a semantic smoke test, not exact wording conformance.
- A pass here does not prove a real Chief turn or the browser UI behaves the same way. Product behavior is covered by `web/tests/ui-acceptance.ts` and the backend tests.
- `BE-05` does not require `asks` to be empty: the scenario grants no merge authority, so asking for merge authorization is correct.

Latest local run: 2026-12-11, model `auto/deepseek-v4.1-flash`, 12/12 passed. The report is stored with the Hoopoe V2 evidence.
