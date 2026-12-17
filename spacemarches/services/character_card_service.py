"""The card format (D102).

Ari: *"I feel like 'card' as a format should populate with everything sent to it. And some locations
should be 'morph' card, or 'gear' card, or etc."*

So a card is a **format**, not a fixed set of fields: it renders every collection it is handed, each
under that collection's own label, and a collection it is not handed does not appear. Which
collections a location hands it is that location's own decision, named as a *card kind*:

    CARD_KINDS["morph"]     -> ("morphs",)              the roster's row
    CARD_KINDS["gear"]      -> ("gear",)                a gear card
    CARD_KINDS["morph-gear"]-> ("morphs", "gear")        a record's character list
    CARD_KINDS["full"]      -> None                     everything the summary holds

``None`` (the full card) is the **default** everywhere: D101's rule still holds -- show is the
default, and dropping is the explicit act. A location that names a kind is making that choice
explicitly, and the choice is one word in one table.

A collection with no label of its own is shown under **its own name** rather than dropped: the same
rule D101 set for the summary, carried into the format.
"""

from __future__ import annotations

from typing import Any, Iterable

#: Every collection a card can carry, in the order a card shows them.
CARD_COLLECTIONS: tuple[str, ...] = (
    "morphs",
    "traits",
    "sleights",
    "substrains",
    "gear",
    "skills",
    "languages",
    "motivations",
    "skill_packs",
    "reputations",
)

#: The label each collection carries. A collection with no entry here shows under its own name.
COLLECTION_LABELS: dict[str, str] = {
    "morphs": "Morphs",
    "traits": "Ego Traits",
    "sleights": "Psi Sleights",
    "substrains": "Async Powers",
    "gear": "Gear",
    "skills": "Skills",
    "languages": "Languages",
    "motivations": "Motivations",
    "skill_packs": "Packs",
    "reputations": "Reputations",
}

#: Summary keys that are **not** collections, and so are never a card row: the identity fields the
#: card's own header states, and the scalars. D101's `ALREADY_SHOWN`, in the format's terms.
NOT_A_COLLECTION = frozenset(
    {
        "character_name",
        "full_name",
        "concept",
        "ego_type",
        "gender",
        "description",
        "muse_name",
        "aptitudes",
        "flex",
        "skill_count",
    }
)

#: The named card kinds a location may choose from. ``None`` means every collection.
CARD_KINDS: dict[str, tuple[str, ...] | None] = {
    "morph": ("morphs",),
    "gear": ("gear",),
    "skills": ("skills",),
    "morph-gear": ("morphs", "gear"),
    "full": None,
}


def collection_label(key: str) -> str:
    """A collection's label -- its own name when nobody named it."""
    return COLLECTION_LABELS.get(key, str(key).replace("_", " ").strip().title())


def card_collections(summary: dict[str, Any] | None, kind: str | Iterable[str] | None = None) -> list[str]:
    """Which collections this card carries.

    ``kind`` is a name in :data:`CARD_KINDS`, an explicit iterable of collection keys, or ``None`` --
    which means **every** collection the summary holds. A kind that is not a name raises, so a typo
    cannot silently produce an empty card.
    """
    if summary is None:
        return []
    everything = False
    if kind is None:
        wanted: Iterable[str] = CARD_COLLECTIONS
        everything = True
    elif isinstance(kind, str):
        if kind not in CARD_KINDS:
            raise KeyError(f"unknown card kind: {kind!r}")
        named = CARD_KINDS[kind]
        everything = named is None
        wanted = CARD_COLLECTIONS if named is None else named
    else:
        wanted = tuple(kind)
    carried = [key for key in wanted if summary.get(key)]
    if everything:
        # A collection nobody here has a name for is **still carried**, under its own name: dropping
        # it would be a cull (D101), and the card is the format that made that promise.
        for key, value in summary.items():
            if key in carried or key in NOT_A_COLLECTION:
                continue
            if isinstance(value, (list, tuple, dict)) and value:
                carried.append(key)
    return carried


def card_payload(
    summary: dict[str, Any] | None,
    kind: str | Iterable[str] | None = None,
    *,
    title: str | None = None,
    subtitle: str | None = None,
) -> dict[str, Any]:
    """The payload one card renders: a label and a value list for each collection it carries."""
    rows: list[dict[str, Any]] = []
    for key in card_collections(summary, kind):
        value = (summary or {}).get(key)
        if isinstance(value, dict):
            items = [f"{k}: {v}" for k, v in value.items()]
        elif isinstance(value, (list, tuple)):
            items = [str(v) for v in value]
        else:
            items = [str(value)]
        if items:
            rows.append({"label": collection_label(key), "items": items, "key": key})
    return {"title": title, "subtitle": subtitle, "rows": rows, "kind": kind if isinstance(kind, str) else ""}
