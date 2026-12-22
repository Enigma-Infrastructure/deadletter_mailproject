"""A compendium entry's versions: an erratum is a new state of the row (D115).

Ari, 2026-12-20: *"Errata is specifically regarding compendium data across game version."* and
*"Replace (using a similar timeline tracking for the compendium data)."*

So this is the compendium's own ``SheetRevision``: a write **replaces** the entry's revisable fields
in place -- one read gives the active text, which is what "replace" buys -- and appends a version
holding the state the erratum left, with the diff against the version before it. Two readers get what
they need from one table: the entry page shows the history, and a sheet line that copied an older
version can be told it is behind (D115.1).

Nothing here touches a sheet. A line's copy belongs to the line, and the version it took is recorded
there; this module only knows what the entry said, and when.
"""
from __future__ import annotations

from typing import Any

from django.db import transaction

from ..models import Ep2EntryRevision

#: The fields an erratum may state. A version holds these and nothing else: an id, the pack an entry
#: belongs to, and the flags that decide visibility are not text a book can correct, and a version
#: that could move an entry between packs would break every reference that names it.
REVISABLE_FIELDS = ("name", "description", "reference", "system")


def state_of(entry) -> dict[str, Any]:
    """The entry's revisable fields as they stand."""
    return {field: getattr(entry, field) for field in REVISABLE_FIELDS}


def version_of(entry) -> int:
    """The entry's newest version number -- ``0`` for an entry no erratum has ever touched."""
    newest = entry.revisions.order_by("-version").values_list("version", flat=True).first()
    return newest or 0


def history_of(entry) -> list[Ep2EntryRevision]:
    """The entry's versions, newest first -- what the entry page shows."""
    return list(entry.revisions.order_by("-version"))


def diff_states(before: dict, after: dict) -> list[dict]:
    """The changes between two states, as JSON paths with both sides.

    The shape ``SheetRevision.changes`` speaks (``[{path, op, before, after}]``), so the two histories
    can be read by one reader when the timeline gains the compendium (docs/mesh-app.md section 135.6).
    """
    changes: list[dict] = []
    for field in REVISABLE_FIELDS:
        old = before.get(field)
        new = after.get(field)
        if old == new:
            continue
        changes.append({"path": field, "op": "changed", "before": old, "after": new})
    return changes


def revise_entry(entry, *, fields: dict, note: str = "", author=None) -> Ep2EntryRevision:
    """Apply an erratum: replace the entry's fields and append the version it left behind.

    A field the caller does not name is left alone -- an erratum corrects what it names -- and the
    diff is taken against the entry as it stood. **An erratum that changes nothing is still a
    version**, which is the property ``SheetRevision`` already has and pins ("a save that changed
    nothing is still a state"): the note may be the whole of the correction.

    The superseded text is not copied into the version: the diff holds it, both sides, and that is
    where a reader asking "what did this say before" reads it. Copying it as well would make a version
    row's size the entry's size, for a fact the diff already carries.
    """
    unknown = sorted(set(fields) - set(REVISABLE_FIELDS))
    if unknown:
        raise ValueError("an erratum cannot correct these fields: " + ", ".join(unknown))
    before = state_of(entry)
    after = {**before, **fields}
    changes = diff_states(before, after)
    with transaction.atomic():
        for field, value in after.items():
            setattr(entry, field, value)
        entry.save(update_fields=[*REVISABLE_FIELDS, "updated_at"])
        return Ep2EntryRevision.objects.create(
            entry=entry,
            version=version_of(entry) + 1,
            state=after,
            changes=changes,
            note=note,
            author=author if getattr(author, "is_authenticated", False) else None,
        )
