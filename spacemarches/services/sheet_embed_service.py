"""Server-authorized sheet payloads for the embedded MeshNet sheet.

MeshNet is being narrowed from "the whole app" to one component inside a dossier:
a ``<div id="meshnet-sheet">`` that renders a single sheet and nothing else — no
HashRouter navigation, no roster, no save slots. That component is only allowed to
read what this module hands it, and this module is written on the same rule as the
bucket: **Django decides, the client renders.**

What a viewer may receive:

* the sheet's public ``summary`` (never ``raw_data`` unless they own the sheet),
* the secret overlays they actually cleared, merged onto that summary,
* sealed overlays as stubs only — no label, no payload, just the public puzzle
  prompt and the requirement. The label of a hidden sub-sheet is itself a spoiler.

Writes go the other way and through the same door: :func:`save_sheet_document` is
the only way a component may change a sheet, it is owner-only, and it hands the
document to the existing validated save pipeline so ``summary`` and the character
name are always re-derived on the server rather than trusted from the client.
"""
from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from spacemarches.models import GeneratedCharacter, SheetRevision
from spacemarches.services.character_sync_service import save_generated_character
from spacemarches.services.clearance_service import (
    character_overlays_payload,
    merge_overlay_payload,
)
from spacemarches.services.protection_service import protection_state

# The document type MeshNet writes in its own exports. Django stores that document
# verbatim, so the embedded sheet round-trips the app's own format rather than one
# invented here.
SHEET_DOCUMENT_TYPE = "point-buy-exported"


class SheetNotVisible(Exception):
    """The viewer is not entitled to this sheet at all (caller should 404)."""


class SheetNotEditable(Exception):
    """The viewer may read this sheet but not change it (caller should 403)."""


def _pack_entries(packs: Any) -> list[dict[str, Any]]:
    """Design packs as a list, whichever shape the record happens to be in."""
    if isinstance(packs, dict):
        return [pack for pack in packs.values() if isinstance(pack, dict)]
    if isinstance(packs, list):
        return [pack for pack in packs if isinstance(pack, dict)]
    return []


def _pack_map(packs: Any) -> dict[str, dict[str, Any]]:
    """Design packs keyed by id — the shape the rest of the app is written against.

    Records saved before MeshNet changed its export envelope carry ``packs`` as a map;
    the current model calls the same thing ``dependencyPacks`` and holds an array.
    Django keeps storing the map (``extract_point_buy_summary`` and the export path
    read it) and translates at this one boundary.
    """
    if isinstance(packs, dict):
        return {str(key): value for key, value in packs.items() if isinstance(value, dict)}
    keyed: dict[str, dict[str, Any]] = {}
    for pack in _pack_entries(packs):
        pack_id = str(pack.get("id") or "").strip()
        if pack_id:
            keyed[pack_id] = pack
    return keyed


def sheet_visibility(character: GeneratedCharacter, request, viewer) -> dict[str, Any]:
    """Whether ``viewer`` may read this sheet, mirroring the publication rules.

    Unclaimed records never appear on shared surfaces; draft or non-public sheets
    are owner-only; ``st_only`` sheets are for Storytellers and the owner.
    """
    is_owner = bool(
        viewer is not None
        and getattr(viewer, "is_authenticated", False)
        and character.user_id is not None
        and character.user_id == viewer.pk
    )
    if character.user_id is None:
        raise SheetNotVisible("Unclaimed records stay private.")
    if not character.public_view and not is_owner:
        raise SheetNotVisible("Sheet is private.")
    if character.status != GeneratedCharacter.STATUS_COMPLETED and not is_owner:
        raise SheetNotVisible("Sheet is not published.")
    protection = protection_state(character, request, viewer=viewer)
    if protection["locked"] and not is_owner:
        raise SheetNotVisible(protection["reason"] or "Sheet is sealed.")
    return {"is_owner": is_owner, "protection": protection}


def sheet_document(character: GeneratedCharacter) -> dict[str, Any]:
    """The sheet's editable document, in the shape the embedded component reads.

    Serves the stored document (the app's own export format) with the pack
    translation applied and both pack spellings present, so a record written by an
    older MeshNet build still imports against the current model. Empty for a
    character that has no sheet document yet.
    """
    raw = character.raw_data if isinstance(character.raw_data, dict) else {}
    if not raw:
        return {}
    document = dict(raw)
    entries = _pack_entries(document.get("packs")) or _pack_entries(
        document.get("dependencyPacks")
    )
    document["packs"] = _pack_map(document.get("packs")) or _pack_map(entries)
    document["dependencyPacks"] = entries
    document.setdefault("type", SHEET_DOCUMENT_TYPE)
    document.setdefault("createdAt", character.created_at.isoformat())
    return document


def _stored_raw(character: GeneratedCharacter) -> dict[str, Any]:
    raw = character.raw_data
    return dict(raw) if isinstance(raw, dict) else {}


def stored_document(character: GeneratedCharacter, document: dict[str, Any]) -> dict[str, Any]:
    """Translate a document arriving from the component into what Django stores.

    A sheet document is an envelope of blocks, and the builder component only knows
    the ones it renders. Its save therefore merges over what is already stored
    instead of replacing it, so a block the component has never heard of -- the life
    path a character was built from, and the timeline anchors, backups and gear
    stashes that are meant to sit alongside them -- survives a save that never meant
    to touch it. Silence preserves a block; sending it explicitly, including as null,
    is what changes it. Inside its own block the component is authoritative, which is
    what makes deleting a skill or a piece of gear actually stick.

    The array spelling of the packs is dropped rather than stored twice: ``packs``
    already carries the same payload, records stay half the size, and
    :func:`sheet_document` re-adds the array on the way back out. Without this a sheet
    that had been saved once would accumulate a duplicate copy of every dependency
    pack on every save.
    """
    if not isinstance(document, dict):
        raise ValueError("Sheet document must be a JSON object.")
    existing = _stored_raw(character)
    stored = {**existing, **document}
    # Packs accumulate rather than replace: they are the evidence a reader needs to
    # render the sheet's designs, so a save that bundles nothing new must not throw
    # away packs an earlier one brought, and a save that brings one adds to them.
    packs = {
        **_pack_map(existing.get("packs")),
        **(_pack_map(document.get("packs")) or _pack_map(document.get("dependencyPacks"))),
    }
    stored.pop("dependencyPacks", None)
    if packs:
        stored["packs"] = packs
    stored.setdefault("type", SHEET_DOCUMENT_TYPE)

    # The record's own markers are not the component's to move: a save advances the
    # revision, stamps when it happened, and leaves creation where it was. A timeline
    # reading this record has to be able to trust all three, and a component that
    # restamped createdAt on every save would quietly rewrite history.
    if existing.get("createdAt"):
        stored["createdAt"] = existing["createdAt"]
    else:
        stored.setdefault("createdAt", character.created_at.isoformat())
    try:
        previous_revision = int(existing.get("revision") or 0)
    except (TypeError, ValueError):
        previous_revision = 0
    stored["revision"] = previous_revision + 1
    stored["revisedAt"] = timezone.now().isoformat()
    return stored

# The envelope's own bookkeeping: it describes the act of saving rather than the
# character, so a change pass skips these and hears only what happened to the sheet.
SAVE_BOOKKEEPING_KEYS = frozenset({"revision", "revisedAt", "createdAt"})


def diff_sheet_documents(
    before: Any,
    after: Any,
    *,
    path: str = "",
    limit: int = 500,
    changes: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Every field a save changed, as JSON paths with both sides of the change.

    This is the mechanical layer a timeline stands on, and deliberately the whole of
    it. Meaning belongs somewhere else: whether a morph swap reads as *sleeved into
    this body* or as a whim is a decision about narration, not about equality of JSON.
    Here a change is a path, an operation and the two values, nothing inferred.

    Only the server sees both documents -- the record as it was and the record as it
    was saved -- so this is the one place a change can be reported as what actually
    happened rather than as a client's claim about it.

    Dicts recurse, so ``pointBuy.aptitudes.cog`` is reported rather than a wall of
    ``pointBuy changed``; anything else is compared whole, because inside a block its
    component is authoritative and a list that differed is one fact, not fifty. A field
    that was absent is ``added`` and one that went missing is ``removed``, with a null
    meaning "not there" as much as "explicitly null". ``createdAt``, ``revisedAt`` and
    ``revision`` are skipped at the root: they move on every save, and reporting them
    would claim the character changed every time the record was touched.
    """
    if changes is None:
        changes = []
    if changes and changes[-1]["op"] == "truncated":
        return changes
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            if not path and key in SAVE_BOOKKEEPING_KEYS:
                continue
            diff_sheet_documents(
                before.get(key),
                after.get(key),
                path=key if not path else f"{path}.{key}",
                limit=limit,
                changes=changes,
            )
            if changes and changes[-1]["op"] == "truncated":
                return changes
        return changes
    if before != after:
        if len(changes) >= limit:
            # Bound the report rather than hand a caller a document-sized response.
            changes.append({"path": "", "op": "truncated", "before": None, "after": None})
            return changes
        changes.append(
            {
                "path": path,
                "op": "changed"
                if before is not None and after is not None
                else ("added" if before is None else "removed"),
                "before": before,
                "after": after,
            }
        )
    return changes


def save_sheet_document(
    character: GeneratedCharacter,
    request,
    viewer,
    document: dict[str, Any],
) -> tuple[GeneratedCharacter, list[dict[str, Any]]]:
    """Persist a sheet document sent by the embedded component. Owner only.

    Authorization is checked here rather than at the endpoint so the rule lives with
    the rest of the sheet's rules: a viewer who may not even see the sheet raises
    :class:`SheetNotVisible` (404), and a viewer who may read it but not change it
    raises :class:`SheetNotEditable` (403). The document itself is handed to the
    existing save pipeline, which caps its size, validates and normalizes it, and
    re-derives ``summary`` and the character name — nothing the client asserts about
    the character is trusted.

    One block needs putting back afterwards. The shared point-buy normalizer drops an
    envelope-level ``lifePath``, because MeshNet's own schema refuses it and the
    exported file has to be importable there. A stored record is not that file: the
    life path written at finalize is read back by the sync service, and a reader
    raising a character's sheet must not be the thing that costs it its history. So
    blocks the component never sent are restored after normalization, and the export
    path stays free to strip them on the way out.

    Returns ``(saved, changes)``: the record as saved, and the mechanical report of
    what this save changed -- the raw material a timeline classifies into events. The
    save is also kept as a :class:`~spacemarches.models.SheetRevision`, because a
    timeline needs states it can point at rather than a live record the next save
    overwrites.
    """
    visibility = sheet_visibility(character, request, viewer)
    if not visibility["is_owner"]:
        raise SheetNotEditable("Only the sheet's owner can save it.")
    before = _stored_raw(character)
    blocks = {key: value for key, value in before.items() if key not in document}
    with transaction.atomic():
        saved, _created = save_generated_character(
            viewer,
            raw_data=stored_document(character, document),
            source_system=character.source_system,
            character_pk=character.pk,
        )
        current = saved.raw_data if isinstance(saved.raw_data, dict) else {}
        restored = {key: value for key, value in blocks.items() if key not in current}
        if restored:
            saved.raw_data = {**current, **restored}
            saved.save(update_fields=["raw_data"])
        # The record as it was and the record as it now stands, side by side: what
        # this save actually did. Recorded with the save itself, in the same
        # transaction, so a state and its account of how it was reached cannot
        # disagree, and a rolled-back save leaves no revision claiming otherwise.
        changes = diff_sheet_documents(before, saved.raw_data)
        SheetRevision.objects.create(
            character=saved,
            revision=saved.raw_data.get("revision") or 0,
            document=saved.raw_data,
            changes=changes,
            saved_by=viewer if getattr(viewer, "is_authenticated", False) else None,
        )
    return saved, changes


def sheet_embed_payload(character: GeneratedCharacter, request, viewer) -> dict[str, Any]:
    """The complete, viewer-specific payload for the embedded sheet.

    Returns ``{sheet, overlays, locked_overlays, merged, clearance, sources}``.
    Raises :class:`SheetNotVisible` when the viewer has no claim on the sheet at
    all, so callers can 404 rather than leak its existence.
    """
    visibility = sheet_visibility(character, request, viewer)
    is_owner = visibility["is_owner"]

    summary = character.summary if isinstance(character.summary, dict) else {}
    sheet: dict[str, Any] = {
        "id": character.pk,
        "character_name": character.character_name,
        "source_system": character.source_system,
        "source_label": character.get_source_system_display(),
        "status": character.status,
        "summary": summary,
        "dossier_id": character.dossier_id,
        "updated_at": character.updated_at.isoformat(),
    }
    # raw_data is the editable sheet state. It is a MeshNet concern, so only the
    # sheet's owner receives it; viewers get the server-rendered summary plus
    # whatever overlays they cleared.
    document: dict[str, Any] = {}
    if is_owner:
        sheet["raw_data"] = character.raw_data if isinstance(character.raw_data, dict) else {}
        document = sheet_document(character)

    overlays = character_overlays_payload(character, request, viewer)["overlays"]
    cleared = [o for o in overlays if not o.get("locked")]
    sealed = [o for o in overlays if o.get("locked")]

    merged = merge_overlay_payload(summary, cleared)

    return {
        "sheet": sheet,
        "overlays": overlays,
        "cleared_overlays": cleared,
        "locked_overlays": sealed,
        "merged": merged,
        "clearance": {
            "is_owner": is_owner,
            "protection": visibility["protection"]["protection"],
            "locked": visibility["protection"]["locked"],
            "editable": is_owner,
        },
        "sources": {
            "overlays_applied": merged.get("secret_overlays_applied", []),
        },
        # The embedded component hydrates from this. Empty for a viewer who may not
        # edit, which is also how it knows to render read-only.
        "document": document,
    }
