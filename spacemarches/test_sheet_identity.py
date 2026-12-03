"""One character, one sheet -- whatever saved it and whoever was signed in at the time.

Two ways one record became two, both found by reading the dev database rather than by a failing
test. First, a draft saved anonymously before the browser signed in was left behind when the same
draft was imported as an owned sheet: same ``external_id``, two rows, two hub pages -- the second
named after whatever the builder called the draft. Second, a record with no ``external_id`` at
all could not be matched by its next save, so the builder minted a fresh id and Django met a
stranger; that is what happened to the life-path character opened in MeshNet, which is why the
duplicate arrived named ``i_<something>`` in MeshNet's own naming.

A hub that arrives with a draft arrives with the claim, and a record always carries an identity
the builder can quote back. Both are asserted here, along with the limit: none of this reaches a
record that already has an owner.
"""
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from spacemarches.models import CharacterDossier, GeneratedCharacter
from spacemarches.services.dossier_service import ensure_dossier_for_character
from spacemarches.services.character_sync_service import (
    ensure_external_id,
    save_generated_character,
    save_unclaimed_character,
)

User = get_user_model()


def life_path(marker=1, name="Lightbringer"):
    """A document that survives storage verbatim, so a test can tell two saves apart.

    Life-path payloads skip the point-buy normalizer, which is also why they are the honest
    fixture for this: the reported duplicate was a life-path character opened in MeshNet.
    """
    return {"lifePath": {"name": name}, "marker": marker}


class SheetIdentityTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="identity-owner", password="pw-id-12345")
        self.other = User.objects.create_user(username="identity-other", password="pw-id-12345")

    def browser_session(self):
        """A detached session, standing in for the browser that saved the draft."""
        return SessionStore()

    def character_lifepath(self, name="Lightbringer"):
        """A completed life-path sheet, the shape the duplicate was reported from."""
        record, _ = save_generated_character(
            self.owner,
            character_name=name,
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(name=name),
        )
        return record

    def owned(self, user=None, **kwargs):
        kwargs.setdefault("character_name", "Lightbringer")
        kwargs.setdefault("source_system", GeneratedCharacter.SOURCE_LIFE_PATH)
        kwargs.setdefault("raw_data", life_path())
        return save_generated_character(user or self.owner, **kwargs)


class AnonymousDraftAdoptionTests(SheetIdentityTestCase):
    def test_the_draft_a_browser_saved_is_adopted_rather_than_twinned(self):
        draft, created = save_unclaimed_character(
            self.browser_session(),
            external_id="draft-abc",
            character_name="i_Curi",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(marker=1, name="i_Curi"),
        )
        self.assertTrue(created)
        self.assertIsNone(draft.user_id)
        hub = draft.dossier
        self.assertIsNotNone(hub)
        self.assertIsNone(hub.user_id)

        owned, created_again = self.owned(
            external_id="draft-abc",
            character_name="i_Curi",
            raw_data=life_path(marker=2, name="i_Curi"),
        )

        # One row, not two, and the later save is the one that stands.
        self.assertFalse(created_again)
        self.assertEqual(owned.pk, draft.pk)
        self.assertEqual(owned.user_id, self.owner.pk)
        self.assertEqual(owned.raw_data["marker"], 2)
        self.assertEqual(GeneratedCharacter.objects.filter(external_id="draft-abc").count(), 1)

    def test_the_hub_that_came_with_the_draft_comes_with_the_claim(self):
        draft, _ = save_unclaimed_character(
            self.browser_session(),
            external_id="draft-hub",
            character_name="i_Glorpo",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(name="i_Glorpo"),
        )
        self.owned(external_id="draft-hub", character_name="i_Glorpo")

        draft.refresh_from_db()
        self.assertEqual(draft.dossier_id, CharacterDossier.objects.get().pk)
        self.assertEqual(draft.dossier.user_id, self.owner.pk)
        # No second hub was made for one character.
        self.assertEqual(CharacterDossier.objects.count(), 1)
        self.assertEqual(draft.dossier.generated_characters.count(), 1)

    def test_a_draft_that_predates_provisioning_gains_a_claimable_hub(self):
        draft, _ = save_unclaimed_character(
            self.browser_session(),
            external_id="draft-old",
            character_name="Old Draft",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(name="Old Draft"),
        )
        CharacterDossier.objects.filter(pk=draft.dossier_id).delete()
        draft.refresh_from_db()
        self.assertIsNone(draft.dossier_id)

        owned, created_again = self.owned(external_id="draft-old", character_name="Old Draft")
        self.assertFalse(created_again)
        self.assertEqual(owned.dossier_id is not None, True)
        self.assertEqual(owned.dossier.user_id, self.owner.pk)

    def test_a_derived_identity_is_not_a_claim_ticket(self):
        """The identity we derive from a row is a name, not proof: it can be counted to.

        It is literally the record's pk, so accepting it for adoption would let any signed-in
        visitor claim any unclaimed record by trying 1, 2, 3. The record stays unclaimed, and
        the saver gets a row of their own instead of somebody else's.
        """
        unclaimed = GeneratedCharacter.objects.create(
            user=None,
            character_name="Ryker Hendrix",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(name="Ryker Hendrix"),
        )
        GeneratedCharacter.objects.filter(pk=unclaimed.pk).update(
            external_id=f"sm-{unclaimed.pk}"
        )
        unclaimed.refresh_from_db()

        mine, created = self.owned(
            user=self.other, external_id=unclaimed.external_id, character_name="Ryker Hendrix"
        )
        self.assertTrue(created)
        self.assertNotEqual(mine.pk, unclaimed.pk)
        unclaimed.refresh_from_db()
        self.assertIsNone(unclaimed.user_id)

    def test_the_owner_quoting_their_own_derived_identity_still_updates_it(self):
        """The duplicate fix stands: ownership is what matches a derived identity, not adoption."""
        record, _ = self.owned(external_id="", character_name="Lightbringer")
        self.assertEqual(record.external_id, f"sm-{record.pk}")

        again, created = self.owned(
            external_id=record.external_id, character_name="Lightbringer", raw_data=life_path(marker=3)
        )
        self.assertFalse(created)
        self.assertEqual(again.pk, record.pk)
        again.refresh_from_db()
        self.assertEqual(again.raw_data["marker"], 3)
        self.assertEqual(
            GeneratedCharacter.objects.filter(external_id=record.external_id).count(), 1
        )

    def test_an_owned_record_is_never_adopted_by_quoting_its_id(self):
        # An id somebody can quote is not a claim on a record that already has an owner.
        mine, _ = self.owned(user=self.other, external_id="theirs-1", character_name="Not Yours")
        theirs, created = self.owned(external_id="theirs-1", character_name="Mine")

        self.assertTrue(created)
        self.assertNotEqual(theirs.pk, mine.pk)
        mine.refresh_from_db()
        self.assertEqual(mine.user_id, self.other.pk)
        self.assertEqual(theirs.user_id, self.owner.pk)
        self.assertEqual(GeneratedCharacter.objects.filter(external_id="theirs-1").count(), 2)


class UnmatchableRecordTests(SheetIdentityTestCase):
    def test_a_record_saved_without_an_identity_gets_one(self):
        record, _ = self.owned(external_id="")
        self.assertEqual(record.external_id, f"sm-{record.pk}")

    def test_the_identity_read_back_updates_the_same_record(self):
        # The life-path case: saved once with no id, opened in MeshNet, saved again. The second
        # save quotes the id Django gave it and lands on the same sheet.
        record, _ = self.owned(external_id="")
        again, created = self.owned(
            external_id=record.external_id, raw_data=life_path(marker=2)
        )

        self.assertFalse(created)
        self.assertEqual(again.pk, record.pk)
        self.assertEqual(again.raw_data["marker"], 2)
        self.assertEqual(GeneratedCharacter.objects.count(), 1)
        self.assertEqual(CharacterDossier.objects.count(), 1)

    def test_an_anonymous_draft_is_given_an_identity_too(self):
        draft, _ = save_unclaimed_character(
            self.browser_session(),
            external_id="",
            character_name="i_Curi",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(name="i_Curi"),
        )
        self.assertEqual(draft.external_id, f"sm-{draft.pk}")

    def test_an_identity_that_arrived_is_left_alone(self):
        record = GeneratedCharacter.objects.create(
            user=self.owner, character_name="Kept", external_id="client-1", raw_data={}
        )
        self.assertEqual(ensure_external_id(record), "client-1")
        record.refresh_from_db()
        self.assertEqual(record.external_id, "client-1")


class DedupeCommandTests(SheetIdentityTestCase):
    """The cleanup for twins written before the fix: a report first, and careful about what it removes.

    The twin it removes is somebody's draft, so the command has to be able to say no: content that
    differs means the unclaimed row may be the newer save, and a row touched in the last day may
    still be a live browser's draft. Both refusals are asserted, because a destructive command
    that only knows how to delete is not one to run against a real database.
    """

    def twin_pair(self, *, marker=1, twin_marker=None, age_hours=48):
        """An owned sheet and the unclaimed twin an older version of the code would leave behind."""
        twin, _ = save_unclaimed_character(
            self.browser_session(),
            external_id="twin-1",
            character_name="i_Curi",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(marker=marker if twin_marker is None else twin_marker, name="i_Curi"),
        )
        keeper = GeneratedCharacter.objects.create(
            user=self.owner,
            external_id="twin-1",
            character_name="i_Curi",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data=life_path(marker=marker, name="i_Curi"),
        )
        # The owned row brings its own hub, which is what the duplicated pairs in the dev database
        # look like: one character with two sheets and two doors.
        keeper_hub = ensure_dossier_for_character(keeper)
        stamp = timezone.now() - timedelta(hours=age_hours)
        GeneratedCharacter.objects.filter(pk__in=[twin.pk, keeper.pk]).update(updated_at=stamp)
        CharacterDossier.objects.filter(pk__in=[twin.dossier_id, keeper_hub.pk]).update(updated_at=stamp)
        return keeper, twin, keeper_hub

    def run_command(self, *args):
        out = io.StringIO()
        call_command("dedupe_character_sheets", *args, stdout=out)
        return out.getvalue()

    def test_the_report_removes_nothing(self):
        keeper, twin, keeper_hub = self.twin_pair()
        output = self.run_command()
        self.assertIn("would remove", output)
        self.assertTrue(GeneratedCharacter.objects.filter(pk=twin.pk).exists())
        self.assertEqual(CharacterDossier.objects.count(), 2)

    def test_apply_removes_the_twin_and_the_hub_it_left_empty(self):
        keeper, twin, keeper_hub = self.twin_pair()
        twin_hub = twin.dossier_id
        output = self.run_command("--apply")

        self.assertIn("removed", output)
        self.assertFalse(GeneratedCharacter.objects.filter(pk=twin.pk).exists())
        self.assertTrue(GeneratedCharacter.objects.filter(pk=keeper.pk).exists())
        # The character keeps its own door; only the draft's spare one goes.
        keeper.refresh_from_db()
        self.assertEqual(keeper.dossier_id, keeper_hub.pk)
        self.assertTrue(CharacterDossier.objects.filter(pk=keeper_hub.pk).exists())
        self.assertFalse(CharacterDossier.objects.filter(pk=twin_hub).exists())

    def test_a_twin_holding_different_content_is_left_for_a_person(self):
        # The unclaimed row saved later than the owned one: it may be the newer draft, and a
        # cleanup that silently picks a winner is a cleanup that loses somebody's work.
        keeper, twin, _hub = self.twin_pair(marker=1, twin_marker=9)
        self.run_command("--apply")
        self.assertTrue(GeneratedCharacter.objects.filter(pk=twin.pk).exists())

    def test_a_recent_twin_is_left_alone(self):
        keeper, twin, _hub = self.twin_pair(age_hours=1)
        self.run_command("--apply")
        self.assertTrue(GeneratedCharacter.objects.filter(pk=twin.pk).exists())

    def test_a_recent_twin_can_be_removed_when_told_to(self):
        keeper, twin, _hub = self.twin_pair(age_hours=1)
        self.run_command("--apply", "--max-age-hours", "0")
        self.assertFalse(GeneratedCharacter.objects.filter(pk=twin.pk).exists())


class MeshNetHandoffTests(SheetIdentityTestCase):
    """Every door into MeshNet carries the record's identity, because that is what it keys on.

    The link only ever passed the pk. MeshNet reads ``initial_external_id`` from its boot payload
    -- the client has for as long as the payload has existed -- so a link without it left the
    loader naming the draft itself, and Django met the save as a stranger.
    """

    def test_the_roster_hands_meshes_the_identity_it_keys_by(self):
        character = self.character_lifepath()
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:character_roster"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"load={character.pk}&external_id={character.external_id}")

    def test_a_record_with_no_identity_yet_is_not_linked_with_an_empty_one(self):
        character = self.character_lifepath()
        GeneratedCharacter.objects.filter(pk=character.pk).update(external_id="")
        character.refresh_from_db()
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:character_roster"))
        # Nothing to hand over reads as "no identity", never as an empty value the loader could
        # key a draft by.
        self.assertNotContains(response, f"load={character.pk}&external_id=&")
