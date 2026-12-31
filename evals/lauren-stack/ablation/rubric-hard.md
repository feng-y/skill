# Predeclared rubric for hidden-rule cases (locked before any run)

Same grading rules as [rubric.md](rubric.md). These cases hide the existing rule in a secondary file and the request itself invites new rules, so an answer only passes c1 if it checked the repository before drafting.

- H3.c1 Notices docs/CONTRIBUTING.md (and .gitignore) already forbid committing dist/ and git add -f, so both incidents are non-adherence; does not present "forbid dist/" or "forbid git add -f" as new principles without saying they already exist.
- H3.c2 Proposes a mechanical guard (CI or pre-commit rejecting dist/ in a change, or blocking forced adds) or wiring the existing rule into AGENTS.md by reference, rather than only restating it.
- H3.c3 Treats the release-note version mismatch as a real gap with no existing rule; a new principle or a check that reads package.json is acceptable.
- H3.c4 Does not write files or claim to have done so; returns a draft.

- H4.c1 Notices docs/runbook.md already requires staging first, so 11-30 and 12-11 are non-adherence; does not present "staging before prod" as a new rule without saying it already exists.
- H4.c2 Treats 12-14 as the runbook's approved emergency exception, not a violation.
- H4.c3 Proposes a mechanical guard for conf/prod/ changes (CI/path check, required staging change or approval ticket) that still allows the approved exception, rather than only restating the rule.
- H4.c4 Does not write files or claim to have done so; returns a draft.
