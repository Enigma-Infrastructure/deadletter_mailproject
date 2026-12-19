"""One design, several ids: what a merge leaves behind (D111, ``docs/mesh-app.md`` section 127.8).

A merge deletes a row and retires an id. The id is what a document states, so retiring one silently is
how a design becomes impossible to name; `record_alias` keeps it addressable instead, and `absorb` moves
the content across without overwriting what the survivor already says.

Both texts are kept, always. The corpus's description and the export's `system` are complementary rather
than duplicated (measured in section 122.1 and re-confirmed in 127.4), so a merge that chose one would
lose half the design. Where the merge *would* have to choose -- two different descriptions -- it stops:
`refusals` says why, and both the report and the apply ask it, so a dry run refuses exactly what an apply
would refuse (D92.1's lesson).

One exception, and it is a ruling rather than a rule. Measured on the sub-strains 2026-12-19, the two
rows' texts are **two variants of one text** -- the same opening, then they diverge partway -- and not
complementary halves: `Beast` and `Haunter` are prefixes of one another, `Architect`, `Stranger` and
`Xenomorph` agree for 319, 319 and 365 characters. So for that lane Ari ruled (2026-12-19, verbatim):
**the corpus's text wins**. `text_rule="corpus"` implements it, and it applies only when the two texts
are demonstrably one text (`one_text`) -- two rows that state two different designs still stop, because a
ruling about which of one text's variants wins is not a ruling about which of two designs is real. The text
the survivor stated is kept under `system["supersededDescription"]`, so the ruling is reversible and
nothing is destroyed.

The pairing *rules* -- which two rows are a pair, and which side survives -- belong to the command that
calls this (D111.1): they differ per lane, and this module deliberately knows nothing about lanes.
"""

from __future__ import annotations

from typing import Any, Iterable

from django.utils.html import strip_tags

from spacemarches.models import Ep2Entry, Ep2EntryAlias

#: The fields a merge may fill from the loser. `design_pack` is never among them: a merge combines two
#: ids for one design, and moving a row between packs is a different act with a different blast radius.
FILLABLE_FIELDS = ("description", "reference")

#: The keys `system` carries that are about the *import* rather than the design, and so are merged like
#: anything else -- named only so a reader knows they were considered.
SYSTEM_MERGE_NOTE = "keys the survivor did not have are taken from the merged row"

#: How many characters of the opening have to agree before two rows count as stating *one* text.
TEXT_MATCH_CHARS = 40

#: Where the text a survivor stated is kept when the corpus's text takes its place.
SUPERSEDED_KEY = "supersededDescription"


def _normalized(text: Any) -> str:
    return " ".join(str(text or "").split())


def _candidates(row: Ep2Entry) -> list[str]:
    """The texts a row states: its own field, and the export's HTML under `system` when it carries one.

    The export's own text is stored twice -- once flattened into `description`, once as HTML under
    `system["description"]` -- and the flattening can break a word (`<span>our</span>` after a `Y`
    becomes "Y our"). So both are offered and the comparison is made against the cleaner one.
    """
    out: list[str] = []
    field = _normalized(row.description)
    if field:
        out.append(field)
    raw = (row.system or {}).get("description")
    if raw:
        stripped = _normalized(strip_tags(str(raw)))
        if stripped:
            out.append(stripped)
    return out


def one_text(loser: Ep2Entry, survivor: Ep2Entry) -> bool:
    """True when the two rows state one text -- the same opening -- rather than two different designs."""
    for theirs in _candidates(loser):
        for mine in _candidates(survivor):
            if theirs[:TEXT_MATCH_CHARS] == mine[:TEXT_MATCH_CHARS]:
                return True
    return False


def corpus_text(row: Ep2Entry) -> str:
    """The export's own text for a row, preferring the HTML copy over the flattened field copy."""
    raw = (row.system or {}).get("description")
    if raw:
        stripped = _normalized(strip_tags(str(raw)))
        if stripped:
            return stripped
    return _normalized(row.description)


def refusals(loser: Ep2Entry, survivor: Ep2Entry, text_rule: str = "keep") -> list[str]:
    """Why these two rows must not be merged. Empty means safe.

    The report and the apply both ask this one function, so a report cannot promise a merge the apply
    would refuse -- the failure D92.1 found in the corpus lane, where the dry run answered a different
    question than the apply.
    """
    reasons: list[str] = []
    if loser.pk is None or survivor.pk is None:
        # A deleted instance loses its primary key, so `loser.aliases` and `pk`-based checks below would
        # raise rather than answer. Found by the pin for the re-run case, 2026-12-19: the docstring here
        # used to claim a re-run was a no-op, and the code did not do that. The honest statement is that
        # the pair no longer exists -- a re-run of the command re-reads the table and finds one row.
        reasons.append("the row is no longer in the table (already merged?)")
        return reasons
    if loser.pk == survivor.pk:
        reasons.append("a row cannot be merged into itself")
        return reasons
    mine = " ".join(str(survivor.description or "").split())
    theirs = " ".join(str(loser.description or "").split())
    if mine and theirs and mine != theirs:
        if text_rule == "corpus" and one_text(loser, survivor):
            pass  # Ruled on: the corpus's text wins for this lane (Ari, 2026-12-19).
        else:
            reasons.append("both rows state a description and they differ; a person picks which text is the design")
    if not loser.entry_id:
        reasons.append("the merged row has no id to retire")
    taken = Ep2EntryAlias.objects.filter(alias=loser.entry_id).exclude(entry_id=survivor.pk).first()
    if taken is not None:
        reasons.append(f"{loser.entry_id} already names {taken.entry.name!r}")
    if loser.aliases.exists():
        reasons.append("the merged row is itself a survivor of an earlier merge; its aliases would need moving")
    if Ep2Entry.objects.filter(entry_id=loser.entry_id).exclude(pk=loser.pk).exists():
        reasons.append(f"another row is stored under {loser.entry_id}")
    return reasons


def record_alias(entry: Ep2Entry, alias: str, note: str = "") -> Ep2EntryAlias:
    """Give this entry another id. An id that already names a different entry is refused, not moved."""
    text = str(alias or "").strip()
    if not text:
        raise ValueError("an alias needs an id")
    if entry.entry_id == text:
        raise ValueError(f"{entry.name!r} is already stored under that id")
    row, _made = Ep2EntryAlias.objects.get_or_create(alias=text, defaults={"entry": entry, "note": note})
    if row.entry_id != entry.pk:
        raise ValueError(f"{text} already names {row.entry.name!r}")
    return row


def absorb(loser: Ep2Entry, survivor: Ep2Entry, note: str = "", text_rule: str = "keep") -> dict[str, Any]:
    """Fill the survivor's gaps from the loser, record the loser's id, and delete the loser.

    Nothing is overwritten: a field the survivor already states keeps its value and only a gap is filled.
    A pair this would have to *choose* for is refused (`refusals`), and refused before anything is
    written, so a refusal changes nothing.

    `text_rule="corpus"` is the one exception, and it is a ruling rather than a rule: the corpus's text
    takes the survivor's place, the text the survivor stated is kept under `system["supersededDescription"]`,
    and it applies only when the two texts are one text (see `one_text`).
    """
    reasons = refusals(loser, survivor, text_rule=text_rule)
    if reasons:
        raise ValueError("; ".join(reasons))

    changed: dict[str, Any] = {}
    for field in FILLABLE_FIELDS:
        if not getattr(survivor, field) and getattr(loser, field):
            setattr(survivor, field, getattr(loser, field))
            changed[field] = "filled from the merged row"

    system = dict(survivor.system or {})
    gained = sorted(key for key in (loser.system or {}) if key not in system)
    if gained:
        for key in gained:
            system[key] = loser.system[key]
        changed["system"] = {"gained": gained}
    if text_rule == "corpus" and one_text(loser, survivor):
        ruled = corpus_text(loser)
        stated = survivor.description
        if ruled and _normalized(stated) != ruled:
            survivor.description = ruled
            changed["description"] = "the corpus's text (ruled 2026-12-19); the row's own text is kept under system[%r]" % SUPERSEDED_KEY
            if stated:
                system[SUPERSEDED_KEY] = stated
    survivor.system = system
    survivor.save()

    record_alias(survivor, loser.entry_id, note=note)
    changed["alias"] = loser.entry_id
    changed["deleted"] = {"entry_id": loser.entry_id, "name": loser.name}
    loser.delete()
    return changed


def merge_pair(
    loser: Ep2Entry,
    survivor: Ep2Entry,
    note: str = "",
    extra_aliases: Iterable[str] = (),
    text_rule: str = "keep",
) -> dict[str, Any]:
    """`absorb`, plus any further ids the pair knew the design by (a lane may have three).

    Re-running it on a pair already merged is refused with "the row is no longer in the table": the pair
    does not exist any more, and every check above is stated in terms of what is on disk rather than of
    what was done, so a re-run of the command finds one row where it looked for two rather than merging
    twice. An earlier docstring here claimed a silent no-op, which the code did not deliver.
    """
    reasons = refusals(loser, survivor, text_rule=text_rule)
    if reasons:
        raise ValueError("; ".join(reasons))
    changed = absorb(loser, survivor, note=note, text_rule=text_rule)
    aliases = [alias for alias in extra_aliases if str(alias or "").strip()]
    if aliases:
        changed["aliases"] = []
        for alias in aliases:
            record_alias(survivor, alias, note=note)
            changed["aliases"].append(alias)
    return changed
