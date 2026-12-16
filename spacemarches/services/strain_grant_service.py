"""Identity for the grants a sub-strain offers: one free sleight, one negative trait.

The brief in `docs/ep2-content-import.md` §21 measured the six `exovirus_substrain` rows and
concluded that neither grant column is an id. That is true of the **corpus** columns:
`free_sleight_keys` and `negative_trait_keys` are Foundry slugs (0 of 48 as `entry_id`), and the
`*_options` strings are display text that `find_designs` matches through `icontains` on name, pack
and description -- `Grok` returns four rows, including the strain itself. It is not true of the
row as a whole. The **export's** option dicts, carried in the same `system` since D92's merge,
hold `design.uid` values such as `gammaSleight:ep-crb:Us1swce1yvuWAzRA`; moved into our id order
that is `ep-crb:gammaSleight:Us1swce1yvuWAzRA`, a row in the table. §22 measured all 31 export
options across the five seeded strains: every uid resolves to a row, and in two cases the row's
name differs from the corpus display (`Implant Skill` / `Implant Memory`, `Alien Behavioral
Disorder` / `Alien Behavior Disorder`), which is why the uid wins over a name guess.

The sixth strain, `The Swarm`, has no export dict at all (it came from the corpus, not the export).
Its one sleight resolves by a unique exact name; its trait (`Swarm Unity`) has no row. This module
reports that rather than inventing one.

Scope: this is increment A of §21.4 -- identity only. It writes nothing, creates no sheet line,
chooses no option and enforces no constraint. Where expansion happens (seed, editor or render) and
what an unresolvable option becomes are still Ari's decisions (§21.3).
"""

from __future__ import annotations

import re
from typing import NamedTuple

from ..models import Ep2Entry

#: Corpus column, export column and the category the grant must land in.
GRANT_FIELDS: dict[str, tuple[str, str, str]] = {
    "free_sleight": (
        "free_sleight_options",
        "freeSleightOptions",
        Ep2Entry.CATEGORY_SLEIGHT,
    ),
    "negative_trait": (
        "negative_trait_options",
        "negativeTraitOptions",
        Ep2Entry.CATEGORY_TRAIT,
    ),
}

RESOLVED_BY_UID = "export design.uid"
RESOLVED_BY_NAME = "unique exact name"

_SPLIT = re.compile(r"\s*[;|]\s*")
_LEVEL = re.compile(r"=\d+\s*$")


class GrantResolution(NamedTuple):
    """One option and the row it names, or a reason it cannot be named.

    `entry` is never a first hit: it is the uid's row, or the one exact-name row when there is
    exactly one. An unresolved result carries no entry, so a caller cannot accidentally write a
    guess as a sheet line.
    """

    status: str
    entry: Ep2Entry | None
    reason: str

    @property
    def resolved(self) -> bool:
        return self.status == "resolved"


def _unresolved(reason: str) -> GrantResolution:
    return GrantResolution("unresolved", None, reason)


def grant_options(strain: Ep2Entry, kind: str) -> list[str]:
    """The corpus display strings for one grant, in corpus order."""
    field = GRANT_FIELDS[kind][0]
    return [
        part.strip()
        for part in _SPLIT.split(str((strain.system.get("corpus") or {}).get(field) or ""))
        if part.strip()
    ]


def display_name(option: str) -> str:
    """The name inside the brackets, without a level suffix.

    `Mental Disorder [Bipolar Disorder]` names the trait `Bipolar Disorder`, and the corpus's
    `Enhanced Behavior [Swarm Unity]=2` names `Swarm Unity` at level 2. Read from the corpus side;
    the export side uses uids and needs no name at all.
    """
    bracket = re.search(r"\[([^\]]+)\]", option)
    name = bracket.group(1) if bracket else option
    return _LEVEL.sub("", name).strip()


def option_uid(strain: Ep2Entry, kind: str, index: int) -> str | None:
    """The export's `design.uid` at the same option index, or `None` for a corpus-only strain.

    The option keys (`k000000000000000`, ...) are ordinal, so sorting them keeps the two lists
    aligned. A row whose export list disagrees in length with its corpus list is a data problem,
    not something to zip-truncate: `resolve_grant` reports it.
    """
    export = strain.system.get(GRANT_FIELDS[kind][1]) or {}
    if not isinstance(export, dict) or not export:
        return None
    values = [export[key] for key in sorted(export)]
    if len(values) <= index:
        return None
    value = values[index]
    if not isinstance(value, dict):
        return None
    return str((value.get("design") or {}).get("uid") or "")


def uid_to_entry_id(uid: str) -> str | None:
    """`gammaSleight:ep-crb:hash` -> `ep-crb:gammaSleight:hash`.

    Our ids put the pack first and the Foundry type second (§16's two id spaces). Nothing is
    looked up here; this only converts the spelling.
    """
    bits = str(uid or "").split(":")
    if len(bits) != 3 or not all(bits):
        return None
    foundry_type, pack, key = bits
    return f"{pack}:{foundry_type}:{key}"


def resolve_grant(strain: Ep2Entry, kind: str, option: str) -> GrantResolution:
    """Resolve one chosen option to one `Ep2Entry`, with a reason either way.

    Tries the export uid at the option's index first. Only a strain with no export option dict
    falls back to an exact name, and only a single exact hit is accepted. There is no `icontains`
    path here by design: that is the lookup a person types into, not an identity rule.
    """
    if kind not in GRANT_FIELDS:
        return _unresolved(f"not a grant kind: {kind}")
    if strain.category != Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN:
        return _unresolved("not an exovirus sub-strain")
    options = grant_options(strain, kind)
    if option not in options:
        return _unresolved(f"{option!r} is not an option of {strain.name}")
    expected_category = GRANT_FIELDS[kind][2]

    export = strain.system.get(GRANT_FIELDS[kind][1]) or {}
    if isinstance(export, dict) and export:
        if len(export) != len(options):
            return _unresolved(
                f"export lists {len(export)} options, the corpus lists {len(options)}"
            )
        uid = option_uid(strain, kind, options.index(option))
        if not uid:
            return _unresolved("the export option has no design.uid")
        entry_id = uid_to_entry_id(uid)
        if not entry_id:
            return _unresolved(f"not a design.uid: {uid}")
        row = Ep2Entry.objects.filter(entry_id=entry_id).first()
        if row is None:
            return _unresolved(f"no row for {entry_id}")
        if row.category != expected_category:
            return _unresolved(
                f"{entry_id} is category {row.category}, expected {expected_category}"
            )
        return GrantResolution("resolved", row, RESOLVED_BY_UID)

    name = display_name(option)
    rows = list(Ep2Entry.objects.filter(name__iexact=name, category=expected_category))
    if not rows:
        return _unresolved(f"no {expected_category} row named {name!r}")
    if len(rows) > 1:
        return _unresolved(f"{len(rows)} {expected_category} rows named {name!r}")
    return GrantResolution("resolved", rows[0], RESOLVED_BY_NAME)
