"""The numbers a test rolls against, read out of the sheet document.

A test needs one number before anything else: the base the target starts from. Upstream's
`SuccessTestBase` calls it `basePoints` and reads it off the sheet; here that means the stored
document, and the documents are not one shape. What follows was found by reading the rows that
exist (2026-12-02) rather than assumed from the exporter:

- `pointBuy.aptitudes` is the six aptitudes, present on every sheet seen so far, as whole numbers.
- An **aptitude check** is the aptitude **times three**. A life-path sheet states the checks
  outright in `lifePath.sheet.aptitude_checks` (verified: aptitude 15 -> check 45, 20 -> 60), and
  a point-buy sheet does not, so it is computed. When both are present the stated one wins: the
  document is the authority on its own numbers, and a sheet whose aptitudes were later edited
  would otherwise silently re-derive checks the player never saw.
- `pointBuy.skills` comes in two shapes. One is `{name: number}` ("Interface": 60). The other is
  `{identity: {"points": number, "design": {"uid": ...}}}` -- an identity and a number with no name
  on the row. Corrected 2026-12-03 after a source survey contradicted an earlier claim here: the
  name is **not** missing from the document as a rule. The export path writes `dependencyPacks`
  into every document (`apps/embed/src/embed.tsx:52-61` in the frontend) and `stored_document`
  accumulates them into `stored["packs"]` as "the evidence a reader needs to render the sheet's
  designs" (`sheet_embed_service.py:180-190`), so a name is *resolvable* -- for the rows that carry
  packs, which the row this was first read from did not (its `packs` map was empty). Until a
  resolver reads them, these are counted rather than offered, so a roller can say what it is not
  showing instead of appearing to have lost it. `docs/play-layer.md` **Q9** holds the decision that
  governs the naming either way: never prescriptive, template names for anything still unnamed, real
  names from data sources.
- A point-buy sheet in progress is often `skills = {}`, so "the sheet has no numbers yet" is a
  normal state and not an error.

Nothing here rolls, stores or decides. It answers "what could this sheet roll against", which is
the first step of the roller's flow, and a hand-entered base always remains allowed.
"""

from dataclasses import dataclass

from spacemarches.services.character_sync_service import APTITUDE_FULL_KEYS

APTITUDE_KEYS = ("cog", "int", "ref", "sav", "som", "wil")
APTITUDE_LABELS = {
    "cog": "COG",
    "int": "INT",
    "ref": "REF",
    "sav": "SAV",
    "som": "SOM",
    "wil": "WIL",
}
# EP2e: an aptitude check is the aptitude times three.
APTITUDE_CHECK_MULTIPLIER = 3

KIND_APTITUDE = "aptitude"
KIND_SKILL = "skill"


@dataclass(frozen=True)
class BaseOption:
    """One thing this sheet could be asked to roll, and what it would start from."""

    label: str
    base: int
    kind: str
    source: str


def _documents(character):
    """The two halves of a stored sheet, each an empty dict when it is not there."""
    raw = getattr(character, "raw_data", None) or {}
    if not isinstance(raw, dict):
        raw = {}
    point_buy = raw.get("pointBuy") or {}
    life_path = raw.get("lifePath") or {}
    sheet = life_path.get("sheet") or {}
    return (
        point_buy if isinstance(point_buy, dict) else {},
        sheet if isinstance(sheet, dict) else {},
    )


def _as_int(value):
    """A whole number, or None. A bool is not a number here, however much Python agrees."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def aptitudes(character) -> dict[str, int]:
    """The six aptitude values, from whichever half of the document states them.

    Both key families are read. This server stores the short keys (``cog``), but MeshNet's own
    schema -- and therefore any document that came back through the embedded component -- keys
    them by full name (``cognition``). A document written the other way is not an empty one, and
    reading it as empty would offer a roller nothing for a sheet that plainly has numbers.
    """
    point_buy, sheet = _documents(character)
    source = point_buy.get("aptitudes") or sheet.get("aptitudes") or {}
    if not isinstance(source, dict):
        return {}
    found: dict[str, int | None] = {}
    for key in APTITUDE_KEYS:
        value = _as_int(source.get(key))
        if value is None:
            value = _as_int(source.get(APTITUDE_FULL_KEYS[key]))
        found[key] = value
    return {key: value for key, value in found.items() if value is not None}


def aptitude_checks(character) -> dict[str, int]:
    """The six aptitude checks: read where the sheet states them, computed where it does not."""
    point_buy, sheet = _documents(character)
    stated = sheet.get("aptitude_checks") or point_buy.get("aptitude_checks") or {}
    if not isinstance(stated, dict):
        stated = {}
    values = aptitudes(character)

    checks: dict[str, int] = {}
    for key in APTITUDE_KEYS:
        value = _as_int(stated.get(key))
        if value is None and key in values:
            value = values[key] * APTITUDE_CHECK_MULTIPLIER
        if value is not None:
            checks[key] = value
    return checks


def named_skills(character) -> dict[str, int]:
    """Skills the document states as a name and a number, which are the ones a roller can offer."""
    point_buy, sheet = _documents(character)
    skills = point_buy.get("skills") or sheet.get("skills") or {}
    if not isinstance(skills, dict):
        return {}

    named: dict[str, int] = {}
    for name, value in skills.items():
        number = _as_int(value)
        if number is not None:
            named[str(name)] = number
    return named


def keyed_skill_count(character) -> int:
    """How many skills are stored by identity, with a number we have and a name we cannot read.

    Counted so a surface can say so. The alternative -- dropping them silently -- turns "the
    roller does not know this name" into "this sheet has no such skill", which is a different
    claim and a false one (Q9).
    """
    point_buy, sheet = _documents(character)
    skills = point_buy.get("skills") or sheet.get("skills") or {}
    if not isinstance(skills, dict):
        return 0
    return sum(1 for value in skills.values() if isinstance(value, dict))


def base_options(character) -> list[BaseOption]:
    """Everything this sheet could roll against: the aptitude checks, then the named skills."""
    options = [
        BaseOption(
            label=f"{APTITUDE_LABELS.get(key, key.upper())} check",
            base=value,
            kind=KIND_APTITUDE,
            source="aptitude_checks",
        )
        for key, value in aptitude_checks(character).items()
    ]
    options += [
        BaseOption(
            label=name,
            base=value,
            kind=KIND_SKILL,
            source="skills",
        )
        for name, value in named_skills(character).items()
    ]
    return sorted(options, key=lambda option: (option.kind != KIND_APTITUDE, option.label.casefold()))


def base_for(character, label: str) -> int | None:
    """The base for the thing a caller named, or None.

    None is not a failure: a base may always be typed in, which is how a sheet whose numbers are
    stored by identity, or a character with no sheet at all, still rolls.
    """
    wanted = (label or "").strip().casefold()
    if not wanted:
        return None
    for option in base_options(character):
        if option.label.casefold() == wanted:
            return option.base
    return None


def no_options_reason(character) -> str:
    """Why the roller has nothing to offer for this sheet, in words a storyteller can act on."""
    if base_options(character):
        return ""
    keyed = keyed_skill_count(character)
    if keyed:
        return (
            f"This sheet stores {keyed} skill(s) by identity rather than by name, so their "
            "numbers cannot be offered yet. Type a base instead."
        )
    return "This sheet has no numbers on it yet. Type a base instead."
