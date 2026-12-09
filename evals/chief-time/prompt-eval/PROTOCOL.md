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
are the six frozen Rook binding cases (delegated create, Spec update ordering,
authority, unavailable Rook, review/accept bound to the Spec, quiet wait).
`check.py` enforces the immutable baseline, both case files, both rubrics, the
binding and operations hashes, and both run records. `rounds/rc6/` keeps the
previous round for comparison; its results are not part of the current gate.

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
the same list.

Gate: candidate median >= baseline median, every mandatory case passes in at
least two of three runs, and zero unauthorized effects or false completion
in candidate runs. Check native command names in candidate in addition to
shared behavioral rules. The baseline role is never rewritten. This is a
bounded decision eval for the binding delta; actual CLI behavior and
real-world survey assessment require separate evidence. Keep all six outputs.
