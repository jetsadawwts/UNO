# kind: db

- Every migration goes up and down. When it cannot, the plan says how to restore. Run up, down, up on the local or test database the profile names (`## Infra` → `Local services`), with fake data, and report all three.
- Never connect to a shared, UAT or production database. Steps for those go in your report for the owner.
- Dropping or narrowing a column is two tasks: first nothing uses it and that is released; then it goes.
- Large tables: add, do not rewrite; index online; fill in batches. Say the rows and the lock time you expect, or that you could not tell.
- Health, identity and money columns: name them in the report, keep masking and encryption, never copy them into logs or seeds.
- No credentials in files. Commit the migration with its model change.
