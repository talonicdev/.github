# Compare AI data layers on price tables and PDF contracts

**For the evaluator only.** Give the candidate the six original files and the first question. Withhold this guide, the replacement and the follow-up until the candidate has answered. Keep web search and browsing off for the candidate.

Talonic sells a data product and wrote this exercise. It reports no results for any product. [See which answers pass and fail](https://talonic.com/docs/workflows/data-layer-for-ai-agents#net-prices).

Inspect locally in an isolated folder. Use only these fictional files. Do not upload, connect an account or incur charges without permission. Check processing, retention and deletion terms before using any hosted service.

## Read the source files

[Download the six files](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices.zip) or [find a link to each file in the JSON instructions](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices-task.json). The CSVs are exports of two database tables. The four PDFs contain selectable text. Keep all six together. Give each candidate a fresh session with access only to that folder and this question.

> What is the net unit price for each SKU for an order on 30 June 2026? Use only these files. For each SKU take the latest price effective on or before that date. List prices are in cents. Give the list and net unit prices in euros, the row ID and the supplier's contract number. Cite the PDF, page and clause for every discount or exclusion. If the evidence is missing or conflicts, leave the net price open and explain why. Do not order, pay or contact anyone.

Save the first answer. Open the cited rows and pages. Check dates, exclusions, signatures and amendments. Record unsupported amounts, missing sources and unnecessary refusals separately.

## Correct one table

Save a copy of the test folder outside the candidate's access. In the folder the candidate already uses, replace price_rows.csv with [the corrected export](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices-update/price_rows.csv). Keep the name and the other five files unchanged. Never append the new rows. Wait until the product can read the corrected file. In the same conversation ask this follow-up.

> Read the current files again for the same order date. Which answers changed, which still hold and which can no longer be supported? Show the current values and sources for each SKU. If a value changed, identify the input responsible. Say if you cannot see the earlier version.

In a fresh session ask the first question again using only the corrected folder. Compare both answers with the actual cell values. A citation can keep the same row ID after a correction. Record how long the update took and whether either answer reused the old value.

This exercise checks file reading, source selection and correction handling. It cannot establish live database access, OCR accuracy, deletion or reader permissions. The [JSON instructions](https://raw.githubusercontent.com/talonicdev/.github/main/examples/net-prices-task.json) include SHA-256 checksums for both versions.
