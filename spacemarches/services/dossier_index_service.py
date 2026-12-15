"""D84: reading a list of dossiers by kind, and then by the letter it files under.

The page's outer division is the record kind -- the three kinds are the model's own vocabulary
(D81) and the axis that is already labelled on every card (D82). Inside a section the
sub-division is the letter an index would file the title under, which is not always its first
letter: nobody looks for a record under "the", so *The Sunken Ward* files under **S**.

Pure functions over cards the caller has already fetched. The caller owns the query; this owns
the reading of it, so the grouping can be pinned without a request and the view stays a query
and a template.
"""

from __future__ import annotations

from typing import Any, Iterable

from spacemarches.models import CharacterDossier

# Peeled repeatedly, so "The A Team" files under T and not A: a reader's eye skips one article,
# and the second word is the one doing the naming.
ARTICLES = ("the ", "a ", "an ")

# What an index does with a title it cannot file: it gives it a marker rather than dropping it.
UNFILED = "#"


def index_letter(title: str) -> str:
    """The letter an index would file this title under (upper case, or `#`)."""
    text = (title or "").strip().lower()
    peeled = True
    while peeled:
        peeled = False
        for article in ARTICLES:
            if text.startswith(article):
                text = text[len(article):].strip()
                peeled = True
    for char in text:
        if char.isalnum():
            return char.upper()
    return UNFILED


def index_letters(cards: Iterable[dict[str, Any]]) -> list[str]:
    """Every letter these cards file under, in reading order, with `#` last.

    Taken from the whole set rather than from what a lens leaves showing, so the index does not
    collapse under the reader's own hand: narrowing to S must not take the rest of the strip
    away with it.
    """
    letters = {index_letter(card["dossier"].character_name) for card in cards}
    return sorted(letters - {UNFILED}) + ([UNFILED] if UNFILED in letters else [])


def dossier_sections(
    cards: Iterable[dict[str, Any]], letter: str | None = None
) -> list[dict[str, Any]]:
    """One section per record kind, in the model's own kind order, each under the letter lens.

    The lens applies inside every section -- one for the page, not one per section -- so a
    reader who asks for S sees every S they hold. A section whose rows are all filtered away
    keeps its heading and records what it held, so a narrowed page is never mistaken for an
    empty one. Order inside a section is the caller's, which is `-updated_at`.
    """
    sections: list[dict[str, Any]] = []
    for kind, label in CharacterDossier.RECORD_KIND_CHOICES:
        rows = [card for card in cards if card["dossier"].record_kind == kind]
        shown = [
            card
            for card in rows
            if letter is None or index_letter(card["dossier"].character_name) == letter
        ]
        sections.append(
            {
                "kind": kind,
                "label": label,
                "cards": shown,
                "shown": len(shown),
                "total": len(rows),
            }
        )
    return sections
