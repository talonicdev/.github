"""Offline diagnosis of the first unconfirmed layer before a Talonic read.

The host supplies facts it already observed. This module contacts nothing,
starts no sign-in, changes no permission and accepts no client or token.
A False value means not confirmed. It does not prove the opposite.

auth              unknown, challenged, login_failed, refresh_failed,
                  insufficient_scope or accepted.
                  OAuth settings alone are unknown. Use login_failed when
                  a fresh client remains signed out after an attempted login.
                  Use refresh_failed only for an observed failure renewing a session.
initialized       MCP initialize completed in this session
tools_capability  the initialize result declared tools
list_complete     tools/list was followed through every nextCursor
listed            the server list contained the exact tool name
exposed           this agent's own catalog contains that tool
"""
from connect import TOOL

AUTH = ("unknown", "challenged", "login_failed", "refresh_failed", "insufficient_scope", "accepted")

NEXT = {
    "invalid_observation":
        "Supply one documented auth value and five true or false facts.",
    "login_failed":
        "The last sign-in did not complete. Stop automatic retries. Report the failure "
        "to the host owner. Confirm sign-in and a tool listing in a fresh session. "
        "Keep callback URLs, logs and credentials private.",
    "refresh_failed":
        "The host could not renew the session. Stop automatic retries. "
        "Ask the host owner to inspect the renewal failure. Confirm a fresh "
        "session and current tool listing before use. Keep credentials, "
        "callback URLs and logs private.",
    "auth_unknown":
        "Ask the host whether the server accepted this session. "
        "Do not start sign-in on a guess.",
    "sign_in_required":
        "Ask the reader to sign in once through the host. If the session is "
        "still challenged afterward, stop and ask the host to investigate.",
    "scope_review_required":
        "Stop and ask an authorized person to review the scope. "
        "Repeating the same sign-in is not a fix.",
    "not_initialized":
        "Ask the host to confirm that MCP initialize completed.",
    "tools_not_supported":
        "Ask the host to check the endpoint and its declared tools capability.",
    "list_incomplete":
        "Ask the host to follow every nextCursor in tools/list, "
        "then diagnose again.",
    "tool_not_listed":
        f"The server list lacks {TOOL}. Ask the host to check the endpoint, "
        "workspace and scope. Any copy in the agent catalog may be stale.",
    "tool_not_exposed":
        f"The server lists {TOOL} but this agent cannot see it. Ask the host "
        "to check its tool filter and refresh the catalog or open a new "
        "session. Another sign-in is not indicated.",
    "requires_authorization":
        "The tool is visible. Reading still needs an approved workspace, "
        "reader and read action checked by the host.",
}


def _result(code):
    return {"code": code, "next": NEXT[code]}


def diagnose(*, auth, initialized, tools_capability, list_complete, listed,
             exposed):
    """Return the first unconfirmed layer as {"code": str, "next": str}."""
    facts = (initialized, tools_capability, list_complete, listed, exposed)
    if (type(auth) is not str or auth not in AUTH
            or any(type(fact) is not bool for fact in facts)):
        return _result("invalid_observation")
    if auth == "unknown":
        return _result("auth_unknown")
    if auth in ("login_failed", "refresh_failed"):
        return _result(auth)
    if auth == "challenged":
        return _result("sign_in_required")
    if auth == "insufficient_scope":
        return _result("scope_review_required")
    if not initialized:
        return _result("not_initialized")
    if not tools_capability:
        return _result("tools_not_supported")
    if not listed:  # Absence is only known once every page was read.
        return _result("tool_not_listed" if list_complete
                       else "list_incomplete")
    if not exposed:
        return _result("tool_not_exposed")
    return _result("requires_authorization")
