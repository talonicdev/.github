"""Reconcile one declared report to its supporting ledger rows."""
import re

QUESTION = "Do the cited rows and declared net amount match the ledger?"
RULE = (
    "One report row; 1-1000 report_lines and 1-1000 ledger rows. Ledger is the "
    "complete, authoritative scope. Lines match ledger 1:1 by entry_id. REVIEW "
    "if entry sets, any row amount, or the declared net differ, even when errors "
    "offset. Amounts are signed integer cents in one currency. Duplicate keys, "
    "other report_ids, mixed currency or malformed input WITHHOLD. Extra string "
    "columns are ignored."
)
KEYS = {"report": "report_id", "report_lines": "entry_id", "ledger": "entry_id"}


def _data(line1, line2, currency2):
    def row(entry, cents, currency="USD"):
        return {"entry_id": entry, "report_id": "R1",
                "currency": currency, "amount_cents": cents}
    return {
        "report": [{"report_id": "R1", "currency": "USD", "amount_cents": "8500"}],
        "report_lines": [row("E1", line1), row("E2", line2)],
        "ledger": [row("E1", "10000"), row("E2", "-1500", currency2)],
    }


# BEFORE has offsetting row errors: its net still equals 8500.
BEFORE = _data("9500", "-1000", "USD")
AFTER = _data("10000", "-1500", "USD")
AMBIGUOUS = _data("10000", "-1500", "EUR")


def evaluate(rows):
    try:
        if set(rows) != set(KEYS):
            return "WITHHOLD"
        amounts, scopes = {}, set()
        for source, key in KEYS.items():
            table = rows[source]
            if type(table) is not list or not 1 <= len(table) <= 1000:
                return "WITHHOLD"
            found = amounts[source] = {}
            for row in table:
                if any(type(v) is not str or not v.strip() for v in row.values()):
                    return "WITHHOLD"
                cents = row["amount_cents"]
                if (row[key] in found
                        or not re.fullmatch(r"0|-?[1-9][0-9]{0,14}", cents)
                        or not re.fullmatch(r"[A-Z]{3}", row["currency"])):
                    return "WITHHOLD"
                found[row[key]] = int(cents)
                scopes.add((row["report_id"], row["currency"]))
        if len(amounts["report"]) != 1 or len(scopes) != 1:
            return "WITHHOLD"
        net = next(iter(amounts["report"].values()))
        ledger = amounts["ledger"]
        ok = amounts["report_lines"] == ledger and net == sum(ledger.values())
        return "CLEAR" if ok else "REVIEW"
    except Exception:
        return "WITHHOLD"
