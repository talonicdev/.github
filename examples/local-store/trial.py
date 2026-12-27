"""Find a museum object's display case from the catalogue and placement log."""

import json
import subprocess
import sys
import tempfile

from talonic_local import Store


def locate(store, accession, previous=None):
    """Resolve the full path again and flag any superseded evidence."""
    proof = store.trace("catalogue", accession, ("tag", "placements"))
    changed = previous is not None and proof != previous
    return {
        "object": proof[0]["fields"]["title"],
        "case": proof[1]["fields"]["case"],
        "changed": changed,
        "evidence": proof,
    }


def display(result):
    citations = ", ".join(
        f"{row['source']} #{row['record']}" for row in result["evidence"]
    )
    status = "Refreshed" if result["changed"] else "Current"
    print(f"{status} | {result['object']} in {result['case']} ({citations})")


def seed(directory):
    with Store(directory) as store:
        store.replace("catalogue", [
            {"accession": "A1", "title": "Cloud Map", "tag": "7"},
            {"accession": "A2", "title": "Copper Finch", "tag": "007"},
        ], key="accession")
        store.replace("placements", [
            {"tag": "007", "case": "East 2"},
            {"tag": "7", "case": "West 1"},
        ], key="tag")
        return locate(store, "A2")["evidence"]


def demo():
    with tempfile.TemporaryDirectory(dir=".") as directory:
        # The importing process exits before this one opens the store.
        saved = json.loads(subprocess.check_output(
            [sys.executable, "-B", __file__, "--seed", directory]
        ))
        with Store(directory) as store:
            assert store.current(saved)
            original = locate(store, "A2", saved)
            assert not original["changed"] and original["case"] == "East 2"
            assert [(r["source"], r["record"]) for r in original["evidence"]] == [
                ("catalogue", 2), ("placements", 1)
            ]
            display(original)

            revision = store.sources()["placements"]
            store.replace("placements", [
                {"tag": "7", "case": "West 1"},
                {"tag": "007", "case": "North 3"},
            ], key="tag", expected=revision)

            assert not store.current(saved)
            updated = locate(store, "A2", saved)
            assert updated["changed"] and updated["case"] == "North 3"
            assert updated["evidence"][-1]["record"] == 2
            assert store.current(updated["evidence"])
            display(updated)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--seed":
        print(json.dumps(seed(sys.argv[2])))
    else:
        demo()
