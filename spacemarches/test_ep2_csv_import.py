"""Tests for the CSV import path (docs/ep2-content-import.md).

One service (`ep2_csv_service`) sits behind two doors — `manage.py
import_ep2_csv` and the Storyteller upload on a design pack — so these tests
hit both and pin the promises the brief makes: a whole-file refusal writes
nothing, a re-import is stable, and the shipped template itself imports.
"""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.messages import get_messages
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import DesignPack, Ep2Entry
from spacemarches.services.design_pack_service import (
    create_custom_design_pack,
    ensure_canonical_design_packs,
)
from spacemarches.services.ep2_csv_service import (
    MAX_BYTES,
    MAX_ROWS,
    CsvImportRefused,
    import_csv,
    parse_csv,
    validate_rows,
)
from spacemarches.services.ep2_service import format_pack_label

User = get_user_model()

TEMPLATE_PATH = Path(__file__).resolve().parent / "fixtures" / "ep2_import_template.csv"
HEADER = (
    "key,name,category,pack,entry_type,ware_type,complexity,gear_points,"
    "description,reference,storyteller_only"
)
ROW_OK = "grip-pads,Grip Pads,gear,physical-augmentations,physicalTech,BCH,minor,1,Climbing gear.,EP2e p. 326,no"


def csv_file(*lines: str) -> str:
    return "\n".join(lines) + "\n"


class CsvImportTestCase(TestCase):
    """Shared fixture: an owner, an outsider, and one custom pack they can edit."""

    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="csvowner", password="pw")
        self.other = User.objects.create_user(username="csvother", password="pw")
        self.pack = create_custom_design_pack(self.owner, name="CSV Test Pack", slug="csv-test-pack")
        self.template_text = TEMPLATE_PATH.read_text(encoding="utf-8")

    def temp_csv(self, content: str) -> Path:
        handle, name = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        path = Path(name)
        path.write_text(content, encoding="utf-8", newline="")
        self.addCleanup(lambda: path.exists() and path.unlink())
        return path

    def count(self) -> int:
        return Ep2Entry.objects.filter(design_pack=self.pack).count()


class CsvParseTests(CsvImportTestCase):
    def test_shipped_template_imports_cleanly(self):
        rows = parse_csv(self.template_text)
        _, errors = validate_rows(self.pack, rows)
        self.assertEqual(len(rows), 3)
        self.assertEqual(errors, [])

    def test_unknown_column_refuses_the_file(self):
        with self.assertRaises(CsvImportRefused) as ctx:
            parse_csv(csv_file("key,name,category,waretype", "x,X,gear"))
        self.assertIn("Unknown column", ctx.exception.errors[0].message)

    def test_missing_required_column_refuses_the_file(self):
        with self.assertRaises(CsvImportRefused) as ctx:
            parse_csv(csv_file("key,name", "x,X"))
        self.assertIn("category", ctx.exception.errors[0].message)

    def test_stray_comma_in_a_cell_refuses_the_file(self):
        with self.assertRaises(CsvImportRefused) as ctx:
            parse_csv(csv_file("key,name,category", "x,X name,gear,extra"))
        self.assertIn("more cells than the header", ctx.exception.errors[0].message)

    def test_blank_lines_are_skipped_and_row_numbers_follow_the_file(self):
        rows = parse_csv(
            csv_file(HEADER, "first,First,gear", "", "second,Second,bad-category")
        )
        self.assertEqual([row["_row"] for row in rows], ["2", "4"])
        _, errors = validate_rows(self.pack, rows)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].row, 4)

    def test_more_than_max_rows_refuses_the_file(self):
        lines = [HEADER] + [f"k{i},Entry {i},gear" for i in range(MAX_ROWS + 1)]
        with self.assertRaises(CsvImportRefused) as ctx:
            parse_csv("\n".join(lines) + "\n")
        self.assertIn(str(MAX_ROWS), ctx.exception.errors[0].message)

    def test_empty_file_and_header_only_refuse(self):
        for text in ("", "   \n"):
            with self.assertRaises(CsvImportRefused):
                parse_csv(text)
        with self.assertRaises(CsvImportRefused) as ctx:
            parse_csv(csv_file(HEADER))
        self.assertIn("no rows", ctx.exception.errors[0].message)

    def test_bom_and_crlf_are_accepted(self):
        text = "\ufeff" + csv_file(HEADER, ROW_OK).replace("\n", "\r\n")
        rows = parse_csv(text)
        _, errors = validate_rows(self.pack, rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(errors, [])


class CsvServiceTests(CsvImportTestCase):
    def test_valid_rows_are_written_with_namespaced_ids(self):
        result = import_csv(self.owner, self.pack, csv_file(HEADER, ROW_OK))
        self.assertEqual((result.created, result.updated, result.rows), (1, 0, 1))
        entry = Ep2Entry.objects.get(design_pack=self.pack)
        self.assertEqual(entry.entry_id, "csv-test-pack:grip-pads")
        self.assertEqual(entry.system["wareCodes"], ["B", "C", "H"])
        self.assertEqual(entry.system["wareType"], "bioware")
        self.assertEqual(entry.system["complexity"], "minor")
        self.assertEqual(entry.system["acquisition"], {"cost": 1, "resource": "gearPoints"})
        self.assertTrue(entry.is_custom)
        self.assertEqual(entry.created_by, self.owner)

    def test_ware_row_carries_the_group_label_the_highlight_reads(self):
        import_csv(self.owner, self.pack, csv_file(HEADER, ROW_OK))
        entry = Ep2Entry.objects.get(design_pack=self.pack)
        self.assertEqual(entry.system["category"], format_pack_label("physical-augmentations"))
        self.assertEqual(entry.system["category"], "Physical Augmentations")

    def test_morph_row_uses_morph_points(self):
        row = "alder,Alder,morph,biomorphs,morph,,,6,Body.,EP2e p. 100,no"
        import_csv(self.owner, self.pack, csv_file(HEADER, row))
        entry = Ep2Entry.objects.get(design_pack=self.pack)
        self.assertEqual(entry.system["acquisition"], {"cost": 6, "resource": "morphPoints"})

    def test_reimport_is_stable_and_applies_edits(self):
        import_csv(self.owner, self.pack, csv_file(HEADER, ROW_OK))
        edited = ROW_OK.replace("Climbing gear.", "Better climbing gear.")
        result = import_csv(self.owner, self.pack, csv_file(HEADER, edited))
        self.assertEqual((result.created, result.updated), (0, 1))
        self.assertEqual(self.count(), 1)
        entry = Ep2Entry.objects.get(design_pack=self.pack)
        self.assertEqual(entry.description, "Better climbing gear.")

    def test_bad_category_refuses_the_whole_file(self):
        text = csv_file(HEADER, ROW_OK, "clash,Clash,not-a-category")
        with self.assertRaises(CsvImportRefused) as ctx:
            import_csv(self.owner, self.pack, text)
        self.assertEqual(self.count(), 0)
        self.assertTrue(any(e.row == 3 for e in ctx.exception.errors))

    def test_row_without_a_name_is_reported_with_its_row_number(self):
        text = csv_file(HEADER, "k1,Name one,gear", "k2,,gear")
        with self.assertRaises(CsvImportRefused) as ctx:
            import_csv(self.owner, self.pack, text)
        self.assertEqual(self.count(), 0)
        errors = ctx.exception.errors
        self.assertEqual(len(errors), 1)
        self.assertEqual((errors[0].row, errors[0].column), (3, ""))
        self.assertIn("name", errors[0].message.lower())

    def test_duplicate_key_inside_one_file_is_refused(self):
        text = csv_file(HEADER, ROW_OK, ROW_OK)
        with self.assertRaises(CsvImportRefused) as ctx:
            import_csv(self.owner, self.pack, text)
        self.assertEqual(self.count(), 0)
        self.assertTrue(any("duplicate" in e.message for e in ctx.exception.errors))

    def test_key_belonging_to_another_pack_is_refused(self):
        other_pack = create_custom_design_pack(self.owner, name="Elsewhere", slug="elsewhere")
        Ep2Entry.objects.create(
            design_pack=other_pack,
            entry_id="csv-test-pack:grip-pads",
            name="Not Ours",
            category=Ep2Entry.CATEGORY_GEAR,
            pack="other",
        )
        with self.assertRaises(CsvImportRefused) as ctx:
            import_csv(self.owner, self.pack, csv_file(HEADER, ROW_OK))
        self.assertEqual(self.count(), 0)
        self.assertTrue(
            any("already belongs to another pack" in e.message for e in ctx.exception.errors)
        )

    def test_key_too_long_for_the_prefix_is_refused(self):
        long_key = "k" * 60
        text = csv_file(HEADER, f"{long_key},Long Key,gear")
        with self.assertRaises(CsvImportRefused) as ctx:
            import_csv(self.owner, self.pack, text)
        self.assertEqual(self.count(), 0)
        self.assertTrue(any("too long" in e.message for e in ctx.exception.errors))

    def test_formula_leading_cell_is_refused(self):
        text = csv_file(HEADER, "x,=SUM(A1),gear")
        with self.assertRaises(CsvImportRefused):
            import_csv(self.owner, self.pack, text)
        self.assertEqual(self.count(), 0)

    def test_column_error_carries_the_file_line_not_the_row_index(self):
        text = csv_file(HEADER, "ok,Ok,gear", "", "bad2,Bad2,gear,,,ZZ")
        with self.assertRaises(CsvImportRefused) as ctx:
            import_csv(self.owner, self.pack, text)
        column_errors = [e for e in ctx.exception.errors if e.column == "ware_type"]
        self.assertEqual(len(column_errors), 1)
        self.assertEqual(column_errors[0].row, 4)

    def test_unknown_ware_code_is_reported(self):
        text = csv_file(HEADER, "x,X,gear,,,XZ,,,,no")
        with self.assertRaises(CsvImportRefused) as ctx:
            import_csv(self.owner, self.pack, text)
        self.assertTrue(any(e.column == "ware_type" for e in ctx.exception.errors))

    def test_outsider_cannot_import(self):
        with self.assertRaises(PermissionError):
            import_csv(self.other, self.pack, csv_file(HEADER, ROW_OK))
        self.assertEqual(self.count(), 0)

    def test_failure_on_a_later_row_leaves_nothing_written(self):
        text = csv_file(HEADER, ROW_OK, "second,Second,gear")
        real_persist = import_csv.__globals__["persist_custom_entry"]
        calls = {"n": 0}

        def explode(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] > 1:
                raise RuntimeError("write failed midway")
            return real_persist(*args, **kwargs)

        with mock.patch(
            "spacemarches.services.ep2_csv_service.persist_custom_entry", side_effect=explode
        ):
            with self.assertRaises(RuntimeError):
                import_csv(self.owner, self.pack, text)
        self.assertEqual(self.count(), 0)

    def test_official_pack_is_refused_to_a_player(self):
        """Revised in place by D90 (2026-12-16).

        This pin was `test_official_pack_is_refused_even_for_staff`, and it said the opposite of
        what Ari decided (docs/ep2-content-import.md section 18.6): the book packs are open to
        **staff and Storytellers**, which is `roles.runs_the_play_layer`. So the refusal is real but
        it is no longer the whole rule -- the two pins below say who may pass through.
        """
        ensure_canonical_design_packs()
        official = DesignPack.objects.get(slug="ep-crb")
        with self.assertRaises(PermissionError):
            import_csv(self.other, official, csv_file(HEADER, ROW_OK))
        self.assertFalse(Ep2Entry.objects.filter(design_pack=official).exists())

    def test_official_pack_is_importable_by_staff(self):
        """D90: the door is open to the play layer -- staff, here."""
        staff = User.objects.create_user(username="csvstaff", password="pw", is_staff=True)
        ensure_canonical_design_packs()
        official = DesignPack.objects.get(slug="ep-crb")

        result = import_csv(staff, official, csv_file(HEADER, ROW_OK))

        self.assertEqual((result.created, result.updated, result.rows), (1, 0, 1))
        self.assertTrue(Ep2Entry.objects.filter(design_pack=official).exists())

    def test_official_pack_is_importable_by_a_storyteller(self):
        """D90: and to a Storyteller, who is not staff and carries no superuser flag."""
        storyteller = User.objects.create_user(
            username="csvst", password="pw", is_st=True
        )
        ensure_canonical_design_packs()
        official = DesignPack.objects.get(slug="ep-crb")

        result = import_csv(storyteller, official, csv_file(HEADER, ROW_OK))

        self.assertEqual((result.created, result.updated, result.rows), (1, 0, 1))
        self.assertTrue(Ep2Entry.objects.filter(design_pack=official).exists())


class ImportCsvCommandTests(CsvImportTestCase):
    def run_command(self, path: Path, **kwargs):
        out = io.StringIO()
        call_command(
            "import_ep2_csv",
            file=str(path),
            pack=self.pack.slug,
            user=self.owner.username,
            stdout=out,
            **kwargs,
        )
        return out.getvalue()

    def test_command_imports_the_template(self):
        output = self.run_command(TEMPLATE_PATH)
        self.assertIn("3 new", output)
        self.assertEqual(self.count(), 3)

    def test_command_refuses_a_bad_file_and_writes_nothing(self):
        path = self.temp_csv(csv_file(HEADER, ROW_OK, "bad,Bad,not-a-category"))
        with self.assertRaises(CommandError):
            self.run_command(path)
        self.assertEqual(self.count(), 0)

    def test_command_dry_run_writes_nothing(self):
        path = self.temp_csv(csv_file(HEADER, ROW_OK))
        output = self.run_command(path, dry_run=True)
        self.assertIn("Nothing was written", output)
        self.assertEqual(self.count(), 0)

    def test_dry_run_refuses_a_pack_the_caller_may_not_write(self):
        """A --dry-run answers the question the real import answers.

        Found by reading the dry run against its own promise (2026-12-09): the
        report path validated rows and never asked who was asking, so a pack the
        caller may not write to reported "rows would import" and the apply path then
        refused the same file.

        Revised in place by D90 (2026-12-16): the caller was `staff`, because an official pack
        refused *everyone* then. It now refuses only accounts that do not run the play layer
        (docs/ep2-content-import.md section 18.6), so the caller here is a player. The property
        this pin carries -- one answer, not two -- is unchanged.
        """
        player = User.objects.create_user(username="csvplayer", password="pw")
        ensure_canonical_design_packs()
        official = DesignPack.objects.get(slug="ep-crb")
        path = self.temp_csv(csv_file(HEADER, ROW_OK))

        def run(**extra):
            return call_command(
                "import_ep2_csv",
                file=str(path),
                pack=official.slug,
                user=player.username,
                stdout=io.StringIO(),
                **extra,
            )

        with self.assertRaises(CommandError) as report:
            run(dry_run=True)
        with self.assertRaises(CommandError) as applied:
            run()
        # One answer, not two: the report path refuses in the apply path's own words.
        self.assertEqual(str(report.exception), str(applied.exception))
        self.assertIn("permission", str(applied.exception).lower())
        self.assertFalse(Ep2Entry.objects.filter(design_pack=official).exists())

    def test_command_create_only_refuses_an_existing_row(self):
        path = self.temp_csv(csv_file(HEADER, ROW_OK))
        self.run_command(path)
        with self.assertRaises(CommandError):
            self.run_command(path, create_only=True)
        self.assertEqual(self.count(), 1)

    def test_command_unknown_pack_user_and_file(self):
        path = self.temp_csv(csv_file(HEADER, ROW_OK))
        for kwargs in (
            {"pack": "no-such-pack"},
            {"user": "no-such-user"},
        ):
            with self.assertRaises(CommandError):
                call_command(
                    "import_ep2_csv",
                    file=str(path),
                    pack=kwargs.get("pack", self.pack.slug),
                    user=kwargs.get("user", self.owner.username),
                )
        with self.assertRaises(CommandError):
            call_command(
                "import_ep2_csv",
                file=str(self.pack.slug) + ".missing",
                pack=self.pack.slug,
                user=self.owner.username,
            )

    def test_command_refuses_a_file_that_is_not_utf8(self):
        handle, name = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        path = Path(name)
        path.write_bytes(b"\xff\xfe\x00,garbage,\x80")
        self.addCleanup(lambda: path.exists() and path.unlink())
        with self.assertRaises(CommandError):
            self.run_command(path)


class CsvUploadViewTests(CsvImportTestCase):
    def upload(self, content: bytes, user=None):
        user = user or self.owner
        self.client.force_login(user)
        return self.client.post(
            reverse("spacemarches:design_pack_detail", kwargs={"slug": self.pack.slug}),
            {
                "action": "import_pack_csv",
                "csv_file": SimpleUploadedFile("rows.csv", content, content_type="text/csv"),
            },
        )

    def test_anonymous_upload_is_sent_to_login(self):
        response = self.client.post(
            reverse("spacemarches:design_pack_detail", kwargs={"slug": self.pack.slug}),
            {"action": "import_pack_csv"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])
        self.assertEqual(self.count(), 0)

    def test_outsider_sees_read_only_refusal(self):
        response = self.upload(csv_file(HEADER, ROW_OK).encode(), user=self.other)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.count(), 0)

    def test_upload_success_redirects_with_counts(self):
        response = self.upload(csv_file(HEADER, ROW_OK).encode())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.count(), 1)
        messages_list = list(get_messages(response.wsgi_request))
        self.assertTrue(any("1 created" in str(m) for m in messages_list))

    def test_refused_file_renders_the_report_and_writes_nothing(self):
        response = self.upload(csv_file(HEADER, ROW_OK, "bad,Bad,not-a-category").encode())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.count(), 0)
        errors = response.context["csv_errors"]
        self.assertTrue(any(e["row"] == 3 for e in errors))
        self.assertEqual(len(response.context["csv_rows"]), 2)
        self.assertContains(response, "none were imported")

    def test_missing_and_oversized_and_malformed_uploads_are_refused(self):
        self.client.force_login(self.owner)
        url = reverse("spacemarches:design_pack_detail", kwargs={"slug": self.pack.slug})
        missing = self.client.post(url, {"action": "import_pack_csv"})
        self.assertContains(missing, "Choose a CSV file")
        big = self.upload(b"a" * (MAX_BYTES + 1))
        self.assertContains(big, "MB limit")
        self.assertEqual(self.count(), 0)
        broken = self.upload(b"\xff\xfe,not utf-8,\x80")
        self.assertContains(broken, "not valid UTF-8")
        self.assertEqual(self.count(), 0)

    def test_pack_page_offers_the_template_download(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:design_pack_detail", kwargs={"slug": self.pack.slug})
        )
        self.assertContains(response, reverse("spacemarches:ep2_csv_template"))
        self.assertContains(response, 'name="csv_file"')

    def test_template_download_serves_the_csv(self):
        response = self.client.get(reverse("spacemarches:ep2_csv_template"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("attachment", response["Content-Disposition"])
        body = response.content.decode("utf-8")
        self.assertTrue(body.startswith("key,name,category"))
        self.assertIn("cortical-stack", body)

    def test_command_and_web_door_produce_the_same_counts(self):
        web_pack = self.pack
        command_pack = create_custom_design_pack(self.owner, name="Second", slug="csv-second")
        path = self.temp_csv(self.template_text)
        call_command(
            "import_ep2_csv",
            file=str(path),
            pack=command_pack.slug,
            user=self.owner.username,
        )
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("spacemarches:design_pack_detail", kwargs={"slug": web_pack.slug}),
            {
                "action": "import_pack_csv",
                "csv_file": SimpleUploadedFile(
                    "rows.csv", self.template_text.encode(), content_type="text/csv"
                ),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            Ep2Entry.objects.filter(design_pack=command_pack).count(),
            Ep2Entry.objects.filter(design_pack=web_pack).count(),
        )