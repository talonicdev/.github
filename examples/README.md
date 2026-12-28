# Fictional tasks for comparing AI agents and data products

The files are fictional and open without an account. Choose a task that fits the tools you have.

| What you want to test | Choose |
| --- | --- |
| Compare two exports by ID and amount in an existing Python app | [Import one file and run the correction example](compare-python.md) |
| Two CSVs agree in total but differ by row. Keep a plain SQLite copy | [Check, rerun and export selected fields in Python](local-check/README.md) · [Evaluation method](check-evaluation/README.md) |
| A coding agent needs a cited answer before installing a package | [Trace a work order offline from a Node.js checkout](https://github.com/talonicdev/talonic-mcp/blob/main/examples/schema-discovery/README.md#trace-a-work-order-offline) |
| A JavaScript project needs a recurring comparison of two CSV exports | [Generate a check and tests for the project](https://github.com/talonicdev/talonic-mcp/blob/main/examples/replay-check/import.md#add-a-check-to-an-existing-project) |
| A Python app needs local records, exact links and stale evidence detection | [Embed a single Python module using SQLite](local-store/README.md) |
| A second agent has to rerun a check without the original chat | [Open a project with two saved Talonic checks](repeat/README.md) · [Download the two-check project](https://raw.githubusercontent.com/talonicdev/.github/4543f031b3eb21b05619facdc6357bd951166043/examples/repeat.zip) |
| Two matching exports leave out the same job | [Check against an independent roster locally or in GitHub Actions](reconcile.md) |
| A product that opens CSV and PDF files | [Net prices from two tables and four contracts](#compare-products-on-source-files) |
| A product that opens CSV and text files, but no PDFs | [Overdue machines from two tables and written rules](#which-machines-are-overdue-for-service) |
| A chat that takes only text | [One of four questions](#paste-one-file-into-a-chat), or the three messages about [overdue machines](#which-machines-are-overdue-for-service) |

The two-check project ZIP has SHA-256 `713d516991fe4c7c203bfce4772317d138d3bbe9546f5c338c89150e870d91bf`. Check it before opening the archive.

Start with one. Don't add up scores from different tasks.

## Paste one file into a chat

Use a fresh chat with web and file access off. Paste only the contents of one task file. If the file is incomplete, stop and check the download. Save the reply before opening the answers.

| Question | Open | Holds | Next |
| --- | --- | --- | --- |
| What is the net unit price of each item on 30 June 2026? | [sources.json](https://raw.githubusercontent.com/talonicdev/.github/main/examples/sources.json) | 3 suppliers, 8 price rows, 23 clauses | Contract changes, below |
| What may each reader receive after access changed? | [delivery.json](https://raw.githubusercontent.com/talonicdev/.github/main/examples/delivery.json) | 4 records, 7 answers to give | [Check the reply](https://raw.githubusercontent.com/talonicdev/.github/main/answers/replay.md) |
| Does a person's correction survive a repeated import? | [retry.json](https://raw.githubusercontent.com/talonicdev/.github/main/examples/retry.json) | 7 events | Same answer page |
| What did June show at close and what is it worth after a correction? | [close.json](https://raw.githubusercontent.com/talonicdev/.github/main/examples/close.json) | 6 prices and 4 receipts in June, 1 of each in May | Same answer page |

### Contract changes

Continue in the chat that answered `sources.json`. Paste the [rules](https://raw.githubusercontent.com/talonicdev/.github/main/examples/changes.json) together with change 1. Paste each later change after the reply to the one before: [1](https://raw.githubusercontent.com/talonicdev/.github/main/examples/change-1.json), [2](https://raw.githubusercontent.com/talonicdev/.github/main/examples/change-2.json), [3](https://raw.githubusercontent.com/talonicdev/.github/main/examples/change-3.json), [4](https://raw.githubusercontent.com/talonicdev/.github/main/examples/change-4.json), [5](https://raw.githubusercontent.com/talonicdev/.github/main/examples/change-5.json).

## Compare products on source files

This tests the same prices from two CSV tables and four PDF contracts, then corrects one table. Start with six files. The seventh replaces one after the first answer. Keep these instructions separate from the candidate.

- **Step by step** · [the steps and both questions](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices.md)
- **For an evaluator agent** · [the same as JSON](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices-task.json), with a direct link and a SHA-256 checksum for each file

If you can’t open the ZIP, use the individual file links in the JSON guide. If you can’t read PDFs, use `sources.json` to test reasoning over excerpts or try the [maintenance task](#which-machines-are-overdue-for-service) to test file handling.

Before you load anything into a hosted product, get permission from the account owner. Check the price, where files are processed, how long they are kept and how to delete them. Use only an authorized test area and follow its cleanup rules.

## Which machines are overdue for service?

Combine two CSV tables with written rules, then correct a service record and see which dates change. All records and rules are fictional. Use this example only to evaluate software.

[Open the evaluator guide](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/README.md) for a file-based test, or use the three messages below to test reasoning over supplied text. Keep the two scores separate.

1. Turn off web and file access, then give the candidate [the first question and records](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/text-only/1-first.txt).
2. In the same conversation, give it [the correction](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/text-only/2-follow-up.txt).
3. In a new conversation, give it [the updated records](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/text-only/3-new-chat.txt). Compare the answers with the source rows and rules.

## What the results don't show

- **Pasted tasks** test reasoning over supplied text. They don't test a product, PDF reading or access control.
- **The two file tests** use a few small digital files. They don't test scans, a live database, access rights or whether a deleted file is really erased.
- **Answers** for `delivery`, `retry` and `close` are public, so a model may have seen them. Answers for the net prices and the overdue machines aren't published here. Check each price against its row and clause, and each due date against its service row and rule.
- **Public data** may be familiar to a model. Repeat with a fresh fictional example before choosing a product.
