"""Editing a board — the one write path for every change a Storyteller makes to it.

The views parse a request and translate a refusal into a status code. They do not decide what
may change, and they do not decide *who* may: `hex_access.is_storyteller` answers that, asked
**here** rather than in the view, so an endpoint that forgets to ask cannot be walked through
(the house rule — access is decided where the caller cannot opt out of).

Every function refuses before it writes. `HexEditRefused` carries a message fit for the reader
and the status the view should answer with; nothing is written when it is raised.

One write path per concern:
  rename / status / archive / restore  -> `HexSession`
  a tile's content, tier and state     -> `HexTile`
  the shape of the grid                -> `hex_engine.resize_grid` (placement lives in the engine)
  the steward list                     -> `HexSteward`, owner only
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from spacemarches.models import (
    HexCategory,
    HexChallengeItem,
    HexSession,
    HexSteward,
    HexTile,
)
from spacemarches.services import hex_access, hex_engine
from spacemarches.services.hex_layout import CONTENT_BANDS, UNCHARTED_BAND

# The board's own status machine. `archived_at` is deliberately *not* one of these values:
# archiving must not say what the board was, or a completed board would come back active.
EDITABLE_STATUSES = ("lobby", "active", "complete")
# Read off the model rather than spelled again: the label a Storyteller chooses and the value a
# ruling reads are one list (D41). `test_hex_edit` pins that this list is what the field offers.
CHART_APPROVAL_MODES = tuple(value for value, _label in HexSession.CHART_APPROVAL_CHOICES)

MAX_TITLE = 160
MAX_CUSTOM_TITLE = 140
MAX_CUSTOM_BODY = 20_000  # a body is prose, not a dump: the drawer is a 430px panel
MAX_STEWARDS = 20  # bounded lists are the house rule; a board is not a mailing list
TILE_FIELDS = (
    "custom_title",
    "custom_body_md",
    "state",
    "target_difficulty",
    # **The repeatability flag (D66).** It is a property of the node in the same way the tier and the
    # state are — a rule about what may happen here — so it belongs in the node editor's door rather
    # than in a second one. The ruling (§44) is that the flag is **read live**: flipping it changes
    # what may be attempted from that moment on and leaves everything already recorded alone.
    "is_repeatable",
)
TILE_STATES = {key for key, _label in HexTile.STATE_CHOICES}

# A **library** challenge's editable face (D26c/D26d). Deliberately does not include `slug`: a
# slug is an address other rows and tools may quote, and renaming it is not an edit a Storyteller
# asked for. `is_active` is not here either — retiring has its own verb, so it can never ride in
# on a normal edit.
ITEM_FIELDS = ("title", "description_md", "difficulty", "rez_value", "category")
MAX_ITEM_TITLE = 140
MAX_ITEM_BODY = 20_000
# REZ is one per tier: `seed_hex_bingo` writes `rez_value = difficulty`, the model's help text says
# 1–4, and `hex_engine` already floors anything under 1 at 1 when it scores a claim. So the bound is
# the product's own ladder — read off `CONTENT_BANDS` rather than written out again — and not a
# number invented for a form. The column is unbounded: a form without a bound hands the reader a way
# to write 10**9 into a score.
MIN_REZ = min(CONTENT_BANDS)
MAX_REZ = max(CONTENT_BANDS)

_UNSET = object()


class HexEditRefused(Exception):
    """A refusal, in words the reader can act on. Nothing was written."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


class AccessRefused(HexEditRefused):
    def __init__(self, message: str = "Only the board's Storyteller may do that."):
        super().__init__(message, status=403)


def _require_storyteller(request, session) -> None:
    if not hex_access.is_storyteller(session, request):
        raise AccessRefused()


def _require_owner(request, session) -> None:
    if not hex_access.is_owner(session, request):
        raise AccessRefused("Only the board's creator may name co-Storytellers.")


def _require_editable(session) -> None:
    if session.is_archived:
        raise HexEditRefused("This board is archived. Restore it before editing.")


# --------------------------------------------------------------------------
# The board itself
# --------------------------------------------------------------------------


def rename_board(request, session, *, title) -> HexSession:
    _require_storyteller(request, session)
    _require_editable(session)
    title = (title or "").strip()
    if not title:
        raise HexEditRefused("A board needs a title.")
    if len(title) > MAX_TITLE:
        raise HexEditRefused(f"A board title may be {MAX_TITLE} characters.")
    session.title = title
    session.save(update_fields=["title", "updated_at"])
    return session


def set_status(request, session, *, status) -> HexSession:
    """Move the board through its own status machine — archiving has its own verb."""
    _require_storyteller(request, session)
    _require_editable(session)
    status = (status or "").strip()
    if status not in EDITABLE_STATUSES:
        raise HexEditRefused(
            f"Status must be one of: {', '.join(EDITABLE_STATUSES)}."
        )
    session.status = status
    session.save(update_fields=["status", "updated_at"])
    return session


def set_chart_approval(request, session, *, mode) -> HexSession:
    """Choose how this board approves a chart: awaited, or pre-approved (D41).

    Same shape as `set_status` — the Storyteller, an editable board, a value the field actually
    offers — because it is the same kind of change: a setting of the board, not an edit of what is
    on it. The write it governs is in `hex_submission_service`.
    """
    _require_storyteller(request, session)
    _require_editable(session)
    mode = (mode or "").strip()
    if mode not in CHART_APPROVAL_MODES:
        raise HexEditRefused(
            f"Approval must be one of: {', '.join(CHART_APPROVAL_MODES)}."
        )
    session.chart_approval = mode
    session.save(update_fields=["chart_approval", "updated_at"])
    return session


def archive_board(request, session) -> HexSession:
    """Delete, in the only form that keeps what is on it (D12).

    Hides the board from the hub and freezes its moves (`hex_engine.move_refusal`); the tiles,
    the marks and the REZ are all left exactly where they are.
    """
    _require_storyteller(request, session)
    if session.is_archived:
        raise HexEditRefused("This board is already archived.")
    session.archived_at = timezone.now()
    session.save(update_fields=["archived_at", "updated_at"])
    return session


def restore_board(request, session) -> HexSession:
    """The one edit an archived board allows."""
    _require_storyteller(request, session)
    if not session.is_archived:
        raise HexEditRefused("This board is not archived.")
    session.archived_at = None
    session.save(update_fields=["archived_at", "updated_at"])
    return session


# --------------------------------------------------------------------------
# A tile's content, tier and state
# --------------------------------------------------------------------------


def update_tile(request, session, tile, *, fields) -> HexTile:
    """Apply the tile fields the caller actually sent — no field they did not send moves.

    Only the keys in `TILE_FIELDS` are accepted; anything else is a refusal naming the field,
    not a silent drop. `clearance_required` is not editable: it is stored and serialized but
    read by no rule on any surface yet (see `docs/mesh-app.md` D…), and a field nobody reads
    is not a knob worth offering.
    """
    _require_storyteller(request, session)
    return _update_tile(session, tile, fields=fields)


def _update_tile(session, tile, *, fields) -> HexTile:
    """`update_tile`'s write, with no authority asked — the door asks it.

    Split out for the one caller whose authority is a *ruling* rather than a request: a board set
    to approve charts outright writes an accepted chart through this function, inside
    `hex_submission_service`, where `can_resolve_submission` has already answered. One write, two
    doors — the second door (a pre-approving board) exists because the first one requires a
    Storyteller's request and an auto-accept has none.
    """
    _require_editable(session)
    if tile.session_id != session.id:
        raise HexEditRefused("That node is not on this board.")
    if not isinstance(fields, dict) or not fields:
        raise HexEditRefused("No change was sent.")

    unknown = [k for k in fields if k not in TILE_FIELDS]
    if unknown:
        raise HexEditRefused(f"Unknown field(s): {', '.join(sorted(unknown))}.")

    to_save: dict = {}

    if "custom_title" in fields:
        value = fields["custom_title"]
        if not isinstance(value, str):
            raise HexEditRefused("A node title must be text.")
        value = value.strip()
        if len(value) > MAX_CUSTOM_TITLE:
            raise HexEditRefused(
                f"A node title may be {MAX_CUSTOM_TITLE} characters."
            )
        to_save["custom_title"] = value

    if "custom_body_md" in fields:
        value = fields["custom_body_md"]
        if not isinstance(value, str):
            raise HexEditRefused("A node body must be text.")
        if len(value) > MAX_CUSTOM_BODY:
            raise HexEditRefused(f"A node body may be {MAX_CUSTOM_BODY} characters.")
        to_save["custom_body_md"] = value

    if "state" in fields:
        value = fields["state"]
        if value not in TILE_STATES:
            raise HexEditRefused(
                f"State must be one of: {', '.join(sorted(TILE_STATES))}."
            )
        to_save["state"] = value

    if "target_difficulty" in fields:
        value = fields["target_difficulty"]
        if isinstance(value, bool) or not isinstance(value, int) or value not in CONTENT_BANDS:
            raise HexEditRefused("Tier must be 1, 2, 3 or 4.")
        to_save["target_difficulty"] = value

    if "is_repeatable" in fields:
        value = fields["is_repeatable"]
        # **A real boolean or nothing.** `isinstance(True, int)` is true in Python, so a check that
        # only asked for an integer would accept `1` — and a flag that can be written as "yes", 1 or
        # true would eventually be read as a string somewhere and mean something else.
        if not isinstance(value, bool):
            raise HexEditRefused("Repeatable must be true or false.")
        to_save["is_repeatable"] = value

    # Locking a node clears any move recorded on it — the same rule the old view spelled, now
    # in the one place that writes a tile's state (it was previously only reached for
    # goals_map, so this is a behaviour match, not a change).
    if to_save.get("state") == "locked":
        to_save["owner"] = None
        to_save["claimed_at"] = None
    if to_save.get("state") == "claimed" and tile.owner_id is None:
        to_save["claimed_at"] = None

    for key, value in to_save.items():
        setattr(tile, key, value)
    tile.save()
    return tile


# --------------------------------------------------------------------------
# Curating a board's content after it exists (D26)
# --------------------------------------------------------------------------
# Two powers meet in this section and must not blur: **placing** a library challenge on a node is
# a board edit, so it belongs to the board's Storyteller (`hex_access.can_curate_board`); **editing
# or retiring** the library item itself belongs to its author or staff
# (`hex_access.can_edit_challenge`) and is the same power on every board. An item's author who is
# not a Storyteller may fix their own challenge's wording but may not put it anywhere.


def _require_item_editor(request, item) -> None:
    if not hex_access.can_edit_challenge(item, request):
        raise AccessRefused("Only the challenge's author or staff may change it.")


def place_tile_challenge(request, session, tile, *, item_id) -> HexTile:
    """Set, change or clear the challenge on one node — the write a board never had (D26a).

    An `item_id` of None/""/0 **clears**: the node keeps its text and its state and loses its
    content, and its band returns to **undefined** (`UNCHARTED_BAND`, 0) rather than keeping a
    band its content is no longer there to justify — so the cell reads the gradient around it
    again (D22a/D25) instead of claiming a difficulty nothing on it supports.

    Otherwise the challenge's own tier becomes the node's band, so the cell's name
    (`<Tier>-<Letter>`, D14), its colour and a tier bingo keep saying the same thing (Q8).

    Validate everything, then apply once inside a transaction: a refusal writes nothing.

    The build-time counterpart is `hex_engine.assign_items_to_tiles`, which fills *every* position in
    one pass while a board is being created and writes nothing itself; this is the one write a
    **finished** board accepts for a single node. Neither re-implements the other: creation has one
    board to fill and a supply to spread; curation has one node and one item.
    """
    _require_storyteller(request, session)
    return _place_tile_challenge(session, tile, item_id=item_id)


def _place_tile_challenge(session, tile, *, item_id) -> HexTile:
    """`place_tile_challenge`'s write, with no authority asked — the door asks it.

    Split out for the same reason as `_update_tile`: a board whose approval mode is "approve all"
    accepts a chart as it is submitted, and there the **ruling** is the authority, not a request.
    """
    _require_editable(session)
    if tile.session_id != session.id:
        raise HexEditRefused("That node is not on this board.")

    clearing = item_id in (None, "", 0, "0")
    if not clearing:
        try:
            pk = int(item_id)
        except (TypeError, ValueError):
            raise HexEditRefused("Choose a challenge from the library.")

    with transaction.atomic():
        if clearing:
            tile.challenge_item = None
            tile.target_difficulty = UNCHARTED_BAND
        else:
            item = HexChallengeItem.objects.filter(pk=pk, is_active=True).first()
            if item is None:
                # A retired item is not "no such item": the reader who tried is told the
                # difference, because the fix is different (restore it, or pick another).
                if HexChallengeItem.objects.filter(pk=pk).exists():
                    raise HexEditRefused("That challenge has been retired from the library.")
                raise HexEditRefused("No such challenge in the library.")
            tile.challenge_item = item
            tile.target_difficulty = item.difficulty
        tile.save(update_fields=["challenge_item", "target_difficulty"])
    return tile


def retier_tiles_holding(item, difficulty: int) -> int:
    """Re-band every tile holding `item` to `difficulty`, returning how many moved (D26d).

    A placed challenge's tier *is* its tile's band (D14/Q8), so an item whose tier is edited must
    take its tiles with it, in one statement and inside the caller's transaction, reporting what
    it moved the way a resize reports what it did.

    This is a second writer of `HexTile.target_difficulty` beside `update_tile`, and it is separate
    on purpose: `update_tile` is a *per-node* edit of one board, gated on being that board's
    Storyteller, while an item's tier belongs to its author and changes on every board at once. A
    loop of `update_tile` calls would refuse on a board the author does not run — and would be one
    query per tile. **Recorded as a stopgap** (D26d): the reputation/activation model
    (`docs/meshapp-roadmap.md` S2/S5, Q15/Q16) is where a tile's band is meant to be decided, and
    when it lands this coupling is what it replaces.
    """
    return (
        HexTile.objects.filter(challenge_item=item)
        .exclude(target_difficulty=difficulty)
        .update(target_difficulty=difficulty)
    )


def edit_challenge(request, item, *, fields) -> tuple[HexChallengeItem, int]:
    """Edit a library challenge's own words, tier, REZ or category (D26c/D26d).

    Returns `(item, tiles_moved)` — `tiles_moved` is non-zero only when the tier changed and some
    tile holding the item was re-banded. Only the keys in `ITEM_FIELDS` are accepted; a field the
    caller did not send does not move.
    """
    _require_item_editor(request, item)
    if not isinstance(fields, dict) or not fields:
        raise HexEditRefused("No change was sent.")
    unknown = [key for key in fields if key not in ITEM_FIELDS]
    if unknown:
        raise HexEditRefused(f"Unknown field(s): {', '.join(sorted(unknown))}.")

    to_save: dict = {}

    if "title" in fields:
        value = fields["title"]
        if not isinstance(value, str):
            raise HexEditRefused("A challenge title must be text.")
        value = value.strip()
        if not value:
            raise HexEditRefused("A challenge needs a title.")
        if len(value) > MAX_ITEM_TITLE:
            raise HexEditRefused(f"A challenge title may be {MAX_ITEM_TITLE} characters.")
        to_save["title"] = value

    if "description_md" in fields:
        value = fields["description_md"]
        if not isinstance(value, str):
            raise HexEditRefused("A challenge description must be text.")
        if len(value) > MAX_ITEM_BODY:
            raise HexEditRefused(f"A description may be {MAX_ITEM_BODY} characters.")
        to_save["description_md"] = value

    if "difficulty" in fields:
        value = fields["difficulty"]
        if isinstance(value, bool) or not isinstance(value, int) or value not in CONTENT_BANDS:
            # Band 0 is a display value, not a difficulty an item may carry (D22a).
            raise HexEditRefused("Tier must be 1, 2, 3 or 4.")
        to_save["difficulty"] = value

    if "rez_value" in fields:
        value = fields["rez_value"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise HexEditRefused("REZ must be a whole number.")
        if value < MIN_REZ or value > MAX_REZ:
            raise HexEditRefused(f"REZ must be between {MIN_REZ} and {MAX_REZ} — one per tier.")
        to_save["rez_value"] = value

    if "category" in fields:
        value = (fields["category"] or "").strip() if isinstance(fields["category"], str) else ""
        category = HexCategory.objects.filter(slug=slugify(value)[:64]).first() if value else None
        if category is None:
            raise HexEditRefused("Choose one of the library's categories.")
        to_save["category"] = category

    moved = 0
    with transaction.atomic():
        for key, value in to_save.items():
            setattr(item, key, value)
        item.save()
        if "difficulty" in to_save:
            moved = retier_tiles_holding(item, to_save["difficulty"])
    return item, moved


def set_challenge_active(request, item, *, active: bool) -> HexChallengeItem:
    """Retire a challenge (`is_active=False`) or bring it back (D26c).

    Retiring writes **nothing to any tile**: a board holding the item keeps exactly what it drew,
    which is the whole reason this is a flag and not a delete — the board is a record, and the
    item's words are part of it. A retired item stops being offered by the library and by
    placement; a board that already carries it reads as it did.
    """
    _require_item_editor(request, item)
    active = bool(active)
    if item.is_active == active:
        # Two refusals that say the same shape of thing, because they are the same mistake from
        # opposite ends — and each names the state the caller actually found.
        raise HexEditRefused(
            "That challenge is already active." if active else "That challenge is already retired."
        )
    item.is_active = active
    item.save(update_fields=["is_active"])
    return item


# --------------------------------------------------------------------------
# The grid
# --------------------------------------------------------------------------


def edit_grid(request, session, *, action) -> dict:
    """Add or remove a whole ring of tiles.

    Placement itself is the engine's (`resize_grid`) — this answers only whether the change
    may happen at all. Both directions refuse an archived board, and the engine refuses a ring
    that carries anybody's mark rather than dropping a player's work on the floor.
    """
    _require_storyteller(request, session)
    _require_editable(session)
    if action == "add_ring":
        if session.grid_radius >= hex_engine.MAX_GRID_RADIUS:
            # The button is on the panel at every radius, so the reader who presses it at the top
            # is told the board is at its largest -- not handed "choose a radius between 3 and 7",
            # which is not a choice they were making.
            raise HexEditRefused(
                f"This board is already at the largest grid (R{hex_engine.MAX_GRID_RADIUS})."
            )
        new_radius = session.grid_radius + 1
    elif action == "remove_ring":
        # The floor is the *supported* floor (D37), not zero: a board built before the range moved
        # (an old R2 from the Discord command) can still grow up into range, and can no longer be
        # shrunk further out of it.
        if session.grid_radius <= hex_engine.MIN_GRID_RADIUS:
            raise HexEditRefused(
                f"This board is already at its smallest grid (R{hex_engine.MIN_GRID_RADIUS})."
            )
        new_radius = session.grid_radius - 1
    else:
        raise HexEditRefused("Action must be add_ring or remove_ring.")
    try:
        return hex_engine.resize_grid(session, new_radius)
    except ValueError as exc:
        # The engine's refusal is already written for the reader (radius, or a marked ring).
        raise HexEditRefused(str(exc)) from exc


# --------------------------------------------------------------------------
# Co-Storytellers (owner only)
# --------------------------------------------------------------------------


def list_stewards(session) -> list[dict]:
    rows = (
        HexSteward.objects.filter(session=session).select_related("user")
    )
    return [
        {
            "id": row.user_id,
            "username": getattr(row.user, "username", str(row.user_id)),
            "granted_at": row.granted_at.isoformat() if row.granted_at else None,
        }
        for row in rows
    ]


def add_steward(request, session, *, username) -> dict:
    """Name a co-Storyteller. Owner only — stewardship cannot promote itself (D11).

    The owner themselves is never a steward row: they hold the board by creation, so the
    steward list cannot be edited into a way of removing them. An archived board allows only
    one edit — restore — so stewardship is not granted while it is frozen.
    """
    _require_owner(request, session)
    _require_editable(session)
    handle = (username or "").strip()
    if not handle:
        raise HexEditRefused("Give an account name to add.")
    match = (
        get_user_model()
        .objects.filter(Q(username__iexact=handle) | Q(email__iexact=handle))
        .distinct()
        .first()
    )
    if match is None:
        raise HexEditRefused("No account matches that name.")
    if session.created_by_id and match.pk == session.created_by_id:
        raise HexEditRefused("That account created this board — they already hold it.")
    if session.stewards.filter(user=match).exists():
        raise HexEditRefused("That account is already a co-Storyteller.")
    if session.stewards.count() >= MAX_STEWARDS:
        raise HexEditRefused(
            f"This board already has the maximum of {MAX_STEWARDS} co-Storytellers."
        )
    row = HexSteward.objects.create(session=session, user=match, granted_by=request.user)
    return {
        "id": match.pk,
        "username": getattr(match, "username", str(match.pk)),
        "granted_at": row.granted_at.isoformat() if row.granted_at else None,
    }


def remove_steward(request, session, *, user_id) -> None:
    """Owner only. Removing the owner is not expressible — they are not in this list."""
    _require_owner(request, session)
    _require_editable(session)
    row = HexSteward.objects.filter(session=session, user_id=user_id).first()
    if row is None:
        raise HexEditRefused("That account is not a co-Storyteller on this board.")
    row.delete()