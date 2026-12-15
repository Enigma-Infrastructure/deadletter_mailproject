"""D81: records with a kind, and typed links between them.

Six pins for "relationships first". A relation is a storyteller's edge, not a bare join
table: the owner or the play layer may make one, the source gates who sees it, and an
unreadable target is never named. The character door must keep working unchanged.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, DossierRelation, GeneratedCharacter
from spacemarches.services.dossier_relation_service import (
    add_relation,
    may_edit_relations,
    relations_for,
)

User = get_user_model()
VOICE = CharacterDossier.VOICE_FIRST_PERSON


def make_record(name, owner=None, **overrides):
    defaults = {
        "character_name": name,
        "slug": name.lower().replace(" ", "-"),
        "narrative_voice": VOICE,
        "user": owner,
    }
    defaults.update(overrides)
    return CharacterDossier.objects.create(**defaults)


class RecordKindTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="kind-owner", password="pw-kind-12345"
        )
        self.client.force_login(self.owner)

    def test_every_record_defaults_to_a_character(self):
        record = make_record("Unspecified Record", self.owner)
        record.refresh_from_db()
        self.assertEqual(record.record_kind, CharacterDossier.RECORD_CHARACTER)

    def test_the_character_door_still_creates_a_character_record(self):
        response = self.client.post(
            reverse("spacemarches:dossier_list"),
            {
                "character_name": "Still A Character",
                "narrative_voice": VOICE,
                "intent": "character",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            CharacterDossier.objects.get(character_name="Still A Character").record_kind,
            CharacterDossier.RECORD_CHARACTER,
        )
        self.assertTrue(
            GeneratedCharacter.objects.filter(character_name="Still A Character").exists()
        )

    def test_the_record_door_creates_a_location_when_selected(self):
        response = self.client.post(
            reverse("spacemarches:dossier_list"),
            {
                "character_name": "The Sunken Ward",
                "narrative_voice": VOICE,
                "record_kind": CharacterDossier.RECORD_LOCATION,
            },
        )
        self.assertEqual(response.status_code, 302)
        record = CharacterDossier.objects.get(character_name="The Sunken Ward")
        self.assertEqual(record.record_kind, CharacterDossier.RECORD_LOCATION)
        self.assertFalse(
            GeneratedCharacter.objects.filter(character_name="The Sunken Ward").exists()
        )


class RelationGateTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="rel-owner", password="pw-rel-12345"
        )
        self.stranger = User.objects.create_user(
            username="rel-stranger", password="pw-stranger-12345"
        )
        self.storyteller = User.objects.create_user(
            username="rel-st", password="pw-st-12345", is_st=True
        )
        self.source = make_record("The Source Record", self.owner)
        self.target = make_record("The Target Record", self.owner)

    def _post(self, user, target, kind=""):
        self.client.force_login(user)
        return self.client.post(
            reverse("spacemarches:dossier_relation_add", kwargs={"slug": self.source.slug}),
            {"target": target.pk, "kind": kind},
        )

    def test_owner_and_storyteller_can_add_a_link_and_a_stranger_cannot(self):
        self.assertEqual(self._post(self.owner, self.target).status_code, 302)
        self.assertTrue(
            DossierRelation.objects.filter(source=self.source, target=self.target).exists()
        )
        other = make_record("A Storyteller's Target", self.owner)
        self.assertEqual(self._post(self.storyteller, other).status_code, 302)
        self.assertTrue(
            DossierRelation.objects.filter(source=self.source, target=other).exists()
        )
        third = make_record("A Stranger's Target", self.stranger)
        self.assertEqual(self._post(self.stranger, third).status_code, 404)
        self.assertFalse(
            DossierRelation.objects.filter(source=self.source, target=third).exists()
        )
        self.assertFalse(may_edit_relations(self.source, self.stranger))

    def test_an_unreadable_target_is_an_unnamed_placeholder(self):
        sealed = make_record(
            "The Sealed Safehouse",
            self.stranger,
            slug="the-sealed-safehouse",
            protection=GeneratedCharacter.PROTECTION_ST_ONLY,
        )
        add_relation(source=self.source, target=sealed, user=self.owner)
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": self.source.slug})
        )
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn("a record you cannot read", body)
        self.assertNotIn("The Sealed Safehouse", body)
        # The add form must not offer a name the reader cannot open either.
        self.assertNotIn(f'value="{sealed.pk}"', body)
        items = relations_for(self.source, response.wsgi_request, self.owner)
        self.assertFalse(items[0]["readable"])

    def test_a_duplicate_is_refused_but_a_second_kind_between_the_pair_is_allowed(self):
        add_relation(source=self.source, target=self.target, user=self.owner)
        with self.assertRaises(ValueError):
            add_relation(source=self.source, target=self.target, user=self.owner)
        self.assertEqual(DossierRelation.objects.count(), 1)
        second = add_relation(
            source=self.source,
            target=self.target,
            kind=DossierRelation.KIND_THREATENS,
            user=self.owner,
        )
        self.assertEqual(second.kind, DossierRelation.KIND_THREATENS)
        self.assertEqual(DossierRelation.objects.count(), 2)

    def test_the_plain_default_needs_no_kind_choice(self):
        relation = add_relation(source=self.source, target=self.target, user=self.owner)
        self.assertEqual(relation.kind, DossierRelation.KIND_RELATED_TO)
