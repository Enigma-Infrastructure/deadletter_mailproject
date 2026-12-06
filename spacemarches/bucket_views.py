"""Owner-facing authoring console for the SCP-style dossier bucket.

The owner (and only the owner) can author the bucket's clearance-tiered content
here: BIO/writeup sections, the narrative timeline rail, and the hidden sub-sheet
overlays that surface on a character only once someone clears them.

Everything a viewer receives is still filtered by ``clearance_service``; this
module only writes the content and arms the locks.
"""
from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from .markdown_utils import render_markdown_safe
from .models import (
    CharacterDossier,
    CharacterSecretOverlay,
    ClearanceGated,
    DossierSection,
    DossierTimelineEvent,
    GeneratedCharacter,
    ProtectionAccessLog,
    ReputationGrant,
    SheetRevision,
)
from .services.character_sync_service import get_sheet_rep_choices
from .services.clearance_service import (
    bucket_payload,
    clear_clearance,
    reputation_score,
    set_clearance,
)

VALID_CLEARANCE = {value for value, _label in ClearanceGated.CLEARANCE_CHOICES}


def _owned_dossier(request, pk: int) -> CharacterDossier:
    """Only the dossier's owner authors its bucket."""
    return get_object_or_404(
        CharacterDossier.objects.select_related("user"),
        pk=pk,
        user=request.user,
    )


def _bucket_url(dossier: CharacterDossier) -> str:
    return reverse("spacemarches:dossier_bucket_manage", kwargs={"pk": dossier.pk})


def _clearance_from_post(request) -> dict:
    """Parse the shared clearance form fields, clamping anything unusable."""
    kind = (request.POST.get("clearance_kind") or ClearanceGated.CLEARANCE_NONE).strip()
    if kind not in VALID_CLEARANCE:
        kind = ClearanceGated.CLEARANCE_NONE

    raw_value = (request.POST.get("required_rep_value") or "").strip()
    try:
        value = max(0, min(999, int(raw_value))) if raw_value else 0
    except ValueError:
        value = 0

    return {
        "kind": kind,
        "network": (request.POST.get("required_rep_network") or "").strip()[:64],
        "value": value,
        "puzzle": (request.POST.get("secret_puzzle_prompt") or "").strip(),
        "answer": (request.POST.get("secret_answer") or "").strip(),
        "redaction_label": (request.POST.get("redaction_label") or "").strip() or "REDACTED",
    }


def apply_clearance(obj, request) -> None:
    """Arm the lock described by the POSTed clearance fields."""
    data = _clearance_from_post(request)
    if data["kind"] == ClearanceGated.CLEARANCE_NONE and not data["answer"] and not data["puzzle"]:
        # Explicitly un-gating a block also drops any stale cipher.
        clear_clearance(obj)
        return
    set_clearance(
        obj,
        kind=data["kind"],
        network=data["network"],
        value=data["value"],
        puzzle=data["puzzle"],
        answer=data["answer"],
        redaction_label=data["redaction_label"],
    )


def _int_or(request, field: str, default: int = 0) -> int:
    raw = (request.POST.get(field) or "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _date_or_none(request, field: str):
    raw = (request.POST.get(field) or "").strip()
    if not raw:
        return None
    from datetime import date

    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _security_log(dossier: CharacterDossier, limit: int = 12):
    """Recent access events for the gated blocks in this bucket."""
    query = Q(pk__in=[])
    section_pks = list(dossier.sections.values_list("pk", flat=True))
    event_pks = list(dossier.timeline_events.values_list("pk", flat=True))
    overlay_pks = list(dossier.secret_overlays.values_list("pk", flat=True))
    if section_pks:
        query |= Q(target_kind=ProtectionAccessLog.TARGET_DOSSIER_SECTION, target_pk__in=section_pks)
    if event_pks:
        query |= Q(target_kind=ProtectionAccessLog.TARGET_TIMELINE_EVENT, target_pk__in=event_pks)
    if overlay_pks:
        query |= Q(target_kind=ProtectionAccessLog.TARGET_SECRET_OVERLAY, target_pk__in=overlay_pks)
    return ProtectionAccessLog.objects.filter(query).select_related("viewer", "owner")[:limit]


# --------------------------------------------------
# Bucket console
# --------------------------------------------------


@login_required
@require_http_methods(["GET"])
def dossier_bucket_manage(request, pk: int):
    """The owner's bucket console: author content, arm locks, preview as a stranger."""
    dossier = _owned_dossier(request, pk)

    preview_public = request.GET.get("preview") == "public"
    if preview_public:
        # Exactly what an anonymous visitor receives: no session unlocks, no owner bypass.
        preview = bucket_payload(dossier, None, None, render=render_markdown_safe)
    else:
        preview = None

    viewer = request.user
    rep_view = []
    for choice in get_sheet_rep_choices()[:8]:
        network = (choice.get("name") or "").strip()
        if not network:
            continue
        rep_view.append({"network": network, "score": reputation_score(viewer, network)})

    return render(
        request,
        "spacemarches/dossier_bucket.html",
        {
            "dossier": dossier,
            "sections": dossier.sections.all(),
            "timeline_events": dossier.timeline_events.select_related("character", "parent"),
            "overlays": dossier.secret_overlays.select_related("character"),
            "overlay_characters": GeneratedCharacter.objects.filter(dossier=dossier).order_by("character_name"),
            "loose_characters": GeneratedCharacter.objects.filter(user=dossier.user, dossier__isnull=True).order_by("character_name"),
            "clearance_choices": ClearanceGated.CLEARANCE_CHOICES,
            "section_kinds": DossierSection.KIND_CHOICES,
            "timeline_kinds": DossierTimelineEvent.KIND_CHOICES,
            "state_options": _state_options(dossier),
            "rep_choices": get_sheet_rep_choices(),
            "my_reputation": rep_view,
            "security_log": _security_log(dossier),
            "preview_public": preview_public,
            "preview": preview,
            "bucket_url": _bucket_url(dossier),
            "dossier_url": reverse("spacemarches:dossier_hub", kwargs={"slug": dossier.slug}),
            "review_url": reverse("spacemarches:dossier_review_by_id", kwargs={"pk": dossier.pk}),
        },
    )


# --------------------------------------------------
# Sections
# --------------------------------------------------


@login_required
@require_POST
def bucket_section_save(request, pk: int, section_pk: int | None = None):
    """Create or update one clearance-gated BIO/writeup section."""
    dossier = _owned_dossier(request, pk)
    if section_pk is None:
        section = DossierSection(dossier=dossier)
    else:
        section = get_object_or_404(DossierSection, pk=section_pk, dossier=dossier)

    title = (request.POST.get("title") or "").strip()
    if not title:
        messages.error(request, "A section needs a title.")
        return redirect(_bucket_url(dossier))

    kind = (request.POST.get("kind") or DossierSection.KIND_BIO).strip()
    if kind not in {value for value, _label in DossierSection.KIND_CHOICES}:
        kind = DossierSection.KIND_BIO

    section.kind = kind
    section.title = title[:200]
    section.body = request.POST.get("body") or ""
    section.order = _int_or(request, "order", section.order or 0)
    section.is_published = request.POST.get("is_published") == "1"
    section.save()
    apply_clearance(section, request)
    messages.success(request, f"Section “{section.title}” saved.")
    return redirect(_bucket_url(dossier))


@login_required
@require_POST
def bucket_section_delete(request, pk: int, section_pk: int):
    dossier = _owned_dossier(request, pk)
    section = get_object_or_404(DossierSection, pk=section_pk, dossier=dossier)
    title = section.title
    section.delete()
    messages.info(request, f"Section “{title}” removed.")
    return redirect(_bucket_url(dossier))


# --------------------------------------------------
# Timeline
# --------------------------------------------------


def _state_options(dossier: CharacterDossier):
    """Every retained state of this dossier's sheets, for attaching an entry to one save.

    The option's value is the revision row's pk rather than the number, because a revision marker
    is only meaningful with the sheet it belongs to: revision 4 exists on every sheet, and a
    console that sent the number alone would let an entry point at a state of another character.
    """
    rows = (
        SheetRevision.objects.filter(character__dossier=dossier)
        .select_related("character")
        .order_by("character__character_name", "-revision")
    )
    return [
        {
            "pk": row.pk,
            "character_id": row.character_id,
            "revision": row.revision,
            "label": f"{row.character.character_name} — revision {row.revision}",
            "saved_at": row.created_at,
        }
        for row in rows
    ]


def _state_from_post(request, dossier: CharacterDossier):
    """The retained state this entry is about, resolved inside this dossier or not at all."""
    raw = (request.POST.get("state") or "").strip()
    if not raw.isdecimal():
        return None
    return (
        SheetRevision.objects.filter(pk=raw, character__dossier=dossier)
        .select_related("character")
        .first()
    )


@login_required
@require_POST
def bucket_timeline_save(request, pk: int, event_pk: int | None = None):
    """Create or update one node on the narrative rail (event, fork, log, throughline)."""
    dossier = _owned_dossier(request, pk)
    if event_pk is None:
        event = DossierTimelineEvent(dossier=dossier)
    else:
        event = get_object_or_404(DossierTimelineEvent, pk=event_pk, dossier=dossier)

    title = (request.POST.get("title") or "").strip()
    if not title:
        messages.error(request, "A timeline entry needs a title.")
        return redirect(_bucket_url(dossier))

    kind = (request.POST.get("kind") or DossierTimelineEvent.KIND_EVENT).strip()
    if kind not in {value for value, _label in DossierTimelineEvent.KIND_CHOICES}:
        kind = DossierTimelineEvent.KIND_EVENT

    character_id = (request.POST.get("character") or "").strip()
    parent_id = (request.POST.get("parent") or "").strip()

    # A state, when one is chosen, decides the sheet as well as the revision: they are one fact,
    # and letting the two controls disagree would produce an entry pointing at revision 4 of a
    # sheet that has never been saved. It decides the kind too, and for every kind rather than
    # only for an ``event``: a node that names a save is a note on it, so whatever the operator
    # had selected in the kind control is not what this entry is. Keeping the selected kind is
    # what let a fork become a save's note and vanish from the rail as a fork.
    state = _state_from_post(request, dossier)
    if state is not None:
        kind = DossierTimelineEvent.KIND_NOTE

    event.kind = kind
    event.title = title[:200]
    event.body = request.POST.get("body") or ""
    event.occurred_on = _date_or_none(request, "occurred_on")
    event.sort_order = _int_or(request, "sort_order", event.sort_order or 0)
    event.cipher_hint = (request.POST.get("cipher_hint") or "").strip()[:200]
    event.is_published = request.POST.get("is_published") == "1"
    event.character = state.character if state is not None else (
        dossier.generated_characters.filter(pk=character_id).first() if character_id.isdecimal() else None
    )
    event.revision = state.revision if state is not None else None
    event.parent = (
        dossier.timeline_events.filter(pk=parent_id).exclude(pk=event.pk).first() if parent_id.isdecimal() else None
    )
    event.save()
    apply_clearance(event, request)
    messages.success(request, f"Timeline entry “{event.title}” saved.")
    return redirect(_bucket_url(dossier))


@login_required
@require_POST
def bucket_timeline_delete(request, pk: int, event_pk: int):
    dossier = _owned_dossier(request, pk)
    event = get_object_or_404(DossierTimelineEvent, pk=event_pk, dossier=dossier)
    title = event.title
    event.delete()
    messages.info(request, f"Timeline entry “{title}” removed.")
    return redirect(_bucket_url(dossier))


# --------------------------------------------------
# Secret overlays
# --------------------------------------------------


@login_required
@require_POST
def bucket_overlay_save(request, pk: int, overlay_pk: int | None = None):
    """Create or update a hidden sub-sheet overlay on one of this bucket's sheets."""
    dossier = _owned_dossier(request, pk)
    if overlay_pk is None:
        overlay = CharacterSecretOverlay(dossier=dossier)
    else:
        overlay = get_object_or_404(CharacterSecretOverlay, pk=overlay_pk, dossier=dossier)

    character_id = (request.POST.get("character") or "").strip()
    character = (
        GeneratedCharacter.objects.filter(pk=character_id)
        .filter(Q(dossier=dossier) | Q(user=dossier.user))
        .first()
    )
    if character is None:
        messages.error(request, "Choose a sheet in this bucket for the overlay.")
        return redirect(_bucket_url(dossier))

    label = (request.POST.get("label") or "").strip()
    if not label:
        messages.error(request, "An overlay needs a label (it is itself a spoiler until cleared).")
        return redirect(_bucket_url(dossier))

    raw_payload = (request.POST.get("payload") or "").strip() or "{}"
    try:
        payload = json.loads(raw_payload)
    except json.JSONDecodeError as err:
        messages.error(request, f"Overlay payload must be valid JSON ({err.msg}).")
        return redirect(_bucket_url(dossier))
    if not isinstance(payload, dict):
        messages.error(request, "Overlay payload must be a JSON object.")
        return redirect(_bucket_url(dossier))

    overlay.character = character
    overlay.label = label[:200]
    overlay.payload = payload
    overlay.note = request.POST.get("note") or ""
    overlay.save()
    apply_clearance(overlay, request)
    messages.success(request, f"Overlay “{overlay.label}” saved on {character.character_name}.")
    return redirect(_bucket_url(dossier))


@login_required
@require_POST
def bucket_overlay_delete(request, pk: int, overlay_pk: int):
    dossier = _owned_dossier(request, pk)
    overlay = get_object_or_404(CharacterSecretOverlay, pk=overlay_pk, dossier=dossier)
    label = overlay.label
    overlay.delete()
    messages.info(request, f"Overlay “{label}” removed.")
    return redirect(_bucket_url(dossier))


# --------------------------------------------------
# Cipher terminal (publication pages)
# --------------------------------------------------


def handle_bucket_unlock_post(request, dossier: CharacterDossier, *, redirect_to: str):
    """Handle a cipher submission from a publication page. Returns a response or None.

    Shared by the dossier review and character publication pages so both use one
    verification path (``clearance_service.submit_cipher``).
    """
    if request.method != "POST":
        return None
    action = (request.POST.get("action") or "").strip()
    if action not in {"unlock_block", "unlock_overlay"}:
        return None

    from django.contrib import messages as _messages

    viewer = request.user if request.user.is_authenticated else None
    target_kind = (request.POST.get("target_kind") or "").strip()

    if action == "unlock_overlay":
        # Overlays are targeted by pk and must belong to a sheet in this dossier.
        raw_pk = (request.POST.get("target_pk") or "").strip()
        target = (
            dossier.secret_overlays.filter(pk=raw_pk).first() if raw_pk.isdecimal() else None
        )
    elif target_kind == ProtectionAccessLog.TARGET_TIMELINE_EVENT:
        raw_pk = (request.POST.get("target_pk") or "").strip()
        target = dossier.timeline_events.filter(pk=raw_pk).first() if raw_pk.isdecimal() else None
    else:
        raw_pk = (request.POST.get("target_pk") or "").strip()
        target = dossier.sections.filter(pk=raw_pk).first() if raw_pk.isdecimal() else None

    if target is None:
        _messages.error(request, "That sealed block is not part of this dossier.")
        return redirect(redirect_to)

    from .services.clearance_service import submit_cipher

    answer = (request.POST.get("answer") or "").strip()
    if submit_cipher(target, request, viewer, answer):
        _messages.success(request, "Cipher accepted — the seal lifts for this session.")
    else:
        _messages.error(request, "Incorrect cipher — the lock held.")
    return redirect(redirect_to)


def overlay_stubs_for_publication(dossier: CharacterDossier):
    """Live overlay rows for a publication page (the view then filters/serializes them)."""
    return dossier.secret_overlays.select_related("character").order_by("id")


__all__ = [
    "dossier_bucket_manage",
    "bucket_section_save",
    "bucket_section_delete",
    "bucket_timeline_save",
    "bucket_timeline_delete",
    "bucket_overlay_save",
    "bucket_overlay_delete",
    "handle_bucket_unlock_post",
    "overlay_stubs_for_publication",
    "apply_clearance",
]
