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

**A board may pre-approve its charts.** `HexSession.chart_approval` is *custom* — every chart waits
for the Storyteller, the behaviour the rail shipped with — or *all* (D41): under *all* a chart is
written to its node as it is submitted, and the row records that **no person ruled on it**
(`resolved_by` stays NULL). A decision a rule made says that it was the rule's.

**The Audience charts too.** An anonymous reader submits as the board's single `Audience` seat
(D39), so the participant this module is handed may have no account — and everything that compares
a participant to a viewer (`is_open`, withdrawal, ratings) still compares the same field it always
did.

**Nothing here is reversible by accident.** A refusal writes nothing (`hex_edit_service.HexEditRefused`,
so the reader gets the service's own words back), a judged submission is not judged twice, and the one
way out of a rejection is a new row — which the model's partial unique constraint deliberately allows.
"""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from spacemarches.models import (
    HexChallengeItem,
    HexSession,
    HexSubmissionRating,
    HexTile,
    HexTileClaim,
    HexTileSubmission,
)
from spacemarches.services import (
    hex_access,
    hex_clock,
    hex_duplicate_service,
    hex_edit_service,
    hex_engine,
)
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

KINDS = (
    HexTileSubmission.KIND_CHART,
    HexTileSubmission.KIND_EVIDENCE,
    HexTileSubmission.KIND_SUGGESTION,
)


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
# The window (D59)
# --------------------------------------------------------------------------
# A chart of a **front-line** node opens the frontier's grace period: the interval a player who
# moves forward gives to those behind them so their advance does not wait on stragglers (§31). It is
# not a lock-in and nothing auto-accepts -- expiry changes no submission's fate, it only frees the
# player who opened it.
#
# The instant is stamped at the act that opens the window and never recomputed. Whether a chart
# *opened* a window is a fact about the moment it was made, and the frontier moves on afterwards: a
# reader that re-derived "was this tile on the front line" would be answering a question about a
# different board.
#
# One null, two questions. `window_ends_at is None` means "this chart opened no window", and the
# clock reads the same null as "no deadline, so nothing has passed" -- both correct, and opposite.
# That is why the reader below is not a delegation, and why a falsiness check anywhere near this
# field is a bug in either direction.


def _open_window(session: HexSession, tile: HexTile, submission: HexTileSubmission) -> None:
    """Stamp this chart's deadline if it was made on the front line, on a board that has a window.

    Both conditions are ordinary refusals rather than errors -- a board with no window and a chart of
    settled ground are the normal case -- and the absence of a deadline is how the row records that.
    Null means "opened no window", never "expired", and `window_is_open` below is where that
    distinction is enforced, because it is not one the clock can make on a reader's behalf.
    """
    if not session.window_hours:
        return
    if (tile.q, tile.r) not in {(t.q, t.r) for t in hex_engine.frontier_tiles(session)}:
        return
    if submission.created_at is None:
        # Belt and braces: an unsaved row has no start to measure from, and inventing one would
        # make the deadline disagree with the timestamp a reader sees beside it.
        return
    # The start is the submission's own `created_at`, not a fresh reading of the clock: the window
    # begins when the chart was made, and taking it from the row means the stored pair is exactly
    # `created_at + window_hours` rather than that plus however long the INSERT took.
    submission.window_ends_at = hex_clock.deadline(
        submission.created_at, timedelta(hours=session.window_hours)
    )
    submission.save(update_fields=["window_ends_at"])


def window_is_open(submission: HexTileSubmission, *, at=None) -> bool:
    """Is this submission's grace period still standing? (D59)

    **The one comparison that has to be made here rather than delegated.** `hex_clock.has_passed`
    answers a null instant with `False` -- *"no deadline, so nothing has passed"* -- which is right
    for a clock and backwards for a window: a submission that opened no window has nothing to wait
    on, so it is not holding the edge, and delegating blindly would call every windowless submission
    a player mid-wait. Two questions over one null, and the clock can only answer its own.

    This is a test for `None`, not a falsiness check: `None` is a value the field stores and means
    "no window", whereas a deadline that has passed is a different fact with the same answer.
    """
    if submission.window_ends_at is None:
        return False
    return not hex_clock.has_passed(submission.window_ends_at, at=at)


def open_windows(session: HexSession, *, at=None) -> list[HexTileSubmission]:
    """The submissions still holding the edge on this board (D59).

    Only **live** charts. A chart a Storyteller has ruled on is finished with either way -- an
    accepted one is a move that happened, a rejected one is a move that failed -- and neither is a
    player waiting on anybody. (Found 2026-12-13 by the bug pass, after the tests were already green:
    counting ruled-on rows made this answer **twice for one tile**, which is the shape of the bug)
    A rejection is exactly what allows a retry, so the retry's stamped row and the rejected one both
    matched, and the rejected one was briefly *the* answer.

    The frontier is a thin band and a window is opened at most once per chart on it, so the candidate
    set -- every live submission on this board that opened one -- stays small, and the boundary rule
    stays in `hex_clock` instead of being spelled a second time in SQL. A queryset filter would be
    faster and would be a *second* answer to "has this passed", which is the drift the clock exists
    to prevent. The two conditions are different in kind: `state` is a fact about this row, and
    whether the window has passed is the clock's question.
    """
    candidates = session.submissions.filter(
        window_ends_at__isnull=False, state=HexTileSubmission.STATE_PROPOSED
    ).select_related("tile", "participant")
    return [s for s in candidates if window_is_open(s, at=at)]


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
    *change* content, which is the curator's power (D26) and not a player's proposal. And a challenge
    the board already carries is refused for the same reason (D39) — an item standing on a node is
    content of this board, wherever it stands.

    The participant may be the board's shared **Audience** seat (D39): the rail neither knows nor
    asks whether the charter has an account, except for the one difference the user named — a seat
    with no account chooses from the library and may not describe a challenge of its own.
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
        item = HexChallengeItem.objects.filter(pk=pk, is_active=True).first()
        if item is None:
            raise HexEditRefused("No such challenge in the library.")
        # D39: an item already standing on this board is not a chart of this node — it is a request
        # to *change* what the board says, which is the curator's power (D26) and not a player's
        # proposal. Refused here rather than only hidden from the picker, because the picker is
        # presentation and this is the guarantee: `exclude_placed` in the drawer can only filter
        # the tiles that reader may see, and a locked node's item is not one of them.
        if HexTile.objects.filter(session=session, challenge_item=item).exists():
            raise HexEditRefused(
                "That challenge is already on this board. Chart a node with one it does not have."
            )
        title = ""
        body_md = ""
        claimed_difficulty = item.difficulty
    else:
        # D39: describing your own challenge is the one thing an account adds to a chart — the
        # user's answer turned into a rule. Asked here as well as in the form, because a form is a
        # suggestion and this is the rule: an anonymous caller posting a title is refused, not
        # quietly filed as the Audience's own words.
        if participant.is_audience:
            raise HexEditRefused(
                "Charting as the Audience means choosing a challenge from the library — sign in to "
                "describe one of your own."
            )
        title = _clean(title, MAX_CHART_TITLE, "A chart title")
        body_md = _clean(body_md, MAX_CHART_BODY, "A chart body")
        if not title:
            raise HexEditRefused("A chart needs a title, or a challenge selected from the library.")
        if isinstance(claimed_difficulty, bool) or not isinstance(claimed_difficulty, int):
            raise HexEditRefused("Say which tier you think this node is: 1, 2, 3 or 4.")
        if claimed_difficulty not in CONTENT_BANDS:
            raise HexEditRefused("A claimed tier must be 1, 2, 3 or 4.")

    with transaction.atomic():
        # Was an inline filter that had to remember the rejected-row exclusion and, since D62, the
        # node's own repeatability. One function now answers both, for all three kinds.
        existing = _live_submission(tile, participant, HexTileSubmission.KIND_CHART)
        if existing is not None:
            # A live row is either still being judged or already accepted — both are "you have had
            # your say about this node", and each is answered with the state it is actually in.
            raise HexEditRefused(
                "Your chart of this node is already accepted."
                if existing.state == HexTileSubmission.STATE_ACCEPTED
                else "You already have an open chart for this node."
            )
        # **A suggestion is the same say in its other form** (D61), so one voice cannot stack two
        # proposals for one node. The per-kind constraint cannot see this — keying on `kind` is what
        # makes a chart and a suggestion independent rows — and its own docstring is why it matters:
        # "stacking them would let one voice fill a rail". Evidence stays outside this rule for the
        # reason it is a different kind at all: it documents a *mark*, which is a layer of its own,
        # so a node may carry a chart and an evidence row without that being two proposals.
        _refuse_rival_kind(
            tile,
            participant,
            HexTileSubmission.KIND_SUGGESTION,
            "You have already suggested what this node is. Withdraw that first, or wait for a ruling.",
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
        _open_window(session, tile, submission)
        if session.chart_approval == HexSession.CHART_APPROVAL_ALL:
            # D41: the board pre-approves, so the ruling happens here — inside the same
            # transaction, through the same writer a Storyteller's acceptance uses, and recorded
            # as nobody's. A chart that the writer refuses takes the row with it: the board did not
            # accept a chart it could not write.
            return _accept_submission(session, submission, request=None, reason="")
    return submission


def _evidence_parts(link: str, captured_text: str) -> tuple[str, str, dict]:
    """The link's shape and the floor under evidence — one spelling, two callers (D60, D61).

    Extracted when the **suggestion** became the second caller. `submit_evidence` and
    `submit_suggestion` say the same two things about a capture — a link has to be a Discord message
    link, and evidence has to be *something* — and two copies would drift apart one refusal at a
    time, which is the failure mode this file's other extractions were made for.
    """
    ids = parse_message_link(link) if link else {}
    if link and ids is None:
        raise HexEditRefused(
            "That link is not a Discord message. A message link looks like "
            "https://discord.com/channels/<server>/<channel>/<message>."
        )
    # **Q22 reversed 2026-12-13 (D60).** The rule was *"the text is the evidence; the link is where
    # it came from"*, and a bare link was refused because the web process cannot fetch it — so a
    # deleted message would leave a row that scores nothing and says nothing. The user's answer:
    # *"I would like to make it so a link is valid. However, if a link is provided - perhaps a
    # field/line for 'Archive the text'?"* So a link alone **is** evidence: it points at where the
    # thing happened, which is what *"I claimed it because it happened here"* actually is. Archiving
    # the words becomes an **offer the row records having taken or not** (`captured_from`).
    #
    # What survives of Q22 is the floor, and it is the old refusal one step weaker: evidence has to be
    # *something*. Neither a link nor the words is still a row with nothing behind it.
    if not link and not captured_text:
        raise HexEditRefused(
            "Evidence is a link to where it happened, or what the message said. One of the two has "
            "to be here — a claim with neither has nothing behind it."
        )
    return link, captured_text, (ids or {})


def _live_submission(tile, participant, kind: str):
    """This person's one live submission of this kind on this node — or `None` if the node repeats.

    **One function for the three doors (D62).** This is `hex_one_live_submission_per_kind`, which used
    to be a partial unique index and is now a check: an index condition can only see its *own* row, so
    "unless the node is repeatable" — `HexTile.is_repeatable`, another table's column — is not
    expressible in it. `HexTileSubmission.Meta` records where the constraint was and what the move
    cost; the short version is that the rule is now something each door has to ask, which is why they
    all ask *this* one instead of three filters that agree by luck.

    **The rejected-row exclusion is the part most easily lost in a move.** A rejected row is not a live
    one, so a refusal must leave the node open to the person who tried — found 2026-12-10j by
    `test_a_rejected_chart_may_be_charted_again…`, and the reason this is a named condition rather
    than a bare `exists()`.

    `None` does not mean "there are no rows": a repeatable node with three attempts on it answers
    `None` too, and a caller that reads the two as the same thing has stopped asking the node's
    question. Every caller here only cares whether to refuse, which is why the return shape is
    "the row that blocks you, or nothing".
    """
    if tile.is_repeatable:
        return None
    return (
        HexTileSubmission.objects.filter(tile=tile, participant=participant, kind=kind)
        .exclude(state=HexTileSubmission.STATE_REJECTED)
        .first()
    )


def _refuse_rival_kind(tile, participant, kind: str, words: str) -> None:
    """Refuse a **live** submission of another kind by the same person on the same node (D61).

    The same condition as `hex_one_live_submission_per_kind` — a rejected row is not a live one —
    because a rule that forgot it would refuse the retry the constraint deliberately allows.
    """
    existing = (
        HexTileSubmission.objects.filter(tile=tile, participant=participant, kind=kind)
        .exclude(state=HexTileSubmission.STATE_REJECTED)
        .first()
    )
    if existing is not None:
        raise HexEditRefused(words)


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
    """Document a node you have **marked**: where it happened, and — if you choose — what was said (D31).

    Evidence is captured against **your own mark**, so evidence for a node you have not marked is
    refused: a confirmation of nothing is a lie the rail would then repeat. (A **suggestion** is the
    other door, and D61 is why it needed one — a frontier node cannot be marked at all, so requiring
    a mark would have made the frontier's own evidence impossible to record.)

    **A link is evidence; the archived words are an offer (Q22 reversed, 2026-12-13).** The floor
    below is what is left of the old rule.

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

    link, captured_text, ids = _evidence_parts(link, captured_text)

    # **D65 history reader — deliberately not `.standing()`.** The user's answer: evidence *may* be
    # filed for a mark that has been taken back, *"but flagged for the Storyteller"*. So this asks
    # whether the participant has **ever** marked the node, and the flag on the row says the mark is
    # gone. Every other claim read wants `standing()`; this one has to say so out loud.
    if not HexTileClaim.objects.filter(tile=tile, participant=participant).exists():
        raise HexEditRefused("Mark the field first — evidence documents your own mark.")

    if captured_text:
        captured_text = sanitize_capture(captured_text)

    with transaction.atomic():
        if _live_submission(tile, participant, HexTileSubmission.KIND_EVIDENCE) is not None:
            raise HexEditRefused("You have already documented this node.")

        # **The same message is not a second submission (D64, phase 1).** An identity that can be
        # *proved* — the same parsed message, or the same link with no readable id — is refused
        # outright: re-filing it cannot turn one message into two pieces of evidence. Asked *after* the
        # live-slot rule, and it excludes refused rows the same way — a rejection asks for the evidence
        # again, done properly, and that retry is usually the *same* message with the words archived
        # (`hex_duplicate_service.same_act`; two pre-existing pins settled it).
        #
        # A bare paste is untouched by this and cannot be: it has no identity at all (the rule the user
        # gave when D62 was described), which is what phases 2 and 3 are for.
        earlier = hex_duplicate_service.same_act(
            tile, participant, message_id=ids.get("message_id", ""), link=link
        )
        if earlier is not None:
            raise HexEditRefused(
                "That is the same message you already filed here. Two attempts need two pieces of "
                "evidence — a different message, or the words themselves."
            )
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
            # **How the row was captured, and the only place the three differ.** `bot` fetched the
            # message itself, `pasted` carries the archived words, and `link` is a pointer with no
            # archive — which is exactly the row a deleted message takes with it. Reading it back is
            # how the rail, and later the rep phase, tells an archive from a pointer.
            captured_from=(captured_from if captured_text else "") or ("link" if link else ""),
            captured_attachments=list(attachments or []),
        )
    return submission


# --------------------------------------------------------------------------
# The frontier's suggestion (D61)
# --------------------------------------------------------------------------
# The user's shape for it: *"Instead of submitting an evidence, you submit a suggestion for the
# frontier tile - with a piece of evidence that supports the suggestion/claim."* So a suggestion is a
# chart **that must be evidenced** and **that may only be made on the front line** — the evidence is
# what makes it a suggestion, because a proposal with nothing behind it is already expressible and
# that is what the chart form is for.
#
# **The fog is not a gate here, and §38.2's first design was wrong about that.** It had a suggestion
# reaching fogged ground, with `_submittable`'s `locked` refusal becoming verb-dependent. The user's
# answer took it back: *"Should not allow submission in the first place. Removing fog of war should be
# an adjacency discovery. Thus - a seen frontier node, with a challenge is 'do the challenge'. An
# empty node should have the submission box."* Fog is lifted by **adjacency** (`_mark_shared_tile`
# opens the ring on `goals_map`), so a suggestion lands on ground the reader has already been shown,
# and three simplifications fall out: `_submittable` is untouched, the `is_empty` guard stays — and it
# no longer leaks, because a *disclosed* node's emptiness is already in the payload and only locked
# nodes are masked — and what acceptance would do to hidden authored content never arises, because a
# suggestion cannot be made where content stands.


def submit_suggestion(
    session,
    participant,
    tile,
    *,
    title="",
    body_md="",
    claimed_difficulty=None,
    link="",
    captured_text="",
    captured_author="",
    reason="",
) -> HexTileSubmission:
    """Propose what an **empty frontier node** is, with the evidence for saying so (D61).

    Three gates, each with a reason, and the first two are `submit_chart`'s unchanged:

    * the node is **empty** — a node that already says something is asking for a *change*, which is
      the curator's power (D26). Where it is not empty the move is to play it, not to propose over
      it, and the user said so: *"a seen frontier node, with a challenge is 'do the challenge'."*
    * it is on the **front line** — D58's law, read rather than re-derived. The suggestion is a claim
      about the ring next to what the party has reached, and because the fog boundary is visible on
      the board, gating here tells the reader nothing they could not already see.
    * the evidence is **not optional**. This is the one gate a chart does not have, and it is the
      whole difference between the two: take the evidence away and a suggestion is a chart.

    No window is opened, and that is deliberate rather than an omission. `_open_window` stamps the
    grace period a player who **moves forward** gives to those behind them (§31), and the frontier
    moves on **marks** — a suggestion proposes content, it does not advance anybody. Whoever plays the
    node opens the window, because playing it is the move.
    """
    _playable(session)
    if tile.session_id != session.id:
        raise HexEditRefused("That node is not on this board.")
    _submittable(tile)
    if not tile.is_empty:
        raise HexEditRefused(
            "That node already has content. A suggestion is for an empty frontier node — where one "
            "carries a challenge, the move is to do the challenge."
        )
    # `frontier_tiles` returns **tiles**, not coordinates, and it already excludes what somebody
    # holds — so this single membership test is the whole of D58's law as it applies here.
    if (tile.q, tile.r) not in {(t.q, t.r) for t in hex_engine.frontier_tiles(session)}:
        raise HexEditRefused(
            "A suggestion is for a node on the edge of the fog. Chart this one instead — it is "
            "already open ground."
        )

    title = _clean(title, MAX_CHART_TITLE, "A suggested title")
    body_md = _clean(body_md, MAX_CHART_BODY, "A suggested body")
    reason = _clean(reason, MAX_REASON, "A reason")
    link = _clean(link, MAX_LINK, "A link")
    captured_text = _clean(captured_text, MAX_CAPTURE, "Captured text")
    if participant.is_audience:
        raise HexEditRefused(
            "A suggestion carries evidence, and evidence needs an account to stand behind it. Sign "
            "in, or chart a challenge from the library."
        )
    if not title:
        raise HexEditRefused("Say what you think is there — a suggestion needs a title.")
    if isinstance(claimed_difficulty, bool) or not isinstance(claimed_difficulty, int):
        raise HexEditRefused("Say which tier you think this node is: 1, 2, 3 or 4.")
    if claimed_difficulty not in CONTENT_BANDS:
        raise HexEditRefused("A claimed tier must be 1, 2, 3 or 4.")

    # The link's shape and the floor, in `submit_evidence`'s own words — one spelling, because the
    # rail should not explain a bad link two ways depending on which door it came through.
    link, captured_text, ids = _evidence_parts(link, captured_text)
    captured_text = sanitize_capture(captured_text) if captured_text else ""

    with transaction.atomic():
        existing = _live_submission(tile, participant, HexTileSubmission.KIND_SUGGESTION)
        if existing is not None:
            raise HexEditRefused(
                "Your suggestion for this node is already accepted."
                if existing.state == HexTileSubmission.STATE_ACCEPTED
                else "You already have an open suggestion for this node."
            )
        _refuse_rival_kind(
            tile,
            participant,
            HexTileSubmission.KIND_CHART,
            "You have already charted this node. Withdraw that first, or wait for a ruling.",
        )
        # The same phase-1 identity rule as `submit_evidence`, in the same words — a suggestion is a
        # chart that *must* carry evidence (D61), so it can be a duplicated act in exactly the same way,
        # and one spelling of the refusal is the point (D64). Refused rows are excluded here too:
        # `test_a_rejected_suggestion_may_be_made_again` is the pin that says a refusal does not take
        # the message with it.
        earlier = hex_duplicate_service.same_act(
            tile, participant, message_id=ids.get("message_id", ""), link=link
        )
        if earlier is not None:
            raise HexEditRefused(
                "That is the same message you already filed here. Two attempts need two pieces of "
                "evidence — a different message, or the words themselves."
            )
        submission = HexTileSubmission.objects.create(
            session=session,
            tile=tile,
            participant=participant,
            kind=HexTileSubmission.KIND_SUGGESTION,
            reason=reason,
            title=title,
            body_md=body_md,
            claimed_difficulty=claimed_difficulty,
            link=link,
            message_id=ids.get("message_id", ""),
            channel_id=ids.get("channel_id", ""),
            guild_id=ids.get("guild_id", ""),
            captured_text=captured_text,
            captured_author=_clean(captured_author, 120, "A captured author"),
            # Same three values as evidence, same meaning: `bot` fetched it, `pasted` archived the
            # words, `link` is a pointer with no archive (D60).
            captured_from=("pasted" if captured_text else "") or ("link" if link else ""),
        )
        if session.chart_approval == HexSession.CHART_APPROVAL_ALL:
            # D41's one rule, applied to the second kind: a board that pre-approves charts writes
            # a suggestion the same way, through the same writer a Storyteller's acceptance uses.
            return _accept_submission(session, submission, request=None, reason="")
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
    # **A suggestion is rateable, and that is forced by the pane rather than chosen.** The payload's
    # own `can_rate` is `is_open and not is_evidence` (D30), so a suggestion arrives at the rail
    # already carrying a rate control — and a service that refused it would be the D39 mistake in
    # reverse, offering a control whose only possible answer is a refusal. The rule is also right on
    # its merits: a suggestion *is* a claim about a tier, which is the only thing rating is about.
    if not (submission.is_chart or submission.is_suggestion):
        raise HexEditRefused(
            "Only a charted or suggested node can be rated — evidence is not a claim about a tier."
        )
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


def _clean_code(value) -> str:
    """A ruling's **reason code**, or a refusal (D64b).

    Blank is allowed and means what it says: a Storyteller may rule without fitting the ruling into a
    category, and a board's own pre-approval (D41) has no category to fit into. An *unknown* code is
    refused rather than stored — a typo that reaches the database is a ruling nobody can count, and
    counting is the whole reason codes exist.
    """
    code = (value or "").strip()
    if not code:
        return ""
    if code not in dict(HexTileSubmission.RESOLUTION_CODE_CHOICES):
        raise HexEditRefused(
            "That is not a reason this board offers. Rule again with one of the ones it does."
        )
    return code


def resolve_submission(request, submission, *, accept: bool, reason="", code="") -> HexTileSubmission:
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
    # **The type of response, beside the note (D64b).** Validated here rather than at the door, so
    # every caller — the rail today, Discord later — gets the same refusal for the same typo.
    code = _clean_code(code)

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

    if accept:
        return _accept_submission(session, submission, request=request, reason=reason, code=code)

    with transaction.atomic():
        submission.state = HexTileSubmission.STATE_REJECTED
        submission.resolved_by = _ruling_account(request)
        submission.resolved_at = timezone.now()
        submission.resolution_reason = reason
        submission.resolution_code = code
        submission.save(
            update_fields=[
                "state",
                "resolved_by",
                "resolved_at",
                "resolution_reason",
                "resolution_code",
            ]
        )
    return submission


def _ruling_account(request):
    """The account a ruling is filed under — or `None` when the ruler has no account.

    An **anonymous Storyteller** may rule on the board they built (the session grant is one of the
    four ways to hold that authority), and `request.user` is then `AnonymousUser`, which the FK
    rejects with a `ValueError`. Found 2026-12-11 by reading `resolve_submission` against its own
    promise, while splitting this path: accepting a chart on a board built while signed out would
    have been a 500 rather than a ruling. A ruler with no account records no account — the reason
    and the timestamp still say the ruling happened, and `resolved_by` being NULL is already how a
    rule's own decision is written down (D41).
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    return None


def _accept_submission(session, submission, *, request, reason, code="") -> HexTileSubmission:
    """Write an accepted chart and record the ruling — one ruling, whichever door it came through.

    Two callers reach this, and that is why it exists: `resolve_submission`, where a Storyteller
    accepted it, and `submit_chart` on a board whose approval mode pre-approves (D41), where nobody
    did. The write and the bookkeeping are the same in both; `resolved_by` is the one thing that
    differs, and it is **NULL** for the pre-approval because a decision a rule made is not a
    person's.
    """
    with transaction.atomic():
        _write_accepted_chart(session, submission)
        submission.state = HexTileSubmission.STATE_ACCEPTED
        submission.resolved_by = None if request is None else _ruling_account(request)
        submission.resolved_at = timezone.now()
        submission.resolution_reason = (
            reason
            if request is not None
            else "Approved by this board's rule: it writes a chart as it is submitted."
        )
        # A rule's pre-approval carries **no code**, for the reason it carries no `resolved_by`: no
        # person decided anything, so there is no type of response to record (D41). Written out rather
        # than left to default, so the two are visibly the same statement.
        submission.resolution_code = code if request is not None else ""
        submission.save(
            update_fields=[
                "state",
                "resolved_by",
                "resolved_at",
                "resolution_reason",
                "resolution_code",
            ]
        )
    return submission


def _write_accepted_chart(session, submission) -> None:
    """Hand an accepted chart to the one writer that owns that kind of content (D29).

    It calls the **write** rather than the door: `place_tile_challenge` and `update_tile` each ask
    for a Storyteller's request, and a ruling that a board made by rule carries none (D41). Those
    two private names are reached across the module boundary deliberately — there is one write here
    either way, and a second *public* spelling of it is exactly what this design exists to avoid
    (the same call `hex_service` makes on `discord_bingo._faction_color_for`).

    Neither writer is told who is asking, and neither needs to be: what a tile's content may be is
    decided by `HexTile`'s own rules, and who may ask was settled at the door — for the Storyteller's
    ruling in `resolve_submission`, for the pre-approval in `submit_chart`.
    """
    tile = submission.tile
    if submission.challenge_item_id:
        hex_edit_service._place_tile_challenge(
            session, tile, item_id=submission.challenge_item_id
        )
        return
    hex_edit_service._update_tile(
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
        # **D65 history reader — deliberately not `.standing()`.** A node someone documented stays
        # documented however the mark ended; the evidence is the record, and answer 1 keeps it.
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


def my_open_kinds(session, participant) -> dict[tuple[int, int], set[str]]:
    """The kinds this viewer still has standing on each node, keyed `(q, r)` (D67).

    **The client's half of `_refuse_rival_kind`.** That rule refuses a submission of one kind while a
    live row of the other stands, and it deliberately does **not** read the node's repeatability
    (`docs/mesh-app.md` §49): repeatability repeats *the same act*, and a chart and a suggestion are
    still one voice's one say. So when the pane widens its chart and suggestion boxes to a repeatable
    node, it has to know which of the two this viewer already holds — or it draws a form whose only
    outcome is a refusal, which is exactly the defect D63 opened and D61 left reachable on an empty
    frontier node.

    **Derived, never stored**, for the reason `documented_nodes` above is: a rejected row stops
    standing, so a retry reads as free with nothing to clean up in three places.

    The exclusion is `_refuse_rival_kind`'s own — *a rejected row is not a live one* — kept as one
    condition rather than two that agree by luck, since a rule that forgot it would hide the retry the
    refusal deliberately allows.

    A viewer with no participant answers `{}` rather than raising: the Audience holds nothing, which
    is the honest empty answer and not a special case.
    """
    if participant is None:
        return {}
    rows = (
        HexTileSubmission.objects.filter(session=session, participant=participant)
        .exclude(state=HexTileSubmission.STATE_REJECTED)
        .values_list("tile__q", "tile__r", "kind")
        .distinct()
    )
    open_kinds: dict[tuple[int, int], set[str]] = {}
    for q, r, kind in rows:
        open_kinds.setdefault((q, r), set()).add(kind)
    return open_kinds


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
