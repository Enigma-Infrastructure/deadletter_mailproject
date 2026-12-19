"""Reading a sheet document into rows, and writing those rows back out.

D72 puts the authority for a sheet on Django, which makes the MeshNet document a *format* rather
than the record. Three callers arrive as documents -- the embedded builder posting an edit, an
imported character file, and the one-time conversion of what is already stored -- and all three need
the same reading, which is why it lives here rather than at each of them.

**The reading is lossless, and the compendium link is additive.** Every line the document holds
becomes a row that keeps the document's own fields for that line -- including a name the document
stated -- and the link to `Ep2Entry` is *added* on top of that rather than replacing anything. This
ordering is deliberate rather than finished: the rule that a row never restates a design's name only
becomes true once the renderer reads rows instead of the document (slice 2), and enforcing it here
would take names off real sheets in the meantime. `docs/mesh-app.md` 54 carries the argument.

What the rows do **not** carry -- the document's `packs`, its `type`, its `lifePath` audit trail --
comes back as ``remainder`` and is handed in again on the way out, so a round trip is *exact* rather
than approximately so. Modelling the remainder is a later slice's work, and it is reported rather
than dropped. The document itself is not deleted by anything here: it still lives in
`GeneratedCharacter.raw_data` while the rows are built up beside it.

The document's shapes are read using `sheet_render_service`'s own helpers instead of being derived
again here. The converter and the renderer must not disagree about what a document is, and the
round-trip pin is what proves they do not.
"""

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from django.db import transaction

from spacemarches.models import (
    Ep2Entry,
    Ep2EntryAlias,
    GeneratedCharacter,
    Sheet,
    SheetEntry,
    SheetEntryRevision,
)
from spacemarches.services.sheet_render_service import (
    FIELD_ALIASES,
    READOUT_FIELDS,
    _halves,
    _number,
    _uid_of,
    raw_document,
)
from spacemarches.services.content_kind_service import kind_by_collection, line_fields

#: `LINE_FIELDS` (kind -> the document field a line of that kind lives in, in whichever half holds it)
#: stood here as a literal of eleven pairs until D110.2, when it became
#: `content_kind_service.line_fields()`: the pair is a row in the one vocabulary now, so a kind cannot
#: be readable on one surface and invisible on another. It was derived *after* the readers (D110.1)
#: because this is the **write path** -- the map a stored line's document field comes from.

#: The kinds the renderer reads from the point-buy half and from nowhere else. Mirrors
#: `sheet_render_service` exactly; a line of one of these kinds sitting in the life-path half is a
#: line no sheet would ever show.
POINT_BUY_ONLY = frozenset(
    {SheetEntry.KIND_SKILL, SheetEntry.KIND_MOTIVATION, SheetEntry.KIND_REP, SheetEntry.KIND_SKILL_PACK}
)

#: Where a row's fields sat in the document. `root` is a bare document -- one that is neither
#: wrapped in `pointBuy` nor carrying a `lifePath` -- which the renderer reads as a point-buy
#: document made of the document itself, so its lines really are at the root.
HALF_ROOT = "root"
HALF_POINT_BUY = "pointBuy"
HALF_SHEET = "sheet"

#: What a row's payload is. `entry` is the document's own entry for the line, kept verbatim.
#: `scalar` is a line the document held as a bare number, with the payload describing it.
#: `text` is a line the document held as a bare string. `raw` is a line nothing can read, kept so
#: that nothing is lost rather than silently skipped.
SHAPE_ENTRY = "entry"
SHAPE_SCALAR = "scalar"
SHAPE_TEXT = "text"
SHAPE_RAW = "raw"

#: The keys of a row dict, which are the model's own field names.
ROW_FIELDS = ("kind", "reference", "payload", "points", "source", "provenance")


@dataclass
class Conversion:
    """A document read into rows, with whatever the rows do not carry kept beside them."""

    rows: list[dict]
    #: The document with every line collection removed, so the lines can go back where they were.
    remainder: dict
    #: What the reading could not account for, in words. Empty is the good case.
    notes: list[str]
    #: Which of the four population methods handed the document over. Stamped on every row, and on
    #: the sheet the rows hang off.
    source: str = ""


def _row(kind: str, *, source: str, reference: str = "", payload: Any = None, points=None, half: str,
         container: str = "dict", key: str = "", shape: str = SHAPE_ENTRY) -> dict:
    """One row, in the shape the model stores it."""
    provenance = {"half": half, "container": container, "shape": shape}
    if key:
        provenance["key"] = key
    return {
        "kind": kind,
        "reference": reference,
        "payload": payload if isinstance(payload, dict) else {},
        "points": points,
        "source": source,
        "provenance": provenance,
    }


def _collection(container) -> tuple[list, str]:
    """A document collection as ``(items, shape)``, where items are ``(key, value)`` pairs.

    A list has no keys, so its index is carried in the item's own key slot as a string -- enough to
    report which line a note is about, and never used as an identity.
    """
    if isinstance(container, dict):
        return list(container.items()), "dict"
    if isinstance(container, (list, tuple)):
        return [(str(index), value) for index, value in enumerate(container)], "list"
    return [], "dict"


def _design_rows(kind: str, container, *, source: str, half: str) -> tuple[list[dict], list[str]]:
    """Rows for a collection of designs, or of bare strings, as the renderer reads one.

    A dict entry is kept verbatim as the row's payload; a bare number and a bare string are lines in
    their own right; anything else is kept whole and *reported*, because a shape nothing can read is
    not the same as a line that was not there.
    """
    items, container_shape = _collection(container)
    rows: list[dict] = []
    notes: list[str] = []
    for key, entry in items:
        if isinstance(entry, bool) or entry is None:
            continue
        if isinstance(entry, dict):
            fallback = key if isinstance(key, str) and ":" in key else ""
            rows.append(
                _row(
                    kind,
                    source=source,
                    reference=_uid_of(entry, fallback=fallback),
                    payload=entry,
                    points=_number(entry.get("points", entry.get("score"))),
                    half=half,
                    container=container_shape,
                    key=key if container_shape == "dict" else "",
                    shape=SHAPE_ENTRY,
                )
            )
        elif isinstance(entry, (int, float)):
            rows.append(
                _row(
                    kind,
                    source=source,
                    payload={"name": str(key)},
                    points=int(entry),
                    half=half,
                    container=container_shape,
                    key=key if container_shape == "dict" else "",
                    shape=SHAPE_SCALAR,
                )
            )
        elif isinstance(entry, str) and entry.strip():
            rows.append(
                _row(
                    kind,
                    source=source,
                    payload={"text": entry},
                    half=half,
                    container=container_shape,
                    key=key if container_shape == "dict" else "",
                    shape=SHAPE_TEXT,
                )
            )
        else:
            rows.append(
                _row(
                    kind,
                    source=source,
                    payload={"raw": entry},
                    half=half,
                    container=container_shape,
                    key=key if container_shape == "dict" else "",
                    shape=SHAPE_RAW,
                )
            )
            notes.append(f"a {kind.replace('_', ' ')} line nothing can read ({entry!r})")
    return rows, notes


def _readouts(
    point_buy: dict, sheet: dict, *, source: str, point_buy_half: str = HALF_POINT_BUY
) -> tuple[list[dict], list[str], list]:
    """The four readout collections, read through the same fallback chain the renderer uses."""
    # The field->kind direction, from the one vocabulary (D110.2). It used to be a literal here, and
    # before that a second literal map beside `READOUT_FIELDS`, so adding a collection to the renderer
    # without adding it here raised `KeyError` on a document that held one -- which is what D100 hit
    # with `substrains`, after `READOUT_FIELDS` had already grown a fifth entry.
    kind_for_field = kind_by_collection()
    rows: list[dict] = []
    notes: list[str] = []
    read: list[tuple[str, str]] = []
    # D110.1: `READOUT_FIELDS` is a tuple of document fields now -- the heading came from the same list
    # and is the renderer's business, not the writer's.
    for field in READOUT_FIELDS:
        half, container = _chain(point_buy, sheet, field, point_buy_half=point_buy_half)
        if half is None:
            continue
        made, said = _design_rows(kind_for_field[field], container, source=source, half=half)
        rows.extend(made)
        notes.extend(said)
        read.append((half, field))
    return rows, notes, read


def _chain(point_buy: dict, sheet: dict, field: str, *, point_buy_half: str = HALF_POINT_BUY) -> tuple[str | None, Any]:
    """Where a field is read from: the point-buy half first, then the life-path sheet.

    Mirrors the renderer, including the part that matters most -- an entry in the *second* half is
    only read when the first half has nothing to say, so a document holding both is read as holding
    the first.

    ``point_buy_half`` is what the first half is *called* for this document: a bare document is read
    by the renderer as a point-buy half made of the document itself, so its collections are at the
    root, and a row that said ``pointBuy`` about one would point at a half that is not there.
    """
    for name in (field, FIELD_ALIASES.get(field, "")):
        if not name:
            continue
        for half, holder in ((point_buy_half, point_buy), (HALF_SHEET, sheet)):
            container = holder.get(name)
            if isinstance(container, (dict, list, tuple)) and container:
                return half, container
    return None, None


def document_to_rows(document, *, source: str) -> Conversion:
    """Read a sheet document into rows. Writes nothing, and needs no database.

    ``source`` is which of the four population methods handed the document over, and it is stamped
    on every row rather than on the sheet (D72 Q1).
    """
    raw = raw_document(document)
    point_buy, sheet = _halves(document)
    bare = not sheet and "pointBuy" not in raw and "lifePath" not in raw
    half_of_point_buy = HALF_ROOT if bare else HALF_POINT_BUY

    rows: list[dict] = []
    notes: list[str] = []
    #: Which (half, field) collections the rows actually took, so the remainder keeps every one they
    #: did not. A collection the rows did not read has to stay in the remainder: the renderer's
    #: fallback chain means a document can hold one that nothing would ever show, and losing it in a
    #: round trip would be losing data rather than tidying it.
    read: list[tuple[str, str]] = []

    # Aptitudes: a bare number per aptitude, read through the fallback chain.
    half, container = _chain(point_buy, sheet, "aptitudes", point_buy_half=half_of_point_buy)
    if half is not None:
        read.append((half, "aptitudes"))
        for key, value in container.items():
            if isinstance(value, dict):
                rows.append(
                    _row(
                        SheetEntry.KIND_APTITUDE,
                        source=source,
                        reference=str(key),
                        payload=value,
                        half=half,
                        key=str(key),
                        shape=SHAPE_ENTRY,
                    )
                )
                continue
            points = _number(value)
            if points is None:
                rows.append(
                    _row(
                        SheetEntry.KIND_APTITUDE,
                        source=source,
                        reference=str(key),
                        payload={"raw": value},
                        half=half,
                        key=str(key),
                        shape=SHAPE_RAW,
                    )
                )
                notes.append(f"an aptitude nothing can read ({key!r} -> {value!r})")
                continue
            rows.append(
                _row(
                    SheetEntry.KIND_APTITUDE,
                    source=source,
                    reference=str(key),
                    payload={"name": str(key)},
                    points=points,
                    half=half,
                    key=str(key),
                    shape=SHAPE_SCALAR,
                )
            )

    # The four readouts.
    made, said, used = _readouts(point_buy, sheet, source=source, point_buy_half=half_of_point_buy)
    rows.extend(made)
    notes.extend(said)
    read.extend(used)

    # Languages: a list of strings the document states outright.
    half, container = _chain(point_buy, sheet, "languages", point_buy_half=half_of_point_buy)
    if half is not None:
        read.append((half, "languages"))
        made, said = _design_rows(SheetEntry.KIND_LANGUAGE, container, source=source, half=half)
        rows.extend(made)
        notes.extend(said)

    # Motivations, skill packs and reputations live in the point-buy half and nowhere else.
    for field, kind in (
        ("motivations", SheetEntry.KIND_MOTIVATION),
        ("skillPacks", SheetEntry.KIND_SKILL_PACK),
        ("reputations", SheetEntry.KIND_REP),
    ):
        container = point_buy.get(field)
        if not isinstance(container, (dict, list, tuple)) or not container:
            continue
        read.append((half_of_point_buy, field))
        made, said = _design_rows(kind, container, source=source, half=half_of_point_buy)
        rows.extend(made)
        notes.extend(said)

    # Skills are the one collection with a shape of their own: keyed by identity or by name, and
    # always read from the point-buy half.
    skills = point_buy.get("skills")
    if isinstance(skills, dict) and skills:
        read.append((half_of_point_buy, "skills"))
        made, said = _design_rows(SheetEntry.KIND_SKILL, skills, source=source, half=half_of_point_buy)
        rows.extend(made)
        notes.extend(said)

    # A line collection sitting where nothing reads it is a line no sheet would ever show. The rows
    # keep it either way -- it stays in the remainder -- but a reader is told rather than left to
    # notice. The renderer skips these in silence; this is the one place that says so.
    if not bare:
        fields = line_fields()
        for field in sorted(field for field in fields.values() if field in raw):
            notes.append(f"the document holds {field} at its root, where nothing reads them")
        for kind in sorted(POINT_BUY_ONLY):
            field = fields[kind]
            if sheet.get(field):
                notes.append(f"the life-path half holds {field}, which nothing reads")

    return Conversion(rows=rows, remainder=_remainder(raw, read), notes=notes, source=source)


def _holder_at(document: dict, half: str):
    """The dict a half's collections live in, or ``None`` when that half is not there at all.

    Deliberately does not create anything: a remainder is built by *removing* what the rows took,
    and inventing a half to remove from would put an empty `pointBuy` into a document that never
    had one.
    """
    if half == HALF_SHEET:
        life_path = document.get("lifePath")
        sheet = life_path.get("sheet") if isinstance(life_path, dict) else None
        return sheet if isinstance(sheet, dict) else None
    if half == HALF_POINT_BUY:
        point_buy = document.get("pointBuy")
        return point_buy if isinstance(point_buy, dict) else None
    return document


def _remainder(raw: dict, read: list) -> dict:
    """The document with the collections the rows took out of it taken out.

    Only what was read is removed, and only from the half it was read from. Everything else stays,
    including a collection sitting where the renderer's fallback chain would never reach it -- that
    one is kept rather than tidied away, because a round trip that quietly drops a collection is not
    a round trip.
    """
    remainder = deepcopy(raw) if isinstance(raw, dict) else {}
    for half, field in read:
        holder = _holder_at(remainder, half)
        if holder is not None:
            holder.pop(field, None)
    return remainder


def _value_for(row: dict):
    """What a row puts back into the document, from the shape its payload is in."""
    shape = (row.get("provenance") or {}).get("shape")
    payload = row.get("payload") or {}
    if shape == SHAPE_SCALAR:
        return row.get("points")
    if shape == SHAPE_TEXT:
        return payload.get("text", "")
    if shape == SHAPE_RAW:
        return payload.get("raw")
    return payload


def _holder(document: dict, half: str) -> dict:
    """The dict a half's collections live in, made if it is not there yet."""
    if half == HALF_ROOT:
        return document
    if half == HALF_SHEET:
        life_path = document.setdefault("lifePath", {})
        if not isinstance(life_path, dict):
            life_path = document["lifePath"] = {}
        sheet = life_path.setdefault("sheet", {})
        if not isinstance(sheet, dict):
            sheet = life_path["sheet"] = {}
        return sheet
    point_buy = document.setdefault("pointBuy", {})
    if not isinstance(point_buy, dict):
        point_buy = document["pointBuy"] = {}
    return point_buy


def rows_to_document(conversion: Conversion) -> dict:
    """Put the rows back into the document they were read from.

    The remainder comes back with them, so this is a *round trip* rather than an export: what comes
    out is what went in, down to the collections' own keys. Serialising a sheet for MeshNet without
    its remainder is a different job, and a later one.
    """
    document = deepcopy(conversion.remainder)
    if not isinstance(document, dict):
        document = {}
    appended: dict[tuple, list] = {}
    # D110.2: the kind -> field pairs come from the vocabulary, asked once for the whole rebuild rather
    # than per row.
    fields = line_fields()
    for row in conversion.rows:
        provenance = row.get("provenance") or {}
        half = provenance.get("half") or HALF_POINT_BUY
        field = fields[row["kind"]]
        holder = _holder(document, half)
        container_kind = provenance.get("container") or "dict"
        if container_kind == "list":
            # A list is rebuilt in the order the rows come back in, which is the order they went in.
            column = appended.setdefault((id(holder), field), [])
            if field not in holder:
                holder[field] = column
            column.append(_value_for(row))
            continue
        column = holder.get(field)
        if not isinstance(column, dict):
            column = {}
            holder[field] = column
        key = provenance.get("key")
        if not key:
            key = (row.get("payload") or {}).get("name") or row.get("reference") or str(len(column))
        column[key] = _value_for(row)
    return document


def resolve_entry(reference: str):
    """The compendium entry a reference names, or ``None`` when nothing -- or more than one -- does.

    Exact or nothing, and that is the point rather than caution for its own sake: a fallback that
    matched *almost* a key was removed from `sheet_render_service` on purpose, because a name taken
    from a lookup that nearly matched is worse than an honest "cannot name this". A reference is
    seen on a sheet only because a document stated it, and the document's uid reads
    ``type:pack:key`` while `Ep2Entry.entry_id` is usually the bare key and sometimes ``pack:key``
    -- so both are tried, and both have to be unambiguous.

    Where a design is *named* is Q19, and the user answered it: the compendium wins and the designs
    the server ships are the fallback, because the shipped data is known to be out of date.
    """
    return resolve_entries([reference])[str(reference or "").strip()]


def _candidate_keys(reference: str) -> list[str]:
    """The spellings one reference may have in the compendium.

    Four of them, and the last two are D98. A document's uid reads ``type:pack:key`` while
    `Ep2Entry.entry_id` is usually the bare key and sometimes ``pack:key`` (D90's two id spaces), so
    the bare key and ``pack:key`` have always been tried. Two of the spellings actually on our sheets
    resolved to nothing, though, and both were **three-part**:

    * the reference **verbatim**, which is what our own table's id looks like when the document states
      it that way (``ep-crb:activeSkill:a0JqaPCfT0B5KYDp``);
    * the same three parts **swapped**, ``parts[1]:parts[0]:parts[2]`` -- the document writes
      ``type:pack:key`` and our table writes ``pack:type:key`` for the same design.

    Measured over all 222 distinct references on this box's sheets (211 of them three-part, §104):
    **77 resolved** under the old two spellings, **196** with these four, 119 gained and none lost to a
    new ambiguity; the 26 that still do not resolve are honest absences (the six aptitude codes, four
    keys that name no design, and three probe values).

    Everything tries unambiguously or not at all: `resolve_entries` still requires exactly one entry
    to answer across the whole candidate set, so a fourth spelling can add a link but never a guess.
    """
    parts = [part for part in reference.split(":") if part]
    candidates = {parts[-1]}
    if len(parts) >= 2:
        candidates.add(f"{parts[-2]}:{parts[-1]}")
    if len(parts) >= 4:  # a 3-part id is not a 4-part one, and only the first three are a design's
        parts = parts[:3]
    if len(parts) == 3:
        candidates.add(":".join(parts))
        candidates.add(f"{parts[1]}:{parts[0]}:{parts[2]}")
    return sorted(candidates)


def resolve_entries(references) -> dict[str, Any]:
    """Many references in one query, keyed by the reference as given (stripped).

    The same rule as :func:`resolve_entry`, and deliberately the same code: a reference resolves when
    exactly one compendium entry answers to any of its spellings, and to nothing otherwise. The
    single-reference form is this function with one key, so there is one place the rule can be wrong
    rather than two. It exists because a sheet's lines each carry a reference, and asking one at a time
    is a query per line (`AGENTS.md` §5 rule 29).

    Every reference given is a key of the answer, including one with no text -- which resolves to
    nothing, exactly as :func:`resolve_entry` answers for it. A caller can therefore read its own
    reference back out without guarding, and asking about an empty reference asks the compendium
    nothing at all.

    Since D111 an `Ep2EntryAlias` row is a further spelling of the entry it names, so an id a merge
    retired still resolves -- to the survivor. The rule above is what makes that safe: the candidate set
    is a set of *entries*, so a reference matching both an id and an alias of one row answers with that
    row rather than with ambiguity.
    """
    wanted: dict[str, list[str]] = {}
    keys: set[str] = set()
    for reference in references:
        text = str(reference or "").strip()
        candidates = _candidate_keys(text) if text else []
        wanted[text] = candidates
        keys.update(candidates)
    if not keys:
        return {text: None for text in wanted}
    by_key = {entry.entry_id: entry for entry in Ep2Entry.objects.filter(entry_id__in=sorted(keys))}
    # D111: an id a merge retired is a further spelling of the entry it was merged into. One query beside
    # the one above, and the same rule applies to it -- a set of *entries*, so a reference that matches an
    # id and an alias of the same row is one answer rather than an ambiguity.
    by_alias = {
        row.alias: row.entry
        for row in Ep2EntryAlias.objects.filter(alias__in=sorted(keys)).select_related("entry")
    }
    resolved: dict[str, Any] = {}
    for text, candidates in wanted.items():
        matches = {by_key[key] for key in candidates if key in by_key}
        matches.update(by_alias[key] for key in candidates if key in by_alias)
        # More than one spelling answering is ambiguity, exactly as an unmatched reference is nothing.
        resolved[text] = next(iter(matches)) if len(matches) == 1 else None
    return resolved


def row_of(entry: SheetEntry, revision=None) -> dict:
    """A stored line as the row dict the converter speaks in.

    With a revision (D94), the revision's fields win: an erratum appends a **version** of a line
    rather than editing it, so the sheet reads the newest version and the line itself still holds
    what it was imported as.
    """
    row = {field: getattr(entry, field) for field in ROW_FIELDS}
    if revision is not None:
        for field, value in (revision.snapshot or {}).items():
            if field in row:
                row[field] = value
    return row


def newest_revisions(entries) -> dict[int, object]:
    """The newest revision of each of these lines, in one query.

    D94: a line may carry several versions, and the one the sheet reads is the newest. Keyed by the
    entry's id, so the caller can ask for a line's version without a query per line
    (``AGENTS.md`` §5 rule 29).
    """
    ids = [entry.pk for entry in entries]
    if not ids:
        return {}
    newest: dict[int, object] = {}
    revisions = (
        SheetEntryRevision.objects.filter(entry_id__in=ids)
        .order_by("entry_id", "version")
        .select_related("author")
    )
    for revision in revisions:
        newest[revision.entry_id] = revision
    return newest


def conversion_of(sheet: Sheet) -> Conversion:
    """A stored sheet as the conversion the converter speaks in, so it can be read back out.

    This is what makes the round trip testable *through the database* rather than only in memory:
    what a sheet holds has to be enough to rebuild the document it came from.

    D94: a line's newest revision is what the document is built from, so an erratum is read by every
    reader -- the sheet page, the exports, the card -- and none of them has to know it happened.
    """
    entries = list(sheet.entries.all())
    revisions = newest_revisions(entries)
    return Conversion(
        rows=[row_of(entry, revisions.get(entry.pk)) for entry in entries],
        remainder=sheet.remainder if isinstance(sheet.remainder, dict) else {},
        notes=[],
        source=sheet.source,
    )


def stored_document_of(character) -> dict | None:
    """The sheet document as ``raw_data`` holds it, rebuilt from the rows.

    ``None`` when the character has no sheet at all, and that is deliberately not the same as an
    empty document: an empty one is a real answer ("nothing to hydrate"), while no sheet means the
    question was about a character that still lives in ``raw_data`` and the caller should read it
    there. This is D72's cutover in one function -- rows for the sheets written since, the document
    for the rest, until the same sheet is next written.
    """
    sheet = sheet_of(character)
    if sheet is None:
        return None
    return rows_to_document(conversion_of(sheet))


#: The population method a character's own `source_system` names (D72 Q1).
SOURCE_BY_SOURCE_SYSTEM = {
    GeneratedCharacter.SOURCE_POINT_BUY_V2: SheetEntry.SOURCE_POINTBUY,
    GeneratedCharacter.SOURCE_LIFE_PATH: SheetEntry.SOURCE_LIFEPATH,
}


def source_for(character) -> str:
    """Which of D72's four methods produced a character's sheet, as far as `source_system` knows.

    Two of the four are covered, because `source_system` has only ever carried two values; import and
    a hand-submitted sheet arrive from a surface that will say which it is when those slices land.
    """
    return SOURCE_BY_SOURCE_SYSTEM.get(
        getattr(character, "source_system", ""), SheetEntry.SOURCE_POINTBUY
    )


def marker_of(document) -> int:
    """The revision marker a document carries, as a number.

    Spelled twice while the cutover lasts: inside the document, where a roll reads it and every
    writer stamps it (``stamp_sheet_revision``), and on :attr:`Sheet.revision`, where the timeline
    will read it. Both are written from this one value; the slice that makes the timeline read rows
    is where the two collapse.
    """
    try:
        return int((document or {}).get("revision") or 0)
    except (TypeError, ValueError):
        return 0


def live_document_of(character) -> dict:
    """The character's sheet as the record holds it now: the rows, or ``raw_data`` until it has one.

    **The resolver every reader goes through.** D72's cutover leaves a sheet in one of two places at
    once -- rows for the sheets written since, ``raw_data`` for the rest -- and a reader that reaches
    for ``raw_data`` directly does not look broken, it looks *stale*: the numbers are the sheet's, just
    not the ones the player last saved. That is the failure this function exists to make impossible.
    """
    rebuilt = stored_document_of(character)
    if rebuilt is not None:
        return rebuilt
    raw = getattr(character, "raw_data", None)
    return raw if isinstance(raw, dict) else {}


def sheet_of(character) -> Sheet | None:
    """The character's sheet, read by query rather than through ``character.sheet``.

    Deliberately a query. Assigning ``Sheet.character`` while writing primes Django's reverse
    relation cache on the character instance (``_state.fields_cache["sheet"]``), and
    ``update_or_create``'s *update* path sets only the defaults -- never ``character`` itself -- so
    the first sheet written on an instance stays cached there however many times the row is
    rewritten. Measured, after a second write replaced the row: the cached object still held the
    first write's ``remainder``. A reader that trusts ``character.sheet`` reads a sheet that is no
    longer the character's.

    An object with no primary key has no stored sheet, so an unsaved character and the
    document-shaped stand-ins the schema tests use both answer honestly instead of being asked for a
    key they do not have.
    """
    character_pk = getattr(character, "pk", None)
    if not character_pk:
        return None
    return Sheet.objects.filter(character_id=character_pk).first()


def owning_dossier(character):
    """The dossier that owns this character's sheet, or a refusal.

    One rule, one implementation: a sheet belongs to a dossier (BD1), and a character with no dossier
    has no owner for one, so it is refused rather than given one -- the row would be unowned and
    unreachable. Both writers ask this rather than each spelling the rule out.
    """
    dossier = character.dossier
    if dossier is None:
        raise ValueError(
            "a sheet belongs to a dossier (BD1) and this character has none: "
            "link the character to a hub before writing its sheet"
        )
    return dossier


def ensure_sheet(character) -> Sheet:
    """The character's sheet, starting one when nothing has been written to it yet.

    A hand-written line is the one write that does not arrive with a document, so it is the one that
    can come first: the sheet is absent because nothing has been stored, not because a sheet is the
    wrong shape for this character. It is created with the hand-submitted source, an empty remainder
    and revision 0 -- which is exactly a document that holds no lines and no non-line parts, so the
    round trip stays exact.

    :func:`write_sheet` does not need this: it replaces a sheet wholesale and creates the row itself
    when there is none. A character with no dossier is refused by :func:`owning_dossier`, here as
    there.
    """
    sheet = sheet_of(character)
    if sheet is not None:
        return sheet
    sheet, _created = Sheet.objects.get_or_create(
        dossier=owning_dossier(character),
        character=character,
        defaults={
            "remainder": {},
            "source": SheetEntry.SOURCE_HAND_SUBMITTED,
            "revision": 0,
        },
    )
    # See sheet_of(): a write primes Django's reverse cache on the character, and nothing may leave
    # an object there that a later read could take for the stored one.
    character._state.fields_cache.pop("sheet", None)
    return sheet


def document_of(character) -> dict:
    """The document a character's sheet holds, rebuilt from its lines and its remainder."""
    sheet = sheet_of(character)
    if sheet is None:
        return {}
    return rows_to_document(conversion_of(sheet))


def store_document(character, document: dict, *, source: str | None = None) -> bool:
    """Store a document where the sheet's own rules put it, and say which of the two it was.

    Rows once the character has a hub to own them (D72); otherwise the record's ``raw_data`` -- where
    a document has always lived. A sheet belongs to a dossier (BD7) and the hub is what owns it, so a
    character with no hub has nowhere to put rows, and :func:`write_sheet` refuses rather than
    conjuring an owner. Its document waits where it was, and the first write that does have a hub
    converts it, absorbing whatever the live document then held.
    """
    if character.dossier_id is None:
        character.raw_data = document
        character.save(update_fields=["raw_data", "updated_at"])
        return False
    write_sheet(
        character,
        document_to_rows(document, source=source or source_for(character)),
        revision=marker_of(document),
    )
    return True


def write_sheet(character, conversion: Conversion, *, revision: int = 0) -> list[str]:
    """Store a conversion as a character's sheet, and return the notes on what could not link.

    Wholesale: the conversion is a whole sheet, so its rows *replace* the sheet's rows rather than
    merging with them. Merging belongs to a writer that holds only part of a sheet, and none of the
    feeders does -- the embedded builder, an imported file and a hand-submitted form all arrive with
    a document. A partial write is a later slice, and it will need to say so explicitly.

    A reference nothing answers to still gets a line, with its reference intact, because an
    unmatched reference stays reportable (Q9). A note is not a failure.

    The sheet belongs to the character's dossier, which is what owns it (BD1); the character is the
    actor it is written for. A character with no hub is refused rather than given one -- that is
    :func:`owning_dossier`'s rule, shared with the hand writer rather than copied here. Writing a sheet that has no
    actor at all -- a location's -- is a new argument on this function and not a new table: it needs
    no rows of its own, only a `dossier` instead of a `character`.
    """
    notes: list[str] = []
    dossier = owning_dossier(character)
    source = conversion.source or next(
        (row.get("source") for row in conversion.rows if row.get("source")), ""
    )
    with transaction.atomic():
        sheet, _created = Sheet.objects.update_or_create(
            dossier=dossier,
            character=character,
            defaults={
                "remainder": conversion.remainder,
                "source": source,
                "revision": revision,
            },
        )
        sheet.entries.all().delete()
        # One query for the whole sheet: a converted sheet carries a reference per row, and asking one
        # at a time is a query per row (`AGENTS.md` §5 rule 29).
        resolution = resolve_entries(row.get("reference") or "" for row in conversion.rows)
        made: list[SheetEntry] = []
        for row in conversion.rows:
            reference = row.get("reference") or ""
            entry = resolution.get(reference) if reference else None
            if reference and entry is None:
                notes.append(f"nothing in the compendium answers to {reference}")
            made.append(
                SheetEntry(
                    sheet=sheet,
                    entry=entry,
                    **{field: row.get(field) for field in ROW_FIELDS if field != "reference"},
                    reference=reference,
                )
            )
        SheetEntry.objects.bulk_create(made)
        # See sheet_of(): the write primes Django's reverse cache on the character and the update
        # path never clears it, so leave nothing there rather than an object that is already stale.
        character._state.fields_cache.pop("sheet", None)
        dossier._state.fields_cache.pop("sheets", None)
    return notes
