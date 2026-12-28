"""Check a finished schema migration against a declared field mapping.

Sources: legacy, mapping, migrated; 1 to 1000 rows each.
Cardinality: one mapping row per legacy field, one-to-one onto migrated fields;
one migrated row per legacy row, matched by exact text key.
"""

QUESTION = "Did every legacy row reach the new schema with its key and values unchanged?"
RULE = (
    "REVIEW if a key is lost or added, or any mapped value differs as exact text. "
    "No trimming, case folding or type coercion: 007 is not 7. "
    "WITHHOLD on missing, extra, blank or non-text input, duplicate keys, "
    "or a mapping that is not complete and one-to-one. "
    "Assumes both extracts are complete and from the same cutoff."
)
KEYS = {"legacy": "cust_id", "mapping": "old_field", "migrated": "customer_key"}
FIELDS = {
    "legacy": {"cust_id", "full_name", "phone"},
    "mapping": {"old_field", "new_field"},
    "migrated": {"customer_key", "name", "phone_text"},
}
MAX_ROWS = 1000


def _map(new_phone):
    pairs = (("cust_id", "customer_key"), ("full_name", "name"), ("phone", new_phone))
    return [{"old_field": a, "new_field": b} for a, b in pairs]


def _case(key, new_phone="phone_text"):
    return {
        "legacy": [
            {"cust_id": "007", "full_name": "Ann Example", "phone": "0100"},
            {"cust_id": "012", "full_name": "Bob Example", "phone": "0200"},
        ],
        "mapping": _map(new_phone),
        "migrated": [
            {"customer_key": key, "name": "Ann Example", "phone_text": "0100"},
            {"customer_key": "012", "name": "Bob Example", "phone_text": "0200"},
        ],
    }


BEFORE = _case("7")
AFTER = _case("007")
AMBIGUOUS = _case("007", "name")  # two old fields claim one new field


def evaluate(rows):
    if not isinstance(rows, dict) or set(rows) != set(KEYS):
        return "WITHHOLD"
    index = {}
    for source, key in KEYS.items():
        items = rows[source]
        if not isinstance(items, list) or not 0 < len(items) <= MAX_ROWS:
            return "WITHHOLD"
        index[source] = {}
        for row in items:
            if not isinstance(row, dict) or set(row) != FIELDS[source]:
                return "WITHHOLD"
            if any(not isinstance(v, str) or not v.strip() for v in row.values()):
                return "WITHHOLD"
            if row[key] in index[source]:
                return "WITHHOLD"
            index[source][row[key]] = row
    fields = {old: r["new_field"] for old, r in index["mapping"].items()}
    if (
        set(fields) != FIELDS["legacy"]
        or set(fields.values()) != FIELDS["migrated"]
        or fields[KEYS["legacy"]] != KEYS["migrated"]
    ):
        return "WITHHOLD"
    expected = {
        key: {new: row[old] for old, new in fields.items()}
        for key, row in index["legacy"].items()
    }
    return "CLEAR" if expected == index["migrated"] else "REVIEW"
