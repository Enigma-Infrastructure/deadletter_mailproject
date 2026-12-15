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
from spacemarches.services import roles
from spacemarches.services.character_sync_service import (
    APTITUDE_FULL_KEYS,
    save_generated_character,
)
from spacemarches.services.clearance_service import (
    character_overlays_payload,
    merge_overlay_payload,
)
from spacemarches.services.protection_service import protection_state
from spacemarches.services.sheet_entry_service import live_document_of, store_document

# The document type MeshNet writes in its own exports. Django stores that document
# verbatim, so the embedded sheet round-trips the app's own format rather than one
# invented here.
SHEET_DOCUMENT_TYPE = "point-buy-exported"


# --- The document contract the embedded component reads ---------------------------------
#
# MeshNet's ``PointBuy`` schema is the contract the embedded component reads, and it is not
# quite the shape this server stores. Records were written by whatever MeshNet build produced
# them, so both spellings exist in the database and both have to keep working. The boundary
# translates rather than either side bending: serving always speaks the current schema, storing
# always speaks this server's own, and an older record round-trips untouched.
#
# The two drifts seen so far (2026-12-03), read off ``mesh-net`` ``rework``
# (``packages/point-buy/src/point-buy-model.ts``):
#
# * the sub-strain collection is ``subStrains``, and pre-``rework`` exports wrote
#   ``substrains``. A document without the camel-case key leaves the builder's
#   ``MappedCollection`` node undefined, so ``PointBuyCharacterBuilderView`` throws while it
#   builds the step list and the mount is never hydrated -- the sheet page silently falls back
#   to its server-rendered copy;
# * aptitudes are keyed by full name (``cognition``), while pre-``rework`` exports used the
#   short keys (``cog``) the rest of this server speaks. The summary reads the full names, so a
#   short-keyed document renders every aptitude and every derived stat as ``NaN``.
#
# Neither of those is about a *wrong* value; both are about a missing key, which is why the fix
# is a translation rather than a migration. The same class of fault has a second half: the
# builder wraps each of ``pointBuy``'s collections in a ``MappedCollection`` **at construction**
# (``mappings/point-buy.ts``), so an absent collection is not an empty one -- it throws and the
# whole mount never hydrates. A record that legitimately holds no sub-strains still has to say so,
# which is what ``_POINT_BUY_COLLECTION_KEYS`` below makes true on every serve.
_APTITUDE_SHORT_TO_FULL: dict[str, str] = dict(APTITUDE_FULL_KEYS)
_APTITUDE_FULL_TO_SHORT: dict[str, str] = {
    full: short for short, full in APTITUDE_FULL_KEYS.items()
}

#: Legacy record key -> the key the current MeshNet schema names it, and back again.
_POINT_BUY_KEYS_TO_MESHNET: dict[str, str] = {"substrains": "subStrains"}
_POINT_BUY_KEYS_FROM_MESHNET: dict[str, str] = {
    meshnet: legacy for legacy, meshnet in _POINT_BUY_KEYS_TO_MESHNET.items()
}

#: Every collection the builder wraps at construction (``mappings/point-buy.ts``). Serving one of
#: these as absent -- rather than present and empty -- throws while the step list is being built,
#: and the page falls back to its server-rendered copy without saying why. Declared once here and
#: pinned by ``test_sheet_document_schema``, against ``meshnet_document_contract.json``.
_POINT_BUY_COLLECTION_KEYS: tuple[str, ...] = (
    "egoTraits",
    "expertTraining",
    "gear",
    "morphs",
    "motivations",
    "reputations",
    "skills",
    "sleights",
    "subStrains",
)


def _remap_aptitude_keys(aptitudes: Any, mapping: dict[str, str]) -> Any:
    """Rekey an aptitudes map, leaving any key the mapping does not name as it is."""
    if not isinstance(aptitudes, dict):
        return aptitudes
    return {
        mapping.get(str(key).strip().lower(), key): value
        for key, value in aptitudes.items()
    }


def _point_buy_to_meshnet(point_buy: Any) -> Any:
    """A stored ``pointBuy`` block in the shape the embedded component reads."""
    if not isinstance(point_buy, dict):
        return point_buy
    out = dict(point_buy)
    for legacy, current in _POINT_BUY_KEYS_TO_MESHNET.items():
        if legacy in out and current not in out:
            out[current] = out.pop(legacy)
    if "aptitudes" in out:
        out["aptitudes"] = _remap_aptitude_keys(out["aptitudes"], _APTITUDE_SHORT_TO_FULL)
    # Present-and-empty, never absent: see _POINT_BUY_COLLECTION_KEYS. `setdefault` leaves a
    # collection the record actually has exactly as it found it.
    for key in _POINT_BUY_COLLECTION_KEYS:
        out.setdefault(key, {})
    return out


def _point_buy_from_meshnet(point_buy: Any) -> Any:
    """A ``pointBuy`` block from the component, in the shape this server stores."""
    if not isinstance(point_buy, dict):
        return point_buy
    out = dict(point_buy)
    for current, legacy in _POINT_BUY_KEYS_FROM_MESHNET.items():
        if current in out:
            out[legacy] = out.pop(current)
    if "aptitudes" in out:
        out["aptitudes"] = _remap_aptitude_keys(out["aptitudes"], _APTITUDE_FULL_TO_SHORT)
    return out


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

    Unclaimed records are refused to everyone but the table: nobody owns the record,
    so there is no owner's consent to ask, and the dossier holding it is already open
    to exactly those accounts by :func:`spacemarches.views._get_accessible_dossier`.
    A sheet that refused them would be a door the hub could not honestly offer.
    Draft or non-public sheets are owner-only, with one exception: an ``st_only``
    sheet reaches a Storyteller whether or not it has been published.

    Publication is what makes a sheet public. An ST-only sheet was never asking to be,
    so waiting for a flag that says "everyone may see this" before letting the one
    account the owner named read it would mean the record a Storyteller needs in order
    to make something happen is the record they cannot open. Choosing ``st_only`` is
    the owner's consent to Storyteller eyes; the publication flag is a different
    question, asked of a different audience. It stays a real gate for everyone else.

    The exception is deliberately narrow: it is the protection field being consulted,
    not the viewer's standing. A Storyteller gains no reach over a private sheet, and
    none over a sealed one.
    """
    is_owner = bool(
        viewer is not None
        and getattr(viewer, "is_authenticated", False)
        and character.user_id is not None
        and character.user_id == viewer.pk
    )
    is_st_viewer = bool(
        viewer is not None
        and getattr(viewer, "is_authenticated", False)
        and getattr(viewer, "is_st", False)
    )
    st_granted = is_st_viewer and character.protection == GeneratedCharacter.PROTECTION_ST_ONLY
    # The claim gate and the dossier door are one rule: ``roles.runs_the_play_layer`` is the
    # whole of what the dossier door asks, and it is asked here for an unclaimed record only.
    unclaimed = character.user_id is None
    table_read = bool(unclaimed and roles.runs_the_play_layer(viewer))
    if unclaimed and not table_read:
        raise SheetNotVisible("Unclaimed records stay private.")
    may_read = is_owner or st_granted or table_read
    if not character.public_view and not may_read:
        raise SheetNotVisible("Sheet is private.")
    if character.status != GeneratedCharacter.STATUS_COMPLETED and not may_read:
        raise SheetNotVisible("Sheet is not published.")
    protection = protection_state(character, request, viewer=viewer)
    if protection["locked"] and not may_read:
        raise SheetNotVisible(protection["reason"] or "Sheet is sealed.")
    return {"is_owner": is_owner, "protection": protection, "st_granted": st_granted}


def sheet_embed_allowed(character: GeneratedCharacter, request, viewer) -> bool:
    """Whether ``viewer`` may open this sheet's embed page: the one link gate.

    The hub asks this rather than deciding for itself which sheets look openable, so the
    doors it renders are exactly the doors :func:`sheet_embed_payload` answers with a page
    instead of a 404. A sheet that fails the check is a sealed stub on the hub -- empty
    url, no name -- because a link that leads nowhere is worse than no link.
    """
    try:
        sheet_visibility(character, request, viewer)
    except SheetNotVisible:
        return False
    return True


def sheet_document(character: GeneratedCharacter) -> dict[str, Any]:
    """The sheet's editable document, in the shape the embedded component reads.

    Serves the stored document (the app's own export format) with the pack
    translation applied and both pack spellings present, so a record written by an
    older MeshNet build still imports against the current model. Empty for a
    character that has no sheet document yet.

    The stored document comes from the live record -- the rows once the sheet has one, `raw_data`
    until then -- so a converted sheet serves its rows.
    """
    return component_document(live_document_of(character), character)


def component_document(
    raw: dict[str, Any], character: GeneratedCharacter
) -> dict[str, Any]:
    """The stored document in the shape the embedded component reads.

    Split out from :func:`sheet_document` because the payload needs both spellings of one record,
    and reading the record twice to get them would let a write land in between.
    """
    if not raw:
        return {}
    document = dict(raw)
    if "pointBuy" not in document and not (set(document) & SHEET_ENVELOPE_KEYS):
        # A record written before the envelope existed: the document *was* the point-buy
        # payload, with no block around it. Wrap it here rather than hand the embedded
        # component a shape it reads as "nothing to hydrate", because a sheet that
        # silently renders nothing is indistinguishable from a sheet that never changed.
        # The write path stays conservative: the old top-level keys are left in place on
        # the next save rather than guessed away, so nothing is dropped on a shape change.
        document = {"pointBuy": document}
    entries = _pack_entries(document.get("packs")) or _pack_entries(
        document.get("dependencyPacks")
    )
    document["packs"] = _pack_map(document.get("packs")) or _pack_map(entries)
    document["dependencyPacks"] = entries
    document.setdefault("type", SHEET_DOCUMENT_TYPE)
    document.setdefault("createdAt", character.created_at.isoformat())
    if isinstance(document.get("pointBuy"), dict):
        document["pointBuy"] = _point_buy_to_meshnet(document["pointBuy"])
    return document


def stored_raw(character: GeneratedCharacter) -> dict[str, Any]:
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
    # The merge base is the live record, not the stored copy: once a sheet lives as rows, merging
    # over a frozen `raw_data` would resurrect every block the rows had dropped.
    existing = live_document_of(character)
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
    if isinstance(stored.get("pointBuy"), dict):
        # The component is authoritative inside its own block, so a save that sent the current
        # schema is translated back rather than stored twice; the shape this server speaks is
        # the one every reader downstream (summary, stats, the sync service) already assumes.
        stored["pointBuy"] = _point_buy_from_meshnet(stored["pointBuy"])
    stored.update(stamp_sheet_revision(existing, character))
    return stored

# The envelope's own bookkeeping: it describes the act of saving rather than the
# character, so a change pass skips these and hears only what happened to the sheet.
SAVE_BOOKKEEPING_KEYS = frozenset({"revision", "revisedAt", "createdAt"})

#: Every key that marks a stored document as *carrying* blocks rather than *being* one.
#: A document with none of these and no ``pointBuy`` is a pre-envelope payload.
SHEET_ENVELOPE_KEYS = frozenset(
    {
        "type",
        "packs",
        "dependencyPacks",
        "createdAt",
        "revision",
        "revisedAt",
        "state",
        "lifePath",
        "source",
        "importedAt",
    }
)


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


def stamp_sheet_revision(
    existing: dict[str, Any], character: GeneratedCharacter
) -> dict[str, Any]:
    """The markers a new state of the record carries.

    Every change to the stored document advances the revision, not only the builder's
    saves: a condition set outside a scenario, or a wrap committing what a scenario
    left behind, moves the record too, and a timeline reading the history has to see
    every state rather than find one appearing from nowhere.

    ``createdAt`` is never moved. The embedded component ships its own on every payload,
    and a record whose creation time could be restamped by a save would rewrite the one
    field a history is sorted by.
    """
    stamped: dict[str, Any] = {}
    if existing.get("createdAt"):
        stamped["createdAt"] = existing["createdAt"]
    else:
        stamped["createdAt"] = character.created_at.isoformat()
    try:
        previous_revision = int(existing.get("revision") or 0)
    except (TypeError, ValueError):
        previous_revision = 0
    stamped["revision"] = previous_revision + 1
    stamped["revisedAt"] = timezone.now().isoformat()
    return stamped


def record_sheet_revision(
    character: GeneratedCharacter,
    before: dict[str, Any],
    after: dict[str, Any],
    *,
    actor=None,
) -> list[dict[str, Any]]:
    """Keep the state a change produced, with its account of how it was reached.

    Written inside the caller's transaction, alongside the change itself, so a state
    and its report cannot disagree and a change that rolls back leaves no revision
    claiming it happened. ``before``/``after`` are whole documents; the report is the
    difference between them, and the before side of it is what makes the previous
    state recoverable without a second row.
    """
    changes = diff_sheet_documents(before, after)
    SheetRevision.objects.create(
        character=character,
        revision=after.get("revision") or 0,
        document=after,
        changes=changes,
        saved_by=actor if getattr(actor, "is_authenticated", False) else None,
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

    What is stored is **rows** (D72), and ``raw_data`` keeps the copy it froze when the sheet was
    first written -- the insurance §55 asks for. The restored blocks therefore go into the rows
    rather than into a second ``raw_data`` write, which is where the same guarantee now lives: the
    document a reader rebuilds carries the life path the normalizer refused to store.

    Returns ``(saved, changes)``: the record as saved, and the mechanical report of
    what this save changed -- the raw material a timeline classifies into events. The
    save is also kept as a :class:`~spacemarches.models.SheetRevision`, because a
    timeline needs states it can point at rather than a live record the next save
    overwrites.
    """
    visibility = sheet_visibility(character, request, viewer)
    if not visibility["is_owner"]:
        raise SheetNotEditable("Only the sheet's owner can save it.")
    # The diff is taken between the document the sheet held and the document it now holds, both read
    # from the live record (the user's answer: the revision keeps its shape under the cutover).
    before = live_document_of(character)
    blocks = {key: value for key, value in before.items() if key not in document}
    with transaction.atomic():
        saved, _created = save_generated_character(
            viewer,
            raw_data=stored_document(character, document),
            source_system=character.source_system,
            character_pk=character.pk,
            store_document=False,
        )
        stored = saved.raw_data if isinstance(saved.raw_data, dict) else {}
        restored = {key: value for key, value in blocks.items() if key not in stored}
        if restored:
            stored = {**stored, **restored}
        store_document(saved, stored)
        changes = record_sheet_revision(saved, before, stored, actor=viewer)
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
        # One record, both spellings (see live_document_of): the document the component hydrates
        # from and the raw state it is told to keep in step with it. Read once, so a write cannot
        # land between the two and leave the component hydrating from one while saving the other.
        stored = live_document_of(character)
        sheet["raw_data"] = stored
        document = component_document(stored, character)

    # The durable state is the character's condition in the world, which a reader of the
    # dossier is owed; the notes and reasons behind it are the table's business.
    #
    # Imported here rather than at module load: the condition service reads this module's
    # document helpers, so the dependency is called once both modules are built.
    from spacemarches.services.condition_service import character_state

    state = character_state(character)
    condition_payload: dict[str, Any] = {
        "condition": state["condition"],
        "name": state["name"],
        "description": state["description"],
        "mechanical_note": state["mechanical_note"],
        "is_terminal": state["is_terminal"],
        "is_known": state["is_known"],
        "since": state["since"],
    }
    if is_owner or getattr(viewer, "is_st", False):
        condition_payload["note"] = state["note"]
        condition_payload["reason"] = state["reason"]
        condition_payload["instance"] = state["instance"]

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
        "condition": condition_payload,
        # The embedded component hydrates from this. Empty for a viewer who may not
        # edit, which is also how it knows to render read-only.
        "document": document,
    }
