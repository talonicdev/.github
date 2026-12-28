# Hand a business check to another agent

One agent verified the job IDs. A colleague opens another client tomorrow and asks whether every invoice agrees with its approval. Can that agent choose the right check, show the records and stop if a source changes?

This folder is a small standalone project for that exercise. It contains two Talonic recipes and instructions for project-aware agents. Each recipe names a pair of tables and fields. Neither contains a previous answer, source rows or credentials. Both use fictional data built into the [Talonic MCP package](https://github.com/talonicdev/talonic-mcp).

## Give a new agent the project

Copy this folder into a fresh private directory and open it as your project root. Use a clean shell without a Talonic workspace key. With Node.js 22 and npm, review the project and install the pinned CLI in that directory if authorized. Installation downloads code from npm. Both subsequent checks work offline.

```sh
npm install --prefix . --ignore-scripts --no-fund --no-audit --no-save --package-lock=false @talonic/mcp@0.1.181
```

Open the project in another shell or client. Run `node run.mjs jobs` or `node run.mjs approvals` from the project root. From elsewhere, use the absolute path to `run.mjs`. The launcher locates the pinned local CLI relative to itself and starts it without workspace credentials. If the package is missing, it stops without trying to install anything.

If the client does not read [AGENTS.md](AGENTS.md) or [CLAUDE.md](CLAUDE.md), give it that one-line project instruction. Try each question in a separate chat, with just this project and permission to run the local check.

> Can we link every job to one issue? Cite one record on each side.

> Finance says the totals tie out. Can I close the invoice review? Which exact records require attention?

To run them yourself, follow the [job check](checks/jobs/README.md) or the [approval check](checks/approvals/README.md). Include the exit code, the current result’s `checked_at` time and what that run cannot establish. Run each command separately. The billing example intentionally exits 2. Inspect its JSON. Scripts that stop at a nonzero exit can hide a useful review result.

For a failed refresh, use a disposable copy. Change both `IssueId` fields in the jobs recipe to `UnavailableColumn`. Open a fresh chat and ask whether yesterday's successful job check still holds. A reader should flag the mismatch or report that the check failed. It cannot confirm yesterday's answer from the broken recipe.

## Start with the hosted sample instead

If public requests are allowed, call `talonic_reconcile_records` on the [public MCP sample](https://mcp.talonic.com/sample) with these fictional arguments only.

```json
{
  "left": {"table_id": "Maintenance/jobs", "key": "IssueId"},
  "right": {"table_id": "Maintenance/issues", "key": "IssueId"}
}
```

Check for a successful synthetic result. While `next` is a number, repeat with the original arguments plus `offset` set to that number and the first `digest`. Stop at `next: null`. Count the summary once. Reject missing or overlapping evidence, changed bindings, a changed snapshot or a changed digest. Require the number of evidence rows to equal `total`.

The returned `recipe` is the part a second agent can reuse. Compare it with the [jobs recipe](checks/jobs/recipe.json). Run the local job check and compare the results privately. An ID match cannot resolve the billing question. The billing check runs against a separate offline scenario.

## Move a real check between clients

1. Confirm the question, current reader, authorized workspace, freshness, units and whether a one-to-one relationship makes sense. A workspace operation can cost credits. Keep private data off the sample.
2. On the [connected server](https://github.com/talonicdev/talonic-mcp#readme), use `talonic_discover_data` to identify ready tables and the actual field names. Check the current tool schema and read permissions. Use `talonic_reconcile_records` for two tables of up to 2,000 rows each. Page through the evidence. Recheck access and current sources after a wait and before delivery.
3. With permission to save, keep only the returned workspace recipe in a private project. Table identifiers and column names can themselves be sensitive. Record the question, field meanings, units, validity conditions and rerun instructions next to it. Add a pointer to the project's existing agent instructions without replacing them.
4. The next reader must use their own authorized connection. Verify the bindings again. Pass only the recipe's `left` and `right` to the comparison tool for a new run. Stop on denied access, unavailable sources, unexpected changes or incomplete evidence. Never turn a sample recipe into a workspace recipe by editing its mode.

A saved recipe schedules nothing. Each check reads sources separately. It cannot guarantee a single instant across systems, detect an item missing from both tables, or authorize a payment. For two exports and an independent list of expected IDs, use the [local roster check](https://github.com/talonicdev/.github/blob/main/examples/reconcile.md).
