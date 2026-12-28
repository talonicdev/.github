"""Local framework example that prepares a read request offline.

Nothing here contacts a service, opens an account or handles a credential.
"""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))

from connect import plan


def prepare(match):
    """Return a workspace-free request that still needs authorization.

    An invalid match raises ValueError from connect.plan.
    """
    return {"status": "requires_authorization", "request": plan(match)}


# Trusted host integration boundary
#
# An agent may call prepare and show the result to a person. It stops there.
# After a separate approval, the host may pass result["request"] unchanged to
# connect.execute. The host, not the agent or model output, must supply
# these parts.
#
# grant       names the approved workspace, reader and read action
# client      reads with that reader's own credentials or raises
# authorizer  checks current access for the exact match on every call
# identity    returns the reader from the host's authenticated session
# validate    accepts only the documented success shape with its evidence
#
# The hosted success shape is not confirmed here. Write validate from the
# documentation and pin it in a fixture before any connected read.
# Release data only when execute returns status ok. A read approval never
# permits upload, spending, grant changes or publication.


if __name__ == "__main__":
    # Fictional match used only to show the output.
    print(json.dumps(prepare("invoices"), indent=2, sort_keys=True))
