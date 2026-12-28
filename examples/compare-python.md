# Compare two CSV files by ID and amount in Python

Use one Python 3.10+ file to find missing rows, duplicate IDs and amount differences across two small exports. The default comparison checks only IDs and amounts. Include the currency columns when currencies could differ. The inputs stay on your machine. No service, upload, account, package install or project configuration is required.

## Try two offsetting errors

If you can add code to your project, inspect [the source](https://github.com/talonicdev/.github/blob/811e4662eccd2fc06fe41814e7cbf4fce3286406/examples/local-check/compare.py). Save [this pinned file](https://raw.githubusercontent.com/talonicdev/.github/811e4662eccd2fc06fe41814e7cbf4fce3286406/examples/local-check/compare.py) as `talonic_compare.py` in a fresh directory. Check its SHA-256 before use. The expected digest is `cffb4356258af01dd10c8b92d047336f86f5ee10e5e7886dd7935f15b7bc2b12`.

Save the following as `example.py` alongside it and run `python3 -B example.py`. The two files total 30 each. Both individual amounts differ.

```python
from talonic_compare import reconcile

rows = {
    "invoices": [{"id": "007", "total": "10.00"}, {"id": "7", "total": "20.00"}],
    "bank": [{"ref": "7", "paid": "19.00"}, {"ref": "007", "paid": "11.00"}],
}
rules = {"left": ["invoices", "id", "total"], "right": ["bank", "ref", "paid"]}
report = reconcile(rows, rules)
if report["ok"] or [f["id"] for f in report["findings"]] != ["007", "7"]:
    raise SystemExit("Expected two differences")
print(report["findings"][0]["evidence"])

rows["bank"] = [{"ref": "7", "paid": "20.00"}, {"ref": "007", "paid": "10.00"}]
if not reconcile(rows, rules)["ok"]:
    raise SystemExit("Correction did not match")
print("MATCH")
```

Expect invoice record 1 and bank record 2, followed by MATCH. Positions start at 1 after the header. IDs are exact strings, so 007 and 7 remain distinct.

## Check cents and currency together

An invoice for 1,000 euro cents and a payment of 1,000 US cents would pass an amount-only check. Add these rules when both amounts are integer strings in minor units. No conversion or rounding occurs. Run this in the same example after the first check.

```python
cent_rules = {**rules, "unit": "cents", "same": [["currency", "ccy"]]}
pair = {"invoices": [{"id": "007", "total": "1000", "currency": "EUR"}],
        "bank": [{"ref": "007", "paid": "1000", "ccy": "USD"}]}
if reconcile(pair, cent_rules)["findings"][0]["kind"] != "changed":
    raise SystemExit("Expected a currency difference")
pair["bank"][0]["ccy"] = "EUR"
if not reconcile(pair, cent_rules)["ok"]:
    raise SystemExit("Expected a match")
```

On the command line add `--unit cents --same currency ccy`. For decimal amounts omit `--unit cents`. You can compare up to eight additional pairs of nonblank text fields exactly, including case and spaces. Add `--same` once per pair. Missing, invalid or ambiguous inputs must stop the decision.

## Use your own authorized files

Keep the same rules if the headers match. Each side declares its source name, ID column and amount column. Read two distinct, stable exports. The Python function works on supplied rows and cannot tell whether two paths point to the same file.

```python
from os.path import samefile
from talonic_compare import read_csv, reconcile

def check(invoices, bank):
    if samefile(invoices, bank):
        raise ValueError("Provide two independent exports")
    rows = {"invoices": read_csv(invoices), "bank": read_csv(bank)}
    return reconcile(rows, {"left": ["invoices", "id", "total"],
                            "right": ["bank", "ref", "paid"]})
```

Only `report["ok"] is True` means the supplied rows agree on ID, amount and any extra fields listed in `same`. A finding identifies a changed, missing, duplicate or invalid record. Treat any exception as no result. Never reuse an earlier match after an error. The CLI equivalent is `python3 -IB talonic_compare.py invoices.csv id total bank.csv ref paid`. Exit 0 means agreement, 1 means review and 2 means invalid input. Keep the output private because it may contain identifiers and paths.

Use UTF-8 CSVs with headers, exact unique text IDs and signed decimal strings with up to two fractional digits. Confirm currency, date range and units separately wherever the comparison does not cover them. The file reader allows at most 50,000,000 bytes per input and loads both into memory. Matching exports can omit the same invoice. Check an independent source for completeness.

## When another agent needs to repeat it

[Use the larger local project](local-check/README.md) for a saved baseline, a blocked partial refresh or a plain SQLite copy. Export needs a completed refresh, a field selection and counts. It does not need a saved baseline. For the included fictional inputs use this selection.

```json
{"columns":{"ledger":["invoice_id","amount"],"payments":["Reference","Paid"]},"counts":{"ledger":3,"payments":3}}
```

The scheduler reads an existing lock and project. It does not create missing files or check upstream changes that were never imported. Only exit 0 from `once.py` permits reuse of a matching baseline.
