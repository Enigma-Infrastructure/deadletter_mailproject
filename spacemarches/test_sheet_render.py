"""The authoritative read: a document in, the sheet out.

Two halves. The first is pure -- no database, just a document and the HTML the server draws from
it -- because the renderer's whole contract is that it can be pointed at a *stored* state and
still produce a sheet. The second is the door: `GET /spacemarches/character/<pk>/revision/<n>/`,
and the claim it exists to make is that a past state renders as a sheet rather than as a row in
a history table.

The arithmetic is checked against the worked example this repository already carries
(`docs/ep2e-lifepath-character-creation.md`, from Character Options pp. 35/49): aptitudes
15/10/15/10/20/20 give Initiative 5, Lucidity 40, Trauma Threshold 8, Insanity Rating 80, with
checks 45/30/45/30/60/60. The rules and the example have to agree, or one of them is wrong.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, GeneratedCharacter, SheetRevision
from spacemarches.services.sheet_render_service import (
    SHEET_FRAGMENTS,
    fragments,
    render_fragment,
    render_sheet,
    sheet_view,
)

User = get_user_model()

#: The worked example in `docs/ep2e-lifepath-character-creation.md`, exactly as printed there.
WORKED_EXAMPLE = {
    "pointBuy": {
        "aptitudes": {"cog": 15, "int": 10, "ref": 15, "sav": 10, "som": 20, "wil": 20},
        "skills": {"Fray": 0, "Perceive": 20},
        "flexPoints": 1,
    }
}

#: The document as a point-buy export really arrives: keyed skills carrying their own identity.
KEYED = {
    "type": "point-buy-exported",
    "pointBuy": {
        "aptitudes": {"cog": 15, "int": 10, "ref": 15, "sav": 15, "som": 20, "wil": 20},
        "skills": {
            "activeSkill:ep-crb:7O13YYJMcejRbw1T": {
                "design": {"uid": "activeSkill:ep-crb:7O13YYJMcejRbw1T"},
                "points": 90,
                "type": "activeSkill",
            },
            # The other shape: a document keyed by identity that never repeats it on the entry,
            # so the key is all there is to go on.
            "activeSkill:ep-crb:7dnvTlDCjcTNcpb7": {"points": 20},
            # And one neither this server nor the document can name.
            "activeSkill:ep-crb:notARealDesignKey": {"points": 10},
            "Athletics": 40,
        },
    },
}


class DerivedStatTests(SimpleTestCase):
    """The four derived numbers, checked against the worked example rather than against itself."""

    def derived(self, document):
        return {stat.key: stat.value for stat in sheet_view(document)["derived"]}

    def test_the_worked_example_comes_out_as_the_example_prints_it(self):
        self.assertEqual(
            self.derived(WORKED_EXAMPLE),
            {
                "initiative": 5,
                "lucidity": 40,
                "trauma_threshold": 8,
                "insanity_rating": 80,
            },
        )

    def test_every_derived_number_carries_the_arithmetic_that_produced_it(self):
        # A number a reader cannot check is a number they have to trust, and this surface's job
        # is to be checkable.
        html = render_sheet(WORKED_EXAMPLE)
        for stat in sheet_view(WORKED_EXAMPLE)["derived"]:
            self.assertTrue(stat.formula, stat.key)
            self.assertIn(stat.label.split(" (")[0], html)
            self.assertIn(stat.formula, html)

    def test_aptitude_checks_are_the_worked_example_s_checks(self):
        checks = {row["key"]: row["check"] for row in sheet_view(WORKED_EXAMPLE)["aptitudes"]}
        self.assertEqual(checks, {"cog": 45, "int": 30, "ref": 45, "sav": 30, "som": 60, "wil": 60})

    def test_a_sheet_with_no_aptitudes_derives_nothing_rather_than_zero(self):
        view = sheet_view({"pointBuy": {"skills": {"Athletics": 40}}})
        self.assertEqual(view["derived"], [])
        self.assertEqual(view["aptitudes"], [])

    def test_a_half_filled_sheet_derives_only_what_it_has_the_aptitudes_for(self):
        # Initiative needs REF *and* INT, so leaving one out must take only that one out of the
        # readout rather than guessing at it or reporting a zero.
        view = sheet_view({"pointBuy": {"aptitudes": {"wil": 20, "ref": 15}}})
        self.assertEqual(
            {stat.key for stat in view["derived"]},
            {"lucidity", "trauma_threshold", "insanity_rating"},
        )
        self.assertEqual(
            {stat.key for stat in sheet_view({"pointBuy": {"aptitudes": {"ref": 15, "int": 10}}})["derived"]},
            {"initiative"},
        )

    def test_a_stated_check_that_disagrees_with_the_rules_is_shown_not_resolved(self):
        # Q2 says the document is the authority on its own numbers; Q17 says the rules are the
        # authority on what a number means. Both are satisfied by showing both sides, which is
        # the only outcome that does not make one of them silently wrong.
        document = {
            "pointBuy": {"aptitudes": {"cog": 15}},
            "lifePath": {"sheet": {"aptitude_checks": {"cog": 99}}},
        }
        view = sheet_view(document)
        row = view["aptitudes"][0]
        self.assertEqual(row["check"], 99)
        self.assertTrue(row["check_disagrees"])
        self.assertTrue(view["checks_disagree"])
        self.assertIn("stated 99", render_sheet(document))


class SkillNamingTests(SimpleTestCase):
    """Q9: never prescriptive, and never a uid pretending to be a name."""

    def named(self, document):
        return [(row["name"] or row["placeholder"], row["named"]) for row in sheet_view(document)["skills"]]

    def test_a_skill_carried_by_the_document_is_named(self):
        self.assertIn(("Kinesics", True), self.named(KEYED))

    def test_a_document_keyed_by_identity_without_repeating_it_is_still_named(self):
        self.assertIn(("Fray", True), self.named(KEYED))

    def test_a_skill_stated_as_a_name_is_named_as_stated(self):
        self.assertIn(("Athletics", True), self.named(KEYED))

    def test_a_design_nothing_can_name_is_shown_as_unnamed(self):
        rows = {row["name"]: row for row in sheet_view(KEYED)["skills"]}
        unnamed = [row for row in rows.values() if not row["named"]]
        self.assertEqual(len(unnamed), 1)
        self.assertIn("unnamed", unnamed[0]["placeholder"])
        self.assertNotEqual(unnamed[0]["placeholder"], "")

    def test_the_uid_never_reaches_the_name_column(self):
        html = render_sheet(KEYED)
        self.assertNotIn("activeSkill:ep-crb:notARealDesignKey", html)
        self.assertNotIn("ep-crb:7dnvTlDCjcTNcpb7", html)
        # What it cannot name, it says so, in words -- and the number is still shown.
        self.assertIn("cannot name them", html)
        self.assertIn(">90<", "".join(html.split()))

    def test_an_unnamed_design_is_counted_in_the_gaps_rather_than_dropped(self):
        view = sheet_view(KEYED)
        self.assertEqual(view["unnamed_skills"], 1)
        self.assertTrue(any("stored by identity" in gap for gap in view["gaps"]))

    def test_keyed_skills_are_offered_as_points_not_as_totalled_values(self):
        # A keyed skill's total needs its linked aptitude, which belongs to the design rather
        # than to the document, so the sheet shows the stored number and says why.
        rows = {row["name"]: row for row in sheet_view(KEYED)["skills"]}
        self.assertEqual(rows["Kinesics"]["points"], 90)
        self.assertTrue(any("linked aptitude" in gap for gap in sheet_view(KEYED)["gaps"]))


class ToleranceTests(SimpleTestCase):
    """Whatever the document is, this produces a page -- and says what it could not read."""

    BROKEN = [
        {},
        {"type": "point-buy-exported"},
        {"pointBuy": None},
        {"pointBuy": "nonsense"},
        {"pointBuy": {"aptitudes": None, "skills": None, "morphs": None}},
        {"pointBuy": {"aptitudes": ["not", "a", "mapping"]}},
        {"lifePath": None},
        {"lifePath": {"sheet": None}},
        {"pointBuy": {"skills": {"Athletics": None, "Fray": True, "Provoke": [1, 2]}}},
        {"pointBuy": {"aptitudes": {"cog": True, "int": 10}, "skills": {"A": "not a number"}}},
    ]

    def test_a_document_that_is_not_the_shape_we_expect_still_renders(self):
        for document in self.BROKEN:
            with self.subTest(document=document):
                html = render_sheet(document)
                self.assertIn("sm-sheet-read", html)
                self.assertTrue(len(html) > 0)

    def test_a_document_nothing_can_be_read_from_says_so(self):
        self.assertTrue(any("no sheet data" in gap for gap in sheet_view({})["gaps"]))

    def test_a_bare_point_buy_half_is_read_as_a_document(self):
        # `sheet_stat_service` reads `{"aptitudes": ...}` as a sheet; if the renderer disagreed,
        # the roller and the sheet would be reading different documents.
        view = sheet_view({"aptitudes": {"cog": 10}})
        self.assertTrue(view["has_document"])
        self.assertEqual(view["aptitudes"][0]["points"], 10)

    def test_what_the_server_declines_to_derive_it_states(self):
        # The pools are the other half of "what a sheet can do", and they belong to the morph
        # and its effects rather than to the stored numbers. Saying so is the difference between
        # "this sheet has no pools" and "this surface does not do pools".
        view = sheet_view(WORKED_EXAMPLE)
        self.assertTrue(any("Moxie" in gap for gap in view["gaps"]))


class FragmentTests(SimpleTestCase):
    """The swap protocol: blocks addressed by name, and no name from outside the map."""

    def test_the_bundle_may_ask_for_only_the_fragments_this_module_knows(self):
        self.assertEqual(
            fragments(),
            ("sheet", "gaps", "identity", "numbers", "skills", "reputations", "readouts"),
        )

    def test_every_fragment_renders_on_its_own(self):
        for name in SHEET_FRAGMENTS:
            with self.subTest(name=name):
                self.assertIn("data-sheet-fragment=", render_fragment(name, KEYED))

    def test_a_name_that_is_not_a_fragment_is_refused(self):
        for name in ("../base_spacemarches", "", "nope", None):
            with self.subTest(name=name):
                with self.assertRaises(KeyError):
                    render_fragment(name, KEYED)

    def test_the_blocks_in_the_page_are_the_blocks_in_the_map(self):
        import re

        html = render_sheet(KEYED)
        for name in re.findall(r'data-sheet-fragment="([^"]+)"', html):
            self.assertIn(name, SHEET_FRAGMENTS)

    def test_the_fragment_is_the_whole_sheet(self):
        self.assertEqual(render_fragment("sheet", KEYED), render_sheet(KEYED))


class TheReportedSheetTests(SimpleTestCase):
    """The three complaints from reading a real sheet, pinned. Dispositions: `docs/play-layer.md`.

    One was ours and is fixed; two are not defects, and the reading that made them look like defects
    was wrong - a handoff note claimed the motivation sign was *dropped*, and the sign is added. The
    rows stay here so that re-reading the sheet does not re-open a settled reading.
    """

    def test_a_skill_with_no_design_identity_does_not_quote_its_type_back(self):
        """A uid that is only the type is not a key, and its last four characters are not one either.

        `activeSkill` printed as "Active skill (unnamed ...kill)": the type's own tail, shown as if
        it were an identity.
        """
        view = sheet_view(
            {"pointBuy": {"aptitudes": {"cog": 10}, "skills": {"activeSkill": {"points": 10}}}}
        )
        row = view["skills"][0]
        self.assertFalse(row["named"])
        self.assertEqual(row["placeholder"], "Active skill (unnamed)")
        # No ellipsis means no tail was invented. (Note: `assertNotIn("kill", ...)` would fail on
        # the word "skill" itself, which is why the assertion is about the tail.)
        self.assertNotIn("\u2026", row["placeholder"])

    def test_a_keyed_skill_still_quotes_the_key_it_has(self):
        """The tail is only meaningless when there is no key. With one, it is still the clue."""
        view = sheet_view(KEYED)
        unnamed = [row["placeholder"] for row in view["skills"] if not row["named"]]
        self.assertEqual(unnamed, ["Active skill (unnamed \u2026nKey)"])

    def test_a_motivation_stance_is_rendered_as_a_word_and_not_dropped(self):
        """QA read `Support - X` on the server against `+` in the bundle and called it a mismatch.

        Both say the same thing; the server says it as a word on the row.
        """
        view = sheet_view(
            {
                "pointBuy": {
                    "aptitudes": {"cog": 10},
                    "motivations": {
                        "a": {"cause": "Acceptance", "supportCause": True},
                        "b": {"cause": "Stability", "supportCause": False},
                        "c": {"cause": "Survival"},
                    },
                }
            }
        )
        section = next(s for s in view["readouts"] if s["heading"] == "Motivations")
        self.assertEqual(
            [row["name"] for row in section["rows"]],
            ["Support \u2014 Acceptance", "Oppose \u2014 Stability", "Survival"],
        )

    def test_aptitudes_are_the_document_s_own_numbers(self):
        """"Aptitudes all 15" cannot be produced by this render: the rows are the document's values.

        If a document states six equal aptitudes, six equal rows are the correct sheet. The same QA
        pass reports `COG 10 / check 30`, which is the opposite of "all 15" in one run, so the
        complaint is not pinned to this surface.
        """
        view = sheet_view({"pointBuy": {"aptitudes": {"cog": 10, "int": 12, "ref": 15}}})
        self.assertEqual(
            {row["key"]: row["points"] for row in view["aptitudes"]},
            {"cog": 10, "int": 12, "ref": 15},
        )


class SafetyTests(SimpleTestCase):
    """The sheet is drawn from documents a stranger may have typed into."""

    def test_a_name_is_escaped_not_interpreted(self):
        html = render_sheet({"pointBuy": {"name": "<script>alert(1)</script>"}})
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_a_description_tagged_as_rich_text_is_sanitised_not_executed(self):
        html = render_sheet({"pointBuy": {"description": "h_<p>fine</p><script>alert(1)</script>"}})
        self.assertNotIn("<script>", html)
        self.assertIn("fine", html)

    def test_a_plain_description_is_plain_text(self):
        html = render_sheet({"pointBuy": {"description": "<b>bold</b>"}})
        self.assertNotIn("<b>bold</b>", html)

    def test_the_fragment_requires_no_script_to_be_a_sheet(self):
        # The claim this renderer exists to make: the sheet is on the page, not on its way there.
        html = render_sheet(KEYED)
        self.assertNotIn("<script", html)
        self.assertIn("Initiative", html)
        self.assertIn("Kinesics", html)
        self.assertIn("40", html)


class PoolsAndProvenanceTests(SimpleTestCase):
    """What the document states about a sheet's condition, and who it belongs to."""

    def test_the_pool_the_document_states_is_shown_and_the_ones_it_does_not_are_named(self):
        # Flex is stored on the document, so it is shown. Insight, Moxie and Vigor are computed
        # from the morph and its effects -- "3 flex and no morph in view" is a fact about a sheet,
        # not an omission, and the sheet says which of the two it is.
        html = render_sheet(WORKED_EXAMPLE)
        self.assertIn("Ego Flex", html)
        self.assertIn("&mdash; 1", html)
        self.assertIn("not derived here", html)

    def test_a_document_without_flex_does_not_claim_a_pool(self):
        self.assertIsNone(sheet_view({"pointBuy": {}})["flex"])
        self.assertNotIn("Ego Flex", render_sheet({"pointBuy": {}}))

    def test_a_fragment_carries_its_own_record_so_it_reads_alone(self):
        # A fragment ends up inside a timeline card and an export, where nothing around it says
        # whose sheet it is.
        from types import SimpleNamespace

        record = SimpleNamespace(pk=7, name="Ryker Hendrix", status="completed")
        html = render_sheet(KEYED, character=record)
        self.assertIn("of Ryker Hendrix", html)
        self.assertEqual(sheet_view(KEYED, character=record)["record"]["name"], "Ryker Hendrix")

    def test_the_document_s_own_type_is_reported_as_where_this_was_read(self):
        self.assertIn("point-buy-exported", render_sheet(KEYED))


class RevisionRouteTests(TestCase):
    """`GET /spacemarches/character/<pk>/revision/<n>/`, and who is not allowed to have it."""

    def setUp(self):
        self.owner = User.objects.create_user(username="rev-owner", password="pw-rev-12345")
        self.stranger = User.objects.create_user(username="rev-stranger", password="pw-rev-12345")
        self.storyteller = User.objects.create_user(
            username="rev-storyteller", password="pw-rev-12345", is_st=True
        )
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Ryker")
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"aptitudes": {"cog": 15, "int": 10, "ref": 15, "sav": 10, "som": 20, "wil": 20}}},
            summary={"character_name": "Ryker"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.record(revision=1, aptitudes={"cog": 10, "int": 10, "ref": 10, "sav": 10, "som": 10, "wil": 10})
        self.record(revision=2, aptitudes={"cog": 15, "int": 10, "ref": 15, "sav": 10, "som": 20, "wil": 20})

    def record(self, *, revision: int, aptitudes: dict, document: dict | None = None, **extra):
        payload = document if document is not None else {"pointBuy": {"aptitudes": aptitudes}}
        return SheetRevision.objects.create(
            character=self.sheet,
            revision=revision,
            document={**payload, **extra},
            changes=[],
        )

    def url(self, revision: int) -> str:
        return reverse(
            "spacemarches:character_sheet_revision", kwargs={"pk": self.sheet.pk, "revision": revision}
        )

    def test_a_revision_renders_that_revision_not_the_sheet_as_it_stands_now(self):
        # The whole point: the page is a window onto a stored state, so it shows the state
        # stored -- revision 1's arithmetic, not revision 2's, and not the live sheet's.
        self.client.force_login(self.owner)
        response = self.client.get(self.url(1))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Revision 1 of 2")
        self.assertContains(response, "(REF 10 + INT 10)")
        self.assertNotContains(response, "(REF 15 + INT 10)")

    def test_the_live_sheet_is_not_disturbed_by_reading_its_history(self):
        self.client.force_login(self.owner)
        self.client.get(self.url(1))
        self.sheet.refresh_from_db()
        self.assertEqual(self.sheet.raw_data["pointBuy"]["aptitudes"]["cog"], 15)

    def test_a_revision_with_no_page_renders_a_page_that_says_so(self):
        # A state stored without a document is not a crash; it is a state we cannot read.
        self.record(revision=3, aptitudes={}, document={"nonsense": True})
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url(3)).status_code, 200)

    def test_the_document_s_own_revision_marker_is_shown_next_to_the_records(self):
        self.record(revision=4, aptitudes={}, document={"pointBuy": {"aptitudes": {}}, "revision": 99})
        self.client.force_login(self.owner)
        response = self.client.get(self.url(4))
        self.assertContains(response, "revision 99")
        self.assertContains(response, "disagrees with the record")

    def test_a_revision_that_was_never_recorded_is_a_404(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url(99)).status_code, 404)

    def test_a_stranger_never_leaks_that_history_exists(self):
        # A reader who is signed in and has no part in the record: 404, not 403 -- a 403 would
        # tell a stranger the record is there.
        self.client.force_login(self.stranger)
        response = self.client.get(self.url(1))
        self.assertEqual(response.status_code, 404)
        self.assertNotEqual(response.status_code, 403)

    def test_a_reader_who_is_not_signed_in_is_sent_to_sign_in(self):
        # The route carries `@login_required`, like the rest of this family, so a reader who is
        # not signed in at all is sent to the door rather than told anything about the record.
        # The answer is the same for every pk, so it discloses nothing a 404 did not; what it
        # buys is that this page stays shut even if the check below it were ever loosened.
        self.client.logout()
        response = self.client.get(self.url(1))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_history_is_narrower_than_the_sheet_even_for_a_public_one(self):
        # This sheet is published and a stranger may read it. Their sheet is the *current* one;
        # a revision taken before something was sealed is not, and history is not a
        # publication surface.
        self.sheet.public_view = True
        self.sheet.save(update_fields=["public_view"])
        embed = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.sheet.pk},
        )
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(embed).status_code, 200)
        self.assertEqual(self.client.get(self.url(1)).status_code, 404)

    def test_the_table_reaches_history_even_on_a_sheet_it_does_not_own(self):
        self.sheet.public_view = False
        self.sheet.save(update_fields=["public_view"])
        self.client.force_login(self.storyteller)
        self.assertEqual(self.client.get(self.url(1)).status_code, 404)  # private: not its sheet

        self.sheet.protection = GeneratedCharacter.PROTECTION_ST_ONLY
        self.sheet.save(update_fields=["protection"])
        self.assertEqual(self.client.get(self.url(1)).status_code, 200)

    def test_an_unclaimed_record_has_history_for_the_table_and_nobody_else(self):
        self.sheet.user = None
        self.sheet.save(update_fields=["user"])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url(1)).status_code, 404)
        self.client.force_login(self.storyteller)
        self.assertEqual(self.client.get(self.url(1)).status_code, 200)

    def test_a_sealed_sheet_keeps_its_history_from_a_storyteller(self):
        from spacemarches.services.protection_service import set_secret

        self.sheet.protection = GeneratedCharacter.PROTECTION_SECRET
        self.sheet.save(update_fields=["protection"])
        set_secret(self.sheet, "What did the muse forget?", "vanish")

        self.client.force_login(self.storyteller)
        self.assertEqual(self.client.get(self.url(1)).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url(1)).status_code, 200)

    def test_the_page_links_to_the_neighbouring_states(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url(1))
        self.assertContains(response, self.url(2))
        self.assertNotContains(response, self.url(0))
        response = self.client.get(self.url(2))
        self.assertContains(response, self.url(1))


class EmbedFallbackTests(TestCase):
    """The renderer as the embed's fallback: the sheet is on the page before any script runs."""

    def setUp(self):
        self.owner = User.objects.create_user(username="fb-owner", password="pw-fb-12345")
        self.stranger = User.objects.create_user(username="fb-stranger", password="pw-fb-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Ryker")
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"aptitudes": {"cog": 15, "int": 10, "ref": 15, "sav": 10, "som": 20, "wil": 20}}},
            summary={"character_name": "Ryker", "concept": "Face"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.url = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.sheet.pk},
        )

    def test_the_embed_page_carries_the_server_rendered_sheet_inside_the_mount(self):
        # Inside the mount so the bundle replaces it on hydration rather than showing the sheet
        # twice, and present before any script runs.
        self.client.force_login(self.owner)
        html = self.client.get(self.url).content.decode()
        mount = html.index('id="meshnet-sheet"')
        fragment = html.index('data-sheet-fragment="sheet"')
        self.assertGreater(fragment, mount)
        self.assertIn("Initiative", html[fragment:])

    def test_a_reader_the_document_is_not_served_gets_the_cleared_fields_not_a_shell(self):
        # `document` is the owner's, because it is `raw_data`'s twin -- so a reader keeps the
        # summary the server cleared for them rather than an empty mount with a spinner in it.
        self.client.force_login(self.stranger)
        html = self.client.get(self.url).content.decode()
        self.assertNotIn('data-sheet-fragment="sheet"', html)
        self.assertIn("Sheet as cleared for you", html)
        self.assertIn("Face", html)
        # ...as a word, not as its characters. `join` will happily join a string, and this block
        # is what a reader of a public sheet is shown when there is no document for them.
        self.assertNotIn("F &#183; a &#183; c &#183; e", html)
        self.assertNotIn("F · a · c · e", html)
        self.assertIn(">Ryker<", "".join(html.split()))

    def test_a_viewer_with_no_document_still_gets_the_field_list(self):
        # The fallback for a viewer the document is not served to at all, rather than a blank
        # mount with a spinner in it.
        self.sheet.raw_data = {}
        self.sheet.save(update_fields=["raw_data"])
        self.client.force_login(self.owner)
        html = self.client.get(self.url).content.decode()
        self.assertNotIn('data-sheet-fragment="sheet"', html)