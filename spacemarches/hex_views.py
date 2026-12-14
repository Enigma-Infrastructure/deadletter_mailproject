"""JSON API + interactive SVG canvas for Simulspace Hex-Bingo / Goals-Map, plus the
**Mesh App** hub where a board is built and its challenges chosen.

Surfaces, sharing one engine (`spacemarches.services.hex_engine`):
  GET       /spacemarches/meshapp/                — Mesh App hub (library + builder)   PUBLIC
  POST      /spacemarches/meshapp/                — add a challenge / build a board    PUBLIC
  GET       /spacemarches/hex/<str:code>/         — interactive SVG canvas              PUBLIC
  GET       /spacemarches/api/hex/<str:code>/     — JSON board                          PUBLIC
  POST      /spacemarches/api/hex/<str:code>/claim/    — claim (signed-in only)
  POST      /spacemarches/api/hex/<str:code>/tile/     — Storyteller tile toggle
  GET       /spacemarches/api/hex/mastery/        — cross-session REZ rows (signed-in)

Access is decided in one place, `services/hex_access.py` — the views ask it, they do not
answer it themselves. The Mesh App is public (D4): anyone may read a board, build one and
pick challenges. Only a signed-in user may claim, and only the Storyteller may toggle tiles.
Locked Fog-of-War tiles are stripped server-side (payload and SVG) unless the viewer is the
Storyteller.
"""
from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .markdown_utils import render_markdown_safe
from .models import (
    HexCategory,
    HexChallengeItem,
    HexParticipant,
    HexSession,
    HexTile,
    HexTileSubmission,
    PlayerCategoryProgress,
)
from .services import (
    hex_access,
    hex_duplicate_service,
    hex_edit_service,
    hex_engine,
    hex_service,
    hex_submission_service,
)
from .services.hex_engine import MAX_GRID_RADIUS, MIN_GRID_RADIUS
from .services.hex_layout import (
    CONTENT_BANDS,
    content_tier_names,
    tier_color,
    tier_name,
)
from .services.hex_svg import MIN_CELL_SIZE, render_hex_svg

# The grid's range lives in the engine (it owns the grid); the builder borrows it so a radius
# the editor refuses cannot be the radius the builder offers (D37).
MIN_RADIUS = MIN_GRID_RADIUS
MAX_RADIUS = MAX_GRID_RADIUS
MODE_KEYS = {key for key, _ in HexSession.MODE_CHOICES}
PROFILE_KEYS = {key for key, _ in HexSession.RING_PROFILE_CHOICES}
ALGORITHM_KEYS = {key for key, _ in HexSession.GENERATION_ALGORITHM_CHOICES}
# The seed is a shareable string, not a number: bounded here so a pasted paragraph cannot become
# a column value, and any character is safe because it only ever seeds a random.Random string key.
GENERATION_SEED_MAX = 40


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _viewer_pk(request):
    user = getattr(request, "user", None)
    return user.pk if (user is not None and user.is_authenticated) else None


def _tile_payload(
    tile,
    viewer_is_storyteller: bool,
    request,
    *,
    shared: bool = False,
    viewer_pid=None,
    selector: str = "",
    display_tier: int = 1,
):
    locked = tile.state == "locked" and not viewer_is_storyteller
    payload = {
        "id": tile.id,
        "q": tile.q,
        "r": tile.r,
        "ring": tile.ring,
        "state": tile.state,
        # Two bands, two jobs (D22a). `target_difficulty`/`tier_name` are the band the cell was
        # *born* with — the data the editor writes, placement reads and tier bingos count. What is
        # *drawn* is `display_tier`: the cell's own band when it has content, the highest filled
        # neighbour's when it does not, 0 (Uncharted/grey) when nothing filled touches it — with
        # fog applied here, next to `label`, using this viewer's flag. `empty` says whether the
        # checkered edge belongs on it (fog hides it exactly where it hides the label).
        "target_difficulty": tile.target_difficulty,
        "tier_name": tier_name(tile.target_difficulty),
        "display_tier": display_tier,
        "empty": tile.is_empty and not locked,
        "clearance_required": tile.clearance_required,
        # **A rule of the node, not a secret of it (D66).** Whether a node may be attempted more than
        # once is in the same class as the band above and `clearance_required` beside it — a rule about
        # *taking* this cell, not a description of what is on it — so it rides the base payload with
        # them and is not fogged. The drawer's node editor prefills its toggle from here; nothing draws
        # it for a player yet, which is a rendering decision and not a fact this field is hiding.
        "is_repeatable": bool(tile.is_repeatable),
        "locked": locked,
        # What the reader sees in the cell: the name of the position (D14) and what sits on it.
        # `q`/`r` stay in the payload because the edit and claim endpoints address a tile by them;
        # they are an address, not a name, and nothing draws them.
        "selector": selector,
        "label": "LOCKED" if locked else tile.label,
    }
    # A shared board has no owner: the cell carries who has cleared it, and whether that
    # includes the viewer (`docs/mesh-app.md` D7/Q4).
    if shared and not locked:
        # **Standing marks only (D65).** Filtered in Python rather than in the query because these rows
        # arrive prefetched with the tile (`claims__participant`): one filter costs nothing here, where a
        # second query would cost a query per tile.
        claims = (
            [c for c in tile.claims.all() if c.retracted_at is None]
            if hasattr(tile, "claims")
            else []
        )
        # **Cleared by *members*, not by mark rows (D62).** A repeatable node lets one person mark it
        # more than once, and a count of rows would read "2 members" on a cell one member has cleared
        # twice — the member count inflating with a player's own repeats. Keyed by participant rather
        # than by display name, so two participants who happen to share a name are still two members.
        by_participant = {}
        for claim in claims:
            by_participant.setdefault(claim.participant_id, claim.participant.display_name)
        payload["claims"] = {
            "count": len(by_participant),
            "mine": viewer_pid in by_participant,
            "names": list(by_participant.values()),
        }
    if not locked:
        me_pk = _viewer_pk(request)
        owner = tile.owner
        payload["owner"] = None
        if owner:
            payload["owner"] = {
                "id": owner.id,
                "display_name": owner.display_name,
                "faction_color": owner.faction_color,
                "is_me": bool(me_pk) and owner.user_id == me_pk,
            }
        payload["claimed_at"] = tile.claimed_at.isoformat() if tile.claimed_at else None
        payload["custom_title"] = tile.custom_title
        if tile.custom_body_md:
            payload["custom_body_md"] = tile.custom_body_md
            payload["custom_body_html"] = render_markdown_safe(tile.custom_body_md)
        challenge = tile.challenge_item
        if challenge:
            payload["challenge_item"] = {
                "id": challenge.id,
                "slug": challenge.slug,
                "title": challenge.title,
                "description_md": challenge.description_md,
                "description_html": render_markdown_safe(challenge.description_md),
                "difficulty": challenge.difficulty,
                "tier_name": tier_name(challenge.difficulty),
                "rez_value": challenge.rez_value,
                "is_active": challenge.is_active,
                # Whether *this* viewer may edit or retire the item (D26c: its author or staff) and
                # whether they wrote it. Answered here rather than re-derived in the template, so
                # the drawer offers an edit form only where the endpoint would accept one — and so
                # "yours" is said only about one's own challenge.
                "can_edit": hex_access.can_edit_challenge(challenge, request),
                "mine": hex_access.is_challenge_author(challenge, request),
                "category": {
                    "slug": challenge.category.slug,
                    "name": challenge.category.name,
                    "icon": challenge.category.icon,
                    "color_hex": challenge.category.color_hex,
                },
            }
    return payload


def _participant_payload(participant, request):
    if participant is None:
        return None
    return {
        "id": participant.id,
        "display_name": participant.display_name,
        # D39: the board's shared Audience seat, said here rather than guessed from an absent user —
        # a Discord-only participant has no account either, and the two are not the same thing.
        "is_audience": participant.is_audience,
        "faction_color": participant.faction_color,
        "focus_category": {
            "slug": participant.focus_category.slug,
            "name": participant.focus_category.name,
            "icon": participant.focus_category.icon,
        } if participant.focus_category_id else None,
        "mesh_integrity": participant.mesh_integrity,
        "is_eliminated": participant.is_eliminated,
        "is_winner": participant.is_winner,
        "joined_at": participant.joined_at.isoformat() if participant.joined_at else None,
    }


def _viewer_participant(request, session):
    pk = _viewer_pk(request)
    if not pk:
        return None
    return session.participants.filter(user_id=pk).first()


def _session_payload(session, request, participant):
    viewer_is_storyteller = hex_access.is_storyteller(session, request)
    shared = hex_engine.is_shared_board(session)
    viewer_pid = participant.id if participant else None
    tile_rows = list(
        session.tiles.select_related("challenge_item__category", "owner")
        .prefetch_related("claims__participant")
        .all()
    )
    # One read of the whole board, so every cell's name agrees with every other (D14) and every
    # cell's painted band agrees with its name (D22a). Fog is applied with this viewer's flag,
    # exactly as `label` is applied one tile at a time below.
    selectors = hex_engine.selector_names(
        session, tile_rows, include_locked=viewer_is_storyteller
    )
    bands = hex_engine.display_bands(
        hex_engine.cell_views(tile_rows), include_locked=viewer_is_storyteller
    )
    # **One voice, one say — as the server counts it** (D67). Derived here rather than left to the
    # pane for the reason `documented_nodes` is derived below: the client cannot work this out from
    # the rail, because the rail is a second fetch that has not landed yet when the drawer first
    # opens — so a client guessing from it offers the form while the page is slow, which is D63's bug
    # class one layer down (`docs/mesh-app.md` §50.4). One query, only for the viewer.
    open_kinds = hex_submission_service.my_open_kinds(session, participant)
    tiles = [
        _tile_payload(
            tile,
            viewer_is_storyteller,
            request,
            shared=shared,
            viewer_pid=viewer_pid,
            selector=selectors.get((tile.q, tile.r), ""),
            display_tier=bands.get((tile.q, tile.r), tile.target_difficulty or 1),
        )
        for tile in tile_rows
    ]
    players = session.participants.all().order_by("joined_at")
    return {
        "code": session.code,
        "title": session.title,
        "mode": session.mode,
        "mode_label": session.get_mode_display(),
        "ring_profile": session.ring_profile,
        "status": session.status,
        "status_label": session.get_status_display(),
        "grid_radius": session.grid_radius,
        "starting_integrity": session.starting_integrity,
        "discord_guild_id": session.discord_guild_id,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
        "viewer_is_storyteller": viewer_is_storyteller,
        "can_claim": hex_access.can_claim(request),
        # D28/D39: charting is open to **everyone**, anonymous included (they chart as the board's
        # one Audience seat); ruling on a chart is the Storyteller's, and documenting a mark still
        # needs one — which is a precondition of that write, not a second gate here.
        "can_submit": hex_access.can_submit(session, request),
        "chart_approval": session.chart_approval,
        "chart_approval_label": session.get_chart_approval_display(),
        # D41: whether a chart is written as it is submitted. Decided **here**, from the field's own
        # constant, so neither the template nor its JavaScript has to spell "st_all" to find out
        # (rule 27 — a value the law decides is read from the object, never re-derived).
        "chart_approved_on_submit": session.chart_approval
        == HexSession.CHART_APPROVAL_ALL,
        "can_resolve": hex_access.can_resolve_submission(session, request),
        "shared_board": shared,
        # The viewer's own marks, **derived** from the evidence rows rather than stored on the claim:
        # unmarking a node, or having evidence rejected, stops it reading as documented with nothing
        # to clean up (D31). Two queries, only for the viewer.
        "documented_nodes": [
            [q, r] for q, r in hex_submission_service.documented_nodes(session, participant)
        ],
        # **The front line** (D58), shipped for the same reason and by the same rule: a derivation the
        # page reads rather than re-derives. A suggestion may only be made here (D61), and the client
        # has no way to work it out — `frontier_tiles` walks the fog/clear adjacencies of the whole
        # board, and the payload does not carry the fog in that shape. Nothing is leaked by sending
        # it: the fog boundary is drawn on the canvas, so this is a fact the reader can already see.
        "frontier_nodes": [[t.q, t.r] for t in hex_engine.frontier_tiles(session)],
        # **Which kinds this viewer already has standing here** (D67), as `[q, r, kind]` triples —
        # `documented_nodes`' shape and its rule: the pane asks the payload rather than re-deriving a
        # law. The law it mirrors is `_refuse_rival_kind`, which refuses a chart while a live
        # suggestion stands and does **not** read the node's repeatability (§49). Without this the
        # widened chart and suggestion boxes would offer a form the server refuses.
        "my_open_kinds": [
            [q, r, kind] for (q, r), kinds in open_kinds.items() for kind in sorted(kinds)
        ],
        "open_submissions": HexTileSubmission.objects.filter(
            session=session, state=HexTileSubmission.STATE_PROPOSED
        ).count(),
        "viewer_bingos": _viewer_bingos(participant),
        "participant_count": players.count(),
        "audience_display_name": hex_service.AUDIENCE_DISPLAY_NAME,
        "claimed_count": sum(1 for t in tiles if t["state"] == "claimed"),
        "burned_count": sum(1 for t in tiles if t["state"] == "burned"),
        "contested_count": sum(1 for t in tiles if t["state"] == "contested"),
        "locked_count": sum(1 for t in tiles if t["state"] == "locked"),
        "tiles": tiles,
        "participants": [_participant_payload(p, request) for p in players],
        "viewer_participant": _participant_payload(participant, request),
    }


def _get_or_join_participant(request, session):
    """The viewer's participant, joining the board if they are new to it.

    The rule itself is `hex_service.get_or_join_participant` — one spelling of "join", shared with
    the submission path (D28), because a claim and a chart both put a signed-in reader on the board.
    """
    return hex_service.get_or_join_participant(session, request.user)


def _viewer_bingos(participant) -> list[dict]:
    if participant is None:
        return []
    return [
        {"kind": b.kind, "detail": b.detail, "label": b.get_kind_display()}
        for b in participant.bingos.all().order_by("achieved_at")
    ]


def _board_payload(request, session, participant=None):
    if participant is None:
        participant = _viewer_participant(request, session)
    return _session_payload(session, request, participant)


def _tile_from_board(board_payload, tile):
    """The node the caller just wrote, **as the board payload reads it**.

    One read, one naming pass, one answer. Recomputing `selector`/`display_tier` beside the board
    payload looks equivalent and is not: `_session_queryset` prefetches `tiles`, and a prefetched
    manager hands back the board as it was when the *session* was fetched — before the write the
    caller just made. The band in the response would be the band the cell had a moment ago (found
    2026-12-10 in the tile editor's own answer, while building D26 on the same pattern).
    """
    for row in board_payload.get("tiles", []):
        if row["q"] == tile.q and row["r"] == tile.r:
            return row
    return None


def _session_queryset():
    return HexSession.objects.prefetch_related(
        "tiles__challenge_item__category",
        "tiles__owner",
        "tiles__claims__participant",
        "participants",
        # Prefetched so `hex_access.is_storyteller` can answer for a steward without a query
        # per board — the hub loop asks it for every row it lists.
        "stewards",
    )


def _edit_refusal(exc) -> JsonResponse:
    """One translation of a refusal: the words the service wrote, the status it named."""
    return JsonResponse({"ok": False, "error": exc.message}, status=exc.status)


def _session_json(request, session) -> dict:
    """The parts of the board the page header is rendered from, so an edit can be shown back."""
    return {
        "code": session.code,
        "title": session.title,
        "status": session.status,
        "status_label": session.get_status_display(),
        "archived_at": session.archived_at.isoformat() if session.archived_at else None,
        "grid_radius": session.grid_radius,
        "stewards": hex_edit_service.list_stewards(session),
    }


# ---------------------------------------------------------------------------
# Mesh App hub (public) — library, builder, add-challenge
# ---------------------------------------------------------------------------


def _challenge_groups():
    """The active catalogue bucketed by tier, so the builder can offer it by colour."""
    items = list(
        HexChallengeItem.objects.filter(is_active=True).select_related("category")
    )
    groups = []
    # Content bands only: band 0 is what a cell shows when it holds nothing (D22a), so the
    # catalogue has no Uncharted bucket to fill and no grey option to pick for an item.
    for tier in CONTENT_BANDS:
        groups.append({
            "tier": tier,
            "name": tier_name(tier),
            "color": tier_color(tier),
            "items": [it for it in items if it.difficulty == tier],
        })
    return groups


def _render_mesh_app(request, *, error=None, values=None, ac_values=None):
    # One query for the board list, with its player count annotated — the template must not
    # run a `.count()` per row.
    sessions = list(
        _session_queryset()
        # An archived board is hidden from the hub (D12) — its URL still opens it, and the
        # canvas says plainly that it is archived.
        .filter(archived_at__isnull=True)
        .annotate(player_count=Count("participants"))
        .order_by("-created_at")[:12]
    )
    for session in sessions:
        session.is_mine = hex_access.is_storyteller(session, request)
    return render(request, "spacemarches/mesh_app.html", {
        "challenge_groups": _challenge_groups(),
        "categories": HexCategory.objects.all(),
        "sessions": sessions,
        "modes": HexSession.MODE_CHOICES,
        "profiles": HexSession.RING_PROFILE_CHOICES,
        "algorithms": HexSession.GENERATION_ALGORITHM_CHOICES,
        "tier_names": content_tier_names(),
        "max_radius": MAX_RADIUS,
        # Offered as a list rather than spelled out in the template: the cap has one home, and a
        # builder that offers a radius the engine refuses is a bug nobody would notice until then.
        "radius_choices": list(range(MIN_RADIUS, MAX_RADIUS + 1)),
        "error": error,
        "values": values or {},
        "ac_values": ac_values or {},
    })


@require_http_methods(["GET", "POST"])
def mesh_app(request):
    """The Mesh App hub. Public: read the library, add a challenge, build a board."""
    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "add_challenge":
            return _add_challenge(request)
        if action == "build_board":
            return _build_board(request)
        return _render_mesh_app(request, error="Unknown action.")
    return _render_mesh_app(request)


def _unique_slug(base: str, *, prefix: str) -> str:
    slug = slugify(base)[:80] or prefix
    candidate = slug
    n = 2
    while HexChallengeItem.objects.filter(slug=candidate).exists():
        candidate = f"{slug}-{n}"
        n += 1
    return candidate


def _add_challenge(request):
    title = (request.POST.get("title") or "").strip()
    description = (request.POST.get("description_md") or "").strip()
    category_slug = (request.POST.get("category") or "").strip()
    new_category = (request.POST.get("new_category") or "").strip()

    try:
        difficulty = int(request.POST.get("difficulty") or "")
    except (TypeError, ValueError):
        difficulty = 0

    ac_values = {"title": title, "description_md": description,
                 "category": category_slug, "new_category": new_category,
                 "difficulty": difficulty}

    def refuse(why):
        return _render_mesh_app(request, error=why, ac_values=ac_values)

    if not title:
        return refuse("A challenge needs a title.")
    if difficulty not in CONTENT_BANDS:
        # Band 0 is a *display* value (D22a): a challenge is one of the four EP tiers or nothing.
        # Punched by test_add_challenge_needs_a_tier, which posts no tier at all.
        return refuse("Choose a tier (Green, Orange, Red or White).")

    category = HexCategory.objects.filter(slug=category_slug).first()
    if category is None and new_category:
        # A category is a *shared* taxonomy, so naming a new one either names a category that
        # exists or names one that does not -- it must never silently adopt a *different* one, and
        # it must never make a twin of the one it did name (D52). The **name is the identity** and
        # the slug is derived from it, so reading the slug alone gets both cases wrong:
        #   * the same name must adopt the existing row whatever its stored slug. A category's slug
        #     is not necessarily what its name slugifies to -- the seeded "Infosec & Mesh
        #     Intrusion" is stored as `infosec-intrusion` -- and matching on the derived slug alone
        #     creates a duplicate-name twin. (Found by the test, not by reading: the guard below
        #     was written for the clash and this was the second defect underneath it.)
        #   * a taken slug whose name *differs* is a clash, not an adoption. The slug is clamped to
        #     the column's 64 characters, so two different long names can land on one slug.
        #   * a name with no letters or digits slugifies to nothing, and the old fallback put every
        #     such attempt into one shared "new-category" bucket.
        category_name = new_category[:120]
        category = HexCategory.objects.filter(name=category_name).first()
        if category is None:
            derived_slug = slugify(new_category)[:64]
            if not derived_slug:
                return refuse("Give the category a name with at least one letter or number.")
            category = HexCategory.objects.filter(slug=derived_slug).first()
            if category is not None and category.name != category_name:
                return refuse(
                    f"“{category.name}” already covers that. Choose it, or give this one a "
                    "different name."
                )
            if category is None:
                # Still `get_or_create`, so two visitors naming the same *new* category at once
                # get one row rather than an IntegrityError on the unique slug.
                category, _ = HexCategory.objects.get_or_create(
                    slug=derived_slug, defaults={"name": category_name}
                )
    if category is None:
        return refuse("Choose an existing category or name a new one.")

    item = HexChallengeItem.objects.create(
        category=category,
        slug=_unique_slug(title, prefix="challenge"),
        title=title[:140],
        description_md=description,
        difficulty=difficulty,
        rez_value=difficulty,  # REZ is one per tier unless edited later
        created_by=request.user if request.user.is_authenticated else None,
        is_active=True,
    )
    messages.success(request, f"Added “{item.title}” to {category.name} ({tier_name(difficulty)}).")
    return redirect(reverse("spacemarches:mesh_app") + "#library")


def _parse_builder(request):
    """Read and validate the builder form. Returns (config, placed_items, error)."""
    title = (request.POST.get("title") or "").strip() or "Mesh Protocol: Hex-Knockout"
    mode = (request.POST.get("mode") or "").strip()
    profile = (request.POST.get("ring_profile") or "").strip()
    try:
        radius = int(request.POST.get("grid_radius") or "")
    except (TypeError, ValueError):
        radius = 0
    try:
        integrity = int(request.POST.get("starting_integrity") or "3")
    except (TypeError, ValueError):
        integrity = 3
    integrity = max(1, min(9, integrity))
    # The frontier's grace period (D59). 0 is "no window" and the default, so a board built without
    # thinking about it behaves exactly as every board did before. Capped at 30 days because a window
    # longer than the board's own life is not a grace period, and a bound here beats a bound nobody
    # wrote in three callers.
    try:
        window_hours = int(request.POST.get("window_hours") or "0")
    except (TypeError, ValueError):
        window_hours = 0
    window_hours = max(0, min(24 * 30, window_hours))

    algorithm = (request.POST.get("generation_algorithm") or "").strip()
    if algorithm not in ALGORITHM_KEYS:
        algorithm = "coarse"  # the shipped default, not an error (D34: a board must still build)
    seed = (request.POST.get("generation_seed") or "").strip()[:GENERATION_SEED_MAX]

    if mode not in MODE_KEYS:
        return None, None, "Choose a game mode."
    if profile not in PROFILE_KEYS:
        return None, None, "Choose a difficulty layer."
    if not (MIN_RADIUS <= radius <= MAX_RADIUS):
        return None, None, f"Choose a radius between {MIN_RADIUS} and {MAX_RADIUS}."

    ids = []
    for raw in request.POST.getlist("items"):
        if str(raw).isdecimal():
            ids.append(int(raw))
    placed = []
    if ids:
        by_id = {
            it.id: it
            for it in HexChallengeItem.objects.filter(id__in=ids, is_active=True)
        }
        placed = [by_id[i] for i in ids if i in by_id]

    return {
        "title": title[:160],
        "mode": mode,
        "ring_profile": profile,
        "grid_radius": radius,
        "starting_integrity": integrity,
        "window_hours": window_hours,
        "generation_algorithm": algorithm,
        "generation_seed": seed,
    }, placed, None


def _build_board(request):
    config, placed, error = _parse_builder(request)
    if error:
        return _render_mesh_app(request, error=error)
    session = hex_engine.create_hex_session(
        created_by=request.user if request.user.is_authenticated else None,
        placed_items=placed,
        **config,
    )
    # The creator holds Storyteller authority for this board, signed in or not.
    hex_access.grant_storyteller(request, session)

    placed_n = getattr(session, "placed_selection_count", 0)
    unplaced = getattr(session, "unplaced_selection_count", 0)
    blank = getattr(session, "unassigned_tile_count", 0)
    note = f"Board {session.code} is live."
    if placed_n:
        note += f" {placed_n} chosen challenge(s) placed."
    if unplaced:
        note += f" {unplaced} selection(s) did not fit and were left out."
    if blank:
        # Not a failure: a position with nothing on it is a position the reader can see and a
        # later charting pass can fill (D16). The Storyteller still has to be told, or a board
        # full of holes reads as a board that is finished.
        note += f" {blank} position(s) are Unassigned — add challenges to fill them."
    messages.success(request, note)
    return redirect("spacemarches:hex_canvas", code=session.code)


# ---------------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------------


@require_GET
def api_hex_session(request, code: str):
    """Public JSON board state. Locked Fog-of-War payloads are stripped server-side
    unless the viewer is the board's Storyteller."""
    session = get_object_or_404(
        _session_queryset(), code=code.strip().upper(),
    )
    participant = _viewer_participant(request, session)
    return JsonResponse(_session_payload(session, request, participant))


def _claim_evidence_from_body(body) -> dict:
    """The optional evidence riding along with a claim — `{}` when the player offered none (D60).

    **Presence is decided by the link or the words, not by the key.** A form that sends two empty
    strings is the same act as a form that sends nothing at all: the mark is made and the node reads
    as *unsupported*. That is deliberate — it keeps "no evidence" a state rather than a validation
    failure, so the pane cannot produce a refusal by rendering an empty input.
    """
    link = str(body.get("link") or "").strip()
    captured_text = str(body.get("captured_text") or "").strip()
    if not link and not captured_text:
        return {}
    return {
        "link": link,
        "captured_text": captured_text,
        "captured_author": body.get("captured_author") or "",
        "reason": body.get("reason") or "",
    }


@require_POST
def api_hex_claim(request, code: str):
    """Claim a tile / knock out a rival's claimed tile, optionally with the evidence (D60).

    Signed-in callers only."""
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    if not hex_access.can_claim(request):
        # An anonymous viewer reads the board; a claim is refused as itself (JSON 403), not
        # redirected into an HTML login page a fetch() would then choke on.
        return JsonResponse(
            {"ok": False, "error": "Sign in to claim a node on this board."}, status=403
        )
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
        q = int(body.get("q"))
        r = int(body.get("r"))
        action = str(body.get("action") or "claim").strip().lower()
        if action not in ("claim", "unclaim"):
            raise ValueError("action")
    except (ValueError, TypeError):
        return JsonResponse(
            {"ok": False, "error": "Provide JSON body {'q': int, 'r': int, 'action'?: 'claim'|'unclaim'}."},
            status=400,
        )

    if action == "unclaim":
        # Retracting your own mark does not join you to the board just to say nothing.
        participant = session.participants.filter(user_id=request.user.pk).first()
        if participant is None:
            return JsonResponse({"ok": False, "error": "You have not marked this board."}, status=400)
        result = hex_engine.unclaim_tile(session, participant, q, r)
    else:
        participant = _get_or_join_participant(request, session)
        if participant is None:
            return JsonResponse({"ok": False, "error": "Could not join this board."}, status=400)
        # **The mark and its evidence are one act** (D60). The user's answer — *"you can come back
        # later to update your claim with evidence"* — makes evidence optional here: the claim is
        # made either way, and a node marked without it reads as **unsupported**, which is a state
        # rather than a failure.
        #
        # The transaction is the point, not decoration. The act is one act, so a refused link must
        # leave **nothing** rather than a mark whose evidence was thrown away. The refusal is raised
        # *inside* the block and caught outside it — catching it here would commit the claim, which
        # is the one way to get the half-act this is meant to prevent.
        try:
            with transaction.atomic():
                result = hex_engine.claim_or_knockout_tile(session, participant, q, r)
                evidence = _claim_evidence_from_body(body)
                if result.get("ok") and evidence:
                    tile = HexTile.objects.filter(session=session, q=q, r=r).first()
                    if tile is None:
                        raise hex_edit_service.HexEditRefused("No such tile on this board.")
                    hex_submission_service.submit_evidence(session, participant, tile, **evidence)
        except hex_edit_service.HexEditRefused as exc:
            # Answered in words, like every other refusal on this endpoint. The pane checks the
            # link's *shape* before the round trip for the same reason it already asks for the words
            # in the form (D60); this is the door for everything the pane cannot see.
            return JsonResponse({"ok": False, "action": action, "error": str(exc)}, status=400)

    # A refused move (off-board, locked, burned, self-owned) is a 400, not a 500 and not a 200.
    status = 200 if result.get("ok") else 400
    payload = {
        "ok": result.get("ok", False),
        "action": action,
        "events": result.get("events", []),
        "progression": result.get("progression"),
        "bingos": result.get("bingos", []),
        "error": result.get("error"),
        "session_status": result.get("session_status") or session.status,
        "participant": _participant_payload(participant, request),
        "board": _board_payload(request, session, participant),
    }
    return JsonResponse(payload, status=status)


@require_POST
def api_hex_tile_update(request, code: str):
    """Storyteller: change a node's content, tier or state.

    Every mode, not just goals_map — the old endpoint only accepted a state toggle and only
    goals_map was offered a UI, which is why no other board could be edited after creation
    (see `docs/mesh-app.md` §10). Fields the body does not send do not move.
    """
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
        q = int(body.pop("q"))
        r = int(body.pop("r"))
    except (ValueError, TypeError, KeyError):
        return JsonResponse({"ok": False, "error": "Provide JSON body {'q','r',...fields}."}, status=400)
    if not body:
        return JsonResponse({"ok": False, "error": "No change was sent."}, status=400)

    tile = HexTile.objects.filter(session=session, q=q, r=r).first()
    if tile is None:
        return JsonResponse({"ok": False, "error": "No such tile on this board."}, status=400)
    try:
        tile = hex_edit_service.update_tile(request, session, tile, fields=body)
    except hex_edit_service.HexEditRefused as exc:
        return _edit_refusal(exc)

    # This endpoint answers the Storyteller who just edited the row, so the fog is off: the board
    # payload reads names and painted bands with `include_locked=is_storyteller`, and the node in
    # the answer is read out of that same payload rather than recomputed beside it.
    board = _board_payload(request, session)
    return JsonResponse({
        "ok": True,
        "tile": _tile_from_board(board, tile),
        "board": board,
    })


# The library listing is bounded, and says so when it truncates (a silent cap reads as "this is
# all of it"). It is the same public catalogue the Mesh App hub shows (D4) — reading it needs no
# more standing than reading a board does.
LIBRARY_PAGE = 40


def _challenge_payload(item, request) -> dict:
    return {
        "id": item.id,
        "slug": item.slug,
        "title": item.title,
        # Carried so the curator's edit form can be prefilled from the same row the drawer is
        # showing — an edit form that opened blank would invite a retype of work already done.
        "description_md": item.description_md,
        "difficulty": item.difficulty,
        "tier_name": tier_name(item.difficulty),
        "rez_value": item.rez_value,
        "is_active": item.is_active,
        "can_edit": hex_access.can_edit_challenge(item, request),
        "mine": hex_access.is_challenge_author(item, request),
        "category": {
            "slug": item.category.slug,
            "name": item.category.name,
            "icon": item.category.icon,
            "color_hex": item.category.color_hex,
        },
    }


@require_GET
def api_hex_library(request, code: str):
    """The catalogue a curator picks from: the library, filtered, bounded, and public (D26a).

    Board-scoped in the URL only so the drawer has one origin to talk to — and so a nonsense code
    is a 404 rather than an empty list that reads like "the library is empty". Reading it is the
    same act as reading the Mesh App's catalogue, so it asks no more standing than that does; only
    the *writes* beside it are gated, and they are gated in `hex_edit_service` and `hex_access`.
    """
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    tier = request.GET.get("tier") or ""
    category = (request.GET.get("category") or "").strip()
    query = (request.GET.get("q") or "").strip()

    # Active only, always: this is the list a curator **places from**, and a retired challenge is
    # one nobody may place. Nothing here widens for a caller — an item retired from a board is met
    # again *on that board*, which offers its author a Restore beside it.
    items = HexChallengeItem.objects.select_related("category").filter(is_active=True)
    if tier.isdecimal() and int(tier) in CONTENT_BANDS:
        items = items.filter(difficulty=int(tier))
    if category:
        items = items.filter(category__slug=category)
    if query:
        items = items.filter(Q(title__icontains=query) | Q(description_md__icontains=query))
    # D39: what a **charter** may choose from is the catalogue this board does not already carry.
    # A challenge standing on a node is this board's content, so charting it would be asking to
    # move it — refused by `hex_submission_service` whatever the picker says, and filtered here so
    # the form does not offer what the write will turn down.
    #
    # It is filtered **on the server** because the client cannot: the board payload leaves the
    # content of a node this reader may not see out, so a filter in the drawer would offer a
    # challenge standing on a hidden node and learn about that node only by being refused (found in
    # the browser check on 2026-12-11 — the first version of it read a JavaScript global named
    # `board` that does not exist, so it filtered nothing at all).
    #
    # A **Storyteller** sees the whole catalogue: placing one challenge on two nodes is theirs to
    # do, and this is the same question `can_curate_board` answers for the place form.
    if not hex_access.can_curate_board(session, request):
        items = items.exclude(
            pk__in=HexTile.objects.filter(session=session)
            .exclude(challenge_item=None)
            .values("challenge_item_id")
        )
    # One read one row longer than the page, so "truncated" is a fact about the data rather than a
    # guess from a full page (the same shape the hub's board list uses).
    rows = list(items.order_by("difficulty", "title")[: LIBRARY_PAGE + 1])
    truncated = len(rows) > LIBRARY_PAGE
    return JsonResponse({
        "ok": True,
        "code": session.code,
        "items": [_challenge_payload(item, request) for item in rows[:LIBRARY_PAGE]],
        "truncated": truncated,
        "limit": LIBRARY_PAGE,
        # The categories are a small fixed taxonomy (4 rows in the dev DB) and the edit form needs
        # every one of them, so this read is unbounded on purpose: a page bound here would silently
        # hide a category from the form. `items` above is the list that grows, and it is bounded.
        "categories": [
            {"slug": c.slug, "name": c.name} for c in HexCategory.objects.all()
        ],
    })


@require_POST
def api_hex_curate(request, code: str):
    """Storyteller: place, change or clear a node's challenge; author/staff: edit the item (D26).

    One endpoint, explicit `action` (the claim and board endpoints' shape), so a body with several
    intentions can never half-apply: what was asked is what happens, or nothing does. Placement and
    clearing are answered by the board's Storyteller; editing or retiring the library item itself
    is answered by its author or staff — two different powers, each decided in `hex_access`.
    """
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Provide a JSON body."}, status=400)
    action = str(body.get("action") or "").strip().lower()

    tile = None
    item = None
    moved = 0
    try:
        if action in ("place", "clear"):
            try:
                q = int(body.get("q"))
                r = int(body.get("r"))
            except (TypeError, ValueError):
                raise hex_edit_service.HexEditRefused("Name the node to curate.")
            tile = HexTile.objects.filter(session=session, q=q, r=r).first()
            if tile is None:
                raise hex_edit_service.HexEditRefused("No such tile on this board.")
            item_id = None if action == "clear" else body.get("item_id")
            hex_edit_service.place_tile_challenge(request, session, tile, item_id=item_id)
        elif action in ("item_edit", "item_retire", "item_restore"):
            try:
                item_id = int(body.get("item_id"))
            except (TypeError, ValueError):
                raise hex_edit_service.HexEditRefused("Name the challenge to change.")
            item = HexChallengeItem.objects.filter(pk=item_id).first()
            if item is None:
                raise hex_edit_service.HexEditRefused("No such challenge in the library.")
            if action == "item_edit":
                item, moved = hex_edit_service.edit_challenge(
                    request, item, fields=body.get("fields") or {}
                )
            else:
                item = hex_edit_service.set_challenge_active(
                    request, item, active=(action == "item_restore")
                )
        else:
            raise hex_edit_service.HexEditRefused(
                "Action must be place, clear, item_edit, item_retire or item_restore."
            )
    except hex_edit_service.HexEditRefused as exc:
        return _edit_refusal(exc)

    board = _board_payload(request, session)
    payload = {
        "ok": True,
        "board": board,
        "library": _challenge_payload(item, request) if item is not None else None,
        # How many tiles holding the item were re-banded, when a tier edit moved any (D26d).
        "moved": moved,
    }
    if tile is not None:
        # The node the caller just curated, read out of the board payload above — one read, one
        # naming pass, so the answer cannot disagree with itself.
        payload["tile"] = _tile_from_board(board, tile)
    return JsonResponse(payload)


# The rail is bounded and says when it truncated, the way every other list here does. 40 is two
# screens: enough for an evening's proposals on a busy board, small enough that the page stays a
# page. A board with more than this has a moderation problem, not a paging one (Q32).
SUBMISSION_PAGE = 40


def _submission_payload(submission, request, selectors=None, viewer_pid=None, siblings=None) -> dict:
    """One row of the rail, in the shape the rail draws (D28–D31).

    `selectors` is the board's own naming pass, computed **once** for the whole page — a rail that
    named each row itself would be one whole-board walk per row, and the names could disagree with
    the canvas beside them.

    `siblings` is the same idea for D64's percentage: this node's evidence-bearing rows, fetched once
    for the page by the caller. Passed nothing, the row reads its own — which is what the single-row
    answer wants and why this stays one function rather than two shapes.

    Ratings are read from the prefetched manager; a tally is counted here rather than stored, for the
    same reason rep is a sum (nothing to drift).
    """
    viewer = getattr(request, "user", None)
    ratings = list(submission.ratings.all())
    tally = {tier: 0 for tier in CONTENT_BANDS}
    for rating in ratings:
        tally[rating.tier] = tally.get(rating.tier, 0) + 1
    mine = next(
        (r.tier for r in ratings if viewer is not None and r.participant.user_id == viewer.pk),
        None,
    )
    resolution = None
    if submission.resolved_at is not None:
        # **Who ruled** is decided here rather than pieced together by the reader (rule 27), because
        # there are three answers and the third would otherwise be wrong: a chart a board's rule
        # approved (D41) has no ruler at all, and the wording that is honest for evidence —
        # "Confirmed by the player", D31 — would tell the reader a person confirmed it.
        if submission.resolved_by_id:
            by_label = f"Ruled by {submission.resolved_by.get_username()}"
        elif submission.is_evidence:
            by_label = "Confirmed by the player"
        else:
            by_label = "Approved by this board's rule"
        resolution = {
            "by": (
                submission.resolved_by.get_username()
                if submission.resolved_by_id
                else None
            ),
            "by_label": by_label,
            "at": submission.resolved_at.isoformat(),
            "reason": submission.resolution_reason,
            # The **type** of response beside the note (D64b), labelled here for the same reason
            # `by_label` is decided here: the page must not be the place that knows a vocabulary.
            "code": submission.resolution_code,
            "code_label": (
                submission.get_resolution_code_display() if submission.resolution_code else ""
            ),
        }
    own_claims = [
        c for c in submission.tile.claims.all() if c.participant_id == submission.participant_id
    ]
    mark_retracted = bool(own_claims) and all(c.retracted_at is not None for c in own_claims)
    payload = {
        "id": submission.id,
        "kind": submission.kind,
        "kind_label": submission.get_kind_display(),
        "state": submission.state,
        "state_label": submission.get_state_display(),
        "is_open": submission.is_open,
        "q": submission.tile.q,
        "r": submission.tile.r,
        "selector": (selectors or {}).get((submission.tile.q, submission.tile.r), ""),
        "tile_label": submission.tile.label,
        "by": submission.participant.display_name,
        "by_me": bool(
            viewer is not None and submission.participant.user_id == viewer.pk
        ),
        "reason": submission.reason,
        "created_at": submission.created_at.isoformat(),
        # **The frontier's grace period, as an instant and only an instant** (D68). D59 stored it and
        # nothing read it — `open_window_submissions` had no callers outside its own tests (§36.4) — so
        # this is the first thing in the app to look at it. No derived `is_open` rides beside it, and
        # that is deliberate: §31.2 rules that expiry changes no submission's fate, so a boolean would
        # invite a reader to think one does. The pane renders "closes in X" from this and decides
        # nothing on it.
        #
        # **Null means this chart opened no window** — never "expired" (§36.2). One null, two
        # questions, and the pane has to keep them apart exactly as `window_is_open` does.
        "window_ends_at": (
            submission.window_ends_at.isoformat() if submission.window_ends_at else None
        ),
        "claimed_difficulty": submission.claimed_difficulty,
        "claimed_tier_name": (
            tier_name(submission.claimed_difficulty)
            if submission.claimed_difficulty
            else ""
        ),
        "challenge": (
            _challenge_payload(submission.challenge_item, request)
            if submission.challenge_item_id
            else None
        ),
        "title": submission.title,
        "body_md": submission.body_md,
        "evidence": {
            "link": submission.link,
            "message_id": submission.message_id,
            "captured_text": submission.captured_text,
            "captured_author": submission.captured_author,
            "captured_at": (
                submission.captured_at.isoformat() if submission.captured_at else None
            ),
            "captured_from": submission.captured_from,
            "attachments": submission.captured_attachments or [],
        },
        # **Advisory, and computed rather than stored (D64, phase 2).** The comparison reads captured
        # text, which is immutable by design, so a second reading cannot disagree with the first — the
        # test that separates this from D59's stored `window_ends_at`, which is about a moving frontier.
        # Nothing refuses on this number; the ruling is a Storyteller's (phase 3).
        "similarity": (
            hex_duplicate_service.nearest(
                submission.tile,
                submission,
                rows=(siblings or {}).get(submission.tile_id),
            )
            if submission.kind in hex_duplicate_service.EVIDENCE_KINDS
            else None
        ),
        "ratings": {
            "count": len(ratings),
            "tally": [
                {"tier": tier, "name": tier_name(tier), "count": tally.get(tier, 0)}
                for tier in CONTENT_BANDS
            ],
            "mine": mine,
        },
        "resolution": resolution,
        # **The mark this documents may have been taken back (D65).** The ruling allowed a retracted
        # mark to be documented and asked for it to be *flagged for the Storyteller* — so the row says
        # so in words, rather than leaving a reviewer to read evidence for a mark that quietly is not
        # there. True when **every** claim this author has on the node has been retracted.
        "mark_retracted": mark_retracted,
        # What this viewer may do with it, decided by `hex_access` (never re-derived in the JS).
        "can_resolve": hex_access.can_resolve_submission(submission.session, request),
        "can_rate": bool(
            submission.is_open
            and not submission.is_evidence
            and viewer_pid is not None
            and submission.participant_id != viewer_pid
        ),
        "can_withdraw": bool(
            submission.is_open
            and viewer is not None
            and submission.participant.user_id == viewer.pk
        ),
    }
    return payload


def _submission_queryset(session):
    """The rail's rows, with everything it draws already fetched (no N+1 on a list)."""
    return (
        HexTileSubmission.objects.filter(session=session)
        .select_related(
            "tile",
            "participant",
            "challenge_item__category",
            "resolved_by",
        )
        .prefetch_related("ratings__participant", "tile__claims")
    )


@require_http_methods(["GET", "POST"])
def api_hex_submissions(request, code: str):
    """The submission rail: read it, or write to it (D28–D31).

    **Reading is public**, like the library and the board it sits on: a rail only one person can see
    is not a community's judgement, and the same rows are already on a board anyone may read. Of the
    *writes*, **submitting is open to anyone** since D39 — an anonymous reader charts as the board's
    one Audience seat — while ruling on a chart is the board's Storyteller's (D30), and each is
    decided in `hex_access` or in the service rather than here.

    One endpoint with an explicit `action`, the shape every other hex write here uses, so a body with
    several intentions can never half-apply.
    """
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())

    if request.method == "GET":
        return _read_submissions(request, session)

    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Provide a JSON body."}, status=400)
    action = str(body.get("action") or "").strip().lower()

    submission = None
    withdrawn_id = None
    try:
        if action == "submit":
            submission = _submit_from_body(request, session, body)
        else:
            submission, withdrawn_id = _act_on_submission(request, session, body, action)
    except hex_edit_service.HexEditRefused as exc:
        return _edit_refusal(exc)

    # The rail is re-read by the caller (`loadRail()`), exactly as the library is after a curation
    # write — so the answer carries the row that changed and the board it changed on, and nothing
    # else has to be kept in step by hand.
    board = _board_payload(request, session)
    payload = {"ok": True, "board": board, "withdrawn": withdrawn_id}
    if submission is not None:
        # **Re-read, do not describe the object in hand.** The write above changed a row this one
        # was loaded with (a rating appears, a state moves), and a prefetched relation is a snapshot
        # from before it — the answer would show the tally as it was a moment ago.
        submission = _submission_queryset(session).filter(pk=submission.pk).first() or submission
        payload["submission"] = _submission_payload(
            submission,
            request,
            selectors=hex_engine.selector_names(
                session, include_locked=hex_access.can_resolve_submission(session, request)
            ),
            viewer_pid=(board.get("viewer_participant") or {}).get("id"),
        )
    return JsonResponse(payload)


def _read_submissions(request, session) -> JsonResponse:
    viewer_is_storyteller = hex_access.can_resolve_submission(session, request)
    viewer_participant = _viewer_participant(request, session)
    rows = _submission_queryset(session)

    state = (request.GET.get("state") or "").strip().lower()
    if state in ("open", "proposed"):
        rows = rows.filter(state=HexTileSubmission.STATE_PROPOSED)
    elif state in (HexTileSubmission.STATE_ACCEPTED, HexTileSubmission.STATE_REJECTED):
        rows = rows.filter(state=state)
    kind = (request.GET.get("kind") or "").strip().lower()
    if kind in hex_submission_service.KINDS:
        rows = rows.filter(kind=kind)
    if str(request.GET.get("mine") or "") in ("1", "true", "yes"):
        rows = (
            rows.filter(participant=viewer_participant)
            if viewer_participant is not None
            else rows.none()
        )
    # A node's own rows, so the drawer can show what has been said about the node it is describing.
    try:
        q = int(request.GET.get("q"))
        r = int(request.GET.get("r"))
    except (TypeError, ValueError):
        q = r = None
    if q is not None and r is not None:
        rows = rows.filter(tile__q=q, tile__r=r)

    # One row longer than a page, so `truncated` is a fact about the data rather than a guess from
    # a full page (the same shape the hub's board list and the library use).
    # `-id` breaks a tie: two submissions in the same microsecond would otherwise come back in
    # whatever order SQLite chose, and "newest first" that is sometimes wrong is not a sort.
    page = list(rows.order_by("-created_at", "-id")[: SUBMISSION_PAGE + 1])
    truncated = len(page) > SUBMISSION_PAGE
    # The evidence on the page's own nodes, in one more query (D64, phase 2). Bounded by the **tiles
    # this page shows** rather than by the whole board, so a row's percentage is measured against every
    # row a reader can see beside it — no false "nothing like it" for a match that fell off the page —
    # and a board of a thousand submissions costs nothing extra to read.
    siblings: dict[int, list] = {}
    for sibling in (
        HexTileSubmission.objects.filter(
            session=session,
            tile_id__in={r.tile_id for r in page},
            kind__in=hex_duplicate_service.EVIDENCE_KINDS,
        )
        .select_related("participant")
        .order_by("id")
    ):
        siblings.setdefault(sibling.tile_id, []).append(sibling)
    selectors = hex_engine.selector_names(session, include_locked=viewer_is_storyteller)
    viewer_pid = viewer_participant.id if viewer_participant else None
    return JsonResponse(
        {
            "ok": True,
            "code": session.code,
            "items": [
                _submission_payload(
                    row,
                    request,
                    selectors=selectors,
                    viewer_pid=viewer_pid,
                    siblings=siblings,
                )
                for row in page[:SUBMISSION_PAGE]
            ],
            "truncated": truncated,
            "limit": SUBMISSION_PAGE,
            "open_count": HexTileSubmission.objects.filter(
                session=session, state=HexTileSubmission.STATE_PROPOSED
            ).count(),
            "can_submit": hex_access.can_submit(session, request),
            # **The vocabulary travels with the answer** (D64b): the pane builds its picker from this
            # list rather than carrying a copy, which is `can_resolve`'s rule one step further out —
            # nothing about what a ruling may say is decided in the JS.
            "resolution_codes": [
                {"value": value, "label": label}
                for value, label in HexTileSubmission.RESOLUTION_CODE_CHOICES
            ],
            "signed_in": bool(getattr(request.user, "is_authenticated", False)),
            "is_participant": viewer_participant is not None,
        }
    )


def _submit_from_body(request, session, body):
    """A `submit` action: resolve the node, join the board, hand it to the service (D28, D39).

    The join is the point of D28 — *submitting is what makes you part of the board* — and it is the
    same call the claim path makes, so a charter appears in the roster and on the canvas.

    An **anonymous** caller joins as the board's one `Audience` seat (D39) rather than being turned
    away: the seat is found or made here, and the service is handed it exactly as it is handed an
    account's participant — the rail neither knows nor asks which kind it is.
    """
    if not hex_access.can_submit(session, request):
        raise hex_edit_service.AccessRefused("Sign in to chart a node or document a mark.")
    try:
        q = int(body.get("q"))
        r = int(body.get("r"))
    except (TypeError, ValueError):
        raise hex_edit_service.HexEditRefused("Name the node you are submitting about.")
    tile = HexTile.objects.filter(session=session, q=q, r=r).first()
    if tile is None:
        raise hex_edit_service.HexEditRefused("No such tile on this board.")
    participant = hex_service.get_or_join_participant(
        session, request.user
    ) or hex_service.get_or_join_audience(session)
    if participant is None:
        # Reachable only if a racing writer made a row and then vanished (see
        # `get_or_join_participant`); an audience seat is created here rather than found.
        raise hex_edit_service.AccessRefused("Sign in to chart a node or document a mark.")

    kind = str(body.get("kind") or "").strip().lower()
    if kind == HexTileSubmission.KIND_CHART:
        return hex_submission_service.submit_chart(
            session,
            participant,
            tile,
            item_id=body.get("item_id"),
            title=body.get("title"),
            body_md=body.get("body_md"),
            claimed_difficulty=_int_or_none(body.get("claimed_difficulty")),
            reason=body.get("reason"),
        )
    if kind == HexTileSubmission.KIND_EVIDENCE:
        return hex_submission_service.submit_evidence(
            session,
            participant,
            tile,
            link=body.get("link"),
            captured_text=body.get("captured_text"),
            captured_author=body.get("captured_author"),
            reason=body.get("reason"),
            attachments=body.get("attachments"),
        )
    if kind == HexTileSubmission.KIND_SUGGESTION:
        # A suggestion is the frontier's own submission and carries both halves (D61): what the node
        # is, and the evidence for saying so.
        return hex_submission_service.submit_suggestion(
            session,
            participant,
            tile,
            title=body.get("title"),
            body_md=body.get("body_md"),
            claimed_difficulty=_int_or_none(body.get("claimed_difficulty")),
            link=body.get("link"),
            captured_text=body.get("captured_text"),
            captured_author=body.get("captured_author"),
            reason=body.get("reason"),
        )
    raise hex_edit_service.HexEditRefused(
        "A submission is a chart, a suggestion or evidence."
    )


def _act_on_submission(request, session, body, action: str):
    """`rate` / `accept` / `reject` / `withdraw` — each decided where it belongs, not here."""
    if action not in ("rate", "accept", "reject", "withdraw"):
        raise hex_edit_service.HexEditRefused(
            "Action must be submit, rate, accept, reject or withdraw."
        )
    try:
        submission_id = int(body.get("id"))
    except (TypeError, ValueError):
        raise hex_edit_service.HexEditRefused("Name the submission.")
    submission = (
        _submission_queryset(session).filter(pk=submission_id).first()
    )
    if submission is None:
        raise hex_edit_service.HexEditRefused("No such submission on this board.")

    if action == "withdraw":
        submission_id = submission.id
        hex_submission_service.withdraw_submission(request, submission)
        # The row is gone: there is nothing left to describe, so the answer names what was removed
        # and the rail re-reads itself.
        return None, submission_id
    if action == "rate":
        participant = _viewer_participant(request, session)
        if participant is None:
            # **Rating does not join you** (D30a): a view on a board you are not on is noise, and the
            # refusal says what to do about it.
            raise hex_edit_service.HexEditRefused(
                "Mark or chart a node on this board before rating a chart on it."
            )
        hex_submission_service.rate_submission(
            session,
            participant,
            submission,
            tier=_int_or_none(body.get("tier")),
            note=body.get("note"),
        )
        return submission, None
    hex_submission_service.resolve_submission(
        request,
        submission,
        accept=(action == "accept"),
        reason=body.get("reason"),
        code=body.get("reason_code"),
    )
    return submission, None


def _int_or_none(value):
    """A number a JSON body meant, or None — the services refuse what they cannot read.

    `True` is deliberately not 1 here: `int(True)` would quietly turn a boolean into a tier (or an
    id), and "the caller meant tier 1" is not something this boundary gets to decide for them.
    """
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@require_POST
def api_hex_board_update(request, code: str):
    """Storyteller: rename, move the status, archive or restore the board.

    One endpoint, explicit `action` (the claim endpoint's shape) so a body with several
    intentions can never half-apply: what was asked is what happens, or nothing does.
    """
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Provide a JSON body."}, status=400)
    action = str(body.get("action") or "").strip().lower()
    try:
        if action == "rename":
            hex_edit_service.rename_board(request, session, title=body.get("title"))
        elif action == "status":
            hex_edit_service.set_status(request, session, status=body.get("status"))
        elif action == "approval":
            hex_edit_service.set_chart_approval(request, session, mode=body.get("mode"))
        elif action == "archive":
            hex_edit_service.archive_board(request, session)
        elif action == "restore":
            hex_edit_service.restore_board(request, session)
        else:
            raise hex_edit_service.HexEditRefused(
                "Action must be rename, status, approval, archive or restore."
            )
    except hex_edit_service.HexEditRefused as exc:
        return _edit_refusal(exc)
    return JsonResponse({"ok": True, "session": _session_json(request, session)})


@require_POST
def api_hex_grid(request, code: str):
    """Storyteller: add or remove a whole ring of tiles."""
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Provide a JSON body."}, status=400)
    action = str(body.get("action") or "").strip().lower()
    try:
        report = hex_edit_service.edit_grid(request, session, action=action)
    except hex_edit_service.HexEditRefused as exc:
        return _edit_refusal(exc)
    # The tile count changed shape: hand back a fresh board so the canvas can redraw it.
    participant = _viewer_participant(request, session)
    return JsonResponse(
        {
            "ok": True,
            "report": report,
            "session": _session_json(request, session),
            "board": _session_payload(session, request, participant),
        }
    )


@require_POST
def api_hex_stewards(request, code: str):
    """Owner only: name or remove a co-Storyteller (D11)."""
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Provide a JSON body."}, status=400)
    action = str(body.get("action") or "").strip().lower()
    try:
        if action == "add":
            hex_edit_service.add_steward(request, session, username=body.get("username"))
        elif action == "remove":
            try:
                user_id = int(body.get("user_id"))
            except (TypeError, ValueError):
                raise hex_edit_service.HexEditRefused("Provide the account's user id.")
            hex_edit_service.remove_steward(request, session, user_id=user_id)
        else:
            raise hex_edit_service.HexEditRefused("Action must be add or remove.")
    except hex_edit_service.HexEditRefused as exc:
        return _edit_refusal(exc)
    return JsonResponse({"ok": True, "session": _session_json(request, session)})


@login_required
@require_GET
def api_hex_mastery(request):
    """Cross-session REZ progression for the logged-in user."""
    rows = (
        PlayerCategoryProgress.objects.filter(user=request.user)
        .select_related("category")
        .prefetch_related("completed_items")
        .order_by("category__sort_order", "category__name")
    )
    rows = list(rows)
    return JsonResponse({
        "total_rez": sum(row.rez_points for row in rows),
        "rows": [
            {
                "category": {
                    "slug": row.category.slug,
                    "name": row.category.name,
                    "icon": row.category.icon,
                    "color_hex": row.category.color_hex,
                },
                "rez_points": row.rez_points,
                "highest_tier_cleared": row.highest_tier_cleared,
                "tier_name": tier_name(row.highest_tier_cleared) if row.highest_tier_cleared else "",
                "unlocked_rank_title": row.unlocked_rank_title,
                "completed_count": row.completed_items.count(),
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
            for row in rows
        ],
    })


# ---------------------------------------------------------------------------
# Canvas
# ---------------------------------------------------------------------------


@require_GET
def hex_canvas(request, code: str):
    """Public interactive SVG canvas for a HexSession."""
    session = get_object_or_404(_session_queryset(), code=code.strip().upper())
    viewer_is_storyteller = hex_access.is_storyteller(session, request)
    participant = _viewer_participant(request, session)
    board = _session_payload(session, request, participant)
    # The server SVG and the JS must agree on a shared board: hand the renderer the same
    # per-tile claim counts the board payload carries.
    claim_map = {
        (t["q"], t["r"]): t["claims"]
        for t in board["tiles"]
        if t.get("claims")
    }
    # ...and the front line from the same place (D69). `_session_payload` already carries the engine's
    # own answer, so the renderer is handed it rather than re-deriving it — which is what makes the
    # first paint and the client's re-render agree about where the line is *by construction* instead
    # of by discipline. A board with no fog passes an empty set and draws no ring at all.
    frontier_map = {(q, r) for q, r in board["frontier_nodes"]}
    viewer_color = participant.faction_color if participant else None
    return render(request, "spacemarches/simulspace_hex.html", {
        "session": session,
        "board": board,
        "svg_markup": mark_safe(
            render_hex_svg(
                session,
                include_locked=viewer_is_storyteller,
                claims=claim_map,
                viewer_color=viewer_color,
                frontier=frontier_map,
            )
        ),
        "is_storyteller": viewer_is_storyteller,
        "is_owner": hex_access.is_owner(session, request),
        "is_goals_map": session.mode == "goals_map",
        "is_archived": session.is_archived,
        "status_choices": HexSession.STATUS_CHOICES,
        "chart_approval_choices": HexSession.CHART_APPROVAL_CHOICES,
        "stewards": hex_edit_service.list_stewards(session),
        # The client re-renders the canvas after a claim, so it needs the same cell floor the
        # server draws by — injected rather than re-spelled in the template (D37). Formatted here,
        # as a string, so no locale can hand JavaScript a decimal comma.
        "svg_min_cell": f"{MIN_CELL_SIZE:.4f}",
        "can_claim": hex_access.can_claim(request),
        # A6 (docs/auth-surface.md): the sign-in door for this board is built here, once, so the
        # template's JS never assembles a URL. Following it returns the reader to this canvas.
        "sign_in_url": f"{reverse('account_login')}?{urlencode({'next': request.get_full_path()})}",
        "viewer_participant": participant,
    })
