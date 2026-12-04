"""Server-side clearance gate for SCP-style dossier buckets.

Django is the gatekeeper here, and that is the whole point: a ``DossierSection``,
``DossierTimelineEvent`` or ``CharacterSecretOverlay`` is reduced to a redacted
stub *before* anything is serialized, so a sealed BIO block, a Firewall-only
timeline entry, or a hidden Async overlay is never shipped to the browser to be
"hidden" with CSS. DevTools shows the viewer exactly what the server cleared.

Clearance paths (first match wins):
  1. ``owner``   - the dossier's owner always sees their own bucket.
  2. ``st``      - Storyteller (``is_st``) accounts clear ``st_only`` blocks (logged).
  3. ``rep``     - viewer reputation in the required network is high enough.
  4. ``cipher``  - the bypass cipher for that block was submitted this session.
  5. ``public``  - the block is not gated at all.

Reputation is computed live from the append-only ``ReputationGrant`` ledger plus
the viewer's own claimed character sheets; no running total is ever stored.
"""
from __future__ import annotations

from typing import Any

from spacemarches.models import (
    CharacterSecretOverlay,
    DossierSection,
    DossierTimelineEvent,
    GeneratedCharacter,
    ProtectionAccessLog,
    ReputationGrant,
)
from spacemarches.services.protection_service import (
    clear_secret as _clear_secret,
    is_unlocked,
    log_protection_access,
    mark_unlocked,
    set_secret as _set_secret,
    verify_secret,
)

GATE_NONE = "none"
GATE_REP = "rep"
GATE_SECRET = "secret"
GATE_REP_OR_SECRET = "rep_or_secret"
GATE_ST_ONLY = "st_only"

# Overlay payload keys that accumulate as lists when cleared (sleights, traits, ...).
LIST_MERGE_KEYS = ("traits", "sleights", "negative_traits", "positive_traits", "gear", "notes")


def _target_kind(obj) -> str:
    return getattr(obj, "PROTECTION_TARGET_KIND", None) or "dossier"


def owner_user(obj):
    """Resolve the account that owns a gated block, or None for unclaimed content."""
    if obj is None:
        return None
    if isinstance(obj, CharacterSecretOverlay):
        if obj.character_id and obj.character is not None:
            return obj.character.user
        if obj.dossier_id and obj.dossier is not None:
            return obj.dossier.user
        return None
    dossier = getattr(obj, "dossier", None)
    if dossier is not None:
        return dossier.user
    return getattr(obj, "user", None)


def reputation_score(viewer, network: str) -> int:
    """Clearance reputation for ``network``: summed grants + the viewer's best sheet score.

    Grants are an append-only ledger (negative points are corrections). The EP2e
    reputation printed on a claimed character sheet contributes its *highest*
    score rather than a sum, so owning three Firewall-20 sheets is not Firewall-60.
    """
    if not network or viewer is None or not getattr(viewer, "is_authenticated", False):
        return 0

    needle = network.strip().casefold()
    total = 0
    for grant in ReputationGrant.objects.filter(user=viewer):
        if grant.network.strip().casefold() == needle:
            total += int(grant.points or 0)

    best_sheet = 0
    for character in GeneratedCharacter.objects.filter(user=viewer):
        summary = character.summary if isinstance(character.summary, dict) else {}
        reputations = summary.get("reputations") or {}
        if not isinstance(reputations, dict):
            continue
        for key, value in reputations.items():
            if str(key).strip().casefold() != needle:
                continue
            try:
                best_sheet = max(best_sheet, int(value))
            except (TypeError, ValueError):
                continue

    return total + best_sheet


def clearance_state(obj, request, viewer=None) -> dict[str, Any]:
    """Resolve how (or whether) ``viewer`` may see ``obj``'s content.

    Returns ``{clearance_kind, allowed, locked, via, reason, redaction_label,
    required_rep_network, required_rep_value, viewer_reputation, is_owner,
    secret_puzzle_prompt, cipher_hint}``. Callers must treat ``allowed=False``
    as "send only the stub", never "hide it in the template".
    """
    state: dict[str, Any] = {
        "clearance_kind": GATE_NONE,
        "allowed": False,
        "locked": True,
        "via": "",
        "reason": "missing",
        "redaction_label": getattr(obj, "redaction_label", "") or "REDACTED",
        "required_rep_network": "",
        "required_rep_value": 0,
        "viewer_reputation": 0,
        "is_owner": False,
        "secret_puzzle_prompt": "",
        "cipher_hint": getattr(obj, "cipher_hint", "") or "",
    }
    if obj is None:
        return state

    kind = getattr(obj, "clearance_kind", GATE_NONE) or GATE_NONE
    is_authenticated = bool(viewer is not None and getattr(viewer, "is_authenticated", False))
    owner = owner_user(obj)
    is_owner = bool(is_authenticated and owner is not None and getattr(owner, "pk", None) == viewer.pk)

    state.update(
        {
            "clearance_kind": kind,
            "required_rep_network": getattr(obj, "required_rep_network", "") or "",
            "required_rep_value": int(getattr(obj, "required_rep_value", 0) or 0),
            "is_owner": is_owner,
            "secret_puzzle_prompt": getattr(obj, "secret_puzzle_prompt", "") or "",
        }
    )

    if kind in ("", GATE_NONE):
        state.update({"allowed": True, "locked": False, "via": "public", "reason": ""})
        return state

    if is_owner:
        state.update({"allowed": True, "locked": False, "via": "owner", "reason": ""})
        return state

    network = state["required_rep_network"]
    needed = state["required_rep_value"]
    if network:
        state["viewer_reputation"] = reputation_score(viewer, network)

    is_st = bool(is_authenticated and getattr(viewer, "is_st", False))

    if kind == GATE_ST_ONLY:
        if is_st:
            state.update({"allowed": True, "locked": False, "via": "st", "reason": ""})
        else:
            state["reason"] = "Storyteller accounts only."
        return state

    if kind == GATE_REP:
        if network and state["viewer_reputation"] >= needed:
            state.update({"allowed": True, "locked": False, "via": "rep", "reason": ""})
        else:
            state["reason"] = f"Requires {network} {needed} (you hold {state['viewer_reputation']})."
        return state

    if kind == GATE_SECRET:
        if is_unlocked(request, _target_kind(obj), obj.pk):
            state.update({"allowed": True, "locked": False, "via": "cipher", "reason": ""})
        else:
            state["reason"] = "Sealed behind a bypass cipher."
        return state

    if kind == GATE_REP_OR_SECRET:
        if network and state["viewer_reputation"] >= needed:
            state.update({"allowed": True, "locked": False, "via": "rep", "reason": ""})
            return state
        if is_unlocked(request, _target_kind(obj), obj.pk):
            state.update({"allowed": True, "locked": False, "via": "cipher", "reason": ""})
            return state
        state["reason"] = (
            f"Earn {network} {needed} (you hold {state['viewer_reputation']}) or find the bypass cipher."
            if network
            else "Find the bypass cipher."
        )
        return state

    # Unknown/legacy clearance values stay sealed rather than leaking content.
    state["reason"] = "Unknown clearance; held sealed."
    return state


def set_clearance(
    obj,
    *,
    kind: str,
    network: str = "",
    value: int | None = None,
    puzzle: str | None = None,
    answer: str = "",
    redaction_label: str | None = None,
) -> None:
    """Configure the clearance gate on ``obj`` (owner-facing helper).

    An empty ``answer`` keeps any existing cipher hash, so the puzzle prompt can be
    edited without rotating the secret; pass a new answer to rotate it.
    """
    fields = ["clearance_kind", "required_rep_network", "required_rep_value", "updated_at"]
    obj.clearance_kind = kind or GATE_NONE
    obj.required_rep_network = (network or "").strip()
    obj.required_rep_value = int(value or 0)
    if redaction_label is not None:
        obj.redaction_label = redaction_label.strip() or "REDACTED"
        fields.append("redaction_label")
    obj.save(update_fields=[f for f in fields if hasattr(obj, f)])
    if puzzle is not None or answer:
        _set_secret(obj, puzzle if puzzle is not None else obj.secret_puzzle_prompt, answer)


def clear_clearance(obj) -> None:
    """Drop the gate and the stored cipher, returning a block to plain content."""
    _clear_secret(obj)
    obj.clearance_kind = GATE_NONE
    obj.required_rep_network = ""
    obj.required_rep_value = 0
    obj.save(update_fields=["clearance_kind", "required_rep_network", "required_rep_value", "updated_at"])


def submit_cipher(obj, request, viewer, answer: str) -> bool:
    """Try a bypass cipher. On success the block unlocks for this session and is logged."""
    if obj is None or not verify_secret(obj, answer):
        return False
    kind = _target_kind(obj)
    mark_unlocked(request, kind, obj.pk)
    log_protection_access(
        target_kind=kind,
        target_pk=obj.pk,
        owner=owner_user(obj),
        viewer=viewer,
        protection_type=GATE_SECRET,
        note="Bypass cipher accepted",
    )
    return True


def log_st_access(obj, viewer) -> None:
    """Record a Storyteller-only read in the Eclipse Phase security log."""
    log_protection_access(
        target_kind=_target_kind(obj),
        target_pk=obj.pk,
        owner=owner_user(obj),
        viewer=viewer,
        protection_type=GATE_ST_ONLY,
        note="Storyteller clearance view",
    )


def _stub(obj, state: dict[str, Any], *, kind: str) -> dict[str, Any]:
    """The only thing a sealed block is allowed to expose."""
    stub: dict[str, Any] = {
        "id": obj.pk,
        "kind": kind,
        "locked": True,
        "redaction_label": state["redaction_label"],
        "clearance": {
            "kind": state["clearance_kind"],
            "required_rep_network": state["required_rep_network"],
            "required_rep_value": state["required_rep_value"],
            "reason": state["reason"],
        },
    }
    if state["secret_puzzle_prompt"]:
        stub["puzzle_prompt"] = state["secret_puzzle_prompt"]
    if state["cipher_hint"]:
        stub["cipher_hint"] = state["cipher_hint"]
    return stub


def serialize_section(section: DossierSection, request, viewer, *, render=None, mark_safe=None) -> dict[str, Any]:
    state = clearance_state(section, request, viewer)
    if not state["allowed"]:
        return _stub(section, state, kind="section")
    if state["via"] == "st" and not state["is_owner"]:
        log_st_access(section, viewer)
    body_html = render(section.body or "") if render else (section.body or "")
    return {
        "id": section.pk,
        "kind": "section",
        "section_kind": section.kind,
        "title": section.title,
        "body_markdown": section.body or "",
        "body_html": body_html,
        "order": section.order,
        "locked": False,
        "redaction_label": state["redaction_label"],
        "clearance": {"kind": state["clearance_kind"], "cleared_via": state["via"]},
    }


def serialize_timeline_event(event: DossierTimelineEvent, request, viewer, *, render=None) -> dict[str, Any]:
    state = clearance_state(event, request, viewer)
    if not state["allowed"]:
        stub = _stub(event, state, kind="timeline")
        stub["occurred_on"] = event.occurred_on.isoformat() if event.occurred_on else None
        stub["fork_of"] = event.parent_id
        stub["event_kind"] = event.kind
        stub["event_kind_label"] = event.get_kind_display()
        # A sealed note still has to say *which* save it is about, and whose: the timestamp, the
        # sheet and the marker are metadata, not content, and a reader who may see the save is
        # entitled to know that somebody wrote about it. Without these the note is not "sealed"
        # on the rail, it is *absent* -- which is how a lock silently became a missing line.
        stub["revision"] = event.revision
        stub["character_id"] = event.character_id
        return stub
    if state["via"] == "st" and not state["is_owner"]:
        log_st_access(event, viewer)
    return {
        "id": event.pk,
        "kind": "timeline",
        "event_kind": event.kind,
        # The token is for code and the label is for people: a rail that printed `mission_log`
        # was showing a reader a database value, which is the same fault as printing a uid.
        "event_kind_label": event.get_kind_display(),
        "title": event.title,
        "body_markdown": event.body or "",
        "body_html": render(event.body or "") if render else (event.body or ""),
        "occurred_on": event.occurred_on.isoformat() if event.occurred_on else None,
        "sort_order": event.sort_order,
        "fork_of": event.parent_id,
        "character_id": event.character_id,
        "revision": event.revision,
        "locked": False,
        "clearance": {"kind": state["clearance_kind"], "cleared_via": state["via"]},
    }


def serialize_overlay(overlay: CharacterSecretOverlay, request, viewer) -> dict[str, Any]:
    """Serialized overlay. A sealed overlay never leaks its ``label`` — that IS the secret."""
    state = clearance_state(overlay, request, viewer)
    if not state["allowed"]:
        return _stub(overlay, state, kind="overlay")
    if state["via"] == "st" and not state["is_owner"]:
        log_st_access(overlay, viewer)
    return {
        "id": overlay.pk,
        "kind": "overlay",
        "label": overlay.label,
        "payload": overlay.payload if isinstance(overlay.payload, dict) else {},
        "note": overlay.note or "",
        "character_id": overlay.character_id,
        "locked": False,
        "clearance": {"kind": state["clearance_kind"], "cleared_via": state["via"]},
    }


def merge_overlay_payload(sheet_payload: dict[str, Any], overlays: list[dict[str, Any]]) -> dict[str, Any]:
    """Shallow-merge cleared overlay payloads onto a base sheet payload.

    Lists accumulate, dicts merge key-by-key, scalars overwrite. Sealed overlays
    must already have been filtered out by the caller.
    """
    merged = dict(sheet_payload or {})
    applied: list[str] = []
    for overlay in overlays or []:
        payload = overlay.get("payload")
        if not isinstance(payload, dict) or not payload:
            continue
        for key, value in payload.items():
            if isinstance(value, list):
                existing = merged.get(key)
                merged[key] = list(existing) + list(value) if isinstance(existing, list) else list(value)
            elif isinstance(value, dict):
                existing = merged.get(key)
                merged[key] = {**existing, **value} if isinstance(existing, dict) else dict(value)
            else:
                merged[key] = value
        if overlay.get("label"):
            applied.append(str(overlay["label"]))
    if applied:
        merged["secret_overlays_applied"] = applied
    return merged


def bucket_payload(dossier, request, viewer=None, *, render=None) -> dict[str, Any]:
    """Assemble the dossier bucket JSON payload for one viewer.

    Everything the viewer has not cleared is stripped to a stub here — this
    function is the single choke point that keeps sealed content off the wire.
    """
    sections = []
    for section in dossier.sections.all():
        state = clearance_state(section, request, viewer)
        if not section.is_published and not state["is_owner"]:
            continue
        sections.append(serialize_section(section, request, viewer, render=render))

    timeline = []
    for event in dossier.timeline_events.all():
        state = clearance_state(event, request, viewer)
        if not event.is_published and not state["is_owner"]:
            continue
        timeline.append(serialize_timeline_event(event, request, viewer, render=render))

    overlays = []
    for overlay in dossier.secret_overlays.select_related("character").all():
        overlays.append(serialize_overlay(overlay, request, viewer))

    return {
        "dossier": {
            "id": dossier.pk,
            "character_name": dossier.character_name,
            "slug": dossier.slug,
        },
        "sections": sections,
        "timeline": timeline,
        "overlays": overlays,
        "viewer": {
            "authenticated": bool(viewer is not None and getattr(viewer, "is_authenticated", False)),
            "is_owner": bool(
                viewer is not None
                and getattr(viewer, "is_authenticated", False)
                and dossier.user_id is not None
                and dossier.user_id == viewer.pk
            ),
        },
    }


def timeline_event_readable(event: DossierTimelineEvent, request, viewer=None) -> bool:
    """Whether a node's *existence* is this viewer's to know at all.

    The rule is short -- an unpublished node is the owner's alone, and everything else the clearance
    gate decides -- but it has two callers now: `character_rail_nodes` for one sheet's rail, and
    `timeline_graph_service` for the fork graph beside it. A node that fails this is not a stub; it
    is absent, and no surface may hint that it is there.

    Note the difference from clearance itself: a node this returns True for may still arrive as a
    stub, with no title and no body. Whether a line is *there* and whether its words are readable are
    two questions, and only the second one is `clearance_state`'s.
    """
    if event.is_published:
        return True
    return bool(clearance_state(event, request, viewer)["is_owner"])


def character_rail_nodes(character, request, viewer=None, *, render=None) -> list[dict[str, Any]]:
    """One character's timeline entries, cleared for one viewer.

    The same two rules `bucket_payload` applies to a whole dossier, applied to a single sheet's
    nodes: an unpublished entry is the owner's alone, and an entry the viewer has not cleared
    arrives as a stub with no title and no body. A note attached to a state is still a node, so it
    comes through here with its `revision` and is attached to that state by the rail.
    """
    nodes: list[dict[str, Any]] = []
    for event in character.timeline_events.select_related("character", "parent"):
        if not timeline_event_readable(event, request, viewer):
            continue
        nodes.append(serialize_timeline_event(event, request, viewer, render=render))
    return nodes


def character_overlays_payload(character, request, viewer=None) -> dict[str, Any]:
    """Cleared/serialized secret overlays for a single character sheet.

    This is what a sheet endpoint should call before handing JSON to MeshNet: the
    returned payload contains sealed stubs only, so a hidden Async strain never
    reaches the browser of a viewer who has not earned or hacked it.
    """
    overlays = [
        serialize_overlay(overlay, request, viewer)
        for overlay in character.secret_overlays.all()
    ]
    return {
        "character": {"id": character.pk, "character_name": character.character_name},
        "overlays": overlays,
    }
