"""The drawer's buttons and its dispatch table must agree (D61).

A static pin, and the cheapest thing that catches the class of bug it was written for: **a button
nobody wired up**. The rail's dispatch used to be `if chart-submit … else submitEvidence`, so a
*third* button filed evidence and nothing said so — found by adding the third button, which is the
only way that shape ever gets found.

It reads the **template**, so it pins the *wiring* and not the behaviour: it cannot tell you that a
handler does the right thing, only that every button has one and every handler has a button. The
browser check covers the rest, and it is not a substitute — it only runs when someone remembers, and
it only runs on the paths someone happens to click.
"""
from __future__ import annotations

import re
from pathlib import Path

from django.test import SimpleTestCase

TEMPLATE = (
    Path(__file__).resolve().parent / "templates" / "spacemarches" / "simulspace_hex.html"
)


class PaneWiringTests(SimpleTestCase):
    """The drawer's own two wiring tables, read from the template that ships them."""

    def setUp(self):
        self.source = TEMPLATE.read_text(encoding="utf-8")

    def test_every_rail_action_button_has_a_handler(self):
        """The three submission verbs. The button side and the handler side must be the *same set*:
        a button with no handler is a dead control, and a handler with no button is a stale branch."""
        emitted = set(re.findall(r'data-rail-action="([^"]+)"', self.source))
        handled = set(re.findall(r'"([a-z-]+)":\s*submit[A-Za-z]+', self.source))
        self.assertTrue(emitted, "the template emits no rail actions — the fixture moved")
        self.assertEqual(
            emitted - handled,
            set(),
            "a button the drawer renders has no handler; it would fall through to something else",
        )
        self.assertEqual(
            handled - emitted,
            set(),
            "a handler the drawer never calls — dead code, or a button that was renamed",
        )

    def test_the_rail_dispatch_has_no_fallthrough(self):
        """**The shape is the guarantee.** A chain of `else submitX` is how the third button came to
        file evidence, so the absence of that shape is pinned as well as the sets."""
        self.assertIn(
            "RAIL_ACTIONS[railAction]",
            self.source,
            "the dispatch must go through the table, so an unknown button does nothing",
        )
        for handler in ("submitChart", "submitEvidence", "submitSuggestion"):
            self.assertNotIn(
                "else " + handler,
                self.source,
                f"a bare `else {handler}` is a fallthrough: an unwired button would file it",
            )

    def test_every_tile_action_button_is_handled(self):
        """The other family — the drawer's own `data-action` buttons. That chain was already
        explicit and named, and this pins it: a new button with no branch would simply do nothing,
        which is the quiet version of the same bug."""
        emitted = set(re.findall(r'data-action="([^"]+)"', self.source))
        handled = set(re.findall(r'action === "([a-z-]+)"', self.source))
        self.assertTrue(emitted, "the template emits no tile actions — the fixture moved")
        self.assertEqual(
            emitted - handled,
            set(),
            "a button the drawer renders has no branch in the handler",
        )
