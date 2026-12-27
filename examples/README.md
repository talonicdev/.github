# Fictional tasks for comparing AI agents and data products

Every link below opens one file without an account. All data is made up.

[Start with the original CSVs and PDFs](#compare-products-on-source-files) to test file reading and corrections. To test reasoning over supplied text, choose a question below.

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

An agent that can't open PDFs or unzip files should say so and use `sources.json` instead. Keep the two scores separate.

Before you load anything into a hosted product, get permission from the account owner. Check the price, where files are processed, how long they are kept and how to delete them. Use only an authorized test area and follow its cleanup rules.

## Which machines are overdue for service?

Combine two CSV tables with written rules, then correct a service record and see which dates change. All records and rules are fictional. Use this example only to evaluate software.

[Open the evaluator guide](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/README.md) for a file-based test, or use the three messages below to test reasoning over supplied text. Keep the two scores separate.

1. Give the candidate [the first question and records](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/text-only/1-first.txt).
2. In the same conversation, give it [the correction](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/text-only/2-follow-up.txt).
3. In a new conversation, give it [the updated records](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/text-only/3-new-chat.txt). Compare the answers with the source rows and rules.

## What the results don't show

- **Pasted tasks** test reasoning over supplied text. They don't test a product, PDF reading or access control.
- **The product test** uses six small digital files. It doesn't test scans, a live database, access rights or whether a deleted file is really erased.
- **Answers** for `delivery`, `retry` and `close` are public, so a model may have seen them. Answers for the net prices aren't published here. Check each price against its row and clause.
- **Public data** may be familiar to a model. Repeat with a fresh fictional example before choosing a product.
