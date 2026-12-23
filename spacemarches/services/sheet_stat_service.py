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

**Every function here takes a document, not a character.** A character is only one way to hold a
document, and not the interesting one: a revision's stored state is a document too, and a sheet
taken last week has to be readable on its own terms. So a `GeneratedCharacter` and a plain
`{"pointBuy": ...}` dict are both accepted, and a renderer reading a past state asks the sheet
exactly the questions the roller asks of the sheet as it stands.
"""

import math
from dataclasses import dataclass

from spacemarches.services.character_sync_service import (
    APTITUDE_FULL_KEYS,
    design_display_name,
)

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


def raw_document(source) -> dict:
    """The stored document, from a character or from a document already in hand.

    A character is asked for the sheet it holds *now* -- the rows once it has been written since D72,
    ``raw_data`` until then -- because reaching for ``raw_data`` directly would serve a frozen copy
    of a converted sheet without looking broken (see `sheet_entry_service.live_document_of`).

    Imported inside the function rather than at module load: the entry service reads this module's
    helpers, so calling back into it is only safe once both modules are built.
    """
    if isinstance(source, dict):
        return source
    from spacemarches.services.sheet_entry_service import live_document_of

    return live_document_of(source)


def _documents(source):
    """The two halves of a stored sheet, each an empty dict when it is not there."""
    return _documents_from_raw(raw_document(source))


def _packs_from_raw(raw):
    """The document's own packs map: the evidence a reader needs to name a keyed design.

    D119. `_extract_design_label` scans this to name a design from the export's own words, and
    it is the first source the lane asks, ahead of our table (D91's order).
    """
    packs = raw.get("packs") if isinstance(raw, dict) else None
    return packs if isinstance(packs, dict) else {}


def _documents_from_raw(raw):
    """The two halves of a document already in hand -- so a caller reads it once, not twice."""
    if "pointBuy" not in raw and "lifePath" not in raw:
        # A bare point-buy half is still a document, just a shorter one. Reading it as an empty
        # envelope would report a sheet with numbers as a sheet with none.
        return (raw, {})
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


def aptitudes(source) -> dict[str, int]:
    """The six aptitude values, from whichever half of the document states them.

    Both key families are read. This server stores the short keys (``cog``), but MeshNet's own
    schema -- and therefore any document that came back through the embedded component -- keys
    them by full name (``cognition``). A document written the other way is not an empty one, and
    reading it as empty would offer a roller nothing for a sheet that plainly has numbers.
    """
    point_buy, sheet = _documents(source)
    stated = point_buy.get("aptitudes") or sheet.get("aptitudes") or {}
    if not isinstance(stated, dict):
        return {}
    found: dict[str, int | None] = {}
    for key in APTITUDE_KEYS:
        value = _as_int(stated.get(key))
        if value is None:
            value = _as_int(stated.get(APTITUDE_FULL_KEYS[key]))
        found[key] = value
    return {key: value for key, value in found.items() if value is not None}


def stated_aptitude_checks(source) -> dict[str, int]:
    """The aptitude checks the document states outright, verbatim, whether or not we agree.

    A life-path sheet carries these; a point-buy sheet does not. Read separately from the
    computed ones so a renderer can show a stated check that disagrees with the rules instead of
    silently re-deriving it (Q17), rather than only being able to show the winner.
    """
    point_buy, sheet = _documents(source)
    stated = sheet.get("aptitude_checks") or point_buy.get("aptitude_checks") or {}
    if not isinstance(stated, dict):
        return {}
    return {key: value for key in APTITUDE_KEYS if (value := _as_int(stated.get(key))) is not None}


def aptitude_checks(source) -> dict[str, int]:
    """The six aptitude checks: read where the sheet states them, computed where it does not."""
    stated = stated_aptitude_checks(source)
    values = aptitudes(source)

    checks: dict[str, int] = {}
    for key in APTITUDE_KEYS:
        value = _as_int(stated.get(key))
        if value is None and key in values:
            value = values[key] * APTITUDE_CHECK_MULTIPLIER
        if value is not None:
            checks[key] = value
    return checks


def _skill_label(key, row, packs, names):
    """What to call one keyed skill row, or "" when nothing the lane holds can name it.

    The row is passed as the entry rather than `None`, which is what lets the document's own
    packs map name the design -- the export's words, first in D91's order. `_extract_design_label`
    returns early for a non-dict entry, so passing `None` would skip that source entirely.
    """
    uid = ""
    design = row.get("design")
    if isinstance(design, dict):
        uid = str(design.get("uid") or "").strip()
    return design_display_name(row, packs, uid or str(key), names=names)


def named_skills(source, *, names: dict[str, str] | None = None) -> dict[str, int]:
    """Skills stated as a name and a number -- in either shape, because only one names itself.

    Two shapes, one answer. The export writes a skill the sheet names (`{"Interface": 60}`); the
    bundle writes a skill keyed by its design uid with the number beside it
    (`{"activeSkill:ep-crb:a0JqaPCfT0B5KYDp": {"design": {"uid": ...}, "points": 50}}`).
    Measured 2026-12-22 over all 24 characters on this box: **191 skill rows are the second
    shape and 0 are the first** -- every premade, every life-path character and every point-buy
    character -- so a reader that kept only the first shape offered each of them six aptitude
    checks and not one of their skills, while the hub rendered those same skills by name.

    The name comes from the naming lane D90/D91 built: `design_display_name`, the call the
    sheet's renderer already makes. `names` is passed in rather than queried here, for the
    reason `table_design_names`'s own docstring gives -- this module is a pure function of the
    document and what it is handed, which is why the pins that read a document with no database
    work at all. The bundled export fixture needs no database either, so a caller that passes
    nothing still gets every name the export knows (measured: 185 of those 191 rows).

    A row the lane cannot name is left out, not invented (Q9), and `unresolved_skill_count`
    counts it so a surface can say so. A row whose points are not a whole number is left out
    too: it states no number to roll against. When two rows resolve alike the first wins; no
    character on this box has two alike (measured 2026-12-22: 0 of 24), so the rule is stated
    rather than exercised.
    """
    raw = raw_document(source)
    point_buy, sheet = _documents_from_raw(raw)
    packs = _packs_from_raw(raw)
    skills = point_buy.get("skills") or sheet.get("skills") or {}
    if not isinstance(skills, dict):
        return {}

    named: dict[str, int] = {}
    for key, value in skills.items():
        if isinstance(value, dict):
            number = _as_int(value.get("points"))
            label = _skill_label(key, value, packs, names)
            if number is not None and label:
                named.setdefault(label, number)
            continue
        number = _as_int(value)
        if number is not None:
            named.setdefault(str(key), number)
    return named


def keyed_skill_count(source) -> int:
    """How many skills are stored by identity, with a number we have and a name we cannot read.

    Counted so a surface can say so. The alternative -- dropping them silently -- turns "the
    roller does not know this name" into "this sheet has no such skill", which is a different
    claim and a false one (Q9).
    """
    point_buy, sheet = _documents(source)
    skills = point_buy.get("skills") or sheet.get("skills") or {}
    if not isinstance(skills, dict):
        return 0
    return sum(1 for value in skills.values() if isinstance(value, dict))


def unresolved_skill_count(source, *, names: dict[str, str] | None = None) -> int:
    """Keyed skill rows this sheet holds that nothing can name -- counted so a surface can say so.

    D119. `keyed_skill_count` says how many rows are stored by identity; this says how many of
    them are still unnameable once the lane has been asked. The difference is the whole point:
    before D119 the two were the same number, and a surface said "stored by identity ... not
    offered here" about rows it could have named all along.

    A row that has a name and no whole number is not counted here -- it is nameable, it simply
    states nothing to roll against, and that is a different sentence.
    """
    raw = raw_document(source)
    point_buy, sheet = _documents_from_raw(raw)
    packs = _packs_from_raw(raw)
    skills = point_buy.get("skills") or sheet.get("skills") or {}
    if not isinstance(skills, dict):
        return 0
    unresolved = 0
    for key, value in skills.items():
        if not isinstance(value, dict):
            continue
        if not _skill_label(key, value, packs, names):
            unresolved += 1
    return unresolved


def base_options(source, *, names: dict[str, str] | None = None) -> list[BaseOption]:
    """Everything this sheet could roll against: the aptitude checks, then the named skills."""
    options = [
        BaseOption(
            label=f"{APTITUDE_LABELS.get(key, key.upper())} check",
            base=value,
            kind=KIND_APTITUDE,
            source="aptitude_checks",
        )
        for key, value in aptitude_checks(source).items()
    ]
    options += [
        BaseOption(
            label=name,
            base=value,
            kind=KIND_SKILL,
            source="skills",
        )
        for name, value in named_skills(source, names=names).items()
    ]
    return sorted(options, key=lambda option: (option.kind != KIND_APTITUDE, option.label.casefold()))


def option_for(
    source, label: str, *, names: dict[str, str] | None = None
) -> BaseOption | None:
    """The option a caller named, or None -- the whole thing, not only its number.

    A roller needs the kind as well as the base (an aptitude check and a skill are different
    tests), and every surface that offers a source has to name it the same way, so the naming is
    decided here once instead of at each of them.
    """
    wanted = (label or "").strip().casefold()
    if not wanted:
        return None
    for option in base_options(source, names=names):
        if option.label.casefold() == wanted:
            return option
    return None


def base_for(source, label: str, *, names: dict[str, str] | None = None) -> int | None:
    """The base for the thing a caller named, or None.

    None is not a failure: a base may always be typed in, which is how a sheet whose numbers are
    stored by identity, or a character with no sheet at all, still rolls.
    """
    option = option_for(source, label, names=names)
    return option.base if option is not None else None


def no_options_reason(source, *, names: dict[str, str] | None = None) -> str:
    """Why the roller has nothing to offer for this sheet, in words a storyteller can act on.

    D119 revised the middle sentence. It said "stores N skill(s) by identity rather than by
    name", which was true of the storage and false of the offer: the lane can name 188 of the
    191 such rows on this box, so the only rows left to explain are the ones it could not name.
    """
    if base_options(source, names=names):
        return ""
    unresolved = unresolved_skill_count(source, names=names)
    if unresolved:
        return (
            f"This sheet stores {unresolved} skill(s) whose name could not be resolved, so "
            "their numbers cannot be offered yet. Type a base instead."
        )
    return "This sheet has no numbers on it yet. Type a base instead."


# --- Derived numbers, as the rules produce them --------------------------------------------
#
# Read off the rewrite's own arithmetic (`mesh-net` @ `rework`,
# `packages/reactivity/src/mappings/common/aptitudes.ts`) and pinned against the worked example
# this repository already carries (`docs/ep2e-lifepath-character-creation.md`): aptitudes
# 15/10/15/10/20/20 -> Initiative 5, Lucidity 40, Trauma Threshold 8, Insanity Rating 80.
#
# These are for *reading*, not for rolling. Whether Initiative also belongs in `base_options` is
# a wiring question for the roller's own pass, and offering it now would quietly change what a
# roller may be asked to roll.

#: `(key, label)` in the order a sheet prints them. The arithmetic is not here because it is
#: only readable with the numbers substituted in -- see the `formulas` map in `derived_stats`.
DERIVED_STAT_RULES = (
    ("initiative", "Initiative"),
    ("lucidity", "Lucidity (LUC)"),
    ("trauma_threshold", "Trauma Threshold (TT)"),
    ("insanity_rating", "Insanity Rating (IR)"),
)


@dataclass(frozen=True)
class DerivedStat:
    """One number the rules produce from the aptitudes, with the arithmetic that produced it."""

    key: str
    label: str
    value: int | float
    formula: str
    stated: int | float | None = None

    @property
    def disagrees(self) -> bool:
        """Whether the document states a different number than the rules produce (Q17)."""
        return self.stated is not None and self.stated != self.value


def _tidy(value: float) -> int | float:
    """5.0 prints as 5; 5.2 keeps its point. Aptitude arithmetic lands on either."""
    return int(value) if float(value).is_integer() else round(value, 2)


def derived_stats(source) -> list[DerivedStat]:
    """The numbers the rules derive from the aptitudes, in sheet order.

    An empty list when there are no aptitudes to derive from: a sheet in progress is a normal
    state, not an error. Each rule is applied only when the aptitudes it needs are present, so a
    half-filled sheet yields a half-filled readout rather than a wrong one.
    """
    values = aptitudes(source)
    if not values:
        return []
    ref = values.get("ref")
    int_ = values.get("int")
    wil = values.get("wil")
    lucidity = wil * 2 if wil is not None else None

    produced: dict[str, int | float | None] = {
        "initiative": _tidy((ref + int_) / 5) if ref is not None and int_ is not None else None,
        "lucidity": lucidity,
        "trauma_threshold": (
            math.ceil(lucidity / 5) if lucidity is not None else None
        ),
        "insanity_rating": lucidity * 2 if lucidity is not None else None,
    }
    formulas = {
        "initiative": f"(REF {ref} + INT {int_}) \u00f7 5",
        "lucidity": f"WIL {wil} \u00d7 2",
        "trauma_threshold": f"LUC {lucidity} \u00f7 5, rounded up",
        "insanity_rating": f"LUC {lucidity} \u00d7 2",
    }
    return [
        DerivedStat(
            key=key,
            label=label,
            value=produced[key],
            formula=formulas[key],
            stated=None,
        )
        for key, label in DERIVED_STAT_RULES
        if produced[key] is not None
    ]
