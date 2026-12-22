"""D115: an erratum is a version of a compendium entry, not of a sheet line. Brief section 135.

Ari, 2026-12-20: *"Errata is specifically regarding compendium data across game version. Multiple
character sheet revisions should be part of the timeline tracking/forks."* and *"Replace (using a
similar timeline tracking for the compendium data)."*

The pins below ask the **entry** and the **page**, not the service's bookkeeping: a revision that
exists but does not change what the entry says is not a correction, and a version trail nobody can
read is not a trail. The one property carried over from D94's model is the one Ari's `SheetRevision`
already had -- a correction that changes no field is still a version, because the note may be the
whole of it.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import DesignPack, Ep2Entry, Ep2EntryRevision
from spacemarches.services.entry_version_service import (
    REVISABLE_FIELDS,
    history_of,
    revise_entry,
    state_of,
    version_of,
)

User = get_user_model()

ORIGINAL = "<p>Actioneers are fixers, brokers, and deal-makers.</p>"
CORRECTED = "<p>Actioneers are fixers, brokers, and deal-makers. They work alone.</p>"


class EntryRevisionTests(TestCase):
    def setUp(self) -> None:
        self.pack = DesignPack.objects.create(
            name="Version Pack", slug="version-pack", is_official=True, is_public=True
        )
        self.entry = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="version-pack",
            entry_id="version-pack:actioneer",
            name="Actioneer",
            entry_type="aptitude-template",
            category="aptitude_template",
            description=ORIGINAL,
            reference="Eclipse Phase Second Edition p. 45",
            system={"corpus": {"cost": "2"}},
        )
        self.author = User.objects.create_user(username="version-author", password="pw-version-12345")

    def test_an_untouched_entry_has_no_versions(self):
        """Version 0 is "the export's own text", which is what every entry starts as."""
        self.assertEqual(version_of(self.entry), 0)
        self.assertEqual(history_of(self.entry), [])
        self.assertEqual(
            state_of(self.entry),
            {
                "name": "Actioneer",
                "description": ORIGINAL,
                "reference": "Eclipse Phase Second Edition p. 45",
                "system": {"corpus": {"cost": "2"}},
            },
        )

    def test_a_correction_replaces_the_entrys_text(self):
        """Replace, not supersede-and-join: the entry reads its active version with no lookup."""
        revise_entry(self.entry, fields={"description": CORRECTED}, note="the book adds a clause")
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.description, CORRECTED)

    def test_a_correction_appends_a_version_with_both_sides_of_the_change(self):
        revision = revise_entry(
            self.entry, fields={"description": CORRECTED}, note="the book adds a clause", author=self.author
        )
        self.assertEqual(revision.version, 1)
        self.assertEqual(revision.note, "the book adds a clause")
        self.assertEqual(revision.author, self.author)
        self.assertEqual(revision.state["description"], CORRECTED)
        self.assertEqual(
            revision.changes,
            [{"path": "description", "op": "changed", "before": ORIGINAL, "after": CORRECTED}],
        )

    def test_a_version_states_only_the_revisable_fields(self):
        """An id, the pack, and the visibility flags are not text a book can correct."""
        revision = revise_entry(self.entry, fields={"name": "Actioneer (revised)"}, note="rename")
        self.assertEqual(sorted(revision.state), sorted(REVISABLE_FIELDS))
        self.assertNotIn("entry_id", revision.state)
        self.assertNotIn("pack", revision.state)
        self.assertNotIn("is_storyteller_only", revision.state)

    def test_a_field_the_erratum_does_not_name_is_left_alone(self):
        revise_entry(self.entry, fields={"reference": "Eclipse Phase Second Edition p. 46"}, note="page")
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.reference, "Eclipse Phase Second Edition p. 46")
        self.assertEqual(self.entry.description, ORIGINAL)
        self.assertEqual(self.entry.name, "Actioneer")

    def test_a_field_that_is_not_revisable_is_refused(self):
        with self.assertRaises(ValueError):
            revise_entry(self.entry, fields={"entry_id": "version-pack:elsewhere"}, note="move it")

    def test_a_correction_that_changes_nothing_is_still_a_version(self):
        """The property `SheetRevision` already has: the note may be the whole of the correction."""
        revision = revise_entry(self.entry, fields={"name": "Actioneer"}, note="confirmed against the 2026 printing")
        self.assertEqual(revision.changes, [])
        self.assertEqual(revision.version, 1)
        self.assertEqual(version_of(self.entry), 1)

    def test_versions_accumulate_and_the_one_before_stays_readable(self):
        revise_entry(self.entry, fields={"description": CORRECTED}, note="first")
        revise_entry(self.entry, fields={"description": ORIGINAL}, note="second")
        self.assertEqual(version_of(self.entry), 2)
        versions = history_of(self.entry)
        self.assertEqual([v.version for v in versions], [2, 1])
        # The newest is what the entry says; the one before still holds what it said.
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.description, ORIGINAL)
        self.assertEqual(versions[1].state["description"], CORRECTED)

    def test_a_version_is_a_snapshot_and_goes_with_the_entry(self):
        """`state` is written, not derived -- and the FK is CASCADE, so a version has no meaning
        without its entry. The merge lane deletes `Ep2Entry` rows (D111), and its whole point is
        that the surviving row keeps the text."""
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="rename")
        self.assertEqual(Ep2EntryRevision.objects.get(version=1).state["name"], "Actioneer II")
        # The state does not follow the entry after a later edit: it is what *this* version said.
        revise_entry(self.entry, fields={"name": "Actioneer III"}, note="rename again")
        self.assertEqual(Ep2EntryRevision.objects.get(version=1).state["name"], "Actioneer II")
        self.entry.delete()
        self.assertEqual(Ep2EntryRevision.objects.count(), 0)


class TheErratumDoorTests(TestCase):
    def setUp(self) -> None:
        self.pack = DesignPack.objects.create(
            name="Door Pack", slug="door-pack", is_official=True, is_public=True
        )
        self.entry = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="door-pack",
            entry_id="door-pack:actioneer",
            name="Actioneer",
            entry_type="aptitude-template",
            category="aptitude_template",
            description=ORIGINAL,
            reference="Eclipse Phase Second Edition p. 45",
            system={},
        )
        self.reader = User.objects.create_user(username="door-reader", password="pw-door-reader-1")
        self.storyteller = User.objects.create_user(
            username="door-storyteller", password="pw-door-storyteller-1", is_st=True
        )
        self.url = reverse("spacemarches:compendium_entry_erratum", kwargs={"entry_id": self.entry.entry_id})

    def _post(self, user, **data):
        self.client.force_login(user)
        payload = {"name": self.entry.name, "reference": self.entry.reference, "description": ORIGINAL}
        payload.update(data)
        return self.client.post(self.url, payload)

    def test_a_reader_who_is_not_the_play_layer_is_refused(self):
        response = self._post(self.reader, note="I think it says something else", description=CORRECTED)
        self.assertEqual(response.status_code, 403)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.description, ORIGINAL)
        self.assertEqual(Ep2EntryRevision.objects.count(), 0)

    def test_a_storyteller_corrects_the_entry_and_a_version_lands(self):
        response = self._post(self.storyteller, note="the book adds a clause", description=CORRECTED)
        self.assertEqual(response.status_code, 302)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.description, CORRECTED)
        revision = Ep2EntryRevision.objects.get()
        self.assertEqual(revision.version, 1)
        self.assertEqual(revision.author, self.storyteller)
        self.assertEqual(revision.note, "the book adds a clause")

    def test_an_erratum_without_a_note_is_refused(self):
        """The note is the erratum's own text: a version nobody can explain is not a correction."""
        response = self._post(self.storyteller, note="", description=CORRECTED)
        self.assertEqual(response.status_code, 302)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.description, ORIGINAL)
        self.assertEqual(Ep2EntryRevision.objects.count(), 0)

    def test_an_entry_the_writer_cannot_see_is_a_404(self):
        hidden = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="door-pack",
            entry_id="door-pack:hidden",
            name="Hidden",
            entry_type="aptitude-template",
            category="aptitude_template",
            is_storyteller_only=True,
            system={},
        )
        url = reverse("spacemarches:compendium_entry_erratum", kwargs={"entry_id": hidden.entry_id})
        self.client.force_login(self.reader)
        response = self.client.post(url, {"name": "Hidden", "description": "", "reference": "", "note": "x"})
        self.assertEqual(response.status_code, 404)


class TheVersionTrailOnThePageTests(TestCase):
    def setUp(self) -> None:
        self.pack = DesignPack.objects.create(
            name="Page Pack", slug="page-pack", is_official=True, is_public=True
        )
        self.entry = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="page-pack",
            entry_id="page-pack:actioneer",
            name="Actioneer",
            entry_type="aptitude-template",
            category="aptitude_template",
            description=ORIGINAL,
            reference="Eclipse Phase Second Edition p. 45",
            system={},
        )
        self.storyteller = User.objects.create_user(
            username="page-storyteller", password="pw-page-storyteller-1", is_st=True
        )
        self.reader = User.objects.create_user(username="page-reader", password="pw-page-reader-1")
        self.url = reverse("spacemarches:compendium_detail", kwargs={"entry_id": self.entry.entry_id})

    def test_an_unrevised_entry_says_so_and_offers_the_door_to_the_play_layer(self):
        self.client.force_login(self.storyteller)
        body = self.client.get(self.url).content.decode("utf-8")
        self.assertIn("No erratum has touched this entry.", body)
        self.assertIn("Correct this entry", body)

    def test_the_trail_shows_the_note_and_the_change(self):
        revise_entry(self.entry, fields={"description": CORRECTED}, note="the book adds a clause", author=self.storyteller)
        self.client.force_login(self.storyteller)
        body = self.client.get(self.url).content.decode("utf-8")
        self.assertIn("v1", body)
        self.assertIn("the book adds a clause", body)
        self.assertIn("page-storyteller", body)
        self.assertIn("description", body)

    def test_a_reader_sees_the_trail_and_not_the_door(self):
        revise_entry(self.entry, fields={"description": CORRECTED}, note="the book adds a clause", author=self.storyteller)
        self.client.force_login(self.reader)
        body = self.client.get(self.url).content.decode("utf-8")
        self.assertIn("the book adds a clause", body)
        self.assertNotIn("Correct this entry", body)
