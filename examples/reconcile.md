# Reconcile two CSV exports against a roster

Every Friday the job export and the approvals export agree. Both can still omit the same job. A roster from dispatch lets you check which references belong in the batch.

Run the Talonic checker on the machine that already has the files. It checks references, amounts, currency, month, expected count and membership. It prints a small JSON verdict. No Talonic account, package installation or API call is needed.

## Try it locally

From the repository root with Node.js 22.3 or later, run the four-job fictional example.

```sh
node skills/talonic-reconcile/scripts/cli.mjs skills/talonic-reconcile/scripts/demo
```

Expect `{"verdict":"checks_passed","reasons":["none"]}` and exit 0. In a copy of the demo, replace J-20 with J-99 in both left.csv and right.csv. Leave roster.csv alone. The count and total still match, but the result is `{"verdict":"review","reasons":["roster"]}` and exit 2.

## Add the check to an agent project

Review the [skill and its scripts](https://github.com/talonicdev/.github/tree/1f4439d1e0f13e0ecef3d1cac9e6812ea1b0a83d/skills/talonic-reconcile) before installing. The following optional install uses the [skills CLI](https://github.com/vercel-labs/skills) and downloads code from npm and GitHub. Run it at the project root. Choose a project copy and check the destination before confirming.

```sh
npx skills@1.12.2 add https://github.com/talonicdev/.github/tree/1f4439d1e0f13e0ecef3d1cac9e6812ea1b0a83d/skills/talonic-reconcile --skill talonic-reconcile --agent codex --copy
```

For Claude Code, change `codex` to `claude-code`. Try the fictional files first. The check itself runs offline.

> Use talonic-reconcile on its bundled demo. Make a private copy and change J-20 to J-99 in both exports only. Tell me why the result changed, cite the affected record numbers and leave the original files untouched.

For a recurring job, save the instructions with your project. Keep the files private. Give the agent the location of each new batch and the authorized source for its roster. Ask it to verify the cutoff and obtain fresh controls each time. If either is unknown, have it ask for the missing information.

Want to hand a check to another agent? [Try a project with saved Talonic table comparisons](repeat/README.md). Those examples compare two tables. Keep using the separate roster here to detect shared omissions.

## Check for last week's files

A month and a record count can match across two weeks. The checker has no stored history. Confirm the export times and roster cutoff at the source. On a stable private copy, run this from the repository root. For a project install, replace `skills/` with `.agents/skills/` for Codex or `.claude/skills/` for Claude Code.

```sh
node skills/talonic-reconcile/scripts/cli.mjs --next week-1
```

Only a pass returns a `previous` object containing the SHA-256 fingerprints of the two exports and roster just checked. Save that object privately with permission. For week 2, add the object as the value of `previous` in the new `controls.json`. Keep the fresh count, source, currency and period. Never copy the entire verdict into the controls.

If all three files are identical to last week, expect `review` with reasons `previous` and `roster`. Check with the owner before proceeding. Keep the last accepted fingerprints until the next verified pass. If the roster is intentionally fixed, the owner can omit only its fingerprint. To repeat the same batch, use its original controls.

Fingerprints detect identical bytes only. An old file can be reordered or saved again. They cannot establish freshness. Keep fingerprints and private paths out of shared logs. The GitHub action reads `previous` from controls and never emits fingerprints.

## Use your own files

Put these four files in a private folder. Use a simple relative path such as `batch`. Run the following from the folder's parent, using the path to your copy of the checker.

```sh
node /path/to/skills/talonic-reconcile/scripts/cli.mjs batch
```

| File | Contents |
| --- | --- |
| [left.csv](../skills/talonic-reconcile/scripts/demo/left.csv) and [right.csv](../skills/talonic-reconcile/scripts/demo/right.csv) | Two independently exported tables. One row per reference, decimal amounts with a point, uppercase currency and month in YYYY-MM format. |
| [roster.csv](../skills/talonic-reconcile/scripts/demo/roster.csv) | An independently sourced list of expected references and periods. Keep the headers `reference,period`. |
| [controls.json](../skills/talonic-reconcile/scripts/demo/controls.json) | Confirm the count, its source, currency and period before running. Use one JSON value per field. |

By default both exports use `reference,amount,currency,period`. For different names add a `left` or `right` object to controls.json with all four keys, for example `{"key":"Job ID","amount":"Net","currency":"Unit","period":"Month"}`. Keep the amount basis and currency consistent. Use UTF-8 files with a header, up to 2,000 data records and 8 MiB each. Use ordinary files without links. Run on a stable snapshot.

| Verdict | Local exit | Next step |
| --- | --- | --- |
| checks_passed | 0 | Report the checks that passed. Verify source freshness, scope and cutoff separately. |
| review | 2 | For `roster`, compare expected IDs and periods. For `rows`, inspect duplicate, missing and conflicting entries. For `independence` or `previous`, check the exports were independently refreshed. |
| incomplete | 2 | Supply the missing control, column or independent source. |
| no_result | 1 | Check input files, permissions, format and the integrity of the checker. Discard earlier results. |

To locate a discrepancy privately, run `node skills/talonic-reconcile/scripts/cli.mjs --locate batch` from the repository root. The optional `records` field identifies data records, counting from 1 after each header. A quoted newline stays inside a single record. An empty list can indicate a file-level issue. The GitHub action never requests these positions.

For a private row-level investigation, the underlying [standalone checker](https://talonic.com/docs/workflows/compare-csv-files/completeness) can display records. Its detailed output contains data. Keep it out of CI logs. Recheck after every correction. A pass cannot detect errors shared with the roster or establish permission to pay, publish or update anything.

## Run in GitHub Actions

After checkout, place the four inputs under `batch` in the workspace. Review the pinned version and use this step in a trusted workflow.

```yaml
- uses: talonicdev/.github/skills/talonic-reconcile@1f4439d1e0f13e0ecef3d1cac9e6812ea1b0a83d
  id: reconcile
  with:
    folder: batch
```

For a local action, copy the entire [skill directory](../skills/talonic-reconcile) including the vendor directory to `.github/actions/reconcile` and use `uses: ./.github/actions/reconcile`.

The step sets `verdict` and `reasons` and fails unless the verdict is `checks_passed`. Review the [working example](../.github/workflows/reconcile.yml) for a job using only fictional data. Use a trusted runner and only files the runner is authorized to read. A hosted runner receives your inputs. Keep confidential files out of public repositories. GitHub may show the folder argument and the outcome. Use a neutral name. The action uploads no artifacts and needs no credentials. Run locally if the outcome itself is sensitive.

## Verify the code

Run `node skills/talonic-reconcile/scripts/test.mjs` to exercise the CLI and the runner entry point. The vendored checker is an unchanged copy of [Talonic’s published check.mjs](https://talonic.com/examples/export-check/check.mjs) with licenses included. Its SHA-256 is `fd50fdaf060673eb521f46e3331ec5fd21bf5ec34c96088fde41d8e01ab0f665`. The wrapper checks it before use. Review changes to the engine and its digest together.
