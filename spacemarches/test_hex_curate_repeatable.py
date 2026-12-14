"""Curation sets the repeatability flag, and a flip changes nothing already recorded (D66).

D62 made `HexTile.is_repeatable` a flag and put the two rules that ask it in place
(`hex_submission_service._live_submission`, `hex_engine._mark_shared_tile`). It deliberately left the
**writer** out: whether a Storyteller may flip the flag on a node that is already placed, and what that
does to the attempts already standing on it, was an open ruling. §44.1 answered it — *"yes, the flag is
read live, so a Storyteller may make an existing node repeatable and nothing already recorded changes."*

So this slice is the writer, and the ruling has two halves that need two different kinds of pin:

* **The door.** The flag is a property of the node in the same way its tier and its state are, so it
  rides the node editor's own endpoint (`api_hex_tile_update` → `hex_edit_service.TILE_FIELDS`) rather
  than a second one. That is a claim about *where* the write lives, and the pins here hold it to one
  writer with a rule rather than a list of call sites.
* **Read live.** Flipping the flag must leave every row already written exactly as it was, and must
  change what may be attempted *from that moment on*. Both directions are pinned, because a pin that
  only checks "the old attempt survives" would pass on an implementation that had also cached the flag
  somewhere.
"""

from __future__ import annotations

import json
import pathlib
import re

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from spacemarches.hex_views import _board_payload
from spacemarches.models import HexParticipant, HexTile, HexTileClaim, HexTileSubmission
from spacemarches.services import hex_edit_service, hex_engine, hex_submission_service

User = get_user_model()

FIRST_LINK = "https://discord.com/channels/111/222/333"
SECOND_LINK = "https://discord.com/channels/111/222/444"

ROOT = pathlib.Path("C:/Users/ariwi/Projects/deadletter_mailproject/spacemarches")


def post_json(client, url, payload):
    response = client.post(url, data=json.dumps(payload), content_type="application/json")
    return response.status_code, response.json()


class RepeatableCurationFixture(TestCase):
    """One `goals_map` board, radius 3: the centre open, a Storyteller and a stranger."""

    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.stranger = User.objects.create_user(username="stranger", password="pw")
        self.player = User.objects.create_user(username="player", password="pw")
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, created_by=self.owner, title="Curation"
        )
        self.participant = HexParticipant.objects.create(
            session=self.session, display_name="A-Wiz", user=self.player
        )
        self.centre = HexTile.objects.get(session=self.session, q=0, r=0)
        self.assertEqual(self.centre.state, "open", "the fixture's premise moved")

        self.owner_client = Client()
        self.owner_client.force_login(self.owner)
        self.stranger_client = Client()
        self.stranger_client.force_login(self.stranger)

    # -------- helpers --------

    def tile_url(self):
        return reverse(
            "spacemarches:api_hex_tile_update", kwargs={"code": self.session.code}
        )

    def flip(self, value, client=None):
        """Flip the flag through the **node editor's own door** — the only writer there is.

        The write goes over HTTP, so this process's `self.centre` is stale the moment it returns —
        and the two readers take the flag off the tile *instance* they are handed, not off a fresh
        read (that is how every caller in the app passes it, so it is the honest shape here too).
        Refreshing after the flip is what a real caller gets for free by re-fetching the node, and
        without it these tests would be measuring the fixture rather than the rule.
        """
        result = post_json(
            client or self.owner_client,
            self.tile_url(),
            {"q": self.centre.q, "r": self.centre.r, "is_repeatable": value},
        )
        self.centre.refresh_from_db()
        return result

    def flag(self):
        self.centre.refresh_from_db()
        return self.centre.is_repeatable

    def mark(self, q=0, r=0):
        return hex_engine.claim_or_knockout_tile(self.session, self.participant, q, r)

    def document(self, link, tile=None):
        return hex_submission_service.submit_evidence(
            self.session, self.participant, tile or self.centre, link=link
        )

    def evidence_rows(self, tile=None):
        return HexTileSubmission.objects.filter(
            tile=tile or self.centre, kind=HexTileSubmission.KIND_EVIDENCE
        )

    def board_as_player(self):
        """The board as a **non-Storyteller** reads it, fog off."""
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        request.session = {}
        return _board_payload(request, self.session)

    def tile_row(self, board=None):
        board = board or self.board_as_player()
        return next(row for row in board["tiles"] if row["q"] == 0 and row["r"] == 0)


# --------------------------------------------------------------------------
# The door: a Storyteller may flip it, nobody else may, and it is a real boolean
# --------------------------------------------------------------------------


class TheWriterTests(RepeatableCurationFixture):
    def test_a_storyteller_makes_a_placed_node_repeatable(self):
        """The item that was missing. A node that is already on the board can be made repeatable
        after the fact — which is the ruling, and the reason the flag lives in the node editor."""
        self.assertFalse(self.flag(), "a built node starts one-shot")
        status, payload = self.flip(True)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertTrue(self.flag(), "the flag did not reach the row")
        # The answer reads the node back out of the board payload, so the editor that just saved can
        # redraw from the answer alone (the same rule D26 taught this endpoint).
        self.assertTrue(payload["tile"]["is_repeatable"])
        answered = next(
            row for row in payload["board"]["tiles"] if (row["q"], row["r"]) == (0, 0)
        )
        self.assertTrue(answered["is_repeatable"])

    def test_a_storyteller_may_turn_it_back_off(self):
        self.flip(True)
        status, payload = self.flip(False)
        self.assertEqual(status, 200)
        self.assertFalse(self.flag())

    def test_a_non_storyteller_is_refused_and_nothing_is_written(self):
        status, payload = self.flip(True, client=self.stranger_client)
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "Only the board's Storyteller may do that.")
        self.assertFalse(self.flag())

    def test_an_archived_board_refuses_the_flip(self):
        """Archiving freezes a board. The flag is a node property and the node editor is refused on an
        archived board, so the flip is refused with it — the same 400 its sibling fields answer."""
        self.session.archived_at = timezone.now()
        self.session.save(update_fields=["archived_at"])
        status, payload = self.flip(True)
        self.assertEqual(status, 400)
        self.assertIn("archived", payload["error"])
        self.assertFalse(self.flag())

    def test_a_value_that_is_not_a_boolean_is_refused(self):
        """**`isinstance(True, int)` is true in Python**, so a check that only asked for an integer
        would accept `1`. A flag that can be written as "yes", 1 or true will eventually be read as a
        string somewhere and mean something else, so the door takes booleans and nothing else.

        The int case is named first because it is the one a plausible implementation gets wrong.
        """
        for value in (1, 0, "true", "yes", None, [], {}):
            with self.subTest(value=value):
                status, payload = self.flip(value)
                self.assertEqual(status, 400, f"{value!r} was accepted")
                self.assertEqual(payload["error"], "Repeatable must be true or false.")
                self.assertFalse(self.flag(), f"{value!r} reached the row")

    def test_the_flag_reaches_a_player_as_well_as_the_storyteller(self):
        """A rule of the node, not a secret of it: it rides the base payload beside the band and
        `clearance_required`, so it is not fogged. A **locked** node still carries it to a
        non-Storyteller — the fog hides what is on the node, not what may be done with it."""
        self.flip(True)
        self.centre.state = "locked"
        self.centre.save(update_fields=["state"])
        row = self.tile_row()
        self.assertTrue(row["locked"], "the fixture's premise moved: the node is not fogged")
        self.assertTrue(row["is_repeatable"])


# --------------------------------------------------------------------------
# Read live: the ruling's second half
# --------------------------------------------------------------------------


class NothingAlreadyRecordedChangesTests(RepeatableCurationFixture):
    def test_a_live_submission_already_standing_stays_standing(self):
        """A flip leaves the row exactly as it was: same row, same state, still live. Nothing is
        rewritten, rejected or deleted — which is what *"nothing already recorded changes"* means."""
        self.mark()
        submission = self.document(FIRST_LINK)
        before = (submission.pk, submission.state)
        self.flip(True)
        submission.refresh_from_db()
        self.assertEqual((submission.pk, submission.state), before)
        self.assertEqual(self.evidence_rows().count(), 1)

    def test_a_standing_mark_stays_standing(self):
        self.mark()
        claim = HexTileClaim.objects.get(tile=self.centre, participant=self.participant)
        self.flip(True)
        claim.refresh_from_db()
        self.assertIsNone(claim.retracted_at, "the flip retracted a mark it should not touch")
        self.assertEqual(
            HexTileClaim.objects.filter(tile=self.centre).standing().count(), 1
        )

    def test_the_door_opens_from_the_moment_of_the_flip(self):
        """The other half, and the one that proves the flag is read **live** rather than cached: the
        node refused a second document while it was one-shot, and takes one the instant it is
        repeatable — with no rebuild, no re-fetch and no other change."""
        self.mark()
        self.document(FIRST_LINK)
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.document(SECOND_LINK)
        self.assertIn("already documented", str(caught.exception))

        self.flip(True)
        self.document(SECOND_LINK)
        self.assertEqual(self.evidence_rows().count(), 2)

    def test_turning_it_off_closes_the_door_again_without_taking_anything_back(self):
        """Symmetric to the above, and the pair is the point: the flag is read at the moment of the
        attempt. A node made one-shot again refuses the *next* attempt and keeps the two it has."""
        self.flip(True)
        self.mark()
        self.document(FIRST_LINK)
        self.document(SECOND_LINK)
        self.assertEqual(self.evidence_rows().count(), 2)

        self.flip(False)
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.document(
                "https://discord.com/channels/111/222/555"
            )
        self.assertIn("already documented", str(caught.exception))
        self.assertEqual(
            self.evidence_rows().count(), 2, "the flip deleted a recorded attempt"
        )


# --------------------------------------------------------------------------
# The rules, pinned as rules
# --------------------------------------------------------------------------


class TheFlagHasOneWriterAndIsAlwaysReadLiveTests(TestCase):
    """D63 pinned `.locked` and D65 pinned `.standing()` this way, for the same reason: a rule that has
    to be remembered at every call site is a rule that will be forgotten at the next one.

    Two rules are worth pinning statically here, and neither is expressible as a behaviour because
    both are about *absence*:

    * **One writer.** Every assignment to the flag outside its own definition is the node editor's
      door. A second writer would mean a node whose repeatability has two answers depending on which
      endpoint you asked.
    * **One receiver.** Every read is `tile.is_repeatable`. A read off a submission or a claim would be
      a copy of the flag taken at write time, and *"read live"* would quietly stop being true.
    """

    def module_sources(self):
        for path in list(ROOT.glob("*.py")) + list((ROOT / "services").glob("*.py")):
            if path.name.startswith("test_") or "migrations" in path.parts:
                continue
            yield path, path.read_text(encoding="utf-8")

    def test_the_flag_has_exactly_one_writer(self):
        """Named by **file**, not by line number: the rule is that there is one write site and it is
        the node editor's door, and a pin that quoted the line number would fail on the next comment
        added above it while the rule it stands for was still true."""
        writers = set()
        for path, source in self.module_sources():
            for match in re.finditer(r'\["is_repeatable"\]\s*=|\.is_repeatable\s*=\s*(?!models\.)', source):
                writers.add(path.name)
        self.assertEqual(
            writers,
            {"hex_edit_service.py"},
            f"a second writer appeared: {sorted(writers)}",
        )
        # …and the door must actually admit the field. A write site the endpoint's own field list
        # refuses is dead code, and the pin above would still be green while the writer was
        # unreachable — which is exactly the mutation this assertion was added to catch.
        self.assertIn("is_repeatable", hex_edit_service.TILE_FIELDS)

    def test_the_flag_is_never_read_off_a_cached_copy(self):
        """Every read is off a **tile**. The failure this catches is a read off a row that snapshots
        the flag — `submission.is_repeatable`, `claim.is_repeatable` — which is how *"read live"* would
        quietly stop being true.

        `HexTile` is in the set because two comments name the column in prose — the model's own `Meta`
        and `_live_submission` both say *"unless the node is repeatable"* and name `HexTile.is_repeatable`
        as the other table's column. Prose naming the column is not a read.
        """
        receivers = set()
        for path, source in self.module_sources():
            for match in re.finditer(r"(\w+)\.is_repeatable\b", source):
                receivers.add(match.group(1))
        self.assertIn("tile", receivers)
        copies = receivers - {"tile", "HexTile"}
        self.assertEqual(
            copies, set(), f"the flag is read off something that is not a tile: {sorted(copies)}"
        )

    def test_no_other_row_carries_a_copy_of_the_flag(self):
        """The column is declared once, on `HexTile`. A second declaration would be the cached copy
        the rule above forbids, wearing a model field's clothes."""
        declarations = []
        for path, source in self.module_sources():
            declarations += re.findall(r"^\s*is_repeatable\s*=\s*models\.", source, re.M)
        self.assertEqual(len(declarations), 1)


class TheDrawerOffersTheControlTests(TestCase):
    """The page is where the writer is reachable from, and the template is the only place that fact
    lives — there is no browser in this suite (the same source pin D64b used for the rail)."""

    def source(self):
        return (ROOT / "templates" / "spacemarches" / "simulspace_hex.html").read_text(
            encoding="utf-8"
        )

    def test_the_node_editor_offers_the_toggle(self):
        source = self.source()
        editor = source[source.index("function tileEditorHtml") :]
        editor = editor[: editor.index("\n  }")]
        self.assertIn("hex-edit-repeatable", editor)
        self.assertIn("tile.is_repeatable", editor, "the box is not set from the payload")

    def test_saving_the_node_sends_the_flag(self):
        source = self.source()
        save = source[source.index("function saveTile") :]
        save = save[: save.index("\n  }")]
        self.assertIn("hex-edit-repeatable", save)
        self.assertIn("is_repeatable: repeatable.checked", save)
