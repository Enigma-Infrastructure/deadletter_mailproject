"""Reading a change report as events: the middle of ``deltas -> events -> narration``.

`sheet-lifecycle-model.md` settles the pipeline the timeline runs on. **Deltas** are mechanical and
the server computes them honestly, because it is the only side that sees both documents.
**Events** say what a delta means. **Narration** is the last step, and the only one a person
rewrites by hand -- which is what an anchor attached to a state is for.

The deltas are already stored on every accepted save (`SheetRevision.changes`) and they are
complete. The middle step is this module, and it is the only place in the server that decides what
a change *means*.

Three rules the module keeps:

* **Classification happens at read time, not at save time.** A stored change report is honest and
  complete, so a better rule re-reads old history better. Storing the classification would freeze
  whatever the rules said on the day of the save, and leave a sheet's past readable only through
  the vocabulary of the past.
* **Every delta is accounted for.** A rule takes the changes it explains; whatever is left becomes a
  plain fact rather than being dropped. A rail that quietly omits changes is a rail a reader cannot
  trust, and `SheetEvent.kind` is what tells a reader which kind of line they are looking at.
* **A name comes from data or not at all.** Design references resolve through the one resolver the
  summary and the renderer already share (`character_sync_service.design_name_by_key`), and a
  design this server cannot name is described as what it is ("a skill") rather than by its uid.

What the rules deliberately do **not** do is invent a block that does not exist. The model names
one narration ("gear removed while a stash block gained -> cached gear") that cannot fire yet,
because no stash block is written by anything; it is left out rather than guessed at.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from spacemarches.services.character_sync_service import design_name_by_uid

#: A rule read the change and said what it means.
MEANING = "meaning"
#: Nothing read this change; it is reported as the fact it is.
FACT = "fact"

#: ``pointBuy.<collection>.<uid>`` -- the shape of almost every delta a sheet save produces.
_COLLECTION_PATH = re.compile(r"^pointBuy\.(?P<collection>[A-Za-z]+)\.(?P<uid>.+)$")

#: The nine collections the builder owns, and what one entry is called in a sentence.
_COLLECTIONS: dict[str, str] = {
    "skills": "skill",
    "morphs": "morph",
    "egoTraits": "ego trait",
    "sleights": "sleight",
    "gear": "gear",
    "substrains": "sub-strain",
    "subStrains": "sub-strain",
    "expertTraining": "training",
    "motivations": "motivation",
    "reputations": "reputation",
}

#: Paths that are not a collection entry and read as themselves in the schema's own words.
_SIMPLE_PATHS: dict[str, str] = {
    "pointBuy.flexPoints": "flex points",
    "pointBuy.name": "the sheet's name",
    "pointBuy.packs": "the design packs it uses",
    "pointBuy.dependencyPacks": "the packs it depends on",
    "pointBuy.aptitudes": "aptitudes",
    "type": "the document type",
    "packs": "the packs it uses",
    "lifePath": "the source record",
}

#: The durable-state block, which `condition_service` owns rather than the builder. It is the
#: commonest non-builder change a sheet gets -- a scenario's wrap commits through it -- and none of
#: its paths may reach a reader as a path. An unrecognised key inside the block is named as the
#: block, not by its key: a key this module has not been told about is a key it cannot describe.
_STATE_PATHS: dict[str, str] = {
    "condition": "the character's condition",
    "since": "when the condition began",
    "instance": "the condition's instance",
    "note": "the condition's note",
    "reason": "why the condition changed",
    "updatedAt": "the condition's last change",
}

#: The aptitudes, in the short keys this server stores, said the way a reader says them.
_APTITUDES: dict[str, str] = {
    "cog": "Cognition",
    "int": "Intuition",
    "ref": "Reflexes",
    "sav": "Savoir-faire",
    "som": "Somatics",
    "wil": "Willpower",
}

_NOTHING = "—"


@dataclass(frozen=True)
class SheetEvent:
    """One line's worth of a state: what a rule made of it, or the fact nothing made anything of."""

    #: A stable slug for the rule that produced this ("mind_wiped", "sleeved_in", "changed").
    key: str
    #: A short badge for the line: "sleeved in", "raised", "changed".
    label: str
    #: The sentence a reader reads.
    detail: str
    #: The deltas this event accounts for. Never empty: an event explains something real.
    changes: tuple[dict[str, Any], ...] = ()
    #: MEANING when a rule read it, FACT when it is reported as itself.
    kind: str = MEANING

    @property
    def is_meaning(self) -> bool:
        return self.kind == MEANING


def _value(value: Any) -> str:
    """A delta's value in words. An absent side is a dash, not the word "None"."""
    if value is None or value == "":
        return _NOTHING
    if isinstance(value, dict):
        # A collection entry touched as a whole: say what it holds rather than "a dict".
        return ", ".join(f"{key} {value[key]}" for key in sorted(value)) or _NOTHING
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value) or _NOTHING
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _design_name(uid: Any, names: dict[str, str] | None = None) -> str:
    """The name of a design reference, or "" when this server cannot name it.

    D90 (2026-12-16): the uid goes to the resolver whole, not only its key, so this and the sheet
    answer from one place rather than two.

    D91 (2026-12-16): ``names`` is the table's index, handed down from the caller that has a
    database to read it from. Before this the rail named from the bundled export alone, so a
    corpus row read as "a trait" on the sheet and as "an unnamed trait" in the rail -- two surfaces
    of one character disagreeing about the same design. The index is threaded down the seven rules
    rather than fetched here, so this module stays free of the database.
    """
    return design_name_by_uid(str(uid), names=names) or ""


def _subject(uid: Any, collection: str, names: dict[str, str] | None = None) -> str:
    """What to call one collection entry: its name, or an honest description of it."""
    return _design_name(uid, names) or f"a {_COLLECTIONS.get(collection, 'entry')}"


def _describe_path(path: str, names: dict[str, str] | None = None) -> str:
    """A path in the schema's own words, for a change no rule read."""
    if path in _SIMPLE_PATHS:
        return _SIMPLE_PATHS[path]
    if path.startswith("state."):
        return _STATE_PATHS.get(path.split(".", 1)[1], "the character's state")
    match = _COLLECTION_PATH.match(path)
    if match:
        collection = match.group("collection")
        if collection == "aptitudes":
            # The short keys (cog, wil, ...) are named; anything else is *an aptitude* rather than
            # the key it arrived as. A design key printed raw is the uid-in-the-reader's-face this
            # module exists to avoid, and an unnamed aptitude is not a reason to make an exception.
            return _APTITUDES.get(str(match.group("uid")).lower(), "an aptitude")
        return f"{_subject(match.group('uid'), collection, names)} ({_COLLECTIONS.get(collection, collection)})"
    if path.startswith("lifePath."):
        return f"the source record ({path.split('.', 1)[1]})"
    return path or "the whole document"


def describe_change(change: dict[str, Any], names: dict[str, str] | None = None) -> str:
    """One delta as a fact: ``Fray: 30 -> 40``.

    Public because the rail shows unclassified changes to a reader, and a second implementation of
    "how a delta reads" is a second way for two surfaces to disagree about one save.
    """
    op = change.get("op")
    if op == "truncated":
        return "the report was too large to store in full"
    subject = _describe_path(str(change.get("path") or ""), names)
    if op == "added":
        return f"{subject}: gained {_value(change.get('after'))}"
    if op == "removed":
        return f"{subject}: lost {_value(change.get('before'))}"
    return f"{subject}: {_value(change.get('before'))} → {_value(change.get('after'))}"


def _under(changes: Sequence[dict], prefix: str) -> list[dict]:
    return [c for c in changes if str(c.get("path") or "").startswith(prefix)]


def _without(changes: Sequence[dict], claimed: Sequence[dict]) -> list[dict]:
    """The changes a rule did not take.

    By identity, not by equality: two deltas of the same shape (the same aptitude moved twice, a
    collection entry removed and re-added) are not the same delta, and dropping both because one
    was claimed would hide a change from the rail.
    """
    taken = {id(change) for change in claimed}
    return [change for change in changes if id(change) not in taken]


def _collection_of(change: dict) -> str | None:
    match = _COLLECTION_PATH.match(str(change.get("path") or ""))
    return match.group("collection") if match else None


def _uid_of(change: dict) -> str:
    match = _COLLECTION_PATH.match(str(change.get("path") or ""))
    return match.group("uid") if match else ""


# ---------------------------------------------------------------------------------------------
# The rules, in the order they get their turn. Each takes the changes still unclaimed and returns
# the events it read plus the changes it did not.
# ---------------------------------------------------------------------------------------------


def _rule_mind_wiped(changes, document, names=None):
    """Every ego trait gone, with none left standing: the model's word for it is a mind-wipe."""
    traits = _under(changes, "pointBuy.egoTraits")
    if not traits or any(c.get("op") != "removed" for c in traits):
        return [], changes
    point_buy = document.get("pointBuy") if isinstance(document, dict) else None
    if not isinstance(point_buy, dict):
        # Without the state there is no telling an emptied collection from an edited one -- both
        # are "entries removed" -- so this rule declines and the removals are reported as facts.
        # Claiming the wipe anyway would be the classifier putting words in the fiction's mouth.
        return [], changes
    if point_buy.get("egoTraits"):
        # Something is still there, so this was an edit and not a wipe. Say what was lost.
        return [], changes
    listed = ", ".join(_subject(_uid_of(c), "egoTraits", names) for c in traits)
    return [
        SheetEvent(
            key="mind_wiped",
            label="mind-wiped",
            detail=f"Mind-wiped — every ego trait gone ({listed}).",
            changes=tuple(traits),
        )
    ], _without(changes, traits)


def _rule_sleeved_in(changes, document, names=None):
    """A morph arrived: the model's own word for that is being sleeved into it."""
    added = [c for c in _under(changes, "pointBuy.morphs") if c.get("op") == "added"]
    if not added:
        return [], changes
    listed = ", ".join(_subject(_uid_of(c), "morphs", names) for c in added)
    return [
        SheetEvent(
            key="sleeved_in",
            label="sleeved in",
            detail=f"Sleeved into {listed}.",
            changes=tuple(added),
        )
    ], _without(changes, added)


def _rule_left_a_morph(changes, document, names=None):
    removed = [c for c in _under(changes, "pointBuy.morphs") if c.get("op") == "removed"]
    if not removed:
        return [], changes
    listed = ", ".join(_subject(_uid_of(c), "morphs", names) for c in removed)
    return [
        SheetEvent(
            key="left_morph",
            label="unsleeved",
            detail=f"Left {listed}.",
            changes=tuple(removed),
        )
    ], _without(changes, removed)


def _rule_skills(changes, document, names=None):
    """A skill's rating moved, or the skill itself arrived or left.

    All three belong here rather than in the catch-all: spending rez on a new skill is the most
    common thing a save does, and it is a headline ("Gained Athletics"), not a delta filed under
    the change list. Aptitudes are the opposite case and stay where they are -- they are laid down
    once at creation, so an aptitude *appearing* is an oddity, not an event worth a line.

    A `changed` skill whose sides are not numbers is left unclaimed and reported as the fact it is.
    """
    events = []
    claimed = []
    for change in _under(changes, "pointBuy.skills"):
        op = change.get("op")
        name = _subject(_uid_of(change), "skills", names)
        if op == "added":
            event = SheetEvent(
                key="skill_gained",
                label="gained",
                detail=f"Gained {name} ({_COLLECTIONS['skills']}).",
                changes=(change,),
            )
        elif op == "removed":
            event = SheetEvent(
                key="skill_lost",
                label="lost",
                detail=f"Lost {name} ({_COLLECTIONS['skills']}).",
                changes=(change,),
            )
        elif op == "changed" and isinstance(change.get("before"), (int, float)) and isinstance(
            change.get("after"), (int, float)
        ):
            rose = change["after"] > change["before"]
            event = SheetEvent(
                key="skill_raised" if rose else "skill_lowered",
                label="raised" if rose else "lowered",
                detail=(
                    f"{'Raised' if rose else 'Lowered'} {name} "
                    f"{change['before']} → {change['after']}."
                ),
                changes=(change,),
            )
        else:
            continue
        events.append(event)
        claimed.append(change)
    return events, _without(changes, claimed)


def _rule_aptitudes(changes, document, names=None):
    moved = [c for c in _under(changes, "pointBuy.aptitudes") if c.get("op") == "changed"]
    events = []
    for change in moved:
        key = str(change.get("path", "")).rsplit(".", 1)[-1]
        name = _APTITUDES.get(key.lower(), key.upper())
        events.append(
            SheetEvent(
                key="aptitude_moved",
                label="aptitude",
                detail=f"{name} {_value(change.get('before'))} → {_value(change.get('after'))}.",
                changes=(change,),
            )
        )
    return events, _without(changes, moved)


def _rule_collection_entries(changes, document, names=None):
    """Every other collection entry, one event per change, named where a name is available."""
    events = []
    claimed = []
    for change in changes:
        collection = _collection_of(change)
        if collection not in _COLLECTIONS or collection in {"skills", "morphs"}:
            continue
        if collection == "aptitudes":
            continue
        op = change.get("op")
        if op not in {"added", "removed", "changed"}:
            continue
        noun = _COLLECTIONS[collection]
        subject = _subject(_uid_of(change), collection, names)
        if op == "added":
            detail = f"Gained {subject} ({noun})."
            label = "gained"
        elif op == "removed":
            detail = f"Lost {subject} ({noun})."
            label = "lost"
        else:
            detail = f"{subject} ({noun}): {_value(change.get('before'))} → {_value(change.get('after'))}."
            label = "changed"
        events.append(SheetEvent(key=f"{collection}_{op}", label=label, detail=detail, changes=(change,)))
        claimed.append(change)
    return events, _without(changes, claimed)


_RULES = (
    _rule_mind_wiped,
    _rule_sleeved_in,
    _rule_left_a_morph,
    _rule_skills,
    _rule_aptitudes,
    _rule_collection_entries,
)


def events_for(
    changes: Iterable[dict[str, Any]] | None,
    *,
    document: Any = None,
    names: dict[str, str] | None = None,
) -> list[SheetEvent]:
    """A change report as events, most meaningful first, with every delta accounted for.

    ``document`` is the state the changes arrived at. The deltas alone cannot tell an emptied
    collection from an edited one -- both are "entries removed" -- so the rules that need to know
    read the state itself, which every snapshot has by definition. A rule that needs the state
    declines when it is not given one, rather than guessing.

    ``names`` is the table's index of design ids to names (D91). It is handed down, not fetched:
    this module asks no question of the database, and the caller that has one hands the answer in.
    """
    pending = [c for c in (changes or []) if isinstance(c, dict)]
    events: list[SheetEvent] = []
    for rule in _RULES:
        read, pending = rule(pending, document, names)
        events.extend(read)
    events.extend(
        SheetEvent(
            key=f"fact_{change.get('op') or 'changed'}",
            label="changed" if change.get("op") == "changed" else str(change.get("op") or "changed"),
            detail=describe_change(change, names),
            changes=(change,),
            kind=FACT,
        )
        for change in pending
    )
    return events


def summarise(events: Sequence[SheetEvent]) -> str:
    """One line for a rail entry: the meaning if there is any, otherwise the count of facts."""
    meanings = [e.detail for e in events if e.is_meaning]
    facts = len([e for e in events if not e.is_meaning])
    if meanings:
        head = " ".join(meanings[:2])
        return f"{head} (+{len(meanings) - 2} more)" if len(meanings) > 2 else head
    if facts:
        return f"{facts} change{'' if facts == 1 else 's'} to the sheet."
    return "Saved with nothing to report."
