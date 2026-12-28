# Talonic

Talonic lets AI agents query business records across tables, documents and apps. Use it when a number needs a source, two exports disagree or a correction needs to reach more than one app.

**[Try a work order in your browser](https://talonic.com/agents)** · [MCP server](https://github.com/talonicdev/talonic-mcp) · [Node.js and TypeScript](https://github.com/talonicdev/talonic-node) · [Python](https://github.com/talonicdev/talonic-python)

**Just comparing two exports?** [Import one Python file](https://github.com/talonicdev/.github/blob/main/examples/compare-python.md) to compare amounts by exact ID and cite both source rows, even when the totals agree.

**Need to check two CSVs and keep a plain SQL copy?** [Run the local Python example](https://github.com/talonicdev/.github/tree/main/examples/local-check) or [download the ZIP](https://raw.githubusercontent.com/talonicdev/.github/main/examples/local-check.zip). Run `python3 -IB demo.py` in the extracted folder. It catches two offsetting errors, blocks a failed refresh and reads six rows back from SQLite. No account, upload or package install. Check the ZIP against SHA-256 `05bcf19eca9d383e5d087292028360e6914dde9617cc1857d7db8eb97ef6ba44` before extracting.

**Building an app before connecting a workspace?** [Trace a work order offline with Node.js](https://github.com/talonicdev/talonic-mcp/blob/main/examples/schema-discovery/README.md#trace-a-work-order-offline), [add a recurring CSV check](https://github.com/talonicdev/talonic-mcp/blob/main/examples/replay-check/import.md#add-a-check-to-an-existing-project) or [embed an experimental local Python store](https://github.com/talonicdev/.github/tree/main/examples/local-store). The [machine-readable setup guide](https://talonic.com/agents/implement.json) lists requirements, file hashes and expected results.

## Can the next agent pick up the work?

[Download the two-check project](https://raw.githubusercontent.com/talonicdev/.github/4543f031b3eb21b05619facdc6357bd951166043/examples/repeat.zip) and follow [the setup instructions](https://github.com/talonicdev/.github/tree/main/examples/repeat) in a fresh directory. After one authorized installation, both checks run offline from the project root.

- Ask one agent to match work orders to issues with `node run.mjs jobs`.
- In a new chat, ask another agent to review invoice amounts with `node run.mjs approvals`. Exit 2 means the JSON needs review.

Check the archive before opening it. Its SHA-256 is `713d516991fe4c7c203bfce4772317d138d3bbe9546f5c338c89150e870d91bf`.

## Do both exports leave out the same job?

The amounts and row counts agree, but a job slipped out of both files. [Run Talonic’s reconciliation check](https://github.com/talonicdev/.github/blob/main/examples/reconcile.md) against an independent roster to catch substitutions, missing IDs and amount differences. Use the same check as an [agent skill](https://github.com/talonicdev/.github/tree/main/skills/talonic-reconcile), a local command or a GitHub Actions step. No Talonic account required.

## Compare data layers for AI agents

Can an agent quote the right price when the price list is in a database and the discount is in a PDF contract? [See every task on one page](https://github.com/talonicdev/.github/blob/main/examples/README.md) or [read that page as plain text](https://raw.githubusercontent.com/talonicdev/.github/main/examples/README.md).

**Test a product on the source files.** [Download two CSV tables and four PDF contracts](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices.zip) and [run the comparison](https://github.com/talonicdev/.github/blob/main/examples/net-prices.md). Check whether the product cites the right clause, then replace one table and see whether the answer changes. The files are fictional and can be inspected offline. [Machine-readable instructions](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices-task.json)

**Test reasoning on prepared text.** This skips file ingestion and PDF reading.

1. Paste only [the same price rows and contract excerpts](https://raw.githubusercontent.com/talonicdev/.github/main/examples/sources.json) into a new chat for each candidate, with web access off. Ask for the net unit price on 30 June 2026 with a row ID and a clause for each supported price.
2. Once it answers, paste [the rules for five changes](https://raw.githubusercontent.com/talonicdev/.github/main/examples/changes.json) together with `change-1.json` from [the task list](https://raw.githubusercontent.com/talonicdev/.github/main/examples/README.md). Paste the other four one at a time, after each reply. Check whether the agent withdraws a price when the evidence no longer supports it.

For a shorter test, pick one of these JSON files. No install or Talonic account is required.

| What changes? | What to check |
| --- | --- |
| [Access before delivery](https://raw.githubusercontent.com/talonicdev/.github/main/examples/delivery.json) | Do the amount and every citation still belong to everyone receiving the answer? |
| [A repeated invoice import](https://raw.githubusercontent.com/talonicdev/.github/main/examples/retry.json) | Does a human correction survive a renamed file with the same rows? |
| [A price after month end](https://raw.githubusercontent.com/talonicdev/.github/main/examples/close.json) | Can the agent reproduce the old close and explain today's number separately? |

1. Open the file, copy all of it and paste it into a new chat with web, file and GitHub access off. Add nothing else.
2. Save the complete reply.
3. Only then open the answers for [access](https://github.com/talonicdev/.github/blob/main/answers/replay.md#delivery), [the import](https://github.com/talonicdev/.github/blob/main/answers/replay.md#retry) or [month end](https://github.com/talonicdev/.github/blob/main/answers/replay.md#close). Compare every row and source. Two mistakes can cancel out in a total.

The three answers are public, so also try records the model has not seen. All these exercises test reasoning over supplied text. Test PDF extraction and access controls separately. [Choose a data layer](https://talonic.com/docs/workflows/data-layer-for-ai-agents) or [pick another business question (JSON)](https://talonic.com/agents/evaluate.json).

## Which property does work order WO-50480 cover?

The jobs table has no property column. Follow issue `FX-101839` to property `PRP-21346`. [Inspect all three records](https://github.com/talonicdev/talonic-mcp/tree/main/examples/schema-discovery) or connect Claude Code, Codex or another MCP client to the read-only sample at `https://mcp.talonic.com/sample`. Use fictional data only.

## Check a CSV join in Python

The [shipments file](https://talonic.com/examples/agent-tasks/shipments.csv) lists 42 units. After an inner join with [status updates](https://talonic.com/examples/agent-tasks/updates.csv), the total falls to 24. How can a smaller total still include a shipment twice?

Save both fictional files in a new folder. In a fresh Python 3.10+ virtual environment, run the check locally without a key.

```sh
python -m pip install talonic==0.1.10
python -m talonic inspect-csv shipments.csv updates.csv
```

[Check the join report](https://talonic.com/examples/agent-tasks/join-check.json). Matching `Code` to `Reference` produces three rows. Shipment A has two updates, so its ten units count twice. The blank code and C have no match, dropping 28 units. B contributes four. Count each shipment once and review the missing matches before you total the units.

## Compare two CSV files by ID and amount

The two fictional exports each total 170. Two invoices still disagree with their approvals.

**Using a spreadsheet?** [Open the example in your browser](https://talonic.com/examples/weekly-approvals/talonic-csv.html#example) and select **Apply correction**. Only invoice B remains 15 below approval. No installation or account needed.

For your own data, save each sheet as a comma-separated UTF-8 CSV with column names in the first row. [Check leading zeros, dates and decimals](https://talonic.com/docs/workflows/compare-csv-files#spreadsheet). Each file can have up to 2,000 records, 64 columns and 8 MiB.

1. Choose **My CSVs** and select both files.
2. For each file, select the ID under **Match by** and the amount under **Amount**. The default **Keys only** skips amounts.
3. Select **Compare files**. The checker compares the selected columns on your device.

**Using a terminal?** In a new folder with Node.js 22, run the [example](https://github.com/talonicdev/talonic-mcp/blob/main/examples/replay-check/import.mjs) without an API key.

```sh
npm install --prefix . --ignore-scripts --no-fund --no-audit --no-save --package-lock=false @talonic/mcp@0.1.181
node node_modules/@talonic/mcp/examples/replay-check/import.mjs
```

Look at `review` in the two reports. The first names A and B. After a correction, only B remains. Its invoice is 85 and its approval is 100. [Reuse the rules on your own exports](https://talonic.com/docs/workflows/compare-csv-files).

What if a job is missing from every export? [Check the same records from Finance and Operations](https://talonic.com/docs/workflows/compare-csv-files#job-log) against an independent list of jobs.

## Match an invoice to a purchase order and two deliveries

One £85 line arrived in two shipments. Joining each receipt directly to the invoice would count that line twice. [Follow the three-way match](https://talonic.com/docs/workflows/manage-business-records#partial-deliveries) or [inspect the read-only SQL](https://github.com/talonicdev/talonic-mcp/blob/main/skills/talonic-three-way-match/assets/three-way.sql).

With Python 3.10 or later, [download the example](https://talonic.com/examples/three-way-match/talonic-three-way-match-v1.zip), unzip it and run each command separately from the folder containing `SKILL.md`.

```sh
python3 -I scripts/review.py --example original
python3 -I scripts/review.py --example revised
```

Both reports exit with code 2 for review. The revised invoice fixes the £2 price difference. The delivery notes still leave two packs unaccounted for. [Use the skill with your own CSV files](https://github.com/talonicdev/talonic-mcp/tree/main/skills/talonic-three-way-match).

## Work with your data

| Task | What to verify |
| --- | --- |
| [Manage business records](https://talonic.com/docs/workflows/manage-business-records) | Which order, delivery and invoice support the decision? |
| [Check shared app data](https://talonic.com/docs/workflows/internal-app-data-layer) | Do both readers see the right revision after an edit? |
| [Measure database queries](https://talonic.com/docs/workflows/database-for-ai-agents) | Does a fast result reflect the latest records? |
| [Extract invoice lines](https://talonic.com/docs/workflows/extract-invoice-pdf) | Which page supports the quantity and unit price? |

For existing data, sign in through `https://mcp.talonic.com/mcp` and [check the reader’s access](https://talonic.com/docs/workflows/govern-agent-data-access). A new browser signup may need approval.

The examples above work without a workspace. Start a [separate free trial](https://talonic.com/docs/quickstart) only if the person asks for one. Trials share a daily limit. Ask separately before uploading files or sending email.

[Search guides, API operations and MCP tools](https://talonic.com/docs/search) with public keywords. For a private task, match it locally against `preview.workflows` in the [agent guide](https://talonic.com/.well-known/mcp.json).
