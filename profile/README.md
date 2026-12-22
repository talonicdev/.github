# Talonic

Talonic lets AI agents query business records across tables, documents and apps. Use it when a number needs a source, two exports disagree or a correction needs to reach more than one app.

**[Try a work order in your browser](https://talonic.com/agents)** · [MCP server](https://github.com/talonicdev/talonic-mcp) · [Node.js and TypeScript](https://github.com/talonicdev/talonic-node) · [Python](https://github.com/talonicdev/talonic-python)

## Which property does work order WO-50480 cover?

The jobs table has no property column. Follow issue `FX-101839` to property `PRP-21346`. [Inspect all three records](https://github.com/talonicdev/talonic-mcp/tree/main/examples/schema-discovery) or connect Claude Code, Codex or another MCP client to the read-only sample at `https://mcp.talonic.com/sample`. Use fictional data only.

## Compare two CSV files by ID and amount

The two fictional exports each total 170. Two invoices still disagree with their approvals. In a new folder with Node.js 22, run the [example](https://github.com/talonicdev/talonic-mcp/blob/main/examples/replay-check/import.mjs) without an API key.

```sh
npm install --ignore-scripts --save-exact @talonic/mcp@0.1.173
node node_modules/@talonic/mcp/examples/replay-check/import.mjs
```

Look at `review` in the two reports. The first names A and B. After a correction, only B remains. Its invoice is 85 and its approval is 100. [Reuse the rules on your own exports](https://talonic.com/docs/workflows/compare-csv-files).

What if a job is missing from every export? [Check the same records from Finance and Operations](https://talonic.com/docs/workflows/compare-csv-files#job-log) against an independent list of jobs.

## Work with your data

| Task | What to verify |
| --- | --- |
| [Manage business records](https://talonic.com/docs/workflows/manage-business-records) | Which order, delivery and invoice support the decision? |
| [Check shared app data](https://talonic.com/docs/workflows/internal-app-data-layer) | Do both readers see the right revision after an edit? |
| [Measure database queries](https://talonic.com/docs/workflows/database-for-ai-agents) | Does a fast result reflect the latest records? |
| [Extract invoice lines](https://talonic.com/docs/workflows/extract-invoice-pdf) | Which page supports the quantity and unit price? |

For a connected workspace, [check the reader’s access](https://talonic.com/docs/workflows/govern-agent-data-access) and sign in through `https://mcp.talonic.com/mcp`. A new workspace may wait for approval. The two examples above work without one.
