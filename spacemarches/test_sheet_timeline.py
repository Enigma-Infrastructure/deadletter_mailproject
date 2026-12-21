"""The sheet record as a timeline anchor: markers you can trust and a change report.

The Timeline system tracks an evolving sheet. It cannot do that from a record whose
creation time moves every time the sheet is saved, or from a client's account of what
it changed, so this covers the two pieces of infrastructure it stands on:

* every accepted save advances ``revision`` and stamps ``revisedAt`` while leaving
  ``createdAt`` where it was;
* every accepted save reports the differences between the record as it was and the
  record as it now stands, as JSON paths with both sides of each change.

The classification -- what a morph swap *means*, which anchor it hangs from, how it is
worded for a reader -- is the timeline's work and deliberately absent from here.
"""
from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from spacemarches.models import GeneratedCharacter, SheetRevision
from spacemarches.services.point_buy_config_service import point_buy_config
from spacemarches.services.sheet_embed_service import diff_sheet_documents
from spacemarches.services.sheet_entry_service import live_document_of
from spacemarches.test_sheet_save import legacy_document

User = get_user_model()


def full_document(**overrides):
    """A document in the shape the server stores one in.

    Saving a *legacy* sheet reports the normalizer filling in the schema's defaults --
    18 changes on the first save of an old record, then quiet. That first report is
    true and worth seeing, so the "nothing changed" cases start from a document that
    is already normalized rather than pretending an old record is.

    D108 made the point-buy config the nineteenth of those defaults: the normalizer now
    states the server's config on every write, so a stored document carrying
    ``"config": {}`` -- which is what the export wrote before D108 -- is no longer a
    normalized one, and the four "nothing changed" pins here started failing on the
    first save of an untouched sheet (found by the whole-tree gate, §134.1). The fixture
    states the config the *server* states rather than a frozen copy of it: these pins are
    about nothing changing, and a hard-coded economics block would go stale the moment
    the ruleset moved.
    """
    document = legacy_document()
    document["pointBuy"].update(
        {
            "config": point_buy_config(),
            "currentStep": "background",
            "description": "h_",
            "egoTraits": {},
            "egoType": "i_Transhuman",
            "expertTraining": {},
            "fullName": "i_",
            "gear": {},
            "gender": "i_",
            "languages": [],
            "morphs": {},
            "motivations": {},
            "museName": "i_",
            "reputations": {},
            "skillPacks": {},
            "skills": {},
            "sleights": {},
            "substrains": {},
        }
    )
    # The character's name lives inside the build block, as the wire model has it.
    name = overrides.pop("name", None)
    if name is not None:
        document["pointBuy"]["name"] = name
    document.update(overrides)
    return document


class SheetRevisionMarkerTests(TestCase):
    """Markers a history can be sorted by."""

    def setUp(self):
        self.owner = User.objects.create_user(username="rev-owner", password="pw-rev-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={**legacy_document(), "createdAt": "2026-01-01T00:00:00.000"},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.url = reverse(
            "spacemarches:api_character_sheet", kwargs={"pk": self.character.pk}
        )

    def save(self, document):
        response = self.client.post(
            self.url, data=json.dumps(document), content_type="application/json"
        )
        self.character.refresh_from_db()
        return response

    def test_the_first_save_starts_the_revision_count(self):
        self.client.force_login(self.owner)
        self.save(legacy_document(name="i_First"))
        self.assertEqual(live_document_of(self.character)["revision"], 1)

    def test_every_save_advances_it(self):
        self.client.force_login(self.owner)
        self.save(legacy_document(name="i_First"))
        self.save(legacy_document(name="i_Second"))
        self.assertEqual(live_document_of(self.character)["revision"], 2)
        self.assertIn("revisedAt", live_document_of(self.character))

    def test_a_save_never_moves_creation_time(self):
        """The component stamps its own createdAt on every save; the record wins."""
        self.client.force_login(self.owner)
        self.save(
            {**legacy_document(name="i_Curi"), "createdAt": "2027-06-01T12:00:00.000"}
        )
        self.assertEqual(live_document_of(self.character)["createdAt"], "2026-01-01T00:00:00.000")

    def test_a_record_created_without_markers_gets_them(self):
        bare = legacy_document()
        bare.pop("createdAt", None)
        fresh = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Untimestamped",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=bare,
        )
        fresh_url = reverse("spacemarches:api_character_sheet", kwargs={"pk": fresh.pk})
        self.client.force_login(self.owner)
        posted = legacy_document(name="i_Now")
        posted.pop("createdAt", None)
        self.client.post(
            fresh_url,
            data=json.dumps(posted),
            content_type="application/json",
        )
        fresh.refresh_from_db()
        self.assertEqual(live_document_of(fresh)["revision"], 1)
        self.assertEqual(live_document_of(fresh)["createdAt"], fresh.created_at.isoformat())

    def test_the_response_carries_the_new_revision(self):
        self.client.force_login(self.owner)
        body = self.post_response(legacy_document(name="i_Rev"))
        self.assertEqual(body["revision"], 1)
        self.assertEqual(body["document"]["revision"], 1)

    def post_response(self, document):
        return json.loads(
            self.client.post(
                self.url, data=json.dumps(document), content_type="application/json"
            ).content
        )


class SheetChangeReportTests(TestCase):
    """A save reports what changed, not what the client says it changed."""

    def setUp(self):
        self.owner = User.objects.create_user(username="diff-owner", password="pw-diff-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=legacy_document(),
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.url = reverse(
            "spacemarches:api_character_sheet", kwargs={"pk": self.character.pk}
        )

    def post(self, document):
        response = self.client.post(
            self.url, data=json.dumps(document), content_type="application/json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        return json.loads(response.content)

    def test_a_changed_field_is_reported_with_both_sides(self):
        self.client.force_login(self.owner)
        document = legacy_document()
        document["pointBuy"]["flexPoints"] = 3
        body = self.post(document)
        changes = {entry["path"]: entry for entry in body["changes"]}
        self.assertIn("pointBuy.flexPoints", changes)
        self.assertEqual(changes["pointBuy.flexPoints"]["op"], "changed")
        self.assertEqual(changes["pointBuy.flexPoints"]["before"], 2)
        self.assertEqual(changes["pointBuy.flexPoints"]["after"], 3)

    def test_saving_an_unchanged_sheet_reports_nothing(self):
        """Revision moves; the character did not, so the report stays empty."""
        self.client.force_login(self.owner)
        self.character.raw_data = full_document()
        self.character.save(update_fields=["raw_data"])
        body = self.post(full_document())
        self.assertEqual(body["changes"], [])

    def test_a_field_that_was_added_is_reported_as_added(self):
        self.client.force_login(self.owner)
        document = legacy_document()
        document["pointBuy"]["expertTraining"] = {"sneak": 1}
        body = self.post(document)
        added = [entry["path"] for entry in body["changes"] if entry["op"] == "added"]
        self.assertIn("pointBuy.expertTraining", added)

    def test_the_revision_is_reported_even_when_nothing_changed(self):
        self.client.force_login(self.owner)
        self.character.raw_data = full_document()
        self.character.save(update_fields=["raw_data"])
        body = self.post(full_document())
        self.assertEqual(body["revision"], 1)
        self.assertEqual(body["changes"], [])

    def test_a_legacy_sheet_reports_its_normalization_once_then_goes_quiet(self):
        """The first save of an old record reports the defaults the schema fills in."""
        self.client.force_login(self.owner)
        first = self.post(legacy_document())
        self.assertTrue(first["changes"], "a legacy record should report its normalization")
        second = self.post(first["document"])
        self.assertEqual(second["changes"], [])


class DiffSheetDocumentsTests(SimpleTestCase):
    """The report on its own: paths, operations, and nothing inferred."""

    @staticmethod
    def paths(changes):
        return [(entry["path"], entry["op"]) for entry in changes]

    def test_nested_differences_report_the_full_path(self):
        changes = diff_sheet_documents(
            {"pointBuy": {"aptitudes": {"cog": 10}}},
            {"pointBuy": {"aptitudes": {"cog": 12}}},
        )
        self.assertEqual(self.paths(changes), [("pointBuy.aptitudes.cog", "changed")])

    def test_a_field_only_one_side_has(self):
        changes = diff_sheet_documents({"skills": {}}, {"skills": {"infiltration": 1}})
        self.assertEqual(self.paths(changes), [("skills.infiltration", "added")])
        changes = diff_sheet_documents({"skills": {"infiltration": 1}}, {"skills": {}})
        self.assertEqual(self.paths(changes), [("skills.infiltration", "removed")])

    def test_a_list_that_differed_is_one_fact(self):
        changes = diff_sheet_documents(
            {"pointBuy": {"languages": ["C", "J"]}},
            {"pointBuy": {"languages": ["C", "H"]}},
        )
        self.assertEqual(self.paths(changes), [("pointBuy.languages", "changed")])

    def test_a_replaced_block_is_reported_once(self):
        changes = diff_sheet_documents({"lifePath": {"a": 1}}, {"lifePath": ["gone"]})
        self.assertEqual(self.paths(changes), [("lifePath", "changed")])

    def test_save_bookkeeping_is_skipped(self):
        changes = diff_sheet_documents(
            {"revision": 1, "createdAt": "a", "revisedAt": "b", "pointBuy": {"flexPoints": 1}},
            {"revision": 2, "createdAt": "a", "revisedAt": "c", "pointBuy": {"flexPoints": 1}},
        )
        self.assertEqual(changes, [])

    def test_a_huge_change_is_bounded(self):
        before = {str(i): i for i in range(1200)}
        after = {str(i): i + 1 for i in range(1200)}
        changes = diff_sheet_documents(before, after, limit=10)
        self.assertEqual(len(changes), 11)
        self.assertEqual(changes[-1]["op"], "truncated")

    def test_identical_documents_report_nothing(self):
        document = {"type": "point-buy-exported", "pointBuy": {"flexPoints": 2}}
        self.assertEqual(diff_sheet_documents(document, dict(document)), [])


class SheetRevisionRetentionTests(TestCase):
    """Every accepted save is kept, because a timeline needs states to point at.

    The record is overwritten in place by each save, so these rows are the only place
    a past state survives -- and the only thing an anchor can name.
    """

    def setUp(self):
        self.owner = User.objects.create_user(username="hist-owner", password="pw-hist-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=full_document(),
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.url = reverse(
            "spacemarches:api_character_sheet", kwargs={"pk": self.character.pk}
        )
        self.client.force_login(self.owner)

    def post(self, document):
        response = self.client.post(
            self.url, data=json.dumps(document), content_type="application/json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        return json.loads(response.content)

    def revisions(self):
        return list(self.character.sheet_revisions.order_by("revision"))

    def test_a_save_is_kept_as_a_state(self):
        self.post(full_document(name="i_Once"))
        rows = self.revisions()
        self.assertEqual([row.revision for row in rows], [1])
        self.assertEqual(rows[0].document["pointBuy"]["name"], "i_Once")
        self.assertEqual(rows[0].saved_by, self.owner)

    def test_the_state_kept_is_the_state_the_save_left_behind(self):
        """Not the state it started from: the row is what the sheet became."""
        document = full_document(name="i_After")
        document["pointBuy"]["flexPoints"] = 3
        self.post(document)
        row = self.revisions()[0]
        self.assertEqual(row.document["pointBuy"]["flexPoints"], 3)
        self.character.refresh_from_db()
        self.assertEqual(row.document, live_document_of(self.character))

    def test_every_save_is_kept_in_order(self):
        self.post(full_document(name="i_First"))
        self.post(full_document(name="i_Second"))
        self.post(full_document(name="i_Third"))
        rows = self.revisions()
        self.assertEqual([row.revision for row in rows], [1, 2, 3])
        self.assertEqual(rows[2].document["pointBuy"]["name"], "i_Third")

    def test_a_save_that_changed_nothing_is_still_a_state(self):
        self.post(full_document())
        row = self.revisions()[0]
        self.assertEqual(row.changes, [])
        self.assertEqual(row.revision, 1)

    def test_the_state_carries_its_own_account_of_the_change(self):
        document = full_document()
        document["pointBuy"]["flexPoints"] = 3
        body = self.post(document)
        row = self.revisions()[0]
        self.assertEqual(row.changes, body["changes"])
        self.assertEqual(row.changes[0]["path"], "pointBuy.flexPoints")

    def test_a_refused_save_keeps_nothing(self):
        """A save that never happened must not leave a state claiming it did.

        The refusal is a 404 rather than a 403 because visibility is decided before
        ownership: a stranger is not told that someone else's private sheet exists.
        """
        outsider = User.objects.create_user(username="hist-outsider", password="pw-hist-99999")
        self.client.force_login(outsider)
        response = self.client.post(
            self.url, data=json.dumps(full_document()), content_type="application/json"
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.revisions(), [])

    def test_history_belongs_to_one_character(self):
        other = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Someone Else",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=full_document(),
            summary={"character_name": "Someone Else"},
        )
        self.post(full_document(name="i_Mine"))
        other_url = reverse("spacemarches:api_character_sheet", kwargs={"pk": other.pk})
        self.client.post(
            other_url, data=json.dumps(full_document(name="i_Theirs")), content_type="application/json"
        )
        self.assertEqual([row.revision for row in self.revisions()], [1])
        self.assertEqual(
            [row.revision for row in SheetRevision.objects.filter(character=other)], [1]
        )
        self.assertEqual(SheetRevision.objects.count(), 2)
