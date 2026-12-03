"""A character's history as lines: the retained states and the authored nodes, in one rail.

`sheet-lifecycle-model.md` settles the shape this reads:

* **every save is retained as a state** (`SheetRevision`), so history exists without anyone typing
  it in;
* **anchors are rows** (`DossierTimelineEvent`), and the one an author attaches to a save is what
  that save *meant* -- a note like "1 rez" or "skyworm ate my leg";
* **there is no single authoritative clock.** A state has a wall clock (`created_at`, the audit
  trail) and the fiction has authored dates (`occurred_on`). They are shown side by side and never
  substituted for one another.

So a rail has two groups, and which one a line lands in is decided by whether the **fiction** has
dated it, not by when the row was written:

* **dated** -- nodes and notes that carry an `occurred_on`, in the order the author set: the
  fiction's chronology. A state whose note is dated is in this group at that date, which is how a
  save enters the story.
* **undated** -- the saves nobody has written a line about, newest last, so the group reads forward
  the way a change log does.

Nothing here decides who may look: clearance is asked once, by the service that owns the door
(`sheet_embed_service.sheet_visibility`), and nodes arrive already serialized by
`clearance_service.serialize_timeline_event`. That is deliberate -- a viewer passed into this module
would be a second copy of an authorization rule, and two copies disagree.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Sequence

from spacemarches.models import GeneratedCharacter
from spacemarches.services.sheet_event_service import SheetEvent, events_for, summarise

#: The most undated saves shown before the rail says how many it is not showing. A sheet saved
#: forty times is forty lines that mostly mean "still working on it"; a stated count is honest,
#: a silent omission would not be.
UNDATED_LIMIT = 12

STATE = "state"
NODE = "node"


@dataclass(frozen=True)
class RailLine:
    """One line on the rail: a retained save, or an authored node."""

    kind: str
    #: Stable identity for a template's keys: ("state", 7) or ("node", 3).
    key: tuple[str, int]
    #: A save. `events` is the classification of its change report, `note` is the node attached to
    #: it (None when nobody has written one), and `url` is the state's own page.
    revision: int | None = None
    saved_at: Any = None
    saved_by: str = ""
    events: tuple[SheetEvent, ...] = ()
    summary: str = ""
    url: str = ""
    note: dict[str, Any] | None = None
    #: A node, or the note above. `locked` nodes arrive as stubs: no title, no body.
    node_kind: str = ""
    title: str = ""
    body_html: str = ""
    occurred_on: Any = None
    sort_order: int = 0
    locked: bool = False
    redaction_label: str = ""
    fork_of: int | None = None

    @property
    def is_state(self) -> bool:
        return self.kind == STATE

    @property
    def meanings(self) -> list[SheetEvent]:
        return [event for event in self.events if event.is_meaning]

    @property
    def facts(self) -> list[SheetEvent]:
        return [event for event in self.events if not event.is_meaning]

    @property
    def dated(self) -> bool:
        """Whether the *fiction* has dated this line. A save is dated by its note, not by itself."""
        if self.is_state:
            return bool(self.note and self.note.get("occurred_on"))
        return bool(self.occurred_on)

    @property
    def when(self) -> Any:
        """The date this line sits at in the fiction, or None when the fiction has not dated it."""
        if self.is_state:
            return self.note.get("occurred_on") if self.note else None
        return self.occurred_on


def _state_line(state, *, note: dict | None, url: str) -> RailLine:
    events = events_for(state.changes, document=state.document)
    saved_by = getattr(state.saved_by, "username", "") or ""
    return RailLine(
        kind=STATE,
        key=(STATE, state.pk),
        revision=state.revision,
        saved_at=state.created_at,
        saved_by=saved_by,
        events=tuple(events),
        summary=summarise(events),
        url=url,
        note=note,
        # The line's tie-breaker in the fiction's order is the note's, because the note is the only
        # part of a save the fiction knows about. A save with no note never reaches the dated group.
        sort_order=int(note.get("sort_order") or 0) if note else 0,
    )


def _node_line(node: dict) -> RailLine:
    return RailLine(
        kind=NODE,
        key=(NODE, int(node.get("id") or 0)),
        node_kind=str(node.get("event_kind") or ""),
        title=str(node.get("title") or ""),
        body_html=str(node.get("body_html") or ""),
        occurred_on=node.get("occurred_on"),
        sort_order=int(node.get("sort_order") or 0),
        locked=bool(node.get("locked")),
        redaction_label=str(node.get("redaction_label") or ""),
        fork_of=node.get("fork_of"),
    )


def _order_key(line: RailLine) -> tuple:
    """Fiction order: the date the author set, then their tie-breaker, then insertion.

    The date is compared as text because that is what arrives -- the serializer writes ISO dates --
    and it keeps a hand-built `date` from colliding with a string in the same sort.
    """
    return (str(line.when or ""), line.sort_order, line.key[1])


def sheet_history(
    character: GeneratedCharacter,
    *,
    nodes: Iterable[dict[str, Any]] = (),
    state_url: Callable[[int], str] | None = None,
) -> dict[str, Any]:
    """One character's rail: the dated fiction, then the saves nobody has dated yet.

    `nodes` are this character's timeline entries, already serialized for the viewer -- a note is a
    node with a `revision`, and it is attached to the state it names rather than listed twice.
    `state_url` builds the link to a state's own page; without it the lines simply carry no link.
    """
    node_list = [dict(node) for node in (nodes or []) if isinstance(node, dict)]
    notes = {
        int(node["revision"]): node
        for node in node_list
        if node.get("revision") is not None and node.get("character_id") == character.pk
    }

    states = list(
        character.sheet_revisions.select_related("saved_by").order_by("revision")
    )
    state_lines = [
        _state_line(
            state,
            note=notes.get(state.revision),
            url=state_url(state.revision) if state_url else "",
        )
        for state in states
    ]

    standalone = [
        _node_line(node)
        for node in node_list
        if node.get("revision") is None and node.get("character_id") == character.pk
    ]

    dated = sorted(
        [line for line in state_lines + standalone if line.dated],
        key=_order_key,
    )
    # The undated group is what the fiction has not dated: the authored nodes first, then the saves
    # nobody has written a line about, newest last so it reads forward like the change log it is.
    undated_nodes = sorted([line for line in standalone if not line.dated], key=_order_key)
    undated_states = [line for line in state_lines if not line.dated]
    undated = undated_nodes + undated_states[-UNDATED_LIMIT:]
    # Only saves are ever dropped: an authored node is somebody's words, and a cap on saves must
    # not be a way to lose one.
    hidden = len(undated_states) - min(len(undated_states), UNDATED_LIMIT)
    return {
        "character": character,
        "dated": dated,
        "undated": undated,
        "hidden": hidden,
        "undated_nodes": undated_nodes,
        "state_count": len(states),
        "note_count": sum(1 for line in state_lines if line.note),
        "node_count": len(standalone),
        "latest_revision": states[-1].revision if states else None,
    }


def rail_counts(history: dict[str, Any]) -> str:
    """One line for a card: what the rail holds, in plain words."""
    states = history.get("state_count") or 0
    notes = history.get("note_count") or 0
    nodes = history.get("node_count") or 0
    if not (states or notes or nodes):
        return "Nothing recorded yet"
    parts = [f"{states} saved state{'' if states == 1 else 's'}"]
    if notes:
        parts.append(f"{notes} noted")
    if nodes:
        parts.append(f"{nodes} rail entr{'y' if nodes == 1 else 'ies'}")
    return " · ".join(parts)
