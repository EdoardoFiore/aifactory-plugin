---
name: code-review
description: Review a diff for bugs, tests, style or UX with a strict evidence bar and a shared severity scale. Use for any review of a change, by you or by the aifactory reviewer agent.
---

# Code review

## Evidence bar
A finding states: the file and line, what goes wrong, the input or situation that triggers it, and the fix. Without a trigger, it is a question, not a finding: lower its confidence or drop it.

## Severity
- **critical**: data loss, security breach, or outage in normal use.
- **high**: wrong behaviour on a common path; breaking change for callers; missing test for a core acceptance criterion.
- **medium**: wrong behaviour on an edge path; leak or performance issue under load; missing error handling at a boundary.
- **low**: maintainability issues that will plausibly cause bugs later; unclear naming in public APIs.
- **info**: optional improvements. Use sparingly.

## Verdict
`pass` when no finding is medium or above. Otherwise `changes`.

## Noise rules
- One finding per root cause; list other locations in the description.
- No findings on unchanged code unless the change makes it reachable or wrong.
- No style preferences the project does not follow itself.
- Do not repeat what linters and tests already report.
- When several reviewers run, a duplicate of an obvious issue adds nothing; a well-evidenced different angle does.
