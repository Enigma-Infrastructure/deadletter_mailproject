"""Access rules for the Mesh App (Hex Bingo).

One place answers "who is the Storyteller of this board" — the views must not spell a
role predicate of their own (the house rule; see `docs/mesh-app.md` D4). The Mesh App is
public: anyone may read a board, build one and pick its challenges. Only a signed-in user
may claim (an anonymous viewer has no identity to hang progression on yet — Q1).

Storyteller authority answers two different questions and must not blur them:

* *May I edit this board?* — `is_storyteller`, for the creator, a named co-Storyteller
  (`HexSteward`), staff, and the anonymous creator's own session grant.
* *May I name further co-Storytellers?* — `is_owner`, for the creator alone, so stewardship
  cannot be promoted (D11).

One reading of a board is the **Audience**: an anonymous reader charts as a single shared seat
(D39), so `can_submit` no longer asks whether the caller has an account. What still needs one is
a *mark* — `can_claim` is untouched — and documenting a mark is refused by the rail's own
precondition rather than by this module.
"""
from __future__ import annotations

SESSION_KEY = "hex_storyteller_codes"


def is_storyteller(session, request) -> bool:
    """True if this request holds the board's Storyteller authority.

    **Four** ways to hold it: you created the board while signed in; you are a named
    co-Storyteller on it; you are **staff** (D42 — the user's answer, and the one way that is not
    about this board: an admin holds it on every board, including the content, the grid and the
    ruling); or you created it anonymously and the grant is remembered in your own Django session.
    A steward is checked before any other standing, so an eliminated seat can never cost a steward
    the board.

    Staff is checked here rather than in each caller, which is the point of this module: every
    board write asks this function, so the fourth way needs no second spelling.
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        if getattr(user, "is_staff", False):
            return True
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


def can_edit_challenge(item, request) -> bool:
    """May this caller edit or retire a **library** challenge? (D26c)

    Its author, or staff — nobody else. Creating a challenge is public (D4), but editing one is a
    different power: a stranger rewriting the wording of a challenge another person wrote, or
    retiring it out from under the boards already carrying it, is not the same act as adding a
    new one. Retiring is `is_active = False` rather than a delete, so a board holding the item
    never loses what it says (drop nothing; history is narrower than the present).

    Nothing about the *board* is consulted: an item's author holds it on every board, and a
    Storyteller of a board does not own the library item they placed on it.
    """
    if is_challenge_author(item, request):
        return True
    user = getattr(request, "user", None)
    return bool(user is not None and getattr(user, "is_authenticated", False)
                and getattr(user, "is_staff", False))


def is_challenge_author(item, request) -> bool:
    """Did *this* caller write the challenge? (D26c)

    The one spelling of "who wrote it", and it exists because the two questions are not the same
    one: **staff may change anything, but only the author may be told "yours"**. The curator's
    library list marks a row `yours` from this, so a staff member looking at somebody else's
    challenge is not told it is theirs.
    """
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    author_id = getattr(item, "created_by_id", None)
    return bool(author_id and author_id == user.pk)


def can_curate_board(session, request) -> bool:
    """May this caller place or clear a challenge on this board? (D26a)

    The same authority that edits the board — its Storyteller — because placing content decides
    what the board *is*, and a board's content is a board edit. An item's author does not get to
    place it somewhere by virtue of having written it (Q27 leaves a shared-board curator role
    open).
    """
    return is_storyteller(session, request)


def can_submit(session, request) -> bool:
    """May this caller chart a node, or document their own mark, on this board? (D28, D39)

    **Everyone** — the user's answer, and their reasoning is the whole rule: *"them charting
    something they have never played on is them joining as a participant of that board"*. The
    write path calls the same get-or-join the claim path uses, so submitting is what puts you on
    the board; a board's frontier is not consulted here because it is a *mode* (D32, Q33) and not
    the gate.

    **Anonymous included, since D39**: an anonymous reader charts as the board's one "Audience"
    seat, so the question this answers is not "do you have an account" but "is charting open" —
    and it is. The two things an account is still needed for are refused one level down and say so
    in their own words: a *claim* (`can_claim`, which this does not replace) and *evidence*, which
    is captured against a mark and therefore has nothing to attach to for the Audience.
    """
    return True


def can_resolve_submission(session, request) -> bool:
    """May this caller accept or reject a submission on this board? (D30)

    The board's Storyteller. A rating is the community's voice and is deliberately *not* a ruling
    (Q14 stays open), so nothing here consults a tally.
    """
    return is_storyteller(session, request)


def _session_granted(request, code: str) -> bool:
    granted = request.session.get(SESSION_KEY) or []
    return code.strip().upper() in {str(c).strip().upper() for c in granted}
