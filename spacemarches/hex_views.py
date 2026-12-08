"""JSON API + interactive SVG canvas page for Simulspace Hex-Bingo / Goals-Map sessions.

Two distinct surfaces, sharing one engine (spacemarches.services.hex_engine):
  GET/POST  /spacemarches/api/hex/<str:code>/...  — JSON board, claim, ST toggle
  GET       /spacemarches/hex/<str:code>/         — interactive SVG canvas page

Permission model (kept honest to the Fog-of-War rule):
  - Any logged-in user may read board state, but locked tiles (Fog of War) are
    served as locked placeholders with no challenge payload. Only the session
    creator (the Storyteller) gets the full locked-tile payload.
  - Claiming requires a participant; the endpoint auto-joins the logged-in
    user as a participant on first claim.
  - The goals_map tile-state toggle is reserved to the session creator.
"""
from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET, require_POST

from .markdown_utils import render_markdown_safe
from .models import HexParticipant, HexSession, HexTile, PlayerCategoryProgress, HexChallengeItem
from .services import hex_engine
from .services.hex_svg import render_hex_svg

ST_TILE_STATES = ("locked", "open", "contested", "claimed", "burned")


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _is_storyteller(session: HexSession, user) -> bool:
    return session.created_by_id == user.pk


def _participant_payload(participant, request):
    if participant is None:
        return None
    return {
        "id": participant.id,
        "display_name": participant.display_name,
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


def _tile_payload(tile, viewer_is_storyteller: bool, request):
    locked = tile.state == "locked" and not viewer_is_storyteller
    payload = {
        "id": tile.id,
        "q": tile.q,
        "r": tile.r,
        "ring": tile.ring,
        "state": tile.state,
        "target_difficulty": tile.target_difficulty,
        "clearance_required": tile.clearance_required,
        "locked": locked,
        "label": "LOCKED" if locked else tile.label,
    }
    if not locked:
        owner = tile.owner
        payload["owner"] = None
        if owner:
            payload["owner"] = {
                "id": owner.id,
                "display_name": owner.display_name,
                "faction_color": owner.faction_color,
                "is_me": owner.user_id == request.user.pk or owner.discord_user_id == "",
            }
            payload["owner"]["is_me"] = owner.user_id == request.user.pk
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
                "xp_value": challenge.xp_value,
                "category": {
                    "slug": challenge.category.slug,
                    "name": challenge.category.name,
                    "icon": challenge.category.icon,
                    "color_hex": challenge.category.color_hex,
                },
            }
    return payload


def _session_payload(session, request, participant):
    viewer_is_storyteller = _is_storyteller(session, request.user)
    tiles = []
    for tile in session.tiles.select_related("challenge_item__category", "owner").all():
        tiles.append(_tile_payload(tile, viewer_is_storyteller, request))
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
        "created_by_is_me": viewer_is_storyteller,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
        "viewer_is_storyteller": viewer_is_storyteller,
        "participant_count": players.count(),
        "claimed_count": sum(1 for t in tiles if t["state"] == "claimed"),
        "burned_count": sum(1 for t in tiles if t["state"] == "burned"),
        "contested_count": sum(1 for t in tiles if t["state"] == "contested"),
        "locked_count": sum(1 for t in tiles if t["state"] == "locked"),
        "tiles": tiles,
        "participants": [_participant_payload(p, request) for p in players],
        "viewer_participant": _participant_payload(participant, request),
    }


def _get_or_join_participant(request, session):
    """Return the viewer's participant in this session, creating one if none exists."""
    participant = session.participants.filter(user=request.user).first()
    if participant:
        return participant
    participant = _default_participant_for_session(session, request.user)
    return participant


def _default_participant_for_session(session, user):
    from .services.discord_bingo import _faction_color_for

    return HexParticipant.objects.create(
        session=session,
        user=user,
        discord_user_id="",
        display_name=getattr(user, "username", None) or user.get_full_name() or "Operator",
        faction_color=_faction_color_for(session),
        mesh_integrity=session.starting_integrity,
    )


def _board_payload(request, session, participant=None):
    if participant is None and session.status == "active":
        participant = session.participants.filter(user=request.user).first()
    return _session_payload(session, request, participant)


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------


@login_required
@require_GET
def api_hex_session(request, code: str):
    """JSON board state. Locked Fog-of-War payloads are stripped server-side
    unless the viewer is the session's creator/Storyteller."""
    session = get_object_or_404(
        HexSession.objects.prefetch_related("tiles__challenge_item__category", "tiles__owner", "participants"),
        code=code.strip().upper(),
    )
    participant = session.participants.filter(user=request.user).first()
    payload = _session_payload(session, request, participant)
    return JsonResponse(payload)


@login_required
@require_POST
def api_hex_claim(request, code: str):
    """Claim a tile / knock out a rival's claimed tile for the logged-in user."""
    session = get_object_or_404(
        HexSession.objects.prefetch_related("tiles__challenge_item__category", "tiles__owner", "participants"),
        code=code.strip().upper(),
    )
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
        q = int(body.get("q"))
        r = int(body.get("r"))
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Provide JSON body {'q': int, 'r': int}."}, status=400)

    participant = _get_or_join_participant(request, session)
    result = hex_engine.claim_or_knockout_tile(session, participant, q, r)
    payload = {
        "ok": result.get("ok", False),
        "events": result.get("events", []),
        "progression": result.get("progression"),
        "error": result.get("error"),
        "session_status": result.get("session_status") or session.status,
        "participant": _participant_payload(participant, request),
        "board": _board_payload(request, session, participant),
    }
    return JsonResponse(payload)


@login_required
@require_POST
def api_hex_tile_update(request, code: str):
    """Storyteller-only: toggle a tile's state (goals_map live ops)."""
    session = get_object_or_404(
        HexSession.objects.prefetch_related("tiles__challenge_item__category", "tiles__owner", "participants"),
        code=code.strip().upper(),
    )
    if not _is_storyteller(session, request.user):
        return JsonResponse({"ok": False, "error": "Only the session Storyteller may toggle tiles."}, status=403)

    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
        q = int(body.get("q"))
        r = int(body.get("r"))
        state = str(body.get("state") or "").strip()
        if state not in ST_TILE_STATES:
            raise ValueError("invalid state")
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Provide JSON body {'q','r','state'}."}, status=400)

    tile = get_object_or_404(HexTile, session=session, q=q, r=r)
    tile.state = state
    if state == "locked":
        tile.owner = None
        tile.claimed_at = None
    if state == "claimed" and tile.owner_id is None:
        tile.claimed_at = None
    tile.save()

    payload = {
        "ok": True,
        "tile": _tile_payload(tile, True, request),
        "board": _board_payload(request, session),
    }
    return JsonResponse(payload)


@login_required
@require_GET
def api_hex_mastery(request):
    """Cross-session category progression for the logged-in user."""
    rows = (
        PlayerCategoryProgress.objects.filter(user=request.user)
        .select_related("category")
        .prefetch_related("completed_items")
        .order_by("category__sort_order", "category__name")
    )
    return JsonResponse({
        "total_xp": sum(row.xp_points for row in rows),
        "rows": [
            {
                "category": {
                    "slug": row.category.slug,
                    "name": row.category.name,
                    "icon": row.category.icon,
                    "color_hex": row.category.color_hex,
                },
                "xp_points": row.xp_points,
                "highest_tier_cleared": row.highest_tier_cleared,
                "unlocked_rank_title": row.unlocked_rank_title,
                "completed_count": len(list(row.completed_items.all())),
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
            for row in rows
        ],
    })


@login_required
@require_GET
def hex_canvas(request, code: str):
    """Interactive SVG canvas page for a HexSession."""
    session = get_object_or_404(
        HexSession.objects.prefetch_related("tiles__challenge_item__category", "tiles__owner", "participants"),
        code=code.strip().upper(),
    )
    viewer_is_storyteller = _is_storyteller(session, request.user)
    participant = session.participants.filter(user=request.user).first()
    board = _session_payload(session, request, participant)
    return render(request, "spacemarches/simulspace_hex.html", {
        "session": session,
        "board": board,
        "svg_markup": mark_safe(render_hex_svg(session, include_locked=viewer_is_storyteller)),
        "is_storyteller": viewer_is_storyteller,
        "is_goals_map": session.mode == "goals_map",
        "viewer_participant": participant,
    })
