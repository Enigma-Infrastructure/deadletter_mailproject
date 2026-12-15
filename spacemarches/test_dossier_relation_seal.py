"""D86: a link takes its seal at birth, and the empty line tells the truth about hidden links.

The writing path was the whole slice: D81 built the model and the reading rule, D85 fixed who
owns a link, and neither gave the add form a way to seal one. These pins ask what the page and
the stored row actually say, not what the service was handed -- the D85 lesson is that a
string the page never contains makes a check pass with the feature removed.
"""

import html
import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, DossierRelation
from spacemarches.services.dossier_relation_service import add_relation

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


class SealFormTests(TestCase):
    """Criteria 1, 4 and 6: what the add form offers, and what a chosen seal does to the row."""

    def setUp(self):
        self.owner = User.objects.create_user(
            username="seal-form-owner", password="pw-seal-form-12345"
        )
        self.client.force_login(self.owner)
        self.source = make_record("Seal Form Source", self.owner, slug="seal-form-source")
        self.target = make_record("Seal Form Target", self.owner, slug="seal-form-target")

    @staticmethod
    def _visible(markup):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", markup)))

    def _hub(self, record=None):
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": (record or self.source).slug})
        )
        self.assertEqual(response.status_code, 200)
        markup = response.content.decode()
        return markup, self._visible(markup)

    def _add(self, **extra):
        data = {"target": self.target.pk, "kind": DossierRelation.KIND_RELATED_TO}
        data.update(extra)
        return self.client.post(
            reverse("spacemarches:dossier_relation_add", kwargs={"slug": self.source.slug}),
            data,
        )

    def test_the_form_offers_exactly_open_and_storyteller_only(self):
        markup, _text = self._hub()
        match = re.search(r'(?s)<select[^>]*name="clearance_kind"[^>]*>(.*?)</select>', markup)
        self.assertIsNotNone(match, "the add form has no clearance_kind select")
        options = re.findall(r'<option value="([^"]+)"', match.group(1))
        self.assertEqual(options, ["none", "st_only"])
        self.assertIn("Open (anyone who can read this record)", match.group(1))
        # D87 changed the second label: the record it points at now sees an anonymous tag, and the
        # old wording promised the opposite. The label is asserted so the promise cannot drift back.
        self.assertIn(
            "Storyteller only (the record it points at sees an anonymous tag)", match.group(1)
        )

    def test_the_chosen_seal_reaches_the_stored_row(self):
        response = self._add(clearance_kind=DossierRelation.CLEARANCE_ST_ONLY)
        self.assertEqual(response.status_code, 302)
        relation = DossierRelation.objects.get(source=self.source, target=self.target)
        self.assertEqual(relation.clearance_kind, DossierRelation.CLEARANCE_ST_ONLY)

    def test_an_unknown_seal_falls_back_to_open(self):
        self._add(clearance_kind="not_a_tier")
        relation = DossierRelation.objects.get(source=self.source, target=self.target)
        self.assertEqual(relation.clearance_kind, DossierRelation.CLEARANCE_NONE)

    def test_each_target_is_labelled_with_its_kind(self):
        location = make_record(
            "The Sunken Ward",
            self.owner,
            slug="seal-sunken-ward",
            record_kind=CharacterDossier.RECORD_LOCATION,
        )
        threat = make_record(
            "The Hollow Choir",
            self.owner,
            slug="seal-hollow-choir",
            record_kind=CharacterDossier.RECORD_THREAT,
        )
        _markup, text = self._hub()
        # The em dash is written as an entity and html.unescape turns it back into the
        # character a reader sees, so this checks the visible label, not our own markup.
        self.assertIn("The Sunken Ward \u2014 Location", text)
        self.assertIn("The Hollow Choir \u2014 Threat", text)
        self.assertIn("Seal Form Target \u2014 Character", text)
        self.assertNotIn(f'value="{location.pk}">The Sunken Ward<', _markup)


class SealVisibilityTests(TestCase):
    """Criteria 2 and 3: a sealed link is the source's private claim, and the empty line says so."""

    def setUp(self):
        self.source_owner = User.objects.create_user(
            username="seal-source", password="pw-seal-source-12345"
        )
        self.target_owner = User.objects.create_user(
            username="seal-target", password="pw-seal-target-12345"
        )
        self.storyteller = User.objects.create_user(
            username="seal-st", password="pw-seal-st-12345", is_st=True
        )
        self.sunken = make_record(
            "The Sunken Ward",
            self.source_owner,
            slug="seal-vis-sunken",
            record_kind=CharacterDossier.RECORD_LOCATION,
        )
        self.nadia = make_record("Nadia Vance", self.target_owner, slug="seal-vis-nadia")
        self.relation = add_relation(
            source=self.sunken,
            target=self.nadia,
            kind=DossierRelation.KIND_LOCATED_IN,
            clearance_kind=DossierRelation.CLEARANCE_ST_ONLY,
            user=self.source_owner,
        )

    @staticmethod
    def _visible(markup):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", markup)))

    def _hub(self, record, viewer):
        self.client.force_login(viewer)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": record.slug})
        )
        self.assertEqual(response.status_code, 200)
        markup = response.content.decode()
        # Scope to the relations panel: the source's name can appear elsewhere on the hub
        # (the add form offers every unlocked record), so a whole-page absence check lies.
        match = re.search(r'(?s)<section[^>]*aria-label="Relations"[^>]*>(.*?)</section>', markup)
        self.assertIsNotNone(match, "the hub has no relations panel")
        section = match.group(0)
        return section, self._visible(section), markup

    def _tag_row(self, section):
        """D87's tag, as its own <li> -- the panel also holds an add form that names every record
        the reader can reach, so an absence check over the whole panel would fail for reasons that
        have nothing to do with the seal."""
        tags = [row for row in re.findall(r"(?s)<li>.*?</li>", section) if "Anonymous tag" in row]
        self.assertEqual(len(tags), 1, "expected exactly one tag row, found %d" % len(tags))
        return tags[0]

    def test_the_source_owner_sees_the_sealed_link(self):
        section, text, _markup = self._hub(self.sunken, self.source_owner)
        self.assertIn("this record \u2192 Located in \u2192 Nadia Vance", text)
        self.assertIn(
            reverse(
                "spacemarches:dossier_relation_remove",
                kwargs={"slug": self.sunken.slug, "relation_pk": self.relation.pk},
            ),
            section,
        )

    def test_the_play_layer_sees_the_sealed_link(self):
        _section, text, _markup = self._hub(self.sunken, self.storyteller)
        self.assertIn("this record \u2192 Located in \u2192 Nadia Vance", text)

    def test_the_target_owner_sees_a_tag_and_not_the_link(self):
        # D87 revised this pin. It used to assert that the target's owner saw no group and no row
        # at all; they now see the group and an anonymous tag, and what stays hidden is the name,
        # the kind and the control -- which is the whole of what the pin was protecting.
        section, text, _markup = self._hub(self.nadia, self.target_owner)
        self.assertNotIn("The Sunken Ward \u2192 Located in \u2192 this record", text)
        self.assertNotIn("The Sunken Ward", self._visible(self._tag_row(section)))
        self.assertIn("Anonymous tag", text)
        self.assertNotIn("Located in \u2192 this record", text)
        self.assertNotIn(
            reverse(
                "spacemarches:dossier_relation_remove",
                kwargs={"slug": self.nadia.slug, "relation_pk": self.relation.pk},
            ),
            section,
        )

    def test_the_target_hub_shows_the_tag_not_a_claim_of_invisibility(self):
        # D87 revised this pin too: the record a sealed link points at is no longer told "links you
        # cannot see". The D86 line survives as the floor for a reader the hub does not admit at all
        # (`_get_accessible_dossier`, views.py:1157), pinned at the service level in
        # test_dossier_relation_anonymous_tag.py.
        _section, text, _markup = self._hub(self.nadia, self.target_owner)
        self.assertIn("Anonymous tag", text)
        self.assertNotIn("No links you can see on this record yet.", text)
        self.assertNotIn("No links on this record yet.", text)

    def test_a_record_with_no_links_keeps_the_plain_empty_line(self):
        bare = make_record("A Bare Record", self.source_owner, slug="seal-vis-bare")
        _section, text, _markup = self._hub(bare, self.source_owner)
        self.assertIn("No links on this record yet.", text)
        self.assertNotIn("No links you can see on this record yet.", text)


class SealDuplicateTests(TestCase):
    """Criterion 5: a refused duplicate has to say so on the page the redirect lands on."""

    def setUp(self):
        self.owner = User.objects.create_user(
            username="seal-dup-owner", password="pw-seal-dup-12345"
        )
        self.client.force_login(self.owner)
        self.source = make_record("Seal Dup Source", self.owner, slug="seal-dup-source")
        self.target = make_record("Seal Dup Target", self.owner, slug="seal-dup-target")
        self.url = reverse("spacemarches:dossier_relation_add", kwargs={"slug": self.source.slug})

    def test_a_duplicate_says_so_and_adds_nothing(self):
        first = self.client.post(self.url, {"target": self.target.pk, "kind": ""})
        self.assertEqual(first.status_code, 302)
        second = self.client.post(
            self.url, {"target": self.target.pk, "kind": ""}, follow=True
        )
        self.assertEqual(second.status_code, 200)
        text = re.sub(
            r"\s+",
            " ",
            html.unescape(re.sub(r"(?s)<[^>]+>", " ", second.content.decode())),
        )
        self.assertIn("That link already exists.", text)
        self.assertEqual(
            DossierRelation.objects.filter(source=self.source, target=self.target).count(), 1
        )
