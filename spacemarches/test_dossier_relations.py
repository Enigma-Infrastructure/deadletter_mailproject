"""D81: records with a kind, and typed links between them.

Six pins for "relationships first". A relation is a storyteller's edge, not a bare join
table: the owner or the play layer may make one, the source gates who sees it, and an
unreadable target is never named. The character door must keep working unchanged.
"""

import html
import re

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

class RelationDirectionTests(TestCase):
    """D85: a link says which way it runs, and only the linking record's owner takes it away.

    The paragraph this replaced told the target's reader the opposite of the fact: on Nadia's page
    the row read "Located in Nadia Vance" with "The Sunken Ward" dangling after it, because the
    template interpolated the host's own name for the outgoing case and swapped the order for the
    incoming one without ever saying which end was which.
    """

    def setUp(self):
        self.source_owner = User.objects.create_user(
            username="dir-source", password="pw-dir-source-12345"
        )
        self.target_owner = User.objects.create_user(
            username="dir-target", password="pw-dir-target-12345"
        )
        self.storyteller = User.objects.create_user(
            username="dir-st", password="pw-dir-st-12345", is_st=True
        )
        self.sunken = make_record(
            "The Sunken Ward",
            self.source_owner,
            slug="the-sunken-ward-d85",
            record_kind=CharacterDossier.RECORD_LOCATION,
        )
        self.nadia = make_record("Nadia Vance", self.target_owner, slug="nadia-vance-d85")
        self.relation = add_relation(
            source=self.sunken,
            target=self.nadia,
            kind=DossierRelation.KIND_LOCATED_IN,
            user=self.source_owner,
        )

    @staticmethod
    def _visible(markup):
        """What a reader sees: tags gone, entities resolved, whitespace collapsed."""
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", markup)))

    def _hub(self, record, viewer):
        """The markup and what a reader sees of it. Both: a URL exists only in the markup, and a
        sentence only in the text, and checking one for the other passes whatever the page did."""
        self.client.force_login(viewer)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": record.slug})
        )
        self.assertEqual(response.status_code, 200)
        markup = response.content.decode()
        return markup, self._visible(markup)

    def test_the_targets_page_states_which_way_the_link_runs(self):
        _response, text = self._hub(self.nadia, self.target_owner)
        self.assertIn("The Sunken Ward → Located in → this record", text)
        # The retired rendering, which named the host first and the other record after it.
        self.assertNotIn("Located in Nadia Vance The Sunken Ward", text)

    def test_the_sources_page_states_it_the_other_way_round(self):
        _response, text = self._hub(self.sunken, self.source_owner)
        self.assertIn("this record → Located in → Nadia Vance", text)

    def test_each_end_is_listed_under_its_own_heading_and_only_when_it_has_rows(self):
        _response, source_text = self._hub(self.sunken, self.source_owner)
        self.assertIn("This record points at", source_text)
        self.assertNotIn("Points at this record", source_text)
        _response, target_text = self._hub(self.nadia, self.target_owner)
        self.assertIn("Points at this record", target_text)
        self.assertNotIn("This record points at", target_text)
        bare = make_record("A Bare Record", self.source_owner, slug="a-bare-record-d85")
        _response, bare_text = self._hub(bare, self.source_owner)
        self.assertIn("No links on this record yet.", bare_text)
        self.assertNotIn("This record points at", bare_text)

    def _remove_url(self, record):
        """The path the control posts to. Asserting on this, and not on a parameter name: a
        Django path carries no parameter *names*, so a check for "relation_pk=" would pass
        whatever the page rendered -- which is how the first version of this pin was vacuous."""
        return reverse(
            "spacemarches:dossier_relation_remove",
            kwargs={"slug": record.slug, "relation_pk": self.relation.pk},
        )

    def test_the_linking_records_owner_is_offered_the_control(self):
        body, _text = self._hub(self.sunken, self.source_owner)
        self.assertIn(self._remove_url(self.sunken), body)

    def test_the_targets_owner_is_not_offered_the_control_and_cannot_use_it(self):
        body, _text = self._hub(self.nadia, self.target_owner)
        self.assertNotIn(self._remove_url(self.nadia), body)
        refused = self.client.post(self._remove_url(self.nadia))
        self.assertEqual(refused.status_code, 404)
        self.assertTrue(DossierRelation.objects.filter(pk=self.relation.pk).exists())

    def test_the_linking_records_owner_and_the_play_layer_may_take_it_away(self):
        self.client.force_login(self.storyteller)
        allowed = self.client.post(
            reverse(
                "spacemarches:dossier_relation_remove",
                kwargs={"slug": self.sunken.slug, "relation_pk": self.relation.pk},
            )
        )
        self.assertEqual(allowed.status_code, 302)
        self.assertFalse(DossierRelation.objects.filter(pk=self.relation.pk).exists())
        second = add_relation(
            source=self.sunken, target=self.nadia, user=self.source_owner
        )
        self.client.force_login(self.source_owner)
        again = self.client.post(
            reverse(
                "spacemarches:dossier_relation_remove",
                kwargs={"slug": self.sunken.slug, "relation_pk": second.pk},
            )
        )
        self.assertEqual(again.status_code, 302)
        self.assertFalse(DossierRelation.objects.filter(pk=second.pk).exists())
        # And the source's own page offers the control, which is the half the walk found missing
        # from the pins: the absence check passed on both ends because it searched for a string
        # that never appears.
        third = add_relation(
            source=self.sunken,
            target=self.nadia,
            kind=DossierRelation.KIND_THREATENS,
            user=self.source_owner,
        )
        body, _text = self._hub(self.sunken, self.source_owner)
        self.assertIn(
            reverse(
                "spacemarches:dossier_relation_remove",
                kwargs={"slug": self.sunken.slug, "relation_pk": third.pk},
            ),
            body,
        )

    def test_an_unreadable_source_is_a_placeholder_on_the_targets_page(self):
        sealed = make_record(
            "The Sealed Ward",
            self.storyteller,
            slug="the-sealed-ward-d85",
            protection=GeneratedCharacter.PROTECTION_ST_ONLY,
        )
        add_relation(
            source=sealed,
            target=self.nadia,
            kind=DossierRelation.KIND_THREATENS,
            user=self.storyteller,
        )
        _response, text = self._hub(self.nadia, self.target_owner)
        self.assertIn("a record you cannot read", text)
        self.assertNotIn("The Sealed Ward", text)
