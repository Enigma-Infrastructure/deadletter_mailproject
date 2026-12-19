"""The one vocabulary for what a design is (D110, ``docs/mesh-app.md`` sections 121-122).

Before this module there were six hand-maintained lists answering four questions, and the bridge
between two of them carried a **silent default**::

    "kind": KIND_BY_CATEGORY.get(entry.category, SheetEntry.KIND_SKILL)

An unknown category became a *skill* -- which is D100's second bug exactly (a sub-strain arrived as a
skill, so an async's box produced no rows). Here the table is the vocabulary, a category reaches its
kind through an alias, and a category with no kind gets **``""``**, which is a statement rather than a
substitute.

``""`` and not an exception, deliberately: a category outside ``Ep2Entry.CATEGORY_CHOICES`` cannot be
stored, so the only way to arrive here without a kind is to be a kind that has none. The loud part is
``spacemarches/test_content_kind.py``'s completeness pin, which fails the moment a category is added to
the choices without an alias beside it.
"""
from __future__ import annotations

from spacemarches.models import ContentKind, ContentKindAlias


def alias_map() -> dict[str, ContentKind]:
    """Every alias's category -> its kind row, in one query.

    The primitive the others read: one query resolves a whole page of lookup results, so nothing in the
    sheet's path asks per row.
    """
    return {
        alias.category: alias.kind
        for alias in ContentKindAlias.objects.select_related("kind")
    }


def sheet_kind_for_category(category: str) -> str:
    """The sheet-line kind one category makes, or ``""`` when it makes none."""
    if not category:
        return ""
    kind = alias_map().get(category)
    return (kind.sheet_kind or "") if kind else ""


def collection_headings() -> dict[str, str]:
    """Every collection a document holds -> its one heading, in one query.

    The reader that makes ``ContentKind.collection`` and ``ContentKind.heading`` fields with a purpose:
    the sheet's readout, and a card's labels. A kind with a collection and no heading is a hole, and
    ``spacemarches/test_content_kind.py`` fails on it rather than falling back to a titlecased guess.
    """
    return {
        kind.collection: kind.heading
        for kind in ContentKind.objects.exclude(collection="")
    }


def heading_for_collection(field: str) -> str:
    """The heading for one document collection, or ``""`` when the table does not name it."""
    return collection_headings().get(field, "")


def collection_sections(order) -> list[tuple[str, str]]:
    """``(document field, heading)`` for the collections a reader asks for, in **the reader's order**.

    The reader owns the order -- which collections a sheet shows first is a presentation decision, and a
    card and a page legitimately differ -- and the table owns the name and the heading, so the same
    collection cannot be called two things on two surfaces (D110.1). A field with no heading comes back
    with ``""`` for it, which the pin catches.
    """
    headings = collection_headings()
    return [(field, headings.get(field, "")) for field in order]


def sheet_kind_choices() -> list[dict[str, str]]:
    """The kinds a sheet can hold a line for, in the sheet's own order.

    What the page's kind select is built from, so ``label`` and ``order`` have a reader and the select
    cannot drift from the vocabulary the writers use.
    """
    return [
        {"value": kind.sheet_kind, "label": kind.label}
        for kind in ContentKind.objects.exclude(sheet_kind="").order_by("order", "label")
    ]
