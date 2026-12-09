"""Discord /bingo slash-command handlers: Hex-Knockout Bingo & Session Goals-Map.

Mirrors the existing discord.py handlers (dossier/lifepath): sync wrappers via
asgiref, dark-HUD embeds, one PNG attachment per board state.
"""
from __future__ import annotations

import io
from typing import Any

from asgiref.sync import sync_to_async
import discord

from spacemarches.models import (
    DiscordLink,
    HexCategory,
    HexParticipant,
    HexSession,
    PlayerCategoryProgress,
)
from spacemarches.services import hex_engine
from spacemarches.services.hex_renderer import render_session_png

PALETTE = [
    "#00E5FF", "#B388FF", "#69F0AE", "#FFD54F",
    "#FF8A65", "#FF5252", "#7CFC9A", "#FF7AB8",
]

EMBED_COLOR = 0x00E5FF
DARK_BG = 0x0B0F17


def _trunc(text: Any, limit: int) -> str:
    txt = str(text or "").strip()
    if len(txt) <= limit:
        return txt
    return txt[: max(1, limit - 1)].rstrip() + "…"


def _faction_color_for(session: HexSession) -> str:
    count = session.participants.count()
    return PALETTE[count % len(PALETTE)]


def _session_queryset():
    return HexSession.objects.prefetch_related(
        "tiles__challenge_item__category", "tiles__owner", "participants"
    )


# ---------------------------------------------------------------------------
# Sync wrappers
# ---------------------------------------------------------------------------


@sync_to_async
def _linked_user_async(discord_user_id: str):
    link = (
        DiscordLink.objects.select_related("user")
        .filter(discord_user_id=discord_user_id)
        .first()
    )
    return link.user if link and link.user_id else None


@sync_to_async
def _create_session_async(
    *,
    title: str,
    mode: str,
    ring_profile: str,
    grid_radius: int,
    starting_integrity: int,
    discord_guild_id: str,
    discord_channel_id: str,
    focus_category_slug: str | None,
    created_by,
) -> HexSession:
    focus_categories = []
    if focus_category_slug:
        cat = HexCategory.objects.filter(slug=focus_category_slug).first()
        if cat:
            focus_categories = [cat]
    return hex_engine.create_hex_session(
        title=title,
        mode=mode,
        ring_profile=ring_profile,
        grid_radius=grid_radius,
        starting_integrity=starting_integrity,
        created_by=created_by,
        discord_guild_id=discord_guild_id,
        discord_channel_id=discord_channel_id,
        focus_categories=focus_categories,
    )


@sync_to_async
def _join_participant_async(
    *,
    session: HexSession,
    discord_user_id: str,
    display_name: str,
    user,
    faction_color: str | None = None,
    focus_category_slug: str | None = None,
) -> HexParticipant:
    existing = session.participants.filter(discord_user_id=discord_user_id).first()
    if existing is not None:
        return existing
    faction_color = faction_color or _faction_color_for(session)
    focus_cat = None
    if focus_category_slug:
        focus_cat = HexCategory.objects.filter(slug=focus_category_slug).first()
    return HexParticipant.objects.create(
        session=session,
        user=user,
        discord_user_id=discord_user_id,
        display_name=_trunc(display_name, 80) or f"Discord #{discord_user_id[-6:]}",
        faction_color=faction_color,
        focus_category=focus_cat,
        mesh_integrity=session.starting_integrity,
    )


@sync_to_async
def _existing_participant_async(session_pk: int, discord_user_id: str):
    return HexParticipant.objects.filter(
        session_id=session_pk, discord_user_id=discord_user_id
    ).first()


@sync_to_async
def _session_by_code_async(code: str):
    return _session_queryset().filter(code=code.strip().upper()).first()


@sync_to_async
def _find_joinable_session_async(discord_guild_id: str, discord_user_id: str):
    qs = _session_queryset().filter(
        discord_guild_id=discord_guild_id,
        status="active",
    ).exclude(participants__discord_user_id=discord_user_id)
    return qs.distinct().order_by("-created_at").first()


@sync_to_async
def _participating_session_async(discord_user_id: str):
    return (
        _session_queryset()
        .filter(participants__discord_user_id=discord_user_id, status="active")
        .order_by("-created_at")
        .first()
    )


@sync_to_async
def _claim_move_async(session_pk: int, discord_user_id: str, q: int, r: int):
    session = _session_queryset().get(pk=session_pk)
    participant = session.participants.filter(discord_user_id=discord_user_id).first()
    if participant is None:
        return {
            "ok": False,
            "error": "You are not participating in this session. Use `/bingo join` first.",
            "session": session,
        }
    if q < -session.grid_radius or q > session.grid_radius or r < -session.grid_radius or r > session.grid_radius:
        return {
            "ok": False,
            "error": f"Coordinates ({q},{r}) are outside a radius-{session.grid_radius} grid.",
            "session": session,
        }
    result = hex_engine.claim_or_knockout_tile(session, participant, q, r)
    return {**result, "session": session, "participant": participant}


@sync_to_async
def _set_board_anchor_async(session_pk: int, message_id: str, channel_id: str):
    HexSession.objects.filter(pk=session_pk).update(
        discord_message_id=message_id,
        discord_channel_id=channel_id,
    )


@sync_to_async
def _mastery_rows_async(discord_user_id: str):
    qs = (
        PlayerCategoryProgress.objects.filter(discord_user_id=discord_user_id)
        .select_related("category")
        .prefetch_related("completed_items")
        .order_by("category__sort_order", "category__name")
    )
    return [
        {
            "pk": row.pk,
            "rez_points": row.rez_points,
            "highest_tier_cleared": row.highest_tier_cleared,
            "completed_count": len(list(row.completed_items.all())),
            "unlocked_rank_title": row.unlocked_rank_title,
            "category": row.category,
        }
        for row in qs
    ]


@sync_to_async
def _render_png_async(session_pk: int) -> bytes:
    session = _session_queryset().get(pk=session_pk)
    return render_session_png(session).getvalue()


@sync_to_async
def _selector_async(session_pk: int, q: int, r: int) -> str:
    """The name the board gives that cell — the same one the PNG draws in it (D14).

    A pair that is not a cell on this board gets **no** name: `""` rather than the raw axial pair,
    which a reader would read as an address (D16). The caller supplies its own phrase.
    """
    session = _session_queryset().get(pk=session_pk)
    return hex_engine.selector_names(session).get((q, r), "")


# ---------------------------------------------------------------------------
# Embed builders
# ---------------------------------------------------------------------------


@sync_to_async
def _session_embed_async(session_pk: int) -> discord.Embed:
    """Build the board summary embed from a prefetched session.

    Lives in a sync wrapper so it can safely run inside async handlers.
    """
    session = HexSession.objects.prefetch_related(
        "tiles__challenge_item__category", "tiles__owner", "participants"
    ).get(pk=session_pk)
    tiles = list(session.tiles.all())
    total = len(tiles)
    claimed = sum(1 for t in tiles if t.state == "claimed")
    locked = sum(1 for t in tiles if t.state == "locked")
    burned = sum(1 for t in tiles if t.state == "burned")
    contested = sum(1 for t in tiles if t.state == "contested")
    players = list(session.participants.all())

    embed = discord.Embed(
        title=f"⟨ {session.title} ⟩",
        description=f"**{session.get_mode_display()}** · {session.ring_profile.upper()} profile · Radius {session.grid_radius}",
        color=EMBED_COLOR,
    )
    embed.add_field(
        name="Board",
        value=f"Nodes **{total}** · Claimed {claimed} · Contested {contested} · Burned {burned} · Locked {locked}",
        inline=False,
    )
    embed.add_field(
        name="Participants",
        value=", ".join(p.display_name for p in players) or "—",
        inline=False,
    )
    embed.add_field(name="Session Code", value=f"`{session.code}`", inline=True)
    embed.add_field(name="Status", value=session.get_status_display(), inline=True)
    embed.set_footer(text="Hex-Bingo · Simulspace Mesh App")
    return embed


def _events_embed(events: list[str], progression: dict | None) -> discord.Embed:
    embed = discord.Embed(title="⚡ Move Resolved", color=0x69F0AE)
    embed.description = "\n".join(f"• {e}" for e in events) if events else "(no events)"
    if progression:
        embed.add_field(name="Category", value=progression.get("category", "—"), inline=True)
        embed.add_field(
            name="REZ",
            value=f"+{progression.get('rez_gained', 0)}"
            + (f" (+{progression.get('escalation_bonus', 0)} escalation)" if progression.get("escalation_bonus") else ""),
            inline=True,
        )
        embed.add_field(
            name="Rank",
            value=f"{progression.get('tier_name', 'Uninitiated')} — {progression.get('rank_title', '')}",
            inline=True,
        )
    return embed


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------


async def handle_bingo_start_command(
    interaction: discord.Interaction,
    *,
    mode: str,
    grid_radius: int,
    ring_profile: str,
    title: str | None,
    focus_category: str | None = None,
) -> None:
    did = str(interaction.user.id)
    guild_id = str(getattr(interaction, "guild_id", "") or "")
    channel_id = str(getattr(interaction, "channel_id", "") or "")
    user = await _linked_user_async(did)

    session = await _create_session_async(
        title=(title or "Mesh Protocol: Hex-Knockout").strip()[:160],
        mode=mode,
        ring_profile=ring_profile,
        grid_radius=grid_radius,
        starting_integrity=3,
        discord_guild_id=guild_id,
        discord_channel_id=channel_id,
        focus_category_slug=focus_category,
        created_by=user,
    )
    await _join_participant_async(
        session=session,
        discord_user_id=did,
        display_name=getattr(interaction.user, "display_name", "Agent"),
        user=user,
        focus_category_slug=focus_category,
    )

    png_bytes = await _render_png_async(session.pk)
    embed = await _session_embed_async(session.pk)

    file = discord.File(io.BytesIO(png_bytes), filename=f"hex-{session.code}.png")
    await interaction.response.send_message(
        content=f"**{session.code}** — Mesh App is live. Claim your tiles!",
        embed=embed,
        file=file,
    )

    # Store the board's message anchor once the message exists
    try:
        resp = await interaction.original_response()
        msg_id = str(getattr(resp, "id", "") or "")
        if msg_id:
            await _set_board_anchor_async(session.pk, msg_id, channel_id)
    except Exception:
        pass


async def handle_bingo_join_command(
    interaction: discord.Interaction,
    *,
    code: str | None,
    focus_category: str | None = None,
) -> None:
    did = str(interaction.user.id)

    if code:
        session = await _session_by_code_async(code)
        if session is None:
            await interaction.response.send_message(f"No session found with code `{code.strip().upper()}`.", ephemeral=True)
            return
    else:
        guild_id = str(getattr(interaction, "guild_id", "") or "")
        session = await _find_joinable_session_async(guild_id, did)
        if session is None:
            await interaction.response.send_message(
                "No active Mesh App to join in this server. Start one with `/bingo start` or pass `code:` to join a specific session.",
                ephemeral=True,
            )
            return

    if session.status != "active":
        await interaction.response.send_message(f"Session `{session.code}` is {session.get_status_display()} and cannot be joined.", ephemeral=True)
        return

    existing = await _existing_participant_async(session.pk, did)
    if existing is not None:
        await interaction.response.send_message(f"You are already in `{session.code}` as **{existing.display_name}**.", ephemeral=True)
        return

    user = await _linked_user_async(did)
    participant = await _join_participant_async(
        session=session,
        discord_user_id=did,
        display_name=getattr(interaction.user, "display_name", "Agent"),
        user=user,
        focus_category_slug=focus_category,
    )

    png_bytes = await _render_png_async(session.pk)
    embed = await _session_embed_async(session.pk)
    await interaction.response.send_message(
        content=f"Joined `{session.code}` as **{participant.display_name}**.",
        embed=embed,
        file=discord.File(io.BytesIO(png_bytes), filename=f"hex-{session.code}.png"),
    )


async def handle_bingo_claim_command(
    interaction: discord.Interaction,
    *,
    q: int,
    r: int,
    code: str | None = None,
) -> None:
    did = str(interaction.user.id)

    if code:
        session = await _session_by_code_async(code)
        if session is None:
            await interaction.response.send_message(f"No session found with code `{code.strip().upper()}`.", ephemeral=True)
            return
    else:
        session = await _participating_session_async(did)
        if session is None:
            await interaction.response.send_message(
                "You are not participating in any active session. Use `/bingo join` first (or pass `code:`).",
                ephemeral=True,
            )
            return

    result = await _claim_move_async(session.pk, did, q, r)
    if not result.get("ok"):
        # Distinguish a board-state error from an auth error
        err = result.get("error", "Move failed.")
        emote = "🔒" if "join" in err.lower() or "participating" in err.lower() else "⚠️"
        await interaction.response.send_message(f"{emote} {err}", ephemeral=True)
        return

    png_bytes = await _render_png_async(session.pk)
    embed = _events_embed(result.get("events", []), result.get("progression"))
    # Name the cell the way the board and the PNG name it (D14): a raw axial pair is an address
    # for the API, not a name for the table.
    where = await _selector_async(session.pk, q, r) or "a cell that is not on this board"
    await interaction.response.send_message(
        content=f"**{session.code}** — move on to {where}",
        embed=embed,
        file=discord.File(io.BytesIO(png_bytes), filename=f"hex-{session.code}.png"),
    )


async def handle_bingo_mastery_command(interaction: discord.Interaction) -> None:
    did = str(interaction.user.id)
    rows = await _mastery_rows_async(did)

    if not rows:
        await interaction.response.send_message(
            "No category progression recorded yet. Claim hexes in a session to build your ranks.",
            ephemeral=True,
        )
        return

    embed = discord.Embed(
        title="📊 Simulspace Mastery",
        description=f"Cross-session category progress for **{interaction.user}**",
        color=EMBED_COLOR,
    )
    total_rez = 0
    for row in rows:
        total_rez += row["rez_points"]
        cat = row["category"]
        rank = row["unlocked_rank_title"] or hex_engine.RANK_TITLES.get(row["highest_tier_cleared"], "Uninitiated")
        tier_label = hex_engine.tier_name(row["highest_tier_cleared"]) if row["highest_tier_cleared"] else "Unranked"
        embed.add_field(
            name=f"{cat.icon} {cat.name}",
            value=(
                f"**{tier_label}** · {row['rez_points']} REZ\n"
                f"Rank: {rank} · Items cleared: {row['completed_count']}"
            ),
            inline=False,
        )
    embed.set_footer(text=f"Total REZ: {total_rez}")
    await interaction.response.send_message(embed=embed, ephemeral=True)
