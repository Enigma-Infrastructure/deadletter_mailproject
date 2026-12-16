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

from dataclasses import dataclass
from typing import Any, Callable, Iterable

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
    #: The node this one forked from, on its own page: the edge, walked in the direction that says
    #: where a branch came from. Empty when the node forks from nothing, or when the caller did not
    #: offer `sheet_history` a `node_url`.
    fork_url: str = ""
    #: The same, for the note attached to a save rather than for the save itself.
    note_url: str = ""
    #: A node, or the note above. `locked` nodes arrive as stubs: no title, no body. A node uses the
    #: `url` above for its own page, exactly as a state does.
    node_kind: str = ""
    #: The same thing said to a reader ("Mission log"). The token above is for code: a rail that
    #: printed it showed people a database value, `mission_log` and its underscore included.
    node_kind_label: str = ""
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


def _state_line(
    state, *, note: dict | None, url: str, note_url: str = "", names: dict[str, str] | None = None
) -> RailLine:
    events = events_for(state.changes, document=state.document, names=names)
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
        note_url=note_url,
        # The line's tie-breaker in the fiction's order is the note's, because the note is the only
        # part of a save the fiction knows about. A save with no note never reaches the dated group.
        sort_order=int(note.get("sort_order") or 0) if note else 0,
    )


def _node_line(node: dict, *, url: str = "", fork_url: str = "") -> RailLine:
    return RailLine(
        kind=NODE,
        key=(NODE, int(node.get("id") or 0)),
        url=url,
        fork_url=fork_url,
        node_kind=str(node.get("event_kind") or ""),
        node_kind_label=str(node.get("event_kind_label") or ""),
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
    and it keeps a hand-built `date` from colliding with a string in the same sort. Two lines that
    agree on all three are left in the order the caller supplied, which is states before nodes; a
    tie needs the same date *and* the same tie-breaker on two different rows, and the sort is
    stable, so the rail does not reshuffle itself between two reads.
    """
    return (str(line.when or ""), line.sort_order, line.key[1])


def _revision_of(node: dict[str, Any]) -> int | None:
    """The revision a node names, or None when it names none (or names one unreadably).

    A row is never dropped for having a revision this module cannot read: it stands on its own
    instead, which is the same treatment a note naming a save that is not here gets.
    """
    raw = node.get("revision")
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _note_priority(node: dict[str, Any]) -> tuple:
    """Which note is *the* note on a save when somebody wrote two.

    A dated note comes first, because being dated is what puts the save into the fiction's order,
    and a second note on the same save is more likely a comment on it than the intended marker.
    Then the date, the author's tie-breaker, and the row itself, so the choice is deterministic.
    """
    occurred = str(node.get("occurred_on") or "")
    return (0 if occurred else 1, occurred, int(node.get("sort_order") or 0), int(node.get("id") or 0))


def sheet_history(
    character: GeneratedCharacter,
    *,
    nodes: Iterable[dict[str, Any]] = (),
    state_url: Callable[[int], str] | None = None,
    node_url: Callable[[int], str] | None = None,
    names: dict[str, str] | None = None,
) -> dict[str, Any]:
    """One character's rail: the dated fiction, then the saves nobody has dated yet.

    `nodes` are this character's timeline entries, already serialized for the viewer -- a note is a
    node with a `revision`, and it is attached to the state it names rather than listed twice. The
    attach is a **slot**, not a filter: exactly one note becomes a save's own line (the dated one
    first, then by the author's tie-breaker), and every other node -- a second note on that save, a
    note naming a save that is not on this rail -- stands on its own. `state_url` builds the link to
    a state's own page and `node_url` the link to a node's, so a line can be opened rather than only
    looked at; without them the lines simply carry no link.
    """
    node_list = [dict(node) for node in (nodes or []) if isinstance(node, dict)]
    # D91: `names` is the table's index of design ids to names, handed in by the caller that has a
    # database. This service asks no question of the database itself, and the rail's own naming
    # runs through six rules and a fact reader -- so the answer travels down rather than being
    # fetched at each level.

    # The rail reads **every retained state, whole** -- this is the one unbounded read on the page,
    # and it is named rather than hidden. It cannot be narrowed to the fields the lines end up
    # showing: `_state_line` classifies each save through `events_for(state.changes,
    # document=state.document)`, and the deltas alone cannot tell an emptied collection from an
    # edited one, so the state itself is what the rules read. Every save is retained on purpose
    # (`SheetRevisionRetentionTests`), so this grows with the number of times a sheet was saved;
    # see play-layer.md's entry on the rail's cost for the options and who decides.
    states = list(
        character.sheet_revisions.select_related("saved_by").order_by("revision")
    )
    state_revisions = {state.revision for state in states}

    # Every node of this character must end up somewhere on the rail: attached to the save it
    # names, or standing on its own. Both halves of that matter, and each was a defect once --
    # a second note on one save overwrote the first, and a note naming a save that is not here
    # (pruned, or not written yet) matched nothing and so appeared nowhere at all. Somebody's
    # words do not get to be quietly absent because of which save they point at.
    grouped: dict[int, list[dict[str, Any]]] = {}
    detached: list[dict[str, Any]] = []
    for node in node_list:
        if node.get("character_id") != character.pk:
            # A node about another sheet is not this rail's line, and attaching it here would be
            # showing one character's history on another's page. This is an equality test, not a
            # fallback: a node whose `character_id` is *absent* is also not this rail's, because
            # the caller passes one character's entries and a missing id would otherwise put a
            # dossier-level node on whichever sheet was asked for first.
            continue
        revision = _revision_of(node)
        if revision is None:
            detached.append(node)
            continue
        grouped.setdefault(revision, []).append(node)

    notes: dict[int, dict[str, Any]] = {}
    for revision, group in grouped.items():
        if revision not in state_revisions:
            detached.extend(group)
            continue
        ordered = sorted(group, key=_note_priority)
        notes[revision] = ordered[0]
        detached.extend(ordered[1:])

    state_lines = [
        _state_line(
            state,
            note=notes.get(state.revision),
            url=state_url(state.revision) if state_url else "",
            note_url=(
                node_url(int(notes[state.revision]["id"]))
                if node_url and state.revision in notes and notes[state.revision].get("id")
                else ""
            ),
            names=names,
        )
        for state in states
    ]

    standalone = [
        _node_line(
            node,
            url=node_url(int(node["id"])) if node_url and node.get("id") else "",
            fork_url=node_url(int(node["fork_of"])) if node_url and node.get("fork_of") else "",
        )
        for node in detached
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
