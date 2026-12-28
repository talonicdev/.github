# Do the invoiced amounts agree with approvals?

Use the project root containing `checks/`. [recipe.json](recipe.json) compares `Maintenance/jobs.IssueId` to `Maintenance/issues.MaintenanceRef`. The two amount fields are `InvoiceAmountNet` and `ApprovedNet`, both in GBP net. This is a separate fictional billing sample. Do not mix it with the jobs sample.

Use the installed Talonic CLI from `@talonic/mcp@0.1.181` in a clean environment with no workspace key. Run the check locally from the project root. In another directory, replace `run.mjs` with its absolute path.

```sh
node run.mjs approvals
```

Confirm `synthetic: true`, the approvals scenario and all four requested fields. Read every record before reporting. For each difference, give the key, both table names and record IDs, invoice minus approval in GBP net and the next question for the person reviewing the source. Check one-to-one pairing before reporting totals. Equal totals alone cannot settle the question.

Exit 0 with `matched` means the requested fields agree. Exit 2 with `review` means inspect the exceptions in the JSON produced by that run. Exit 2 with `empty` means no data to verify. Exit 1, missing output, inconsistent evidence or another unexpected result means no answer. Discard earlier results. No result authorizes payment or changes.
