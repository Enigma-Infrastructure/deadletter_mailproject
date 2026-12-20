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

from spacemarches.models import (
    Ep2Entry,
    GeneratedCharacter,
    SheetEntry,
    SheetEntryRevision,
    SheetRevision,
)
from spacemarches.services import roles
from spacemarches.services.character_sync_service import (
    APTITUDE_FULL_KEYS,
    APTITUDE_TEMPLATES,
    save_generated_character,
)
from spacemarches.services.clearance_service import (
    character_overlays_payload,
    merge_overlay_payload,
)
from spacemarches.services.content_kind_service import line_fields
from spacemarches.services.point_buy_config_service import config_for
from spacemarches.services.protection_service import protection_state
from spacemarches.services.sheet_entry_service import (
    HALF_POINT_BUY,
    HALF_SHEET,
    conversion_of,
    document_to_rows,
    live_document_of,
    ensure_sheet,
    newest_revisions,
    resolve_entries,
    resolve_entry,
    row_of,
    rows_to_document,
    sheet_of,
    store_document,
)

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
    # D108: the component's `PointBuy` model requires a config -- the point-buy economics -- and a
    # document without one does not mount at all: the builder reads the config's node out of the
    # document's tree and throws. The config is the server's to state (a ruleset constant rather
    # than per-character data), so a record that carries none is given one here, and a record
    # that carries one keeps it.
    out["config"] = config_for(out)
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
    from_revision: int | None = None,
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
        # Where a *continued* state came from, when it came from one (D74 slice 2b): `changes` is a
        # diff against the previous state, which is not the same fact as which state was taken.
        from_revision=from_revision,
    )
    return changes


def save_sheet_document(
    character: GeneratedCharacter,
    request,
    viewer,
    document: dict[str, Any],
    *,
    from_revision: int | None = None,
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
        changes = record_sheet_revision(
            saved, before, stored, actor=viewer, from_revision=from_revision
        )
    return saved, changes


# --- A line written by hand (D74) -------------------------------------------------------
#
# The fourth population method, and the only writer that holds *part* of a sheet. A save here would be
# wrong in a way that is easy to miss: `store_document` replaces every row, so sending the whole sheet
# to save one line would restamp the `source` of lines nobody touched and re-resolve links that were
# already resolved. These write one row each, and the untouched lines are untouched because nothing
# reached them -- which is the whole of the merge rule D74 asked for.

#: Where each half of a sheet lives in a document. `pointBuy` is a top-level block; a life path's own
#: sheet is nested inside it, so a placement is a path rather than a key.
HAND_HOLDER_BY_HALF = {
    HALF_POINT_BUY: ("pointBuy",),
    HALF_SHEET: ("lifePath", "sheet"),
}

#: The kinds a document holds as an array when the sheet has none of that kind yet. Everything else
#: lives in a mapping, keyed by the line's name or reference. Read off the documents the converter
#: accepts: gear and languages are arrays, and aptitudes, skills, morphs, traits, sleights,
#: motivations, reputations and packs are mappings.
HAND_LIST_KINDS = (SheetEntry.KIND_GEAR, SheetEntry.KIND_LANGUAGE)

#: What a hand-written line may be changed in. `source` is not here: how a line arrived is not
#: something a person edits. `entry` is not here either -- it follows `reference`, which is.
HAND_LINE_FIELDS = ("kind", "reference", "payload", "points", "provenance")


def _placement_of(sheet, kind, field, *, of_any_kind: bool = False):
    """One field of the placement the sheet's own lines already use, if any.

    Read off the rows rather than decided here, because the converter accepts either container and
    either half: which one is right is a fact about *this* sheet, not about the kind -- and not about
    the method that handed the document over either, which is what `of_any_kind` is for. A sheet that
    already holds lines of any kind has answered the question.
    """
    rows = sheet.entries.all() if of_any_kind else sheet.entries.filter(kind=kind)
    provenance = rows.values_list("provenance", flat=True).first()
    value = ((provenance or {}) if isinstance(provenance, dict) else {}).get(field)
    return value or ""


def hand_half(sheet, kind: str) -> str:
    """The half of the document a new line of this kind belongs in.

    Off the sheet's own lines: first one of the same kind, then any line at all, and only a sheet
    with no lines whatsoever falls through to the top-level block. The last step used to consult a
    `HAND_HALF_BY_SOURCE` table that was never defined anywhere, and the fallback had never been
    evaluated, because every sheet the suite had ever built already held a line of the kind it was
    asked for -- so a person adding the first line of a kind to a sheet got a NameError (D77).
    """
    return (
        _placement_of(sheet, kind, "half")
        or _placement_of(sheet, kind, "half", of_any_kind=True)
        or HALF_POINT_BUY
    )


def hand_container(sheet, kind: str) -> str:
    """Whether a new line of this kind goes into a list or a mapping."""
    return _placement_of(sheet, kind, "container") or (
        "list" if kind in HAND_LIST_KINDS else "dict"
    )


def _hand_row(kind, reference, payload, points, half, container):
    """The row a hand-written line becomes -- **made by the converter**, not assembled here.

    The invariant a hand line has to keep is the one D73's check watches: it has to be a row the
    converter reads back unchanged. Assembling one field by field is how the first attempt put a
    dict-container line into a collection this sheet kept as a list, which took the sheet's own gear
    lines out of the rebuilt document and made the check report a fault. So a one-line document holding
    the line is read into rows, and the row is whatever comes back, provenance and all.
    """
    given = dict(payload or {})
    # A line read out of an array carries its name as `text`; one read out of a mapping carries it as
    # `name`. Both have to be able to come back the way they went in, which is why the key is looked
    # for in either.
    key = (reference or given.get("name") or given.get("text") or "").strip()
    if not key:
        raise ValueError("a line needs a name or a reference")
    body = {name: value for name, value in given.items() if value is not None and name != "text"}
    if points is not None:
        body["points"] = points
    if reference:
        # What a line that names a design is: the document states the design, and the reference is the
        # design's uid the way this sheet states it. An empty mapping here reads back as a line nothing
        # can read, which is a different thing and not what a link is.
        #
        # It rides *with* whatever else the line says. Writing it only for an otherwise-empty body lost
        # the design from every line that also carried a number: `add_hand_line(kind, reference, points)`
        # -- which is what the page's lookup-and-points form posts -- produced a row with the points and
        # no reference at all. Found 2026-12-14 by the sheet page's own add button, not by slice one's
        # tests, which pinned a reference alone and points alone and never the two together.
        body = {**body, "design": {"uid": reference}}
    says_more_than_a_name = any(name != "name" for name in body)
    # A mapping is what a line that says more than a name looks like; a bare string is what a custom
    # line in an array looks like, and what the converter reads back as text.
    value = body if (says_more_than_a_name or container == "dict") else (given.get("name") or key)

    document: dict = {}
    block = document
    for step in HAND_HOLDER_BY_HALF.get(half, HAND_HOLDER_BY_HALF[HALF_POINT_BUY]):
        block = block.setdefault(step, {})
    block[line_fields()[kind]] = {key: value} if container == "dict" else [value]

    rows = document_to_rows(document, source=SheetEntry.SOURCE_HAND_SUBMITTED).rows
    if not rows:
        raise ValueError("a line nothing can read is not a line")
    return rows[0]


def _hand_write(character, request, viewer, mutate, door=None):
    """One hand-written change: the owner's rule, one row, and the state it produced.

    Owner only, and the rule is the save's own rather than a second copy of it: a viewer who may not
    see the sheet raises :class:`SheetNotVisible` (404) and one who may read it but not change it raises
    :class:`SheetNotEditable` (403), exactly as a save does.

    The revision marker is advanced and written in both of its spellings from one read
    (:func:`stamp_sheet_revision`), and the state is recorded with its diff, so a hand write is a state
    a timeline can point at like any other change to the record.

    D94: the door is a parameter, so the erratum writer can ask a **wider** question (see
    :func:`may_erratum`) without this function growing a second rule to keep in step.
    """
    visibility = sheet_visibility(character, request, viewer)
    if door is None:
        if not visibility["is_owner"]:
            raise SheetNotEditable("Only the sheet's owner can change it.")
    elif not door(character, request, viewer):
        raise SheetNotEditable("Only someone who may edit this sheet can correct it.")
    # A line is the one write that does not arrive with a document, so a sheet that is not there
    # yet is an empty sheet and not a mistake: the first hand-written line starts it. The ownership
    # rule is ensure_sheet's, and a character with no dossier is still refused -- a sheet needs an
    # owner, or the row is one nobody can reach.
    sheet = ensure_sheet(character)
    before = live_document_of(character)
    with transaction.atomic():
        written = mutate(sheet)
        stamped = stamp_sheet_revision(before, character)
        sheet.remainder = {**(sheet.remainder or {}), **stamped}
        sheet.revision = stamped["revision"]
        sheet.save(update_fields=["remainder", "revision", "updated_at"])
        changes = record_sheet_revision(
            character, before, rows_to_document(conversion_of(sheet)), actor=viewer
        )
        # See sheet_of(): a relation cache can hold a sheet that no longer matches the row.
        character._state.fields_cache.pop("sheet", None)
    return written, changes


def _store_hand_row(sheet, row: dict, line=None):
    """Put a converter-made row on a sheet, creating a line or updating one."""
    line = line or SheetEntry(sheet=sheet)
    line.kind = row["kind"]
    line.reference = row["reference"]
    line.entry = resolve_entry(row["reference"])
    line.payload = row["payload"]
    line.points = row["points"]
    line.source = SheetEntry.SOURCE_HAND_SUBMITTED
    line.provenance = row["provenance"]
    line.save()
    return line


def add_hand_line(character, request, viewer, *, kind, reference="", payload=None, points=None):
    """Add one line to a sheet by hand. Owner only.

    A `reference` that resolves is linked to its compendium entry, and one that resolves to nothing
    still gets a line with its reference intact (Q9). A line with no reference at all is a custom line:
    its name lives in `payload`, and **no** `Ep2Entry` is created, because inventing compendium entries
    from a sheet is the promotion verb's business rather than the feeder's (D74).
    """
    if kind not in dict(SheetEntry.KIND_CHOICES):
        raise ValueError(f"{kind!r} is not a kind of line a sheet holds")

    def mutate(sheet):
        row = _hand_row(
            kind, reference, payload, points, hand_half(sheet, kind), hand_container(sheet, kind)
        )
        return _store_hand_row(sheet, row)

    return _hand_write(character, request, viewer, mutate)


def may_edit_sheet(character, request, viewer) -> bool:
    """Whether this viewer may change this sheet: the sheet's own rule, in one place.

    The rule today is the owner's, and every writer asks it through here rather than keeping a copy
    of it (D94): a door written twice is a door that drifts.
    """
    return bool(sheet_visibility(character, request, viewer)["is_owner"])


def may_erratum(character, request, viewer) -> bool:
    """Whether this viewer may write an erratum against this sheet (D94).

    Ari: *"Anyone who may edit the sheet."* The sheet's own edit rule is the owner's, and an erratum
    is that rule **plus the play layer** -- staff and Storytellers -- because an erratum corrects
    published content and the play layer is what edits published content in this app (the
    official-pack door, D90). That widening is deliberate and it is one line to remove; the erratum
    door is otherwise the sheet's own rule and nothing else.
    """
    if may_edit_sheet(character, request, viewer):
        return True
    return bool(roles.runs_the_play_layer(viewer))


def append_erratum(character, request, viewer, line_id, *, fields, note=""):
    """Append a version of one line: an erratum (D94).

    Ari: *"A new revision of the row."* The line is **not** edited: a new version of it is appended,
    the sheet reads the newest, and the version before it stays readable. The sheet's revision marker
    advances and the change is recorded, so an erratum is a step on the sheet's rail like any other
    change to the record -- which is the shape Ari asked for when he called errata a timeline step.

    The door is :func:`may_erratum`, and the refusals are the writers' own: a sheet the viewer may not
    see is a 404, one they may read and not correct is a 403, and a line that is not on this sheet is
    a 404 too.
    """
    unknown = sorted(set(fields) - set(HAND_LINE_FIELDS))
    if unknown:
        raise ValueError("a line cannot be changed in these ways: " + ", ".join(unknown))
    if "kind" in fields and fields["kind"] not in dict(SheetEntry.KIND_CHOICES):
        raise ValueError(f"{fields['kind']!r} is not a kind of line a sheet holds")
    if "payload" in fields and not isinstance(fields["payload"], dict):
        raise ValueError("a line's payload is a mapping")

    def mutate(sheet):
        line = sheet.entries.get(pk=line_id)
        newest = newest_revisions([line]).get(line.pk)
        current = row_of(line, newest)
        changed: dict[str, Any] = {}
        for field, value in fields.items():
            if field == "points":
                # A line's number lives in the document **inside its payload** -- that is where the
                # converter puts it -- so a correction has to move both, or the sheet would read the
                # old number while the editor showed the new one. This is the same reason the hand
                # writer rebuilds the row through the converter rather than setting `points` alone.
                payload = current.get("payload")
                if isinstance(payload, dict):
                    merged = {**payload, "points": value}
                    if merged != payload:
                        changed["payload"] = merged
                if current.get("points") != value:
                    changed["points"] = value
            elif current.get(field) != value:
                changed[field] = value
        if not changed:
            raise ValueError("That is already what the line says.")
        return SheetEntryRevision.objects.create(
            entry=line,
            version=(newest.version + 1) if newest is not None else 1,
            snapshot=changed,
            note=(note or "").strip(),
            author=viewer if getattr(viewer, "is_authenticated", False) else None,
        )

    return _hand_write(character, request, viewer, mutate, door=may_erratum)


def change_hand_line(character, request, viewer, line_id, *, fields):
    """Change what one line says. Owner only.

    `fields` is what to change rather than the whole line, and its keys are checked against
    `HAND_LINE_FIELDS`: a caller cannot set `source`, and cannot set `entry`, which follows `reference`.
    The row is rebuilt through the converter like a new one, because the document's value is where a
    line's number lives -- setting `points` on the row alone would leave the document saying what it
    said before, and the change would be invisible.
    """
    unknown = sorted(set(fields) - set(HAND_LINE_FIELDS))
    if unknown:
        raise ValueError("a line cannot be changed in these ways: " + ", ".join(unknown))
    if "kind" in fields and fields["kind"] not in dict(SheetEntry.KIND_CHOICES):
        raise ValueError(f"{fields['kind']!r} is not a kind of line a sheet holds")
    if "payload" in fields and not isinstance(fields["payload"], dict):
        raise ValueError("a line's payload is a mapping")

    def mutate(sheet):
        line = sheet.entries.get(pk=line_id)
        kind = fields.get("kind", line.kind)
        row = _hand_row(
            kind,
            fields.get("reference", line.reference),
            fields.get("payload", line.payload),
            fields.get("points", line.points),
            hand_half(sheet, kind),
            hand_container(sheet, kind),
        )
        if "provenance" in fields:
            row["provenance"] = fields["provenance"]
        return _store_hand_row(sheet, row, line=line)

    return _hand_write(character, request, viewer, mutate)


def remove_hand_line(character, request, viewer, line_id):
    """Take one line off a sheet. Owner only.

    A line that is not on this sheet raises ``SheetEntry.DoesNotExist``, and because the change and its
    revision are one transaction, nothing is recorded when it does.
    """
    def mutate(sheet):
        line = sheet.entries.get(pk=line_id)
        line.delete()
        return None

    return _hand_write(character, request, viewer, mutate)


#: The six aptitudes, in the order the document states them. A template assigns this set whole.
APTITUDE_CODES = ("cog", "int", "ref", "sav", "som", "wil")


def _flat(text: str) -> str:
    """A name with everything but its letters and digits taken out, for comparing two spellings.

    The corpus writes a template's key with hyphens (`thrill-seeker`) and the shipped constant writes
    the same one without (`thrillSeeker`); both have to name one template.
    """
    return "".join(ch for ch in str(text or "").casefold() if ch.isalnum())


def aptitude_template(key_or_reference: str) -> dict[str, Any] | None:
    """A template's key, its name and its six numbers -- our table first, the constant second.

    D99. The row is the authority for the numbers: the corpus is where they came from
    (`system["corpus"]`, kept as the strings the CSV held), and Ari answered the same order for names
    in Q19 -- the compendium wins and the designs the server ships are the fallback. The **key**
    stays the shipped constant's spelling, because that is the vocabulary the sync door writes into
    `pointBuy.aptitudeTemplate` and the roster's own select posts: a row that disagrees about a number
    does not get to invent a second key for it.
    """
    needle = str(key_or_reference or "").strip()
    if not needle:
        return None
    tail = needle.rsplit(":", 1)[-1]
    shipped = next(
        (
            template
            for template in APTITUDE_TEMPLATES
            if _flat(template["key"]) in {_flat(tail), _flat(needle)}
            or _flat(template["name"]) in {_flat(tail), _flat(needle)}
        ),
        None,
    )
    # Four lookups rather than one OR: the table is small, every one of these is indexed, and the
    # order is the point -- the id as the page posts it, then the id by its last part, then a name.
    templates = Ep2Entry.objects.filter(category=Ep2Entry.CATEGORY_APTITUDE_TEMPLATE)
    row = (
        templates.filter(entry_id=needle).first()
        or templates.filter(entry_id__iendswith=f":{tail}").first()
        or templates.filter(name__iexact=needle).first()
        or templates.filter(name__iexact=tail).first()
    )
    numbers: dict[str, int] = {}
    if row is not None:
        corpus = (row.system or {}).get("corpus") if isinstance(row.system, dict) else None
        for code in APTITUDE_CODES:
            try:
                numbers[code] = int((corpus or {})[code])
            except (KeyError, TypeError, ValueError):
                numbers = {}
                break
    if not numbers:
        if shipped is None:
            return None
        numbers = {code: int(shipped["aptitudes"][code]) for code in APTITUDE_CODES}
    return {
        "key": shipped["key"] if shipped else tail,
        "name": (row.name if row is not None else "") or (shipped["name"] if shipped else tail),
        "aptitudes": numbers,
    }


def apply_aptitude_template(character, request, viewer, *, reference):
    """Apply a template to a sheet: the six assigned aptitudes, and the trope it leaves behind.

    D99, from Ari's own reading of what a template is: *"in character creation this matters ('IE:
    assigned attributes') afterwards, it's simply a 'Approach trope' on the character sheet (and has
    no more automation/mechanical need)."*

    So it is not a line. `pointBuy.aptitudes` is six named keys with numbers -- Dante's reads
    `{"cog": 25, "int": 15, "ref": 15, "sav": 10, "som": 10, "wil": 15}` -- so one template written
    as one line in that collection would be a seventh, design-shaped key: the wrong spot, and the
    reason a template in the wrong spot cannot provide its attributes. One write instead states all
    six the way the converter reads them back (the ability code as the reference, the number as the
    points), **updating** the six that are already there rather than adding six more, and records the
    trope in `pointBuy.aptitudeTemplate` -- the field the sync door writes, so there is one place that
    fact lives and not two that can drift.
    """
    template = aptitude_template(reference)
    if template is None:
        raise ValueError(f"Unknown aptitude template '{reference}'.")

    def mutate(sheet):
        existing = {
            line.reference: line
            for line in sheet.entries.filter(kind=SheetEntry.KIND_APTITUDE)
            if line.reference
        }
        conversion = document_to_rows(
            {"pointBuy": {"aptitudes": dict(template["aptitudes"])}},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        written = [
            _store_hand_row(sheet, row, line=existing.get(row.get("reference")))
            for row in conversion.rows
        ]
        remainder = dict(sheet.remainder or {})
        point_buy = dict(remainder.get("pointBuy") or {})
        point_buy["aptitudeTemplate"] = template["key"]
        remainder["pointBuy"] = point_buy
        sheet.remainder = remainder
        return written

    return _hand_write(character, request, viewer, mutate)


def sheet_lines(character) -> list[dict[str, Any]]:
    """The sheet's lines as the editor shows them: what the sheet holds, and where each came from.

    The rows, not a rendering of a document -- D72 made the rows the record, so this is the record
    read back for a person. Each line says its kind, what it is called, its points, and the source it
    arrived by, because that last one is a fact D72 put on the row and no page has shown yet.
    """
    sheet = sheet_of(character)
    if sheet is None:
        return []
    rows = list(sheet.entries.select_related("entry").all())
    # A hand line writes the reference and does not attach the entry, so those are resolved here -- in
    # one query for the sheet, not one per line (`AGENTS.md` §5 rule 29).
    resolution = resolve_entries(
        entry.reference for entry in rows if entry.reference and not entry.entry_id
    )
    # D94: a line's newest revision is what the sheet reads, so the editor shows the erratum's value
    # and says that the line has been revised.
    revisions = newest_revisions(rows)
    lines: list[dict[str, Any]] = []
    for entry in rows:
        revision = revisions.get(entry.pk)
        effective = row_of(entry, revision)
        payload = effective.get("payload") if isinstance(effective.get("payload"), dict) else {}
        entry_name = entry.entry.name if entry.entry_id and entry.entry else ""
        if not entry_name and effective.get("reference"):
            # A hand line names a design by reference and does not attach the entry itself: the link is
            # resolved on read, so this label resolves it too and shows the name the sheet shows.
            resolved = resolution[effective["reference"]]
            entry_name = resolved.name if resolved is not None else ""
        label = (
            entry_name
            or payload.get("name")
            or payload.get("text")
            or effective.get("reference")
            or "(unnamed)"
        )
        lines.append(
            {
                "id": entry.pk,
                "kind": effective.get("kind"),
                "label": label,
                "reference": effective.get("reference"),
                "points": effective.get("points"),
                "source": entry.source,
                "linked": bool(entry.entry_id),
                # What the erratum changed, and why -- the version before it stays readable.
                "version": revision.version if revision is not None else None,
                "revised": revision is not None,
                "erratum_note": (revision.note if revision is not None else ""),
                "erratum_changes": sorted((revision.snapshot or {}).keys()) if revision is not None else [],
            }
        )
    return lines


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
