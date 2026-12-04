"""The graph beside the rail: one node, the path it branched from, and the paths off it.

`sheet-lifecycle-model.md` settles that **relationships are edges and the network is historical**:
a fork is not a copy of a character, it is a node pointing at the node it diverges from, and the
whole of it is the `parent` link on `DossierTimelineEvent`. `timeline-read-path.md` §7 put the graph
out of *that* pass's scope and named it as its own; this is that pass's read model.

Three things it is deliberately not:

* **Not a tree renderer.** It answers "what does this node sit under, and what came off it" -- one
  level down, one chain up. Drawing a whole ancestry is a canvas, and this is a page.
* **Not a second authorization rule.** Whether a node's existence is the viewer's to know is
  `clearance_service.timeline_event_readable`, the same function the rail asks, and whether its
  words are readable is `serialize_timeline_event`, which turns a sealed node into a stub. A node
  the viewer may not know about is *absent* from every list here, and nothing says it was there.
* **Not a walker of things that are not edges.** Throughlines are a kind, not a link: nothing on the
  model says which nodes share one, so nothing here invents a thread out of a shared title. A
  throughline gets a page like any node and no traversal, which is honest about what the data says.

The walk is bounded twice, for the two things that can go wrong with data a person typed: a chain
longer than `MAX_ANCESTRY` stops and **says so** rather than silently truncating (the rail counts
what it is not showing, for the same reason), and a cycle `parent` links back into stops the walk
with `cycle` set, so a loop cannot hang a page. The console excludes self-parenting but nothing
excludes a ring of three.
"""
from __future__ import annotations

from typing import Any, Callable

from spacemarches.models import DossierTimelineEvent

from .clearance_service import serialize_timeline_event, timeline_event_readable

#: How far up a chain of forks this will walk. The same bound `Situation.chain` keeps for the same
#: reason: a parent link is authored data, and a page must not be able to walk it forever.
MAX_ANCESTRY = 32


def anchor_family(
    event: DossierTimelineEvent,
    request,
    viewer=None,
    *,
    render: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """One node, its ancestry, and its branches -- each already cleared for this viewer.

    ``ancestors`` is nearest first, so a reader meets the node it branched from before the node
    *that* branched from. ``branches`` is one level down: the paths that fork off this one, each of
    which has a page of its own to walk onward from. ``truncated`` and ``cycle`` say when the walk
    stopped early, because a reader is owed the difference between "this is the whole path" and
    "this is as far as I went".
    """
    anchor = serialize_timeline_event(event, request, viewer, render=render)

    ancestors: list[dict[str, Any]] = []
    seen = {event.pk}
    truncated = False
    cycle = False
    node = event.parent
    steps = 0
    while node is not None:
        if node.pk in seen:
            # A ring: two nodes pointing at each other, or three, or a node pointing at itself
            # through a chain. The link is real and the walk cannot honour it, so it stops.
            cycle = True
            break
        if steps >= MAX_ANCESTRY:
            # The cap bounds *steps taken*, not lines listed: a chain of nodes this viewer cannot
            # read is walked through too, and it must not cost a query each for as long as a
            # hostile row can make it.
            truncated = True
            break
        steps += 1
        seen.add(node.pk)
        if timeline_event_readable(node, request, viewer):
            # An unreadable node is walked *through*, not listed: its own existence is not this
            # viewer's to know, and the nodes above it still are. Nothing here reports a gap --
            # a hidden line is absent, the same as it is on the rail.
            ancestors.append(serialize_timeline_event(node, request, viewer, render=render))
        node = node.parent

    branches = [
        serialize_timeline_event(branch, request, viewer, render=render)
        for branch in event.branches.select_related("character", "parent").order_by(
            "occurred_on", "sort_order", "id"
        )
        if timeline_event_readable(branch, request, viewer)
    ]

    return {
        "anchor": anchor,
        "ancestors": ancestors,
        "branches": branches,
        "truncated": truncated,
        "cycle": cycle,
    }
