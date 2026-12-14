"""The pane's fog question, and the payload fact that makes it a question (D63).

Two pins of two different kinds, and the difference is the point.

The **behavioural** one is the answer. On a fogged tile the payload's `locked` flag is
viewer-relative — `state == "locked" and not viewer_is_storyteller` — so a player is told the tile is
locked and the Storyteller who can see through the fog is told it is not, while the tile's own `state`
is the same for both. A pane that asks `locked` is asking *"is this hidden from me?"* while the server
answers *"is this ground fogged?"* and does not care who is looking. Those two questions agree for
every player, which is why the bug survived: it is a Storyteller-only lie.

The **static** one is a shape, and it is the weaker kind. Nothing on this box executes the pane's
JavaScript, so the only automated check available is against the template's text. It is written as a
rule rather than as an expected string — no function may read the viewer-relative flag except the two
that draw what this viewer can see — because a test asserting a particular condition would pass on a
condition in a dead branch. This one fails on the next gate-writer who reaches for `tile.locked`, and
that is not hypothetical: the rule was already written down in `canChartHere`'s own comment, and the
function added beside it (D61's `canSuggestHere`) copied three of its four exclusions and missed the
fog. A rule in a comment is not a rule the next function inherits.
"""
from __future__ import annotations

import re
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase, TestCase

from spacemarches.hex_views import _board_payload
from spacemarches.models import HexTile
from spacemarches.services import hex_engine

User = get_user_model()

TEMPLATE = (
    Path(__file__).resolve().parent / "templates" / "spacemarches" / "simulspace_hex.html"
)


def tile_at(payload, q, r):
    """One tile's row out of a board payload, or a failure that says which tile was missing."""
    for row in payload["tiles"]:
        if row["q"] == q and row["r"] == r:
            return row
    raise AssertionError("the payload has no tile at (%s, %s)" % (q, r))


def _script_regions(source):
    """Only the `<script>` bodies, so the HTML around them cannot be read as a function's tail."""
    return "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script>", source, re.S))


def _function_spans(source):
    """`{name: body}` for every top-level function in the pane's script.

    Top-level ones are indented exactly two spaces, so a nested function (four or more) stays inside
    its parent's span — which is the answer wanted in both places this is used.
    """
    starts = list(re.finditer(r"^  function ([A-Za-z_$][\w$]*)\s*\(", source, re.M))
    spans = {}
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(source)
        spans[match.group(1)] = source[match.start():end]
    return spans


def _without_comments(body):
    """Drop line comments: the *reasons* live there and legitimately name the flag being avoided.

    A `//` inside a string (a URL) is dropped too, which weakens a scan that removes text and can
    therefore only miss, never invent.
    """
    return "\n".join(re.sub(r"//.*$", "", line) for line in body.splitlines())


class FogIsViewerRelativeTests(TestCase):
    """The answer the pane has to key on: `locked` is not the fog, it is the fog *as you see it*."""

    def setUp(self):
        self.session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3)
        # Staff is one of the four ways to hold Storyteller authority, and the one that does not
        # depend on this board, which keeps the fixture about the payload and not about seats.
        self.steward = User.objects.create_user(
            username="fog-steward", password="pw", is_staff=True
        )

    def _payload(self, user):
        request = RequestFactory().get("/spacemarches/hex/")
        request.session = {}  # a factory request has no session; the payload reads it for access
        request.user = user
        return _board_payload(request, self.session)

    def _frontier(self):
        return {(tile.q, tile.r) for tile in hex_engine.frontier_tiles(self.session)}

    def test_the_fixture_premise_is_fogged_ground_away_from_the_centre(self):
        # Asserted first and loudly, so a drift in what a fresh board looks like fails here saying so
        # rather than three assertions later saying something confusing (the lesson in §39.4).
        open_tiles = [
            (tile.q, tile.r)
            for tile in HexTile.objects.filter(session=self.session)
            if tile.state != "locked"
        ]
        self.assertEqual(open_tiles, [(0, 0)], "a fresh goals_map board should disclose the centre")
        fogged = HexTile.objects.get(session=self.session, q=-2, r=0)
        self.assertEqual(fogged.state, "locked")
        self.assertEqual(fogged.ring, 2)

    def test_a_storyteller_sees_the_fogged_tile_as_unlocked_and_a_player_as_locked(self):
        """**The divergence.** Same tile, same payload builder, two viewers, two answers."""
        by_player = tile_at(self._payload(AnonymousUser()), -2, 0)
        by_storyteller = tile_at(self._payload(self.steward), -2, 0)
        self.assertTrue(by_player["locked"], "a player must see fogged ground as locked")
        self.assertFalse(
            by_storyteller["locked"],
            "a Storyteller sees through the fog — that is what the flag means",
        )

    def test_the_tiles_own_state_is_the_same_for_both_viewers(self):
        """Which is why the pane tests `state`: the tile's fog is not a matter of who is looking, and
        this is the field the server's refusal is actually about."""
        by_player = tile_at(self._payload(AnonymousUser()), -2, 0)
        by_storyteller = tile_at(self._payload(self.steward), -2, 0)
        self.assertEqual(by_player["state"], "locked")
        self.assertEqual(by_storyteller["state"], "locked")

    def test_a_fogged_tile_joins_the_front_line_once_a_mark_discloses_the_ring(self):
        """The board the browser check was on, rebuilt — and the other half of the trap.

        Being on the front line does not make a fogged tile suggestible, so `isFrontier` can never be
        the whole gate. On a fresh board the line stops at ring 1 and this tile is not on it; once the
        ring is in the clear, the fog beyond it *is* the line and the server still refuses it. That is
        why the pane needs the tile's own state and not just the frontier.
        """
        self.assertNotIn((-2, 0), self._frontier(), "a fresh board's line stops at ring 1")
        HexTile.objects.filter(session=self.session, ring=1).update(state="open")
        self.assertIn(
            (-2, 0),
            self._frontier(),
            "the adjacency discovery clears ring 1 and puts the ring-2 fog on the line",
        )


class PaneAsksTheTileNotTheViewerTests(SimpleTestCase):
    """The rule, read from the template, because nothing else on this box executes the pane.

    Both halves are needed for the pair to mean anything: the negative one (nobody reads the flag)
    passes just as well when the positive one (every policy function tests the tile's state) has been
    *deleted*, which is the quiet way to break this.
    """

    #: The two that draw what this viewer can see. Reading the flag is correct for them.
    VIEW_ONLY = {"buildSvg", "renderDrawer"}

    #: Every function that decides what the pane offers, and must ask the tile's question.
    POLICY = ("claimVerb", "claimButtonHtml", "canChartHere", "canSuggestHere")

    def setUp(self):
        self.source = TEMPLATE.read_text(encoding="utf-8")
        self.spans = _function_spans(_script_regions(self.source))

    def test_the_fixture_moved_if_the_pane_has_no_script(self):
        self.assertTrue(self.spans, "no top-level functions were found in the template's script")

    def test_every_policy_function_tests_the_tiles_own_state(self):
        for name in self.POLICY:
            self.assertIn(name, self.spans, "%s is gone — the fixture moved" % name)
            self.assertRegex(
                _without_comments(self.spans[name]),
                r'tile\.state\s*(===|!==)\s*"locked"',
                "%s no longer asks the tile's question, so a Storyteller is offered a control the "
                "server refuses (D63)" % name,
            )

    def test_only_the_drawing_functions_read_the_viewer_relative_flag(self):
        readers = sorted(
            name for name, body in self.spans.items() if ".locked" in _without_comments(body)
        )
        self.assertEqual(
            readers,
            sorted(self.VIEW_ONLY),
            "a policy function read the viewer-relative flag. It is `state == \"locked\" and not "
            "viewer_is_storyteller`, so it is *false* for the Storyteller on fogged ground while the "
            "server refuses on the tile's state regardless — ask `tile.state` instead (D63)",
        )

    def test_a_refusal_message_is_never_gated_on_the_status(self):
        """`postJson` parses the body whatever the status, and every refusal on that endpoint sends
        `{"ok": false, "error": "<the reason>"}` at 400 — so requiring `res.ok` for the message threw
        away the one word that explains the refusal."""
        self.assertNotRegex(
            self.source,
            r"res\.ok\s*&&\s*data\.error",
            "the server's own refusal reason must reach the log, not be swallowed by a generic line",
        )
