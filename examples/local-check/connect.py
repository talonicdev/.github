"""Workspace-free planning and guarded read-only execution. No network code."""
import json
from dataclasses import dataclass

TOOL = "talonic_discover_data"
ACTIONS = frozenset({"read"})
FIELDS = ("workspace", "reader", "action")


@dataclass(frozen=True)
class Grant:
    """Names an approval; the trusted authorizer decides if it is valid."""
    workspace: str = ""
    reader: str = ""
    action: str = ""


def _present(value):
    return isinstance(value, str) and bool(value.strip())


def plan(match):
    """Build a request offline and state which authorization is needed."""
    if not _present(match) or len(match) > 200 or not match.isprintable():
        raise ValueError("match must be 1-200 printable characters")
    return {
        "tool": TOOL,
        "arguments": {"view": "tables", "match": match},
        "requires": list(FIELDS),
    }


def _stop(status, reason, **extra):
    return {"status": status, "reason": reason, **extra}


def execute(request, grant, client, authorizer, identity, validate):
    """Read twice, returning data only if evidence and access still hold.

    client(tool, arguments, *, workspace, reader) -> dict; must read with
        that reader's own credentials in that workspace, or raise
    authorizer(reader, workspace, action, match) -> exactly True to allow
    identity() -> current authenticated reader, from a trusted source
    validate(data) -> exactly True for a documented success with evidence
    """
    missing = [f for f in FIELDS if not _present(getattr(grant, f, None))]
    if missing:
        return _stop("blocked", "missing_authorization", missing=missing)
    if grant.action not in ACTIONS:
        return _stop("blocked", "action_not_allowed")
    try:
        match = request["arguments"]["match"]
        valid = request == plan(match)
    except Exception:
        valid = False
    if not valid:
        return _stop("blocked", "request_not_allowed")

    def allowed():
        try:
            return (identity() == grant.reader
                    and authorizer(grant.reader, grant.workspace,
                                   grant.action, match) is True
                    and identity() == grant.reader)
        except Exception:
            return False

    def read():
        # Fresh arguments: a client cannot alter the second request.
        try:
            raw = client(TOOL, {"view": "tables", "match": match},
                         workspace=grant.workspace, reader=grant.reader)
            if not isinstance(raw, dict) or not raw:
                return None
            snapshot = json.dumps(raw, sort_keys=True, allow_nan=False)
            data = json.loads(snapshot)  # Validate exactly what is released.
            if (data.get("isError", False) is not False
                    or data.get("error") is not None
                    or validate(data) is not True):
                return None
            return snapshot
        except Exception:
            return None

    snapshots = []
    for _ in range(2):
        if not allowed():
            return _stop("withheld", "access_denied")
        snapshot = read()
        if snapshot is None:
            return _stop("withheld", "read_failed")
        snapshots.append(snapshot)
    if snapshots[0] != snapshots[1]:
        return _stop("withheld", "evidence_changed")
    data = json.loads(snapshots[1])
    if not allowed():  # Last gate before release.
        return _stop("withheld", "access_denied")
    return {"status": "ok", "data": data}
