"""A player's chart of a node, and the evidence for their own mark (D28–D31).

Two kinds, one record, one rail. What lives here is deliberately narrow:

**A submission is not an edit.** Nothing in this module writes a tile's content directly. Accepting a
*chart* hands it to the writer that already exists for that kind of content —
`hex_edit_service.place_tile_challenge` for a selection, `hex_edit_service.update_tile` for text — so
a node still has exactly two write paths, and they are the ones D26 built. This module decides *when*
one of them runs, never *how*.

**Evidence documents by derivation, not by writing.** A mark (`HexTileClaim`) is never touched: a node
is *documented* when the person who marked it also has an accepted evidence row for it
(`documented_nodes`), so retracting a mark cannot leave a confirmation behind, and an evidence row
that loses its mark stops saying anything without anything having to be cleaned up.

**Nothing here is reversible by accident.** A refusal writes nothing (`hex_edit_service.HexEditRefused`,
so the reader gets the service's own words back), a judged submission is not judged twice, and the one
way out of a rejection is a new row — which the model's partial unique constraint deliberately allows.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from spacemarches.models import (
    HexSubmissionRating,
    HexTileClaim,
    HexTileSubmission,
)
from spacemarches.services import hex_access, hex_edit_service, hex_engine
from spacemarches.services.hex_edit_service import AccessRefused, HexEditRefused
from spacemarches.services.hex_layout import CONTENT_BANDS

# A reason is a sentence or two about *why this*. It is a field, not a required gate: the form asks
# for it and the rail always shows it when it is not blank, but a selection that speaks for itself
# should not be refused for having no prose (2026-12-10j, recorded in `docs/mesh-app.md` §23.4).
MAX_REASON = 2_000
MAX_CHART_TITLE = 140
MAX_CHART_BODY = 20_000
# One archived Discord message, as text. Long enough for a real post, bounded because it is a field a
# reader can fill (the bot caps at the same number when it captures).
MAX_CAPTURE = 4_000
MAX_LINK = 500

KINDS = (HexTileSubmission.KIND_CHART, HexTileSubmission.KIND_EVIDENCE)


def _clean(text, limit: int, field: str) -> str:
    """A caller's text, stripped and bounded — the shape every field here takes."""
    value = "" if text is None else str(text)
    value = value.strip()
    if len(value) > limit:
        raise HexEditRefused(f"{field} may be {limit} characters.")
    return value


def _playable(session) -> None:
    """Why a submission may not be made on this board right now, in the claim paths' own words.

    Reuses `hex_engine.move_refusal` rather than restating "archived or complete": a board that
    refuses a *mark* must refuse a chart with the same sentence, or the two surfaces disagree about
    what the board is doing.
    """
    refusal = hex_engine.move_refusal(session)
    if refusal:
        raise HexEditRefused(refusal)


def _submittable(tile) -> None:
    if tile.state == "burned":
        raise HexEditRefused("Node is burned and permanently offline.")
    if tile.state == "locked":
        raise HexEditRefused("Node is locked behind Fog of War.")
    if tile.state == "contested":
        raise HexEditRefused("That node is contested — settle it before charting it.")


# --------------------------------------------------------------------------
# Submitting
# --------------------------------------------------------------------------


def submit_chart(
    session,
    participant,
    tile,
    *,
    item_id=None,
    title="",
    body_md="",
    claimed_difficulty=None,
    reason="",
) -> HexTileSubmission:
    """Propose what is on an **unassigned** node: a library challenge, or something written (D29).

    A chart is a *selection* (`item_id`) or *written* (`title` + `claimed_difficulty`) — never both
    and never neither, because the two are accepted by different writers and a row that claimed to be
    both would have to pick one at judgement time. A selection takes the challenge's own tier as its
    claim, so what the rail shows and what placement will write cannot disagree.

    The node must be empty: charting a node that already says something is asking the Storyteller to
    *change* content, which is the curator's power (D26) and not a player's proposal.
    """
    _playable(session)
    if tile.session_id != session.id:
        raise HexEditRefused("That node is not on this board.")
    _submittable(tile)
    if not tile.is_empty:
        raise HexEditRefused(
            "That node already has content. Ask the Storyteller to change it, or chart an empty one."
        )

    reason = _clean(reason, MAX_REASON, "A reason")
    item = None
    if item_id not in (None, "", 0, "0"):
        try:
            pk = int(item_id)
        except (TypeError, ValueError):
            raise HexEditRefused("Choose a challenge from the library, or write one.")
        from spacemarches.models import HexChallengeItem

        item = HexChallengeItem.objects.filter(pk=pk, is_active=True).first()
        if item is None:
            raise HexEditRefused("No such challenge in the library.")
        title = ""
        body_md = ""
        claimed_difficulty = item.difficulty
    else:
        title = _clean(title, MAX_CHART_TITLE, "A chart title")
        body_md = _clean(body_md, MAX_CHART_BODY, "A chart body")
        if not title:
            raise HexEditRefused("A chart needs a title, or a challenge selected from the library.")
        if isinstance(claimed_difficulty, bool) or not isinstance(claimed_difficulty, int):
            raise HexEditRefused("Say which tier you think this node is: 1, 2, 3 or 4.")
        if claimed_difficulty not in CONTENT_BANDS:
            raise HexEditRefused("A claimed tier must be 1, 2, 3 or 4.")

    with transaction.atomic():
        existing = (
            HexTileSubmission.objects.filter(
                tile=tile, participant=participant, kind=HexTileSubmission.KIND_CHART
            )
            # **The same condition as the unique constraint**, deliberately: a rejected row is not a
            # live one, and a check that forgot that would refuse the retry the constraint allows
            # (found 2026-12-10j by `test_a_rejected_chart_may_be_charted_again…`).
            .exclude(state=HexTileSubmission.STATE_REJECTED)
            .first()
        )
        if existing is not None:
            # A live row is either still being judged or already accepted — both are "you have had
            # your say about this node", and each is answered with the state it is actually in.
            raise HexEditRefused(
                "Your chart of this node is already accepted."
                if existing.state == HexTileSubmission.STATE_ACCEPTED
                else "You already have an open chart for this node."
            )
        submission = HexTileSubmission.objects.create(
            session=session,
            tile=tile,
            participant=participant,
            kind=HexTileSubmission.KIND_CHART,
            reason=reason,
            challenge_item=item,
            title=title,
            body_md=body_md,
            claimed_difficulty=claimed_difficulty,
        )
    return submission


def submit_evidence(
    session,
    participant,
    tile,
    *,
    link="",
    captured_text="",
    captured_author="",
    captured_at=None,
    attachments=None,
    reason="",
    captured_from="pasted",
) -> HexTileSubmission:
    """Document a node you have **marked**: the link, and what the message said (D31).

    Two things make this a record rather than a bookmark. The message's own text is captured *now*
    and stored here, so a deletion in Discord cannot take the score back; and it is captured against
    **your own mark**, so evidence for a node you have not marked is refused — a confirmation of
    nothing is a lie the rail would then repeat.

    A submission is **accepted as it is written**: confirming your own work needs no ruling, which is
    the user's answer for this pass. A Storyteller may still reject it once (a bad link, a doctored
    capture); the recovery from that is a new row, which the constraint allows.
    """
    _playable(session)
    if tile.session_id != session.id:
        raise HexEditRefused("That node is not on this board.")

    link = _clean(link, MAX_LINK, "A link")
    captured_text = _clean(captured_text, MAX_CAPTURE, "Captured text")
    reason = _clean(reason, MAX_REASON, "A reason")

    ids = parse_message_link(link) if link else {}
    if link and ids is None:
        raise HexEditRefused(
            "That link is not a Discord message. A message link looks like "
            "https://discord.com/channels/<server>/<channel>/<message>."
        )
    # **The text is the evidence; the link is where it came from.** A link on its own is refused
    # because a deleted message would leave a row that scores nothing and says nothing (Q22) — the
    # web process cannot fetch it, so the text has to arrive with the submission. The bot fills the
    # same field when it fetches a message itself (`captured_from="bot"`), so one rule serves both.
    if not captured_text:
        raise HexEditRefused(
            "Paste what the message said as well — a link alone dies with the message (Q22), and "
            "evidence with nothing to read is not evidence."
        )

    if not HexTileClaim.objects.filter(tile=tile, participant=participant).exists():
        raise HexEditRefused("Mark the field first — evidence documents your own mark.")

    if captured_text:
        captured_text = sanitize_capture(captured_text)

    with transaction.atomic():
        existing = HexTileSubmission.objects.filter(
            tile=tile, participant=participant, kind=HexTileSubmission.KIND_EVIDENCE
        ).exclude(state=HexTileSubmission.STATE_REJECTED).first()
        if existing is not None:
            raise HexEditRefused("You have already documented this node.")
        submission = HexTileSubmission.objects.create(
            session=session,
            tile=tile,
            participant=participant,
            kind=HexTileSubmission.KIND_EVIDENCE,
            state=HexTileSubmission.STATE_ACCEPTED,
            # Accepted with **no resolver**: nobody ruled on it, which is what an empty `resolved_by`
            # means. The rail reads "confirmed by the player" rather than naming a Storyteller.
            resolved_at=timezone.now(),
            reason=reason,
            link=link,
            message_id=(ids or {}).get("message_id", ""),
            channel_id=(ids or {}).get("channel_id", ""),
            guild_id=(ids or {}).get("guild_id", ""),
            captured_text=captured_text,
            captured_author=_clean(captured_author, 120, "A captured author"),
            captured_at=captured_at,
            captured_from=captured_from if captured_text else "",
            captured_attachments=list(attachments or []),
        )
    return submission


# --------------------------------------------------------------------------
# Rating (advisory — D30)
# --------------------------------------------------------------------------


def rate_submission(session, participant, submission, *, tier, note="") -> HexSubmissionRating:
    """Record what you think this chart's tier should be. **Decides nothing yet** (Q31).

    Three rules, each with a reason. It is *about the tier*, because "the community determines it was
    really Orange" is the only claim Q15/Q16 can charge for. A rater must be **on the board** — the
    board's roster is who gets a view worth recording, and unlike submitting (D28) rating does not add
    you to it. And a rating is only taken **while the chart is open**: once a Storyteller has ruled,
    another opinion is neither advice nor a record of the judgement.

    One rating per person, edited in place if they change their mind.
    """
    if not submission.is_chart:
        raise HexEditRefused("Only a charted node can be rated — evidence is not a claim about a tier.")
    if submission.participant_id == participant.id:
        raise HexEditRefused("A chart is not rated by the person who wrote it.")
    if not submission.is_open:
        raise HexEditRefused("That chart has already been ruled on.")
    if session.id != submission.session_id:
        raise HexEditRefused("That chart is not on this board.")
    if isinstance(tier, bool) or not isinstance(tier, int) or tier not in CONTENT_BANDS:
        raise HexEditRefused("A rating is a tier: 1, 2, 3 or 4.")
    note = _clean(note, 200, "A note")

    with transaction.atomic():
        rating, _created = HexSubmissionRating.objects.update_or_create(
            submission=submission,
            participant=participant,
            defaults={"tier": tier, "note": note},
        )
    return rating


# --------------------------------------------------------------------------
# Judging
# --------------------------------------------------------------------------


def resolve_submission(request, submission, *, accept: bool, reason="") -> HexTileSubmission:
    """The board's Storyteller accepts or rejects one submission (D30).

    **Acceptance writes the node**, and it writes it through the writer that already exists for what
    the chart is: a selection goes to `place_tile_challenge` (which sets `challenge_item` and
    `target_difficulty` together, D14/Q8), written text goes to `update_tile`. Both are called inside
    this transaction, so a writer that refuses (a bad tier, a retired item, a board that has since
    been archived) leaves the submission **open** — the ruling did not happen rather than half happen.

    A **rejection writes nothing at all**: the node keeps exactly what it had, which is what makes
    "try again" honest.

    Evidence is accepted when it is submitted (D31), so the only ruling it can take here is a
    rejection; that refusal says so in words rather than silently doing nothing.
    """
    session = submission.session
    if not hex_access.can_resolve_submission(session, request):
        raise AccessRefused("Only the board's Storyteller may rule on a submission.")
    reason = _clean(reason, MAX_REASON, "A reason")

    # Evidence is *already accepted* when it is written (D31), so "is it open?" is the wrong
    # question for it: the only ruling left is a rejection. Asked before the general gate, or the
    # answer a Storyteller needs is unreachable and evidence can never be refused at all (found
    # 2026-12-10j by `test_rejecting_evidence_stops_it_documenting_the_mark`).
    if submission.is_evidence:
        if accept:
            raise HexEditRefused(
                "Evidence is confirmed as it is submitted — a Storyteller may only reject it."
            )
        if submission.state != HexTileSubmission.STATE_ACCEPTED:
            raise HexEditRefused("That evidence has already been rejected.")
    elif not submission.is_open:
        raise HexEditRefused(
            "That submission has already been ruled on. A refused chart is answered by charting "
            "again, which leaves the first attempt on the record."
        )

    with transaction.atomic():
        if accept:
            _write_accepted_chart(request, session, submission)
        submission.state = (
            HexTileSubmission.STATE_ACCEPTED if accept else HexTileSubmission.STATE_REJECTED
        )
        submission.resolved_by = request.user
        submission.resolved_at = timezone.now()
        submission.resolution_reason = reason
        submission.save(
            update_fields=["state", "resolved_by", "resolved_at", "resolution_reason"]
        )
    return submission


def _write_accepted_chart(request, session, submission) -> None:
    """Hand an accepted chart to the one writer that owns that kind of content (D29)."""
    tile = submission.tile
    if submission.challenge_item_id:
        hex_edit_service.place_tile_challenge(
            request, session, tile, item_id=submission.challenge_item_id
        )
        return
    hex_edit_service.update_tile(
        request,
        session,
        tile,
        fields={
            "custom_title": submission.title,
            "custom_body_md": submission.body_md,
            "target_difficulty": submission.claimed_difficulty,
        },
    )


def withdraw_submission(request, submission) -> None:
    """Take back your own submission **while nothing has been decided**.

    An open proposal is the caller's own draft — nobody has relied on it and no ruling was written —
    so withdrawing removes the row rather than leaving a tombstone. A judged one is refused: that is
    history, and the recovery from a rejection is a new submission, not an erasure.
    """
    viewer = getattr(request, "user", None)
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        raise AccessRefused("Sign in to withdraw a submission.")
    if submission.participant.user_id != viewer.pk:
        raise AccessRefused("Only the person who submitted it may withdraw it.")
    if not submission.is_open:
        raise HexEditRefused("That submission has already been ruled on.")
    submission.delete()


# --------------------------------------------------------------------------
# Reading it back
# --------------------------------------------------------------------------


def documented_nodes(session, participant) -> set[tuple[int, int]]:
    """The nodes this participant has both **marked and documented** (D31, by derivation).

    Deliberately a read over two tables rather than a flag on the claim: unmarking a node, or having
    an evidence row rejected, must stop the node reading as documented, and a stored flag would have
    to be cleaned up in three places to keep that true.
    """
    if participant is None:
        return set()
    marked = {
        (q, r)
        for q, r in HexTileClaim.objects.filter(
            participant=participant, tile__session=session
        ).values_list("tile__q", "tile__r")
    }
    if not marked:
        return set()
    documented = set(
        HexTileSubmission.objects.filter(
            session=session,
            participant=participant,
            kind=HexTileSubmission.KIND_EVIDENCE,
            state=HexTileSubmission.STATE_ACCEPTED,
        ).values_list("tile__q", "tile__r")
    )
    return marked & documented


# --------------------------------------------------------------------------
# Discord evidence: a link, and what the message said
# --------------------------------------------------------------------------
# The web process holds no Discord credentials, so a link submitted here is captured only if the
# submitter pastes the text — or if the **bot** fetches the message and fills the same fields
# (`captured_from="bot"`). One parser, one sanitiser, so both doors fill the row identically.

_DISCORD_HOSTS = ("discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com")


def parse_message_link(text: str) -> dict | None:
    """The ids in a Discord message link, or None when the text is not one.

    Returns `{}` for a link we cannot read ids out of (a channel link, a link with a query string is
    still read), and `None` when the text is not a Discord link at all — the difference matters,
    because "not a message link" is a refusal while "a message link with no text" is only a warning.
    """
    from urllib.parse import urlparse

    raw = (text or "").strip()
    if not raw:
        return {}
    # A message may be pasted with other text around it; the link is the token that parses.
    for token in raw.split():
        candidate = token.strip("<>()[]")
        try:
            parsed = urlparse(candidate)
        except ValueError:
            continue
        if parsed.scheme not in ("http", "https"):
            continue
        host = (parsed.netloc or "").lower()
        if host not in _DISCORD_HOSTS:
            continue
        parts = [p for p in (parsed.path or "").split("/") if p]
        if len(parts) < 3 or parts[0] != "channels":
            return {}
        guild_id, channel_id, message_id = parts[1], parts[2], parts[3] if len(parts) > 3 else ""
        if not (guild_id.isdigit() and channel_id.isdigit()):
            return {}
        if not message_id.isdigit():
            return {}
        return {"guild_id": guild_id, "channel_id": channel_id, "message_id": message_id}
    return None


def sanitize_capture(text: str) -> str:
    """A captured message as plain text: tags gone, line breaks kept, length bounded.

    nh3 is the project's sanitiser, and it is asked to allow *nothing*: a captured message is
    displayed as text, so the safest reading of "capture what it said" is the words with any markup
    stripped rather than stored and rendered later. The rendered card escapes it again.
    """
    value = str(text or "")
    try:
        import nh3
    except ImportError:  # pragma: no cover - nh3 is a hard dependency of the project
        return value[:MAX_CAPTURE]
    cleaned = nh3.clean(value, tags=set())
    return cleaned[:MAX_CAPTURE]


def capture_from_message(message) -> dict:
    """The capture fields for a Discord message object — duck-typed, so a fake works in a test.

    Everything the archived card shows is read here: the body, the author's display name, when the
    message was *written* (not when it was captured), and the attachments **as links** — nothing is
    downloaded or stored (Q34).
    """
    author = getattr(message, "author", None)
    display = (
        getattr(author, "display_name", None)
        or getattr(author, "name", None)
        or getattr(author, "global_name", None)
        or "Unknown"
    )
    attachments = []
    for attachment in list(getattr(message, "attachments", []) or [])[:10]:
        name = str(getattr(attachment, "filename", "") or "attachment")
        content_type = str(getattr(attachment, "content_type", "") or "")
        attachments.append(
            {
                "name": name[:120],
                "url": str(getattr(attachment, "url", "") or "")[:MAX_LINK],
                # A hint for the card, not a decision: the image itself is never fetched or stored
                # (Q34), so this only chooses whether the row offers a link or a thumbnail slot.
                "is_image": content_type.startswith("image/")
                or name.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")),
            }
        )
    return {
        "link": str(getattr(message, "jump_url", "") or "")[:MAX_LINK],
        "captured_text": sanitize_capture(getattr(message, "content", "") or ""),
        "captured_author": str(display)[:120],
        "captured_at": getattr(message, "created_at", None),
        "attachments": attachments,
        "captured_from": "bot",
    }
