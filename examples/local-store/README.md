# Embed a local data store with source references in Python

One Python file for an agent that needs persistent structured records, exact links and evidence it can recheck on its next run. No services, downloads, account, credential or network access. Requires Python 3.10+ with SQLite. This Talonic reference example uses SQLite in a single trusted local project. It is experimental and separate from the hosted Talonic API and SDKs.

## Try it without a package install

Review [talonic_local.py](talonic_local.py) and the two scripts. From this directory use Python 3.10 or later with SQLite. The test and example use temporary fictional records.

```sh
python3 -B test_local.py
python3 -B trial.py
```

The example imports two sources in one process. A second process follows a link to a display case, then rejects the old evidence when the case changes. Expect East 2 followed by North 3.

## Use it in an existing project

Copy only `talonic_local.py` into a project you can edit. No account, external package or service is required. Keep real data outside version control in a private local directory you control. The following example uses a disposable directory.

```python
from tempfile import TemporaryDirectory
from talonic_local import Store

with TemporaryDirectory() as root:
    with Store(root) as data:
        people = data.replace("people", [{"ref": "007", "team": "blue"}], key="ref")
        data.replace("items", [{"id": "p1", "owner": "007"}], key="id")
        proof = data.trace("items", "p1", ("owner", "people"))
        assert proof[-1]["fields"]["team"] == "blue"
        assert data.current(proof)

    with Store(root) as data:
        data.replace("people", [{"ref": "007", "team": "red"}], key="ref", expected=people)
        assert not data.current(proof)
        assert data.trace("items", "p1", ("owner", "people"))[-1]["fields"]["team"] == "red"
```

## Contract and limits

- Import the complete source as JSON-compatible dictionaries or use `data.load_csv("items", "items.csv", key="id")`. Supply a nonblank string key, including any leading zeros. Each link follows a named field to exactly one ID in the next source. Missing links raise an exception.
- First import expects a new source. Replacements need the revision from the prior write or `data.sources()` taken **before** preparing the update. A conflict requires a new read. No partial updates. Empty imports need `allow_empty=True`.
- Each trace returns private rows, source names, one-based record positions and local revision IDs in one SQLite snapshot. Keep the original trace intact. Recheck with `current` before relying on any saved result. It checks each supplied row against local storage. It cannot verify that a chain was complete or unaltered. Resolve the chain again before acting.
- One local trust boundary. Use a new private directory on a trusted filesystem. No encryption, per-reader checks, history service, semantic matching, scheduling, remote sync, telemetry or automated actions. A refresh invalidates all earlier citations from that source. A source may change upstream without the store knowing.
- Up to 10,000 rows and 16 MiB of serialized JSON per import, 16 links per trace. Prevalidate file sizes and numeric conventions. Standard Python CSV field limits apply. Use decimal strings for money. No assurance of compatibility with any future SDK.
