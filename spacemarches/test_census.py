import json
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.census import (
    get_all_census_questions,
    get_census_attribution,
    get_census_chapters,
    get_census_meta,
    get_census_question,
    get_chapter_questions,
    load_census_schema,
)
from spacemarches.models import (
    CensusAnswerState,
    CensusWalk,
    CharacterDossier,
    DossierTimelineEvent,
    EclipsePhaseCensus,
    GeneratedCharacter,
    ProtectionAccessLog,
)
from spacemarches.services.census_service import (
    compute_census_stats,
    create_census,
    current_walk,
    export_census_html,
    export_census_json,
    export_census_markdown,
    save_census_answer,
)
from spacemarches.services.protection_service import protection_state, set_secret

User = get_user_model()


class CensusSchemaTests(TestCase):
    def test_schema_preserves_community_chapters_and_framing(self):
        schema = load_census_schema()
        meta = get_census_meta()
        self.assertEqual(schema["license"], "CC BY-NC-SA 3.0")
        self.assertIn("ShadowDragon8685", meta["attribution_notice"])
        self.assertIn("GearheadLydia", meta["attribution_notice"])
        self.assertEqual(len(meta["intro_paragraphs"]), 5)
        self.assertTrue(any("Revision 13" in line for line in meta["tracked_changes"]))
        self.assertTrue(any("Moved Questions" in p or "appendix" in p.lower() for p in meta["appendix_notice"]))
        self.assertGreater(len(meta["tracked_changes"]), 30)
        self.assertGreaterEqual(len(meta["legal_notice"]), 4)
        self.assertTrue(any("Creative Commons Attribution-Noncommercial-Share Alike 3.0" in p for p in meta["legal_notice"]))

        chapters = get_census_chapters(include_appendix=True)
        self.assertEqual(len(chapters), 10)
        self.assertEqual(chapters[0]["id"], "origins")
        self.assertEqual(chapters[-1]["id"], "appendix")
        self.assertTrue(chapters[-1]["is_appendix"])

        all_items = get_all_census_questions(include_sexuality=True, include_appendix=True, answerable_only=False)
        answerable = get_all_census_questions(include_sexuality=True, include_appendix=True, answerable_only=True)
        self.assertEqual(len(all_items), 126)
        self.assertEqual(len(answerable), 124)

        for key in [
            "1", "5", "6", "6.1", "6.1f1", "6.1f4", "6.1j",
            "6.2", "6.2a1", "6.2h", "6.2o",
            "11", "11L", "11x",
            "12", "12A", "12D",
            "13", "13a", "13b", "13c", "13c9", "13d_stub", "13e", "13e5",
            "14", "14h", "15", "15f", "16", "16c",
            "13d", "13d1", "13d6",
        ]:
            self.assertIsNotNone(get_census_question(key), f"Missing schema item {key}")

        q_titans = get_census_question("6.1j")
        self.assertIn("point of Rez", q_titans["primer"])
        q_stub = get_census_question("13d_stub")
        self.assertFalse(q_stub["answerable"])
        self.assertIn("moved to the appendix", q_stub["primer"])

    def test_optional_filtering(self):
        no_app = get_all_census_questions(include_sexuality=True, include_appendix=False, answerable_only=True)
        no_sex = get_all_census_questions(include_sexuality=False, include_appendix=False, answerable_only=True)
        self.assertEqual(len(no_app), 117)  # 124 - 7 appendix items
        self.assertEqual(len(no_sex), 101)  # 117 - (10 in 13c..c9 + 6 in 13e..e5)
        ids_no_sex = {q["id"] for q in no_sex}
        self.assertNotIn("13c", ids_no_sex)
        self.assertNotIn("13e1", ids_no_sex)
        self.assertNotIn("13d1", ids_no_sex)


class CensusServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="census_user", password="pw12345!")
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Nova Kestrel",
            slug="nova-kestrel",
        )
        self.sheet = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Nova Kestrel",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
        )

    def test_create_save_clear_and_exports(self):
        census = create_census(
            self.user,
            character_name="",
            dossier=self.dossier,
            character=self.sheet,
        )
        self.assertEqual(census.character_name, "Nova Kestrel")
        self.assertEqual(census.slug, "nova-kestrel")
        self.assertEqual(census.dossier, self.dossier)
        self.assertEqual(census.character, self.sheet)

        saved = save_census_answer(census, "1", "I was on Luna when the uplinks died.", voice="first_person")
        self.assertTrue(saved["answered"])
        self.assertEqual(saved["voice"], "first_person")
        save_census_answer(census, "6.1j", "The TITANs remain an existential dread.", voice="omniscient")

        with self.assertRaises(ValueError):
            save_census_answer(census, "13d_stub", "Not answerable")
        with self.assertRaises(ValueError):
            save_census_answer(census, "999", "Unknown")

        stats = compute_census_stats(census)
        self.assertEqual(stats["answered_count"], 2)
        self.assertEqual(stats["total_questions"], 117)

        md = export_census_markdown(census)
        self.assertIn("# Eclipse Phase Character Questionnaire: Nova Kestrel", md)
        self.assertIn("I was on Luna when the uplinks died.", md)
        self.assertIn("Creative Commons", md)
        self.assertIn("ShadowDragon8685", md)

        # XSS sanitization in HTML export
        save_census_answer(census, "2", '<script>alert("xss")</script> Grown in a vat.')
        html_out = export_census_html(census)
        self.assertNotIn('<script>alert("xss")</script>', html_out)
        self.assertIn("&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;", html_out)
        self.assertIn('<a href="https://docs.google.com/document/d/16xufvywcntUv75oW-LBOKab536s1vkZEq_fF8jXMe4g/edit#heading=h.yfxvgs50z90t"', html_out)
        self.assertIn('<a href="https://docs.google.com/document/d/1XiHbqf5WCdJNzzdggdZcrKyabY_V1-mKFXUMBad1lOw/edit"', html_out)
        self.assertIn('<a href="https://spacemarches.space"', html_out)

        payload = export_census_json(census)
        self.assertEqual(payload["license"], "CC BY-NC-SA 3.0")
        self.assertEqual(len(payload["responses"]), 3)

        cleared = save_census_answer(census, "1", "   ")
        self.assertFalse(cleared["answered"])
        self.assertEqual(compute_census_stats(census)["answered_count"], 2)


class CensusViewsAndProtectionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="alice", password="pw12345!")
        self.other = User.objects.create_user(username="bob", password="pw12345!")
        self.st = User.objects.create_user(username="storyteller", password="pw12345!", is_st=True)
        self.dossier = CharacterDossier.objects.create(
            user=self.owner,
            character_name="Vesper Vance",
            slug="vesper-vance",
        )
        self.census = EclipsePhaseCensus.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Vesper Vance",
            slug="vesper-vance",
        )

    def test_auth_gating_and_user_isolation(self):
        list_url = reverse("spacemarches:census_list")
        detail_url = reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk})
        # Anon browsers get only their own session-bound unclaimed census (none here), never others'.
        resp = self.client.get(list_url)
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, self.census.slug)
        self.assertEqual(self.client.get(detail_url).status_code, 404)

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(detail_url).status_code, 404)

    def test_walkthrough_navigation_ajax_save_and_appendix_opt_in(self):
        self.client.force_login(self.owner)
        portal_resp = self.client.get(reverse("spacemarches:portal"))
        self.assertContains(portal_resp, reverse("spacemarches:census_list"))
        dossier_resp = self.client.get(reverse("spacemarches:dossier_detail", kwargs={"slug": self.dossier.slug}))
        self.assertContains(dossier_resp, reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk}))
        self.assertContains(dossier_resp, "https://spacemarches.space")
        list_resp = self.client.get(reverse("spacemarches:census_list"))
        self.assertContains(list_resp, "https://docs.google.com/document/d/16xufvywcntUv75oW-LBOKab536s1vkZEq_fF8jXMe4g/edit#heading=h.yfxvgs50z90t")
        self.assertContains(list_resp, "https://docs.google.com/document/d/1XiHbqf5WCdJNzzdggdZcrKyabY_V1-mKFXUMBad1lOw/edit")
        self.assertContains(list_resp, "https://spacemarches.space")

        # Appendix gated off by default
        app_resp = self.client.get(reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk}) + "?chapter=appendix")
        self.assertEqual(app_resp.status_code, 200)
        self.assertContains(app_resp, "Show Sensitive Topics Section")
        self.assertNotContains(app_resp, 'id="census-q-13d1"')
        self.assertNotContains(app_resp, "Rape and sexual assault.")

        # Opt in to appendix
        self.client.post(
            reverse("spacemarches:census_settings", kwargs={"pk": self.census.pk}),
            {"action": "toggle_appendix", "chapter": "appendix"},
        )
        app_resp2 = self.client.get(reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk}) + "?chapter=appendix")
        self.assertContains(app_resp2, 'id="census-q-13d1"')
        self.assertContains(app_resp2, "Rape and sexual assault.")

        # AJAX answer save
        ans_url = reverse("spacemarches:census_answer", kwargs={"pk": self.census.pk})
        ajax_resp = self.client.post(
            ans_url,
            data=json.dumps({"question_id": "1", "answer_text": "Escaped Earth orbit.", "voice": "first_person"}),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(ajax_resp.status_code, 200)
        payload = ajax_resp.json()
        self.assertTrue(payload["answered"])
        self.assertEqual(payload["stats"]["answered_count"], 1)

        # Exports work
        md_resp = self.client.get(reverse("spacemarches:census_export", kwargs={"pk": self.census.pk}) + "?format=md")
        self.assertEqual(md_resp.status_code, 200)
        self.assertIn("Escaped Earth orbit.", md_resp.content.decode("utf-8"))
        json_resp = self.client.get(reverse("spacemarches:census_export", kwargs={"pk": self.census.pk}) + "?format=json")
        self.assertEqual(json_resp.status_code, 200)
        self.assertEqual(json_resp.json()["character_name"], "Vesper Vance")

    def test_public_review_and_protection_locks(self):
        save_census_answer(self.census, "1", "Classified Fall memory.")
        review_url = reverse("spacemarches:census_review", kwargs={"pk": self.census.pk})

        # Private by default for outsiders
        self.assertEqual(self.client.get(review_url).status_code, 404)

        # Enable public review + secret lock
        self.census.public_view = True
        self.census.protection = GeneratedCharacter.PROTECTION_SECRET
        self.census.save()
        set_secret(self.census, "Which hab burned?", "O'Neill")

        locked_resp = self.client.get(review_url)
        self.assertEqual(locked_resp.status_code, 200)
        self.assertContains(locked_resp, "Which hab burned?")
        self.assertNotContains(locked_resp, "Classified Fall memory.")

        # Unlock via wrong answer fails
        self.client.post(review_url, {"action": "unlock_census", "answer": "wrong"})
        self.assertNotContains(self.client.get(review_url), "Classified Fall memory.")

        # Unlock via right answer reveals and logs access
        self.client.post(review_url, {"action": "unlock_census", "answer": "O'Neill"})
        unlocked_resp = self.client.get(review_url)
        self.assertContains(unlocked_resp, "Classified Fall memory.")
        self.assertTrue(
            ProtectionAccessLog.objects.filter(
                target_kind=ProtectionAccessLog.TARGET_CENSUS,
                target_pk=self.census.pk,
                protection_type=GeneratedCharacter.PROTECTION_SECRET,
            ).exists()
        )

        # ST-Only lock
        self.census.protection = GeneratedCharacter.PROTECTION_ST_ONLY
        self.census.save()
        self.client.force_login(self.other)
        non_st_resp = self.client.get(review_url)
        self.assertContains(non_st_resp, "Storyteller Access Required")
        self.assertNotContains(non_st_resp, "Classified Fall memory.")

        self.client.force_login(self.st)
        st_resp = self.client.get(review_url)
        self.assertContains(st_resp, "Classified Fall memory.")
        self.assertTrue(
            ProtectionAccessLog.objects.filter(
                target_kind=ProtectionAccessLog.TARGET_CENSUS,
                target_pk=self.census.pk,
                viewer=self.st,
                protection_type=GeneratedCharacter.PROTECTION_ST_ONLY,
            ).exists()
        )
        # Owner sees Security Log on census_detail
        self.client.force_login(self.owner)
        owner_detail = self.client.get(reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk}))
        self.assertContains(owner_detail, "Security Log")
        self.assertContains(owner_detail, "storyteller")


class CensusUxAndCrossSyncTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ux_alice", password="pw12345!")
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Lyra Orbit",
            slug="lyra-orbit",
        )
        self.census = EclipsePhaseCensus.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Lyra Orbit",
            slug="lyra-orbit",
        )

    def test_schema_primers_have_paragraph_breaks_and_clean_appendix_meta(self):
        meta = get_census_meta()
        self.assertTrue(any("It will give you" in p for p in meta["intro_paragraphs"]))
        self.assertFalse(any("Iit will give you" in p for p in meta["intro_paragraphs"]))
        chapters = get_census_chapters(include_appendix=True)
        appendix_ch = next(c for c in chapters if c["id"] == "appendix")
        self.assertEqual(appendix_ch["number"], "Appendix")
        self.assertEqual(appendix_ch["title"], "Sensitive Topics")
        self.assertEqual(appendix_ch["description"], "")
        for qid in ("5", "6", "6.1j", "6.2o", "13a", "15f"):
            q = get_census_question(qid)
            self.assertIn("\n\n", q["primer"], f"Expected paragraph breaks in primer for {qid}")

    def test_view_all_default_untruncated_chapters_appendix_copy_and_clear_ajax(self):
        self.client.force_login(self.user)
        url = reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        # Default View All mode shows sections from multiple chapters immediately
        self.assertIn('id="chapter-origins"', html)
        self.assertIn('id="chapter-politics"', html)
        self.assertIn('id="chapter-exosolar"', html)
        self.assertIn('id="census-q-1"', html)
        self.assertIn('id="census-q-6"', html)
        # Full chapter titles are never truncated
        self.assertIn("Fall, Origin, Morph, Home &amp; Livelihood", html)
        self.assertIn("Politics &amp; Polarizing Entities", html)
        self.assertIn("Gender, Sex &amp; Relationships", html)
        self.assertIn("Appendix: Sensitive Topics", html)
        # Awkward legacy appendix copy is gone
        self.assertNotIn("Chapter Appendix", html)
        self.assertNotIn("Moved Questions (Opt-In Content Warning)", html)
        self.assertNotIn("Content-warned topics (13d1", html)
        # Clear/Skip AJAX bug fix: JS uses form.getAttribute("action"), never form.action
        self.assertIn('form.getAttribute("action")', html)
        self.assertNotIn("fetch(form.action", html)
        # Primers render structured <p> paragraphs via |linebreaks
        self.assertIn('<div class="sm-primer"><p>', html)

        # Save then Clear via AJAX JSON
        ans_url = reverse("spacemarches:census_answer", kwargs={"pk": self.census.pk})
        save_resp = self.client.post(
            ans_url,
            data=json.dumps({"question_id": "1", "action": "save", "answer_text": "Born on Ceres."}),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(save_resp.status_code, 200)
        self.assertTrue(save_resp.json()["answered"])
        clear_resp = self.client.post(
            ans_url,
            data=json.dumps({"question_id": "1", "action": "clear", "answer_text": ""}),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(clear_resp.status_code, 200)
        self.assertFalse(clear_resp.json()["answered"])
        self.assertEqual(clear_resp.json()["stats"]["answered_count"], 0)

    def test_census_dossier_bidirectional_sync_and_backfill(self):
        from spacemarches.services.dossier_service import save_dossier_answer

        self.client.force_login(self.user)
        # Saving Census [11j] (character name) propagates to Dossier [1]
        save_res = save_census_answer(self.census, "11j", "Lyra K. Orbit (callsign: Spar)")
        self.assertEqual(save_res.get("synced_dossier_qid"), "1")
        self.dossier.refresh_from_db()
        self.assertEqual(self.dossier.responses["1"]["answer"], "Lyra K. Orbit (callsign: Spar)")
        self.assertEqual(self.dossier.responses["1"]["source"], "census_sync")

        # Clearing Census [11j] succeeds cleanly without crashing Dossier immutability
        clear_res = save_census_answer(self.census, "11j", "")
        self.assertFalse(clear_res["answered"])
        self.dossier.refresh_from_db()
        self.assertEqual(self.dossier.responses["1"]["answer"], "Lyra K. Orbit (callsign: Spar)")

        # Saving Dossier [6.2f] (Muse) propagates to Census [12]
        d_res = save_dossier_answer(self.dossier, "6.2f", "Helios (custom AI muse)", source="web")
        self.assertEqual(d_res.get("synced_census_qid"), "12")
        self.census.refresh_from_db()
        self.assertEqual(self.census.responses["12"]["answer"], "Helios (custom AI muse)")

        # Backfill when linking a new Census to an existing Dossier with answered questions
        save_dossier_answer(self.dossier, "6.1g", "Survived the Fall aboard an orbital tug.", source="web")
        second_census = create_census(self.user, character_name="Lyra Second", dossier=self.dossier)
        self.assertEqual(second_census.responses["1"]["answer"], "Survived the Fall aboard an orbital tug.")
        self.assertEqual(second_census.responses["12"]["answer"], "Helios (custom AI muse)")

        # Detail templates display sync pills
        census_html = self.client.get(reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk})).content.decode("utf-8")
        dossier_html = self.client.get(reverse("spacemarches:dossier_detail", kwargs={"slug": self.dossier.slug})).content.decode("utf-8")
        self.assertIn("Synced with Dossier [6.1g]", census_html)
        self.assertIn("Synced with Census [1]", dossier_html)

    def test_sensitive_sexuality_wording_and_section_navigator_drawer(self):
        self.client.force_login(self.user)
        url = reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk})
        html = self.client.get(url).content.decode("utf-8")
        self.assertIn("Include sensitive sexuality questions (Section 13)", html)
        self.assertIn("Hide Sensitive Sexuality Questions", html)
        self.assertNotIn("Show Optional Sexuality Questions", html)
        self.assertNotIn("Hide Optional Sexuality Questions", html)
        self.assertIn('id="sm-census-drawer"', html)
        self.assertIn('id="sm-census-drawer-fab"', html)
        self.assertIn('id="sm-census-nav-search"', html)
        self.assertIn("Sections &amp; Focus", html)

        toggle_resp = self.client.post(
            reverse("spacemarches:census_settings", kwargs={"pk": self.census.pk}),
            {"action": "toggle_sexuality", "chapter": "all"},
            follow=True,
        )
        toggled_html = toggle_resp.content.decode("utf-8")
        self.assertIn("Show Sensitive Sexuality Questions", toggled_html)
        self.assertIn("Sensitive sexuality questions (13c, 13e) hidden.", toggled_html)


class CensusWalkTests(TestCase):
    """The walk: where a census left off, what it kept, and the line it leaves on the rail.

    Slice 1 of the scenario engine (N11a: the census gains a cursor and stays itself; N12a: every
    answer is retained as a state). These tests name the promises the brief made -- including the
    two it refuses to fake: a census with no dossier has no rail, and a chapter commits once.
    """

    def setUp(self):
        self.user = User.objects.create_user(username="census_walker", password="pw12345!")
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Nova Kestrel",
            slug="nova-kestrel",
        )
        self.census = create_census(self.user, character_name="Nova Kestrel", dossier=self.dossier)

    def _order(self, census=None) -> list[str]:
        """The walk's order for this census, asked of the document rather than assumed."""
        census = census if census is not None else self.census
        return [
            q["id"]
            for q in get_all_census_questions(
                include_sexuality=bool(census.show_sexuality_sections),
                include_appendix=bool(census.show_sensitive_appendix),
                answerable_only=True,
            )
        ]

    def _smallest_enabled_chapter(self) -> tuple[str, list[str]]:
        """An enabled chapter with the fewest answerable prompts.

        Derived from compute_census_stats -- the same judgement the code uses to decide a chapter is
        complete -- so the test cannot pass by restating the rule some other way.
        """
        best: tuple[str, list[str]] | None = None
        for chapter in compute_census_stats(self.census)["chapters"]:
            if not chapter["is_enabled"] or not chapter["total_questions"]:
                continue
            ids = [
                q["id"]
                for q in get_chapter_questions(
                    chapter["id"],
                    include_sexuality=bool(self.census.show_sexuality_sections),
                    include_appendix=True,
                    answerable_only=True,
                )
            ]
            if ids and (best is None or len(ids) < len(best[1])):
                best = (chapter["id"], ids)
        self.assertIsNotNone(best, "the census document has no enabled answerable chapter")
        return best

    def test_answering_advances_one_walk_row(self):
        order = self._order()
        self.assertGreater(len(order), 2)

        saved = save_census_answer(self.census, order[0], "Amber light", controller=self.user)
        walk = CensusWalk.objects.get(census=self.census, controller=self.user)
        self.assertEqual(walk.tick, 1)
        self.assertEqual(walk.question_id, order[1])
        self.assertEqual(walk.status, CensusWalk.STATUS_ACTIVE)
        self.assertEqual(saved["walk"]["id"], walk.pk)

        save_census_answer(self.census, order[1], "Still amber", controller=self.user)
        walk.refresh_from_db()
        self.assertEqual(walk.tick, 2)
        self.assertEqual(walk.question_id, order[2])
        self.assertEqual(CensusWalk.objects.filter(census=self.census).count(), 1)

    def test_every_answer_is_retained_and_the_revision_comes_from_the_stored_rows(self):
        order = self._order()
        save_census_answer(self.census, order[0], "first reading", controller=self.user)
        save_census_answer(self.census, order[0], "second reading", controller=self.user)

        states = list(CensusAnswerState.objects.filter(census=self.census).order_by("revision"))
        self.assertEqual([state.revision for state in states], [1, 2])
        self.assertEqual([state.answer for state in states], ["first reading", "second reading"])
        self.assertEqual(self.census.responses[order[0]]["answer"], "second reading")

        # A writer this call was never told about. The next revision has to come from the stored
        # rows, not from anything the caller was holding -- the defect the sheet save had, not
        # repeated here.
        CensusAnswerState.objects.create(
            census=self.census,
            question_id=order[0],
            revision=7,
            answer="written by someone else",
        )
        saved = save_census_answer(self.census, order[0], "third reading", controller=self.user)
        self.assertEqual(saved["revision"], 8)

    def test_a_clear_is_a_state_too(self):
        order = self._order()
        save_census_answer(self.census, order[0], "an answer", controller=self.user)
        cleared = save_census_answer(self.census, order[0], "", controller=self.user)

        self.assertFalse(cleared["answered"])
        self.assertEqual(cleared["updated_at"], "")
        self.assertNotIn(order[0], self.census.responses)
        states = list(CensusAnswerState.objects.filter(census=self.census).order_by("revision"))
        self.assertEqual([state.answer for state in states], ["an answer", ""])

    def test_a_completed_chapter_leaves_one_line_and_only_one(self):
        chapter_id, ids = self._smallest_enabled_chapter()
        self.assertTrue(ids)
        for question_id in ids:
            save_census_answer(self.census, question_id, "answered", controller=self.user)

        lines = DossierTimelineEvent.objects.filter(
            dossier=self.dossier, kind=DossierTimelineEvent.KIND_CENSUS
        )
        self.assertEqual(lines.count(), 1)
        line = lines.get()
        self.assertIn("Census", line.title)
        self.assertEqual(line.clearance_kind, DossierTimelineEvent.CLEARANCE_NONE)
        # No authored fiction date: a questionnaire has none, so the rail shows the audit clock.
        self.assertIsNone(line.occurred_on)
        self.assertIsNone(line.revision)
        self.assertEqual(line.body.startswith("Census chapter completed for Nova Kestrel"), True)

        save_census_answer(self.census, ids[0], "answered again", controller=self.user)
        self.assertEqual(lines.count(), 1)

    def test_an_unlinked_census_walks_without_a_line(self):
        loose = create_census(self.user, character_name="Loose Ends")
        order = self._order(loose)
        saved = save_census_answer(loose, order[0], "an answer", controller=self.user)

        self.assertTrue(saved["answered"])
        self.assertEqual(CensusWalk.objects.filter(census=loose).count(), 1)
        self.assertEqual(saved["anchored_chapters"], [])
        self.assertEqual(DossierTimelineEvent.objects.count(), 0)

    def test_a_protected_census_leaves_a_protected_line(self):
        self.census.protection = GeneratedCharacter.PROTECTION_ST_ONLY
        self.census.save(update_fields=["protection"])
        _chapter_id, ids = self._smallest_enabled_chapter()
        for question_id in ids:
            save_census_answer(self.census, question_id, "answered", controller=self.user)

        line = DossierTimelineEvent.objects.get(kind=DossierTimelineEvent.KIND_CENSUS)
        self.assertEqual(line.clearance_kind, DossierTimelineEvent.CLEARANCE_ST_ONLY)

    def test_the_walk_records_who_is_driving(self):
        narrator = User.objects.create_user(username="census_narrator", password="pw12345!")
        order = self._order()
        save_census_answer(self.census, order[0], "the player's reading", controller=self.user)
        save_census_answer(self.census, order[0], "the narrator's reading", controller=narrator)

        self.assertEqual(CensusWalk.objects.filter(census=self.census).count(), 2)
        self.assertEqual(current_walk(self.census, self.user).controller_id, self.user.pk)
        self.assertEqual(current_walk(self.census, narrator).controller_id, narrator.pk)

    def test_the_view_drives_the_same_walk_and_the_page_shows_it(self):
        order = self._order()
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("spacemarches:census_answer", kwargs={"pk": self.census.pk}),
            data=json.dumps({"question_id": order[0], "answer": "through the door"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "saved")
        self.assertEqual(payload["walk"]["question_id"], order[1])
        self.assertEqual(CensusWalk.objects.filter(census=self.census).count(), 1)

        page = self.client.get(reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk}))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context["walk"].tick, 1)
        self.assertContains(page, "tick 1")

    def test_a_sync_is_not_a_walk_step(self):
        """The cross-sync backfill moves values; it does not drive the reader's cursor."""
        order = self._order()
        save_census_answer(
            self.census,
            order[0],
            "backfilled from the dossier",
            propagate=False,
            advance_walk=False,
        )
        self.assertEqual(CensusWalk.objects.filter(census=self.census).count(), 0)
        self.assertEqual(DossierTimelineEvent.objects.count(), 0)
        # It is still a change of the record, so it is still a retained state.
        states = CensusAnswerState.objects.filter(census=self.census)
        self.assertEqual(states.count(), 1)
        self.assertEqual(states.get().answer, "backfilled from the dossier")
        self.assertEqual(self.census.responses[order[0]]["answer"], "backfilled from the dossier")

    def test_clearing_an_answer_does_not_take_the_line_back(self):
        """An anchor says what happened, not what is true now: history is not rewritten."""
        _chapter_id, ids = self._smallest_enabled_chapter()
        for question_id in ids:
            save_census_answer(self.census, question_id, "answered", controller=self.user)
        lines = DossierTimelineEvent.objects.filter(kind=DossierTimelineEvent.KIND_CENSUS)
        self.assertEqual(lines.count(), 1)

        save_census_answer(self.census, ids[0], "", controller=self.user)
        self.assertEqual(lines.count(), 1)

    def test_an_anonymous_walk_is_found_again_rather_than_recreated(self):
        """The one-active-walk constraint cannot deduplicate NULL controllers; the code must."""
        loose = create_census(None, character_name="Unclaimed Walk")
        order = self._order(loose)
        save_census_answer(loose, order[0], "first", controller=None)
        save_census_answer(loose, order[1], "second", controller=None)
        walks = CensusWalk.objects.filter(census=loose)
        self.assertEqual(walks.count(), 1)
        self.assertEqual(walks.get().tick, 2)
        self.assertIsNone(walks.get().controller_id)

    def test_the_page_says_where_a_walk_would_start_before_it_does(self):
        """An unstarted walk is described from the order, and a GET still writes nothing."""
        first_id = self._order()[0]
        self.client.force_login(self.user)
        page = self.client.get(reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk}))
        self.assertEqual(page.status_code, 200)
        self.assertIsNone(page.context["walk"])
        self.assertEqual(page.context["walk_question"]["id"], first_id)
        self.assertContains(page, "not started")
        self.assertContains(page, "#census-q-" + first_id)
        self.assertEqual(CensusWalk.objects.filter(census=self.census).count(), 0)

    def test_the_walk_link_reaches_the_prompt_and_not_just_the_chapter(self):
        order = self._order()
        self.client.force_login(self.user)
        save_census_answer(self.census, order[0], "an answer", controller=self.user)
        walk = CensusWalk.objects.get(census=self.census)
        page = self.client.get(
            reverse("spacemarches:census_detail", kwargs={"pk": self.census.pk}),
            {"chapter": walk.chapter_id},
        )
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'id="census-q-' + walk.question_id + '"')
        self.assertContains(page, "#census-q-" + walk.question_id)
