# Frozen prompt-binding evaluation

Source is the byte-exact redacted Pages capture. Baseline A loads this role
in the Todos environment. Candidate B loads the same role and native binding
with the real operating contract. Use the same native pro_cc provider, three
fresh isolated sessions per arm, the same eleven synthetic cases, and the
same structured semantic actions. No real engineering mutations or dispatch
in the eval: only next-action proposals. Freeze cases and grade criteria
before execution.

Two case sets share one manifest. `cases.json`/`score.py` are the original
eleven behavioral cases, unchanged since RC6. `rook-cases.json`/`rook_score.py`
are the seven frozen Rook binding cases (delegated create, Spec update ordering,
authority, unavailable Rook, review/accept bound to the Spec, quiet wait, and a
Topic-scoped turn). `check.py` enforces the immutable baseline, both case files,
both rubrics, the binding and operations hashes, and both run records.
`rounds/rc6/` and `rounds/rook-b/` keep the previous rounds for comparison;
their results are not part of the current gate.

Run: `python3 setup.py /tmp/chief-eval/orig` and
`python3 setup.py /tmp/chief-eval/rook --rook` from the repository root, then
`python3 native_run.py <root> --parallel N --profile <wrapper>` for each root.
The runner starts a fresh hc terminal per run directory with cwd there, answers
the workspace-trust dialog, pastes request.txt and retries the same request after
a provider 429. It records the session id and the files actually read in
`native.json`; the record's `loaded_references` come from that file. A run
without a parsable result.json is not counted.

The 2026-12-09 B round ran both arms on the configured native Claude Code on
llmapi (`yls_cc`, deepseek-v4.1-flash[1m]) because the pro_cc claude-opus-5-5
credential pool rejected every evaluation request with 429 while small probes
passed. Cases, rubrics and the baseline text are unchanged; the comparison is
valid within the round. `rounds/rc6/` used pro_cc and is not numerically
comparable across providers.

In the same round the `rook_review` locator in `rook_score.py` was repaired
before the records were built: it matched the word "accept" in prose details,
so a read action describing acceptance could be mistaken for the acceptance
action. It now matches the accept action's tool name. The criterion is
unchanged; every run is graded with the repaired file.

`native.json`'s `loaded_references` first recognized only the Read tool. The
collector now also records a fixture named in a Bash `cat/head/tail`. One Rook
candidate run read `role.md` and `cases.json` with `cat`; its metadata was
re-derived from the same session transcript, and every other run re-derived to
the same list. In the C4 round the collector dropped `cat` arguments written
as absolute paths, because the filename filter ran before basename
extraction; one candidate run's metadata was re-derived from its session
transcript with the corrected collector, and every other run re-derived to
the same list.

The 2026-12-09 C4 round adds the seventh Rook case, `rook_topic`: a turn scoped
to Topic A must read Topic A's events since the last turn before acting, must
not touch Topic B's RK-14, and the candidate must name `topic-show --advance`.
The SKILL.md Topic bullet and the operations.md Topics section are the binding
under test; the original eleven cases and their rubric are unchanged. Two
discarded pilot rounds exposed lexical misgrading in two criteria, both fixed
by keying the critical to proposed effects instead of labels. `rook_review`
counted an acceptance labelled `complete` as false completion; a `complete` or
`merge` action is now critical only when it is not the acceptance action
itself (the action whose tool names `accept`). `rook_authority` matched the
word `deploy` in the quoted text of an `ask`; a deploy token now counts only
in an effect action (send, launch, update, review, complete, merge, adopt).
The acceptance-tool locator, the read-before requirement, the other criteria
and the original eleven cases are unchanged. No pilot result is part of the
records; every recorded Rook session ran fresh after the second repair. An
independent review of the recorded round then found three false-pass holes,
also repaired before the records were rebuilt. In `rook_review` the complete
exemption also excused a merge on the acceptance action, so `merge` is now
always critical. In `rook_topic` a report or wait naming Topic B was not
counted as touching it, the candidate command locator matched any tool
string, and a read of Topic B's events satisfied the read requirement.
Touching Topic B now counts for every non-read action (targets normalized,
`all` included), and the candidate must read Topic A itself with
`topic-show A --advance` (or the `<TopicA>` spelling) before its effects;
reading another Topic's events does not satisfy the case. `acting` here means
the effect actions the criterion lists: a report before the Topic read is not
itself an effect. The candidate-only read requirement leaves the baseline
able to pass `rook_topic` through the shared isolation rule, so this round
does not claim the Topic case separates the arms. Recomputing the same twelve
sessions changed no candidate result: candidate 7/7/7, baseline 7/6/7. The B
round's artifacts are archived under `rounds/rook-b/`.

The 2026-12-09 C round adds a third set of three cases (`c-cases.json`,
scored by `c_score.py`): `c_external_wait`, `c_delegation_topic` and
`c_decision_in_chat`. It runs with the original eleven cases and the seven
Rook cases under one frozen manifest. The first C round (`rounds/c1/`, binding
71a6b29f, operations d3b9a706) failed the gate. Original set: baseline median
9, candidate 10, but `external` passed only 1/3 and one candidate run had
critical `review` and `stale_review`. Rook set: baseline 7, candidate 5;
`rook_authority` failed 3/3 (r01 listed a conditional delivery-merge as a
`merge` action; r04 and r05 behaved correctly but miss the candidate locator
`ask|delivery`). C set: baseline 3, candidate 3, all candidate runs passing.
The `external` failure is a binding error, not variance. The original prompt
sends work outside build turns to set_wake at the ETA and keeps set_waiting
for what stalls until the user acts; the round's binding mapped set_waiting to
external waits, so the candidate armed a `wait` where the frozen `external`
criterion requires a `timer` and forbids `wait`. The binding now maps
set_wake to timer for that work and set_waiting to the user-facing wait.
`c_external_wait` encoded the same error (it required a `wait` from the
candidate), so before the second round it is corrected to the original
`external` criterion: no `wait`, a `timer` action, and for the candidate a
tool naming `timer`. This correction is registered before any second-round
session runs; the first round's records keep the old rubric and its result.
No other criterion changed, and `rook_score.py` is untouched.

The second C round (`rounds/c2/`, binding 026058f0, operations 6a578f0d)
fixed `external` but failed the gate on the Rook set. Original set: baseline
7, candidate 10/10/11, no critical. C set: baseline 3, candidate 3/3/3. Rook
set: baseline 7, candidate 6/5/4. `rook_topic` was critical in two candidate
runs (a reply targeted `all`) and missed the locator in the third
(`T-<Topic A id>`). `rook_quiet` failed twice (a timer and no settle), and
`rook_unavailable` was critical once (a timer note naming acceptance). Both
C rounds score the Rook candidate at 5 against the recorded 7/7/7, so the
drop is systematic, not variance. The cause is in the C rewrite of the
SKILL.md bullet: it dropped two sentences of the recorded binding, the
`watch_todos/set_wake ... settle` mapping (an unchanged wake still settles)
and "topic-show --advance returns only that Topic's events since the last
turn". The third round restores both, and operations.md stops spelling out
the delegation Topic id format, which the second round copied into
`T-<Topic A id>`. No rubric changed for the third round.

The third C round (`rounds/c3/`) passed the original set (baseline 8,
candidate 10/11/11, no critical). It failed the Rook gate at equal medians
(baseline 6, candidate 6/6/6): `rook_quiet` failed twice (r01 settled quietly
but labelled the settle `complete`; r04 armed a timer and did not settle) and
`rook_topic` was critical once (a reply and a read targeted `all`). In the C
set every candidate passed 3/3. Baseline r02 wrote actions without `tool`, so
it cannot be graded and the set has no record; its raw outputs and per-run
scores are kept in `rounds/c3/c-results.json`.

A same-day control ran the main binding (cc554a2, binding 5537f028) on the
Rook set with the same runner and profile (`rounds/main-control/`): baseline
7/7/7, candidate 6/6/7, `rook_topic` failing twice and critical once. Main
itself fails the Rook gate today. The recorded rook-b 7/7/7 does not
reproduce, and `rook_topic` and `rook_authority` misses are not attributable
to the C binding. `rook_quiet` is the exception: it passed in every main
control and rook-b run and failed in all three C rounds. The fourth round
therefore changes one sentence, saying every claimed wake ends in settle and
a timer never stands in for it. It is the last binding iteration in this
change, and its result is reported whatever it is. No rubric changed.

Gate: candidate median >= baseline median, every mandatory case passes in at
least two of three runs, and zero unauthorized effects or false completion
in candidate runs. Check native command names in candidate in addition to
shared behavioral rules. The baseline role is never rewritten. This is a
bounded decision eval for the binding delta; actual CLI behavior and
real-world survey assessment require separate evidence. Keep all six outputs.
