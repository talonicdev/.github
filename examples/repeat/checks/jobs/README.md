# Does each job have exactly one issue?

Use the project root containing `checks/`. [recipe.json](recipe.json) compares `Maintenance/jobs.IssueId` to `Maintenance/issues.IssueId` in the fictional jobs sample. It has no amounts. A matching ID says nothing about approval or payment.

Use the installed Talonic CLI from `@talonic/mcp@0.1.181` in a clean environment with no workspace key. Run the check locally from the project root. In another directory, replace `run.mjs` with its absolute path.

```sh
node run.mjs jobs
```

Confirm `synthetic: true`, the sample recipe and the requested table and key fields. Read all evidence. Report whether each nonblank ID has one record on each side. Cite an example with both table names and record IDs. For missing or repeated keys, identify the affected records and request the missing or corrected source.

Exit 0 with `matched` means the requested check passed. Exit 2 with `review` means inspect exceptions. Exit 2 with `empty` means no data to verify. Exit 1, missing output, inconsistent evidence or another unexpected result means no answer. Discard any earlier success.

If the comparison came from the hosted Talonic sample, compare the snapshot, digest and complete ordered evidence to confirm the same result. A difference needs investigation. The offline sample can differ from a newer hosted version.
