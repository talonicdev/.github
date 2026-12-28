# Try a repeatable data check with a plain SQL exit

This experimental Talonic example runs locally with Python 3.10+ and SQLite on macOS or Linux. No signup, service, package installation or network access is needed. Use a trusted copy in a directory you control. The included CSVs are fictional.

## First answer

Run `python3 -IB demo.py` from this folder. Two errors cancel out in the total. The check finds both, refuses a partial refresh and recovers six selected rows in ordinary SQLite. All fixtures are fictional.

For a machine-readable starting point run `python3 -IB choose.py compare kit python`. Replace compare with persist, readers or sample for the other local paths. The search path requires an authorized connection.

The demo removes its temporary project on exit. To keep the project, follow the steps below.

- To inspect the two row citations use `python3 -IB compare.py ledger.csv invoice_id amount payments.csv Reference Paid`. Exit 1 means findings, 2 means invalid input and 0 means agreement. This command prints IDs and file names. Keep the output private.
- To see ten narrow business rules run `python3 -IB workflows.py`. Each example includes fictional records, a correction and a case where the agent should withhold an answer. Citations list all input rows in the bounded example. Record numbers start at 1 after the header.
- To embed a check in a Python app run `python3 -IB app.py` and inspect the call sites. It should print PASS. Keep a working one-off script when a later handoff, trace or rerun would add no value.

## Keep a project and leave with your rows

The following example works in a POSIX shell in this folder. It creates a new private directory and prints its path so you can keep or remove it.

```sh
(set -eu
d=$(mktemp -d "${TMPDIR:-/tmp}/local-check.XXXXXXXX")
printf '%s\n' "$d"
python3 -IB local.py refresh "$d/project" sources.json
python3 -IB local.py baseline "$d/project" baseline.json
python3 -IB once.py "$d/project"
python3 -IB local.py export "$d/project" export.json "$d/customer.sqlite"
python3 -IB local.py verify "$d/project" export.json "$d/customer.sqlite"
python3 -ISB verify_exit.py "$d/customer.sqlite"
python3 -IB local.py restore "$d/restored" restore.json "$d/customer.sqlite"
)
```

Expect PASS, VERIFIED and RESTORED. Stop on any nonzero exit. The printed directory remains for inspection. Compare the selected fields against your original CSV headers before relying on an export. Keep the originals.

Open the file with any ordinary SQLite client. For example, `SELECT invoice_id, amount FROM ledger ORDER BY invoice_id` returns the three original ledger rows. The independent `verify_exit.py` checker has the fictional values built in. For your own data use `local.py verify` against your current trusted source before restoring. It checks all selected cells in row order. Keep the approved file stable between verification and use.

**For your own authorized records**, copy the JSON examples outside the kit. Specify each CSV path relative to the sources file and one exact text key per source. Set both comparison triples to the source name, ID field and amount field. The export contract explicitly lists fields and expected counts. Select only your original columns. Never supply internal records, relationship maps, inferred values or metadata. A person or process with authority over the source must decide which fields are eligible. This program cannot distinguish a customer value from a private value copied into that field.

The export creates new ordinary tables with TEXT columns. Text IDs, decimal strings, Unicode and NULL values are preserved. CSV empty cells are empty strings. Supply Python None via project.replace for SQL NULL. No keys, indexes, foreign keys, views, saved recipes or evidence are added. Customers can join their own ID columns. Restore uses explicit key choices in a fresh project. Only exports with the exact generated schema are supported. These functions never inspect or migrate a TalonicDB engine file.

## Run again safely

- Use the same refresh command with all declared sources. Freeze a consistent set of upstream files before import. Never use a previous result when a step fails. The project blocks reads during a writer's lock and after a marked failed batch. Failure before starting the batch, including invalid command arguments, leaves the previous snapshot unchanged. No check can detect upstream changes that have never been imported.
- `python3 -IB once.py ABSOLUTE_PROJECT_PATH` is suitable for a scheduler you control. It returns 0 only for PASS. INVALID returns 3, DIFFERENT returns 4, CHANGED returns 5, and missing, blocked or timed-out work returns 1. Treat any other exit as failure. It stops after 30 seconds. A current match is separate from permission to publish.
- Before a refresh, preserve any older rows you will need using a separate approved export. A changed batch invalidates the old baseline, even if the amounts now agree. Review the evidence. Use a fresh project and the baseline command for a new decision. Never overwrite the old recipe. Fields, ordering and other imported sources also affect the fingerprint.
- For a local app call `client.call(absolute_path, {"action":"check"})`. The Node 22 adapter exposes `call(project, request, absolutePython)` and the optional `action.mjs` exposes `createCheckAction(project, absolutePython)`. Bind trusted paths in application code. Only proceed on a successful call with `result.status` equal to PASS. A missing directory reports project_not_found in Node and MISSING in Python.
- The initial check uses `project.refresh` and the released experimental `talonic_local.Store` to validate complete source replacements. The durable copy is a private local JSON file. Use `project.reading` to hold a shared snapshot for the duration of a read. Use the version returned by the prior import when writing from an app.

To use an existing Node tool, bind absolute paths outside the model request.

```js
import { createCheckAction } from './action.mjs'
const check = createCheckAction(project, absolutePython)
const { proceed, status } = await check.handler({})
if (proceed !== true) throw new Error(status)
```

To compare with the installed package, put parity.mjs and the three sample CSV files together under a fresh subdirectory of the approved Node project. Run `node parity.mjs` there. Expect two amount differences and then a matched result with no remaining findings.

## Limits and connection

Use an owner-only private POSIX directory and cooperative processes on a local disk. State and SQLite files are unencrypted. This example provides neither hosted permissions nor protection from a malicious local user. A project accepts up to 32 sources, 10,000 rows per source, 8 MiB per CSV, 256 fields per row and 32 MiB for encoded state. The sample store limits JSON to 16 MiB per source. All sources must be nonempty. The saved check supports up to 20 sources, 100,000 rows total, 200 fields and 10,000 characters per value. Use unambiguous ASCII SQL identifiers up to 63 characters. The exit allows 200 fields per table. Comparison assumes one currency, unique IDs and signed decimal strings with at most two fractional digits. Keep a source export and a separate trusted contract. A schema check alone cannot establish that the exported values are authentic.

Run `python3 -IB trust.py` for the two-reader simulation and `python3 -IB preflight.py` for a workspace-free request. Exit 0 from trust.py means only that the fictional exercise passed. Never show another recipient any total, count or citation on that basis. Call preflight.prepare with your approved search term to get a request. The requires field lists what the host must authorize. A connected application must separately bind the authenticated reader, workspace, approved match, authoritative access check and documented response validator. It must recheck access before any later delivery. Nothing in this kit connects, uploads, changes permissions or grants approval.

The optional `sh ci.sh` runs the fictional checks and Node adapter tests sequentially. `node parity.mjs` is separate and requires an existing approved installation of @talonic/mcp 0.1.181 in a Node 22 project. The local Python example, test cases and routing logic are experimental. The bundled implementation.json snapshots the public setup guide. Use the [published guide](https://talonic.com/agents/implement.json) to check currently available options. The [public local store example](https://github.com/talonicdev/.github/tree/38be8240ddcad7205a8f4898dfa04f479cfdbcd1/examples/local-store) supplies talonic_local.py.
