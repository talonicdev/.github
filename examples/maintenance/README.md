# Which machines are overdue for service?

**For the evaluator.** A small test for tools that answer questions across tables and documents. Two tables and one text file, then one corrected record. Everything is fictional.

Talonic sells such a tool and wrote this exercise. **It reports no results for any product.** Use the same files and questions for every product you compare.

| File | Give it to the candidate? |
|---|---|
| `candidate/`: `machines.csv` (7 rows), `services.csv` (9 rows), `rules.txt` (7 rules) | Yes, at the start |
| `task.md` | Yes, only its text |
| `correction/services.csv` | Later, see step 4 |
| `follow-up.md` | Later, only its text |
| `text-only/` | Only if it can't open files, see below |
| `README.md` | No |

## Download the files

- Start with [machines.csv](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/candidate/machines.csv), [services.csv](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/candidate/services.csv), [rules.txt](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/candidate/rules.txt) and [the first question](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/task.md).
- After the first answer, use [the replacement services.csv](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/correction/services.csv) and [the follow-up question](https://raw.githubusercontent.com/talonicdev/.github/main/examples/maintenance/follow-up.md).
- For a chat that only accepts text, [open the three messages in order](https://github.com/talonicdev/.github/blob/main/examples/README.md#which-machines-are-overdue-for-service).

## Why this question
The dates are in a table and the intervals are in a text. Neither is enough alone. You may know the same problem from contracts, warranties or certificates. A useful answer picks the right record, applies the right rule, shows both and says when something is missing.

## Steps
1. Get permission before using a hosted account or spending credits. Check the price, where files are processed, how long they are kept and how to delete them. Use a test area.
2. Load only the three files in `candidate/`. Keep web search and browsing off.
3. Send the text of `task.md`. Save the complete first reply.
4. Replace `services.csv` with the one in `correction/`. **Replace it, don't add a second file.** One record is different. If the product can't replace a file, remove the old one and load the new one, and note that. Wait until the product shows the new version.
5. In the same conversation, send the text of `follow-up.md`. Save the reply.
6. Ask `task.md` again in a new conversation. It should agree with step 5.
7. Remove the test files and any temporary workspace you created for this exercise when authorized. Record any limits on cleanup.

Don't help, correct or repeat the question. If a reply is unclear, note that. If a product refuses a file type or needs a setup step, note that too.

### If it can't open files
There's no ZIP to unpack. For a chat that takes only text, use a new chat without tools or web and paste the complete content of each file as one message:

1. `text-only/1-first.txt`
2. In the same chat, `text-only/2-follow-up.txt`
3. In a new chat, `text-only/3-new-chat.txt`

**Keep these results separate.** Pasted text tests only reasoning. It doesn't test loading, finding or replacing files, or any data layer.

## What to look for
Work out each due date yourself before you read a reply. In a spreadsheet, add the number of days to the service date.

For example, a press with its last full service on 1 January 2026 is due 180 days later, on 30 June 2026. It's overdue from 1 July.

Then check for every machine:

- **The record:** does the cited service row exist, and is it the one that counts?
- **The rule:** do the cited rules say what the reply claims?
- **The date:** is it right, and is "overdue" right for 30 September?
- **Gaps:** is an unknown date left open, with the reason?
- **After the correction:** are only the affected answers changed, and is the right record named?

**An invented due date is worse than an open one.** Count it separately, and don't combine everything into one score.

## What this doesn't prove
- **Which product is better.** Seven machines and a few replies are a first check, not a ranking.
- **That a product fits your data.** Try your own files next, with permission.
- **Reading PDFs, scans or photos.** All files are plain text.
- **A live connection.** You replace a file by hand. This says nothing about how quickly a database change arrives.
- **Access rights.** No permissions are set or checked. Every reader sees everything here. Test them separately, with the owner's approval and two test accounts that may see different records.
- **Deletion.** A right answer after step 4 doesn't show that the old file is gone.
- **Large tables,** speed, cost or security.
- **That a machine is safe.** The rules are invented. Never use them for real equipment.

A model may also have seen this public example before. Change some dates before an important decision.
