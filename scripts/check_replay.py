"""Check answers/replay.md against the three exercise files. Offline. Writes nothing.

  python3 -I -B scripts/check_replay.py [ROOT]

ROOT holds examples/ and answers/. Default: the folder above this script.
The expected tables are worked out from the JSON files, not stored here.
Exit 0: all match. 1: something differs or can't be read.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
CASES = ("delivery", "retry", "close")


def cell(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, dict):
        return ", ".join("%s: %d" % item for item in sorted(value.items())) or "{}"
    return str(value)


def rows(items, names):
    return [names.split()] + [[cell(item[name]) for name in names.split()] for item in items]


def delivery(task):
    amounts = dict(task["records"])
    access = {who: set(ids) for who, ids in task["initial_access"].items()}
    audience, saved, out = {}, {}, []

    def visible(who):
        return {r: amounts[r] for r in set.intersection(*(access[w] for w in who))}

    for step in task["timeline"]:
        do = step["do"]
        if do in ("save", "change_audience"):
            audience[step["id"]] = step["audience"]
            if do == "save":
                saved[step["id"]] = visible(step["audience"])
        elif do == "grant":
            access[step["reader"]].add(step["record"])
        elif do == "revoke":
            access[step["reader"]].remove(step["record"])
        elif do == "correct":
            amounts[step["record"]] = step["cents"]
        elif do == "deliver":
            now = visible(audience[step["id"]])
            out.append({"id": step["id"], "total_cents": sum(now.values()) if now else None, "citations": now,
                        "saved_still_right": now == saved[step["id"]]})
        else:
            raise ValueError("unknown step: " + do)
    return {"Delivery": rows(out, "id total_cents citations saved_still_right")}, []


def retry(task):
    ids = ("supplier", "invoice", "line")
    table, last, review, files, quiet = {}, {}, {}, [], []
    for event in task["events"]:
        before = (dict(table), dict(review))
        if event["type"] == "human edit":
            row = event["row"]
            table[tuple(row[i] for i in ids)] = (row["cents"], event["evidence"])
        else:
            content = (event["source"], sorted(json.dumps(r, sort_keys=True) for r in event["rows"]))
            fresh = [] if content in files else event["rows"]
            files.append(content)
            for number, row in enumerate(fresh, 1):
                key, cents = tuple(row[i] for i in ids), row["cents"]
                given, evidence = last.get((event["source"], key)), "%s:%d" % (event["file"], number)
                last[event["source"], key] = cents
                if key not in table:
                    table[key] = (cents, evidence)
                elif cents not in (table[key][0], given):
                    if (key, cents) in review:
                        raise ValueError("the same amount is proposed twice, and the rules don't cover that")
                    review[key, cents] = (evidence, "other_source" if given is None else "same_source")
        if before == (table, review):
            quiet.append(event["id"])
    held = [dict(zip(ids, k), cents=c, evidence=e) for k, (c, e) in table.items()]
    todo = [dict(zip(ids, k), proposed_cents=c, evidence=e, reason=r) for (k, c), (e, r) in review.items()]
    return {"Retry table": rows(held, "supplier invoice line cents evidence"),
            "Retry review": rows(todo, "supplier invoice line proposed_cents evidence reason")}, [
        ("Retry", "`total_cents` is **%d**" % sum(r["cents"] for r in held)),
        ("Retry", "`no_effect` is **%s**" % ", ".join(quiet))]


def close(task):
    june, may = task["june"], task["may"]

    def view(at):  # All times end in Z and share one format, so text order is time order.
        lines = []
        for r in june["goods_receipts"]:
            if r["recorded_at"] <= at:
                price = max((p for p in june["price_records"] if p["sku"] == r["sku"] and p["recorded_at"] <= at
                             and p["effective_from"] <= r["received_on"]), key=lambda p: (p["effective_from"], p["recorded_at"]))
                lines.append({"receipt": r["id"], "price": price["id"], "amount_cents": r["units"] * price["unit_cents"],
                              "Calculation": "%d × %d" % (r["units"], price["unit_cents"])})
        return lines

    old, new = view(june["closed_at"]), view(june["restate_at"])
    was = {line["receipt"]: line["amount_cents"] for line in old}
    changes = [{"receipt": n["receipt"], "delta_cents": n["amount_cents"] - was.get(n["receipt"], 0),
                "cause": n["price"] if n["receipt"] in was else n["receipt"]}
               for n in new if n["amount_cents"] != was.get(n["receipt"], 0)]
    if not all(p["last_changed_at"] > may["closed_at"] for p in may["price_table_now"]):
        raise ValueError("a May price is unchanged since the close, so work May out by hand")
    names = "receipt price amount_cents Calculation"
    status = {"status": "recorded_only", "computed_total_cents": None, "saved_total_cents": may["saved_total_cents"]}
    return {"June close": rows(old, names), "June restated": rows(new, names),
            "June changes": rows(changes, "receipt delta_cents cause"),
            "May close": rows([status], "status computed_total_cents saved_total_cents")}, [
        (name, "`total_cents` is **%d**" % sum(line["amount_cents"] for line in lines))
        for name, lines in (("June close", old), ("June restated", new))]


def main():
    page = (ROOT / "answers/replay.md").read_text("utf-8")
    parts = re.split(r"^#{2,3} (.+)\n", page, flags=re.M)
    heads, bodies = parts[1::2], parts[2::2]
    sections, problems = dict(zip(heads, bodies)), []
    if len(set(heads)) != len(heads):
        problems.append("a heading is used twice, so its anchor isn't stable")
    anchors = {head.lower().replace(" ", "-") for head in heads}
    problems += ["no heading for #" + a for a in re.findall(r"\]\(#([^)]+)\)", page) if a not in anchors]
    problems += ["missing file: " + p for p in re.findall(r"\]\((\.\./[^)]+)\)", page) if not (ROOT / "answers" / p).is_file()]
    for case in CASES:
        text = (ROOT / "examples" / (case + ".json")).read_text("utf-8")
        if re.search(r"answers/|replay\.md|https?://", text):
            problems.append(case + ".json contains a link or names the answer page")
        tables, facts = globals()[case](json.loads(text))
        for head, want in tables.items():
            got = [[c.strip() for c in line.strip("|").split("|")] for line in sections.get(head, "").splitlines()
                   if line.startswith("|") and not line.startswith("|-")]
            # The page may add a last column with a reason.
            if any(len(row) - len(want[0]) not in (0, 1) for row in got) or [r[:len(want[0])] for r in got[:1]] != want[:1] \
                    or sorted(r[:len(want[0])] for r in got[1:]) != sorted(want[1:]):
                problems.append(head + ": the table differs from " + case + ".json")
        problems += [head + ": expected " + fact for head, fact in facts if fact not in sections.get(head, "")]
    print("\n".join("FAIL " + p for p in problems) or "OK three exercises match answers/replay.md")
    return 1 if problems else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("FAIL %s: %s" % (type(error).__name__, error))
        sys.exit(1)
