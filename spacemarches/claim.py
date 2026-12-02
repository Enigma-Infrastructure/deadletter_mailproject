"""Session-bound unclaimed records and claim-on-login.

Anonymous visitors generate (Point-Buy sheets, Life Path walkthroughs, Census
walkthroughs). Server-side records are created immediately, but owned by nobody
(``user=None``) and never publicly displayed. The browser session binds the
record's pks; when the same browser logs in, the records claim themselves
(user is set once; binding is consumed so nothing re-claims later).
"""
from __future__ import annotations

from django.contrib import messages

from .models import EclipsePhaseCensus, GeneratedCharacter, LifepathSession
from .services.dossier_service import sync_dossier_ownership

SESSION_CHARACTER_IDS = "unclaimed_character_ids"
SESSION_LIFEPATH_IDS = "lifepath_ids"
SESSION_CENSUS_ID = "census_id"


def bind_character(session, character_pk):
    ids = list(session.get(SESSION_CHARACTER_IDS) or [])
    if character_pk not in ids:
        ids.append(character_pk)
    session[SESSION_CHARACTER_IDS] = ids


def bind_lifepath(session, session_pk):
    ids = list(session.get(SESSION_LIFEPATH_IDS) or [])
    if session_pk not in ids:
        ids.append(session_pk)
    session[SESSION_LIFEPATH_IDS] = ids


def unclaimed_lifepaths(session):
    ids = [int(x) for x in (session.get(SESSION_LIFEPATH_IDS) or []) if isinstance(x, int) or str(x).isdigit()]
    return list(
        LifepathSession.objects.filter(pk__in=ids, user__isnull=True).order_by("-updated_at")
    )


def unclaimed_characters(session):
    ids = [int(x) for x in (session.get(SESSION_CHARACTER_IDS) or []) if isinstance(x, int) or str(x).isdigit()]
    return list(
        GeneratedCharacter.objects.filter(pk__in=ids, user__isnull=True).order_by("-updated_at")
    )


def claim_unclaimed_records(request):
    """Claim every session-bound unclaimed record for the logged-in user.

    Returns a short human-readable note (or None) suitable for a flash message.
    Idempotent: once claimed, the binding is consumed and cannot re-claim.
    """
    note_parts = []

    pk_ids = request.session.get(SESSION_CHARACTER_IDS) or []
    if pk_ids:
        claimed_records = list(
            GeneratedCharacter.objects.filter(pk__in=pk_ids, user__isnull=True)
        )
        claimed = GeneratedCharacter.objects.filter(
            pk__in=[record.pk for record in claimed_records]
        ).update(user=request.user)
        for record in claimed_records:
            # The hub follows the claim, and a record that predates provisioning gets one.
            record.user = request.user
            sync_dossier_ownership(record, request.user)
        request.session.pop(SESSION_CHARACTER_IDS, None)
        request.session.modified = True
        if claimed:
            note_parts.append(f"{claimed} unclaimed character sheet{'s' if claimed != 1 else ''}")

    lifepath_pks = request.session.get(SESSION_LIFEPATH_IDS) or []
    if lifepath_pks:
        claimed_lifepaths = 0
        for lifepath_session in LifepathSession.objects.filter(
            pk__in=[int(x) for x in lifepath_pks if str(x).isdigit()],
            user__isnull=True,
        ):
            lifepath_session.user = request.user
            lifepath_session.save(update_fields=["user", "updated_at"])
            gen = lifepath_session.generated_character
            if gen is not None and gen.user_id is None:
                gen.user = request.user
                gen.save(update_fields=["user", "updated_at"])
            if gen is not None:
                sync_dossier_ownership(gen, request.user)
            claimed_lifepaths += 1
        if claimed_lifepaths:
            note_parts.append(f"{claimed_lifepaths} unclaimed Life Path character{'s' if claimed_lifepaths != 1 else ''}")
        request.session.pop(SESSION_LIFEPATH_IDS, None)
        request.session.modified = True

    census_pk = request.session.get(SESSION_CENSUS_ID)
    if isinstance(census_pk, int):
        try:
            census = EclipsePhaseCensus.objects.get(pk=census_pk)
        except EclipsePhaseCensus.DoesNotExist:
            census = None
        if census is not None and census.user_id is None:
            census.user = request.user
            census.save(update_fields=["user", "updated_at"])
            note_parts.append("1 unclaimed Eclipse Phase Census")

    if not note_parts:
        return None
    note = "Claimed " + " and ".join(note_parts) + " — you can now edit and manage them."
    try:
        messages.success(request, note)
    except Exception:
        pass
    return note


class ClaimUnclaimedMiddleware:
    """Claim session-bound unclaimed records on the first authenticated request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            try:
                claim_unclaimed_records(request)
            except Exception:  # noqa: BLE001 - claiming must never break a request
                pass
        response = self.get_response(request)
        return response
