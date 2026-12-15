"""D84: the list read by kind, and then by the letter it files under.

The pins assert the answer -- which records appear, under which heading, in what order -- and
read the section data from the context rather than the template's text, because the template is
the thing most likely to drift out from under the copy.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier
from spacemarches.services.dossier_index_service import (
    dossier_sections,
    index_letter,
    index_letters,
)

User = get_user_model()


class IndexLetterTests(TestCase):
    """What an index does with a title, before any page is involved."""

    def test_an_article_is_not_what_a_reader_looks_under(self):
        self.assertEqual(index_letter("The Sunken Ward"), "S")
        self.assertEqual(index_letter("A Quiet Room"), "Q")
        self.assertEqual(index_letter("An Old Debt"), "O")

    def test_one_article_is_peeled_and_not_two(self):
        # "The A Team" is a T, not an A: a reader's eye skips one article, and the second word
        # is the one naming the record.
        self.assertEqual(index_letter("The A Team"), "T")

    def test_a_title_with_nothing_to_file_under_keeps_its_place(self):
        self.assertEqual(index_letter("---"), "#")
        self.assertEqual(index_letter(""), "#")
        # A title that is nothing but an article still has a letter, and the marker is for titles
        # with no letters or digits at all: filing "the" under T is less surprising than hiding it
        # in the pile at the end.
        self.assertEqual(index_letter("   the  "), "T")


class DossierListByKindTests(TestCase):
    """The page: three sections, one letter lens, and headings that agree with what is shown."""

    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.stranger = User.objects.create_user(username="stranger", password="pw")
        self.vance = self._record("Nadia Vance", CharacterDossier.RECORD_CHARACTER)
        self.ward = self._record("The Sunken Ward", CharacterDossier.RECORD_LOCATION)
        self.room = self._record("A Quiet Room", CharacterDossier.RECORD_LOCATION)
        self.choir = self._record("The Hollow Choir", CharacterDossier.RECORD_THREAT)
        self.zulu = self._record("Zulu Recruit", CharacterDossier.RECORD_CHARACTER)
        # Someone else's record: it must not appear, and must not put a letter in the index.
        self._record("Buffalo Station", CharacterDossier.RECORD_LOCATION, user=self.stranger)
        self.client.force_login(self.owner)

    def _record(self, title, kind, user=None):
        return CharacterDossier.objects.create(
            user=user or self.owner,
            character_name=title,
            slug=title.lower().replace(" ", "-"),
            narrative_voice=CharacterDossier.VOICE_FIRST_PERSON,
            record_kind=kind,
        )

    def _get(self, **params):
        return self.client.get(reverse("spacemarches:dossier_list"), params)

    # -- the sections ----------------------------------------------------------------

    def test_the_page_is_three_sections_in_the_models_own_kind_order(self):
        body = self._get()
        sections = body.context["sections"]
        self.assertEqual(
            [(s["kind"], s["label"], s["total"]) for s in sections],
            [
                ("character", "Character", 2),
                ("location", "Location", 2),
                ("threat", "Threat", 1),
            ],
        )
        # And the headings are on the page, not only in the context.
        for label in ("Character", "Location", "Threat"):
            self.assertContains(body, label)

    def test_a_section_keeps_the_readers_order_which_is_updated_at(self):
        # Touch the first-created character: it must move to the front of its own section,
        # which is what `-updated_at` means and what insertion order would get wrong.
        self.vance.character_name = "Nadia Vance"
        self.vance.save()
        sections = {s["kind"]: s for s in self._get().context["sections"]}
        self.assertEqual(
            [c["dossier"].pk for c in sections["character"]["cards"]],
            [self.vance.pk, self.zulu.pk],
        )

    def test_another_persons_records_are_not_in_any_section(self):
        sections = {s["kind"]: s for s in self._get().context["sections"]}
        names = [c["dossier"].character_name for s in sections.values() for c in s["cards"]]
        self.assertNotIn("Buffalo Station", names)
        self.assertNotIn("B", self._get().context["dossier_letters"])

    # -- the letter lens -------------------------------------------------------------

    def test_the_lens_shows_every_record_that_files_under_the_letter(self):
        body = self._get(letter="s")
        sections = {s["kind"]: s for s in body.context["sections"]}
        self.assertEqual([c["dossier"].character_name for c in sections["location"]["cards"]],
                         ["The Sunken Ward"])
        # "The Sunken Ward" is an S and "The Hollow Choir" is an H, which is the whole point of
        # peeling the article: filing by the first character would have made both of them Ts.
        self.assertEqual(sections["threat"]["shown"], 0)
        self.assertContains(body, "The Sunken Ward")
        self.assertNotContains(body, "The Hollow Choir")

    def test_the_lens_is_case_insensitive_and_uppercased(self):
        upper = self._get(letter="S").context["dossier_letter"]
        lower = self._get(letter="s").context["dossier_letter"]
        self.assertEqual(upper, "S")
        self.assertEqual(lower, "S")

    def test_a_letter_that_leads_nowhere_shows_nothing_and_says_so(self):
        body = self._get(letter="y")
        self.assertEqual(body.context["dossier_shown_total"], 0)
        for name in ("Nadia Vance", "The Sunken Ward", "A Quiet Room", "The Hollow Choir"):
            self.assertNotContains(body, name)
        # The heading still names the lens and the number it left, or the page would read as
        # an empty account rather than a narrowed one.
        self.assertContains(body, "0 of 5")

    def test_the_strip_offers_every_letter_the_records_file_under_not_just_the_shown_ones(self):
        body = self._get(letter="s")
        # H for The Hollow Choir and S for The Sunken Ward, which is the article being peeled:
        # by first character the two of them would both have been Ts.
        self.assertEqual(body.context["dossier_letters"], ["H", "N", "Q", "S", "Z"])
        # The lens is a link for every letter but the one being read, which is marked instead of
        # linking to itself, and "All" appears so the reader can put the page back.
        for letter in ("H", "N", "Q", "Z"):
            self.assertContains(body, '?letter=%s"' % letter)
        self.assertContains(body, 'aria-current="true">S<')
        self.assertNotContains(body, '?letter=S"')
        self.assertContains(body, '>All</a>')

    def test_the_hard_to_file_marker_is_url_encoded(self):
        self._record("---", CharacterDossier.RECORD_THREAT)
        body = self._get()
        self.assertIn("#", body.context["dossier_letters"])
        # A raw # would end the URL rather than be its query value.
        self.assertContains(body, "letter=%23")

    def test_the_heading_names_the_lens_and_the_number_shown(self):
        narrow = self._get(letter="s")
        self.assertEqual(narrow.context["dossier_shown_total"], 1)
        self.assertContains(narrow, "1 of 5")
        self.assertContains(narrow, "filed under S")
        wide = self._get()
        self.assertEqual(wide.context["dossier_shown_total"], 5)
        self.assertContains(wide, "Your Active Dossiers (5)")


class DossierSectionsUnitTests(TestCase):
    """The grouping on its own: no request, no template."""

    def _card(self, title, kind):
        return {"dossier": CharacterDossier(character_name=title, record_kind=kind)}

    def test_a_section_reports_what_it_held_even_when_the_lens_empties_it(self):
        cards = [self._card("Zulu", "threat"), self._card("Nadia", "character")]
        sections = {s["kind"]: s for s in dossier_sections(cards, letter="N")}
        self.assertEqual(sections["threat"]["shown"], 0)
        self.assertEqual(sections["threat"]["total"], 1)
        self.assertEqual(sections["threat"]["label"], "Threat")

    def test_no_lens_shows_everything(self):
        cards = [self._card("Zulu", "threat"), self._card("Nadia", "character")]
        sections = {s["kind"]: s for s in dossier_sections(cards)}
        self.assertEqual(sections["threat"]["shown"], 1)
        self.assertEqual(sections["character"]["shown"], 1)
        self.assertEqual(sections["location"]["shown"], 0)

    def test_letters_come_from_the_whole_set_and_keep_the_marker_last(self):
        cards = [self._card("---", "threat"), self._card("Zulu", "character"),
                 self._card("Nadia", "character")]
        self.assertEqual(index_letters(cards), ["N", "Z", "#"])
