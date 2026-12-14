"""Mesh App identity: adopting a Discord member's marks onto their account.

A shared board can be marked by a Discord member who has no website account yet — the engine
keys a `HexParticipant` by `discord_user_id` and writes `HexTileClaim` rows against it. When
that member later registers and links Discord, those marks and that REZ become theirs
(`docs/mesh-app.md` D8/Q2). This is the same shape as the census/sheet claim-on-login: an
identity is adopted once, at the moment the two identities are joined.
"""
from __future__ import annotations

from django.db import transaction

from spacemarches.models import (
    HexBingo,
    HexParticipant,
    HexTileClaim,
    PlayerCategoryProgress,
)


def get_or_join_participant(session, user):
    """This account's `HexParticipant` on a board, creating one if the account is new to it.

    **The one spelling of "join a board"**, and it is why it lives in the service layer rather than
    in the view that first needed it: a *claim* joins you (the canvas has always done this) and so
    does a *submission* (D28 — charting a board you have never played on is joining it), and two
    callers deciding separately what joining means is how a roster starts disagreeing with itself.

    Returns None only if another writer won a race and then vanished; the unique constraint on
    (session, user) means a racing second caller adopts the row the first one made.

    An **anonymous** caller is answered `None` here on purpose: they have no account to join as.
    What they chart as is the board's single `Audience` seat, which is `get_or_join_audience`
    below — a separate question (D39) rather than a branch in this one.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    existing = session.participants.filter(user_id=user.pk).first()
    if existing is not None:
        return existing
    # Imported here: the colour picker is the Discord surface's own helper and importing it at
    # module scope would make this service depend on `discord_bingo` for a name.
    from spacemarches.services.discord_bingo import _faction_color_for

    try:
        with transaction.atomic():
            return HexParticipant.objects.create(
                session=session,
                user=user,
                discord_user_id="",
                display_name=getattr(user, "username", None)
                or user.get_full_name()
                or "Operator",
                faction_color=_faction_color_for(session),
                mesh_integrity=session.starting_integrity,
            )
    except Exception:
        # Lost the race (or a twin already exists) — the other row wins.
        return session.participants.filter(user_id=user.pk).first()


AUDIENCE_DISPLAY_NAME = "Audience"


def get_or_join_audience(session):
    """The board's one **Audience** seat — what an anonymous reader charts as (D39).

    A single `HexParticipant` with no user, named "Audience", created the first time somebody
    anonymous charts this board and reused by everyone who does afterwards. It is a real roster row
    because it owns real content: the audience's charts are answered, accepted and withdrawn as
    that seat, and a seat that owned content while being invisible would be two surfaces
    disagreeing about who charted a node.

    What a shared seat costs, stated here rather than discovered later:

    * **Whatever one anonymous reader submits, the next anonymous reader may withdraw** — one seat
      is one author, and `withdraw_submission` compares the seat, not the visitor.
    * A **second** anonymous chart of one node is refused exactly as a second chart by one account
      is ("you already have an open chart for this node"), because the rail's rule is per seat.
    * Nothing may be *claimed* as the Audience — `can_claim` still wants an account — so the seat
      holds no marks, appears in no bingo, and can document nothing.

    A **partial unique constraint** on `(session)` where `is_audience` is what makes "one seat"
    true in the database rather than hoped for; two readers charting at once would otherwise mint
    two audiences, so the create adopts the winner of that race, as `get_or_join_participant` does.
    """
    existing = session.participants.filter(is_audience=True).first()
    if existing is not None:
        return existing
    # Imported here for the same reason as in `get_or_join_participant`: the colour picker is the
    # Discord surface's helper, and a name should not make this service depend on that module.
    from spacemarches.services.discord_bingo import _faction_color_for

    try:
        with transaction.atomic():
            return HexParticipant.objects.create(
                session=session,
                user=None,
                is_audience=True,
                discord_user_id="",
                display_name=AUDIENCE_DISPLAY_NAME,
                faction_color=_faction_color_for(session),
                mesh_integrity=session.starting_integrity,
            )
    except Exception:
        # Lost the race: the other anonymous reader's row is the board's audience.
        return session.participants.filter(is_audience=True).first()


@transaction.atomic
def attach_discord_identity(user, discord_user_id: str) -> dict:
    """Give `user` every Mesh App participation and progression row held for a Discord id.

    Returns a small report (`{"participants", "progress_merged"}`) so a caller can say what
    happened. Idempotent: a second call with the same id adopts nothing further.
    """
    did = str(discord_user_id or "").strip()
    if user is None or not did:
        return {"participants": 0, "progress_merged": 0}

    adopted = 0
    for participant in _discord_participants(did):
        twin = (
            HexParticipant.objects.filter(session=participant.session, user=user)
            .exclude(pk=participant.pk)
            .first()
        )
        if twin is None:
            participant.user = user
            participant.save(update_fields=["user"])
            adopted += 1
            continue
        # The member already marked this board under their account: fold the Discord row into
        # the account row rather than refusing (a unique constraint guards each join row).
        _merge_participant(participant, twin)
        adopted += 1

    progress_merged = _merge_progress(user, did)
    return {"participants": adopted, "progress_merged": progress_merged}


def _discord_participants(discord_user_id: str):
    return list(
        HexParticipant.objects.select_for_update().filter(
            discord_user_id=discord_user_id, user__isnull=True
        )
    )


def _merge_participant(source: HexParticipant, target: HexParticipant) -> None:
    """Move `source`'s claims and bingos onto `target`, then drop `source`."""
    # Standing claims only (D65): a claim that was taken back is not something the merged identity
    # holds. The retracted rows are left behind with the old participant rather than copied, because
    # the history belongs to the mark that was made, not to whoever ends up answering for it.
    for claim in source.claims.standing().select_related("tile"):
        HexTileClaim.objects.get_or_create(tile=claim.tile, participant=target)
    for bingo in source.bingos.all():
        HexBingo.objects.get_or_create(
            participant=target, kind=bingo.kind, detail=bingo.detail
        )
    # Mesh state matters to whoever is left standing on a contested board.
    target.mesh_integrity = max(target.mesh_integrity, source.mesh_integrity)
    target.is_winner = target.is_winner or source.is_winner
    target.save(update_fields=["mesh_integrity", "is_winner"])
    source.delete()


def _merge_progress(user, discord_user_id: str) -> int:
    """Fold the Discord REZ rows into the account's, one per category. Returns how many merged."""
    merged = 0
    rows = list(
        PlayerCategoryProgress.objects.select_for_update().filter(
            discord_user_id=discord_user_id, user__isnull=True
        )
    )
    for row in rows:
        target = (
            PlayerCategoryProgress.objects.filter(user=user, category=row.category)
            .exclude(pk=row.pk)
            .first()
        )
        if target is None:
            # No account row yet: the Discord row simply becomes the account's.
            row.user = user
            row.discord_user_id = ""
            row.save(update_fields=["user", "discord_user_id"])
            merged += 1
            continue
        # Both sides have progress: sum the REZ, union the completed items, keep the higher
        # tier (`docs/mesh-app.md` Q2 — revisit if a link ever crosses two accounts).
        target.rez_points += row.rez_points
        target.highest_tier_cleared = max(
            target.highest_tier_cleared, row.highest_tier_cleared
        )
        if not target.unlocked_rank_title:
            target.unlocked_rank_title = row.unlocked_rank_title
        target.save(
            update_fields=["rez_points", "highest_tier_cleared", "unlocked_rank_title"]
        )
        target.completed_items.add(*row.completed_items.all())
        row.delete()
        merged += 1
    return merged
