"""Access rules for the Mesh App (Hex Bingo).

One place answers "who is the Storyteller of this board" — the views must not spell a
role predicate of their own (the house rule; see `docs/mesh-app.md` D4). The Mesh App is
public: anyone may read a board, build one and pick its challenges. Only a signed-in user
may claim (an anonymous viewer has no identity to hang progression on yet — Q1).
"""
from __future__ import annotations

SESSION_KEY = "hex_storyteller_codes"


def is_storyteller(session, request) -> bool:
    """True if this request holds the board's Storyteller authority.

    Two ways to hold it, and no others: you created the board while signed in, or you
    created it anonymously and the grant is remembered in your own Django session.
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False) and session.created_by_id:
        if session.created_by_id == user.pk:
            return True
    return _session_granted(request, session.code)


def grant_storyteller(request, session) -> None:
    """Remember, in the caller's own session, that they are this board's Storyteller."""
    codes = list(request.session.get(SESSION_KEY) or [])
    code = session.code.strip().upper()
    if code not in codes:
        codes.append(code)
        # Keep the list bounded — a browser is not a store of every board it ever made.
        request.session[SESSION_KEY] = codes[-50:]


def can_claim(request) -> bool:
    """Only a signed-in user may claim; an anonymous viewer reads the board."""
    user = getattr(request, "user", None)
    return bool(user is not None and getattr(user, "is_authenticated", False))


def _session_granted(request, code: str) -> bool:
    granted = request.session.get(SESSION_KEY) or []
    return code.strip().upper() in {str(c).strip().upper() for c in granted}
