"""Access rules for the Mesh App (Hex Bingo).

One place answers "who is the Storyteller of this board" — the views must not spell a
role predicate of their own (the house rule; see `docs/mesh-app.md` D4). The Mesh App is
public: anyone may read a board, build one and pick its challenges. Only a signed-in user
may claim (an anonymous viewer has no identity to hang progression on yet — Q1).

Storyteller authority answers two different questions and must not blur them:

* *May I edit this board?* — `is_storyteller`, for the creator, a named co-Storyteller
  (`HexSteward`) and the anonymous creator's own session grant.
* *May I name further co-Storytellers?* — `is_owner`, for the creator alone, so stewardship
  cannot be promoted (D11).
"""
from __future__ import annotations

SESSION_KEY = "hex_storyteller_codes"


def is_storyteller(session, request) -> bool:
    """True if this request holds the board's Storyteller authority.

    Three ways to hold it, and no others: you created the board while signed in; you are a
    named co-Storyteller on it; or you created it anonymously and the grant is remembered in
    your own Django session. A steward is checked before any other standing, so an eliminated
    seat can never cost a steward the board.
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        if session.created_by_id and session.created_by_id == user.pk:
            return True
        # Iterate rather than `.filter(...)`: `_session_queryset` prefetches `stewards`, and a
        # filtered queryset throws the cache away — one hub load would pay a query per board.
        if any(row.user_id == user.pk for row in session.stewards.all()):
            return True
    return _session_granted(request, session.code)


def is_owner(session, request) -> bool:
    """The board's creator — the only account that names or removes co-Storytellers."""
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return bool(session.created_by_id and session.created_by_id == user.pk)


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
