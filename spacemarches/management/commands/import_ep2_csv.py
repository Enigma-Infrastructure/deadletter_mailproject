"""Import Ep2Entry rows from a CSV file — validated as a whole, written in one transaction.

See ``docs/ep2-content-import.md`` for the format and the refusal rules.  The
browser upload on a design pack page calls the same service functions, so the
command and the page cannot disagree.

    manage.py import_ep2_csv --file entries.csv --pack ep-crb --user alice
"""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model

from spacemarches.models import DesignPack, Ep2Entry
from spacemarches.services.design_pack_service import ensure_can_edit_design_pack
from spacemarches.services.ep2_corpus_service import project_corpus, read_corpus
from spacemarches.services.ep2_csv_service import adopt_existing_identity
from spacemarches.services.ep2_csv_service import (
    CsvError,
    CsvImportRefused,
    import_rows,
    parse_csv,
    validate_rows,
)


def _report(errors, stream) -> None:
    for error in errors:
        where = f"row {error.row}" + (f", column {error.column}" if error.column else "")
        detail = f" — {error.value}" if error.value else ""
        stream.write(f"  {where}: {error.message}{detail}")


class Command(BaseCommand):
    help = (
        "Import Ep2Entry rows from a CSV file into a design pack. The whole file is "
        "validated first: any problem refuses the file and writes nothing."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("--file", help="Path to the CSV file (UTF-8).")
        parser.add_argument(
            "--corpus",
            help=(
                "Path to a foreign corpus directory (ep2e-compendium): every CSV in it is read, "
                "projected onto this lane's columns, and imported. Exactly one of --file/--corpus."
            ),
        )
        parser.add_argument("--pack", required=True, help="DesignPack slug to import into.")
        parser.add_argument("--user", required=True, help="Username whose permissions are used.")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate and report what would happen; write nothing.",
        )
        parser.add_argument(
            "--create-only",
            action="store_true",
            help="Refuse rows whose key already exists instead of updating them.",
        )

    def handle(self, *args, **options) -> None:
        pack = DesignPack.objects.filter(slug=options["pack"]).first()
        if pack is None:
            raise CommandError(f"No design pack with slug '{options['pack']}'.")
        user = get_user_model().objects.filter(username=options["user"]).first()
        if user is None:
            raise CommandError(f"No user named '{options['user']}'.")

        if bool(options["file"]) == bool(options["corpus"]):
            raise CommandError("Exactly one of --file or --corpus is required.")

        text = ""
        if options["file"]:
            path = Path(options["file"])
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                raise CommandError(f"Cannot read {path}: {exc}") from exc
            except UnicodeDecodeError as exc:
                raise CommandError(f"{path} is not valid UTF-8 (C9): {exc}") from exc

        # The same question the apply path asks, asked at the same point: a --dry-run that
        # reported "rows would import" for a pack this user may not write to was answering a
        # question it had not asked (2026-12-09).
        try:
            ensure_can_edit_design_pack(user, pack)
        except PermissionError as exc:
            raise CommandError(str(exc)) from exc

        # Rows from whichever door, before either path asks anything about them. The corpus door
        # reports what the category map refused and carries on: a refusal there is a word that was
        # never a sheet line, not a fault in the rows (section 11).
        if options["corpus"]:
            rows, projections = self._corpus_rows(Path(options["corpus"]))
            self._report_refusals(projections)
        else:
            try:
                rows = parse_csv(text)
            except CsvImportRefused as exc:
                _report(exc.errors, self.stderr)
                raise CommandError(str(exc)) from exc

        if options["dry_run"] or options["create_only"]:
            # report path: same validation, no writes
            #
            # D92.1 (2026-12-16): the identity adoption the apply does, at the same point it does
            # it. The report used to validate before adopting, so a name-adopted row -- a
            # sub-strain seeded from the export, whose entry the corpus's key cannot derive an id
            # for -- was counted by the id its key *would* have made, an id no row carries, and
            # reported as new where the apply reported it updated. On the run that landed D92 that
            # read "5 new, 15 updated" against the apply's "15 new, 5 updated": the same corpus,
            # two answers. A dry run must answer the question the import answers (2026-12-09), and
            # --create-only must refuse exactly the rows the apply would update rather than
            # creating alongside them.
            adopt_existing_identity(pack, rows)
            prepared, errors = validate_rows(pack, rows)
            existing = set(
                Ep2Entry.objects.filter(
                    entry_id__in=[p["entry_id"] for p in prepared if p["entry_id"]]
                ).values_list("entry_id", flat=True)
            )
            if options["create_only"]:
                for payload in prepared:
                    if payload["entry_id"] in existing:
                        errors.append(
                            CsvError(
                                payload["_row_no"],
                                "key",
                                payload["entry_id"],
                                "already imported; drop --create-only to update it.",
                            )
                        )
            if errors:
                _report(errors, self.stderr)
                raise CommandError(f"{len(errors)} problem(s) found; nothing imported.")
            if options["dry_run"]:
                created = sum(1 for p in prepared if p["entry_id"] not in existing)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"OK: {len(prepared)} rows would import into '{pack.slug}' "
                        f"({created} new, {len(prepared) - created} updated). "
                        "Nothing was written (--dry-run)."
                    )
                )
                return
            # --create-only alone: fall through to the real import, which re-validates.

        try:
            result = import_rows(user, pack, rows)
        except CsvImportRefused as exc:
            _report(exc.errors, self.stderr)
            raise CommandError(str(exc)) from exc
        except (PermissionError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {result.created} new, {result.updated} updated "
                f"into '{pack.slug}' ({result.rows} rows)."
            )
        )

    # ------------------------------------------------------------------ the corpus door

    def _corpus_rows(self, directory: Path):
        """The corpus projected onto this lane's columns, and what the map refused.

        Writes nothing and decides nothing: a refusal is reported and the rest is imported, because a
        category this lane does not take was never a sheet line rather than a fault in the row.
        """
        try:
            corpus = read_corpus(directory)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        projections = project_corpus(corpus)
        rows: list[dict[str, str]] = []
        for projection in projections.values():
            rows.extend(projection.rows)
        return rows, list(projections.items())

    def _report_refusals(self, projections) -> None:
        """Say what the corpus door read and what the map refused, before anything is written.

        The summary line is printed even when nothing was refused: since D88 the map refuses nothing
        in this corpus, and "0 refused by category" is the door saying it read the files rather than
        the door saying nothing at all.
        """
        total = sum(projection.refused_total for _, projection in projections)
        taken = sum(len(projection.rows) for _, projection in projections)
        self.stdout.write(
            f"CORPUS: {len(projections)} files, {taken} rows taken, "
            f"{total} refused by category"
        )
        if not total:
            return
        for name, projection in projections:
            for category, count in sorted(projection.refused.items(), key=lambda item: -item[1]):
                self.stdout.write(
                    f"  refused {name:<32} {count:>4} rows  category={category:<18} "
                    f"{projection.reasons[category]}"
                )