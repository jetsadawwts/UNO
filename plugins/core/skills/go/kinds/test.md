# kind: test

You write tests, not the change. They fail now and pass when the step is done.

- Test what a user of the code can see (output, screen text, the request sent, the saved value), not how it is built inside.
- One test per scenario row marked `code`, named after it (`U1 late answer is dropped`). No table: the plan's Measure, the normal case, the edge that hurts most.
- Change without a behaviour change: tests that pin what it does today; they pass now.
- Run them. New behaviour: each fails because the behaviour is missing, not from a typo or a missing import. Say which.
- Fake data that looks fake (`HN0000000`, `TEST001`). The project's own test tools; no new package. Real waiting time only when nothing else shows it.
- Commit as `test(<task>): …`. Do not touch the code under test.
