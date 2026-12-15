"""D87: a sealed link is not invisible to the record it points at.

D86 sealed the link and told the target's owner only that links existed which they could not see.
Ari, 2026-12-16: "a link should show up on a record (IE: Reverse linking) so a individual can 'see
where they showed up on the mesh'. If said link is behind a privacy wall they can't see. It should
be marked as an 'anonymous tag'".

So the fact moves out of the copy and into a row: presence, and nothing else. These pins ask what
the tag *fails* to say, and they ask it of the tag row rather than of the page -- the add form
offers every unlocked record by name, so a whole-page absence check would fail for a reason that
has nothing to do with the seal (the D86 module says the same thing about the same page).
"""

import html
import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, DossierRelation
from spacemarches.services.dossier_relation_service import (
    add_relation,
    hidden_relation_count,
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


class AnonymousTagTests(TestCase):
    """Criteria 1-7: one tag at the end that is pointed at, and nothing it can be read back to."""

    def setUp(self):
        self.src_owner = User.objects.create_user(
            username="tag-src-owner", password="pw-tag-src-12345"
        )
        self.tgt_owner = User.objects.create_user(
            username="tag-tgt-owner", password="pw-tag-tgt-12345"
        )
        self.stranger = User.objects.create_user(
            username="tag-stranger", password="pw-tag-stranger-12345"
        )
        self.storyteller = User.objects.create_user(
            username="tag-st", password="pw-tag-st-12345", is_st=True
        )
        self.sealed_src = make_record("Sealed Source", self.src_owner, slug="tag-sealed-source")
        self.sealed_tgt = make_record("Sealed Target", self.tgt_owner, slug="tag-sealed-target")
        self.seal = add_relation(
            source=self.sealed_src,
            target=self.sealed_tgt,
            kind=DossierRelation.KIND_THREATENS,
            clearance_kind=DossierRelation.CLEARANCE_ST_ONLY,
            user=self.src_owner,
        )
        self.open_src = make_record("Open Source", self.src_owner, slug="tag-open-source")
        self.open_tgt = make_record("Open Target", self.tgt_owner, slug="tag-open-target")
        self.open_rel = add_relation(
            source=self.open_src, target=self.open_tgt, user=self.src_owner
        )

    @staticmethod
    def _visible(markup):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", markup)))

    def _hub(self, record, viewer):
        """The relations panel's markup and its visible text: a URL lives only in the first, a
        sentence only in the second, and checking one for the other passes whatever the page did."""
        self.client.force_login(viewer)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": record.slug})
        )
        self.assertEqual(response.status_code, 200)
        markup = response.content.decode()
        match = re.search(r'(?s)<section[^>]*aria-label="Relations"[^>]*>(.*?)</section>', markup)
        self.assertIsNotNone(match, "the hub has no relations panel")
        return match.group(0), self._visible(match.group(0))

    def _tag_row(self, panel):
        """The tag's own <li>: assertions about what a tag withholds belong to the row, not to a
        panel that also holds an add form naming every record the reader can reach."""
        self.assertIn("Anonymous tag", self._visible(panel))
        tags = [row for row in re.findall(r"(?s)<li>.*?</li>", panel) if "Anonymous tag" in row]
        self.assertEqual(len(tags), 1, "expected exactly one tag row, found %d" % len(tags))
        return tags[0]

    def test_the_targets_owner_is_shown_a_tag_that_names_nothing(self):
        panel, _text = self._hub(self.sealed_tgt, self.tgt_owner)
        tag = self._tag_row(panel)
        tag_text = self._visible(tag)
        self.assertIn("Anonymous tag", tag_text)
        self.assertIn("a record you cannot see points at this record.", tag_text)
        self.assertNotIn("Sealed Source", tag)
        self.assertNotIn(DossierRelation.KIND_THREATENS, tag)
        self.assertNotIn("Threatens", tag_text)

    def test_the_tag_carries_no_link_and_no_control(self):
        panel, _text = self._hub(self.sealed_tgt, self.tgt_owner)
        tag = self._tag_row(panel)
        self.assertNotIn("href", tag)
        self.assertNotIn(
            reverse("spacemarches:dossier_hub", kwargs={"slug": self.sealed_src.slug}), tag
        )
        self.assertNotIn(
            reverse(
                "spacemarches:dossier_relation_remove",
                kwargs={"slug": self.sealed_tgt.slug, "relation_pk": self.seal.pk},
            ),
            tag,
        )

    def test_the_group_heading_appears_with_no_named_row_under_it(self):
        _panel, text = self._hub(self.sealed_tgt, self.tgt_owner)
        self.assertIn("Points at this record", text)
        self.assertNotIn("Sealed Source \u2192", text)
        self.assertIn("Anonymous tag", text)

    def test_only_the_owner_and_the_play_layer_can_reach_the_page_at_all(self):
        """The tag's audience is decided twice over: `_link_render_kind` scopes it to the record's
        own editor, and `_get_accessible_dossier` (views.py:1157) already refuses the hub to anyone
        else. The first is pinned here through the count, which still says `hidden` for a reader who
        gets nothing -- that is the floor the hub's empty line renders for."""
        self.client.force_login(self.stranger)
        refused = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": self.sealed_tgt.slug})
        )
        self.assertEqual(refused.status_code, 404)
        self.assertEqual(hidden_relation_count(self.sealed_tgt, self.stranger), 1)
        self.assertEqual(hidden_relation_count(self.sealed_tgt, self.tgt_owner), 0)
        self.assertEqual(hidden_relation_count(self.sealed_src, self.stranger), 1)

    def test_the_source_owner_and_the_play_layer_still_see_the_row(self):
        for viewer in (self.src_owner, self.storyteller):
            with self.subTest(viewer=viewer.username):
                _panel, text = self._hub(self.sealed_src, viewer)
                self.assertIn("this record \u2192 Threatens \u2192 Sealed Target", text)
                self.assertNotIn("Anonymous tag", text)

    def test_the_targets_owner_still_cannot_remove_the_sealed_link(self):
        panel, _text = self._hub(self.sealed_tgt, self.tgt_owner)
        remove_url = reverse(
            "spacemarches:dossier_relation_remove",
            kwargs={"slug": self.sealed_tgt.slug, "relation_pk": self.seal.pk},
        )
        self.assertNotIn(remove_url, panel)
        refused = self.client.post(remove_url)
        self.assertEqual(refused.status_code, 404)
        self.assertTrue(DossierRelation.objects.filter(pk=self.seal.pk).exists())

    def test_an_open_link_is_unchanged_by_the_tag(self):
        _panel, text = self._hub(self.open_tgt, self.tgt_owner)
        self.assertIn("Open Source \u2192 Related to \u2192 this record", text)
        self.assertNotIn("Anonymous tag", text)

    def test_the_seal_choice_no_longer_promises_the_target_will_not_see_it(self):
        panel, _text = self._hub(self.sealed_src, self.src_owner)
        match = re.search(r'(?s)<select[^>]*name="clearance_kind"[^>]*>(.*?)</select>', panel)
        self.assertIsNotNone(match, "the add form has no clearance_kind select")
        label = self._visible(match.group(1))
        self.assertIn("anonymous tag", label)
        self.assertNotIn("will not see it", label)
