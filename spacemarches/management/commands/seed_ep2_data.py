"""Idempotently load the Eclipse Phase 2e reference-data fixture into Ep2Entry.

The fixture (spacemarches/fixtures/ep2_entries.json) is generated from the
Bubz43/ep2e Foundry packs (Eclipse Phase content under CC BY-NC-SA 4.0, Copyright
Posthuman Studios LLC -- see spacemarches/fixtures/ATTRIBUTION.md) and preserves
the full pack `system` payload per entry. Safe to re-run: existing rows are updated in place keyed
by entry_id, new rows are created, missing rows are left alone (no deletes).

``--create-only`` makes it additive: absent rows are created and a row that already exists is
never modified, so it can run in a routine deploy without rewriting anything edited here.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from spacemarches.models import Ep2Entry
from spacemarches.services.design_pack_service import (
    ensure_canonical_design_packs,
    is_storyteller_entry_payload,
)

FIXTURE_RELATIVE = "fixtures/ep2_entries.json"


class Command(BaseCommand):
    help = "Seed the Ep2Entry table from fixtures/ep2_entries.json (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fixture",
            type=str,
            default=None,
            help="Override the fixture path (default: spacemarches/fixtures/ep2_entries.json).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be created/updated without writing to the database.",
        )
        parser.add_argument(
            "--create-only",
            action="store_true",
            dest="create_only",
            help=(
                "Only create rows that are missing; never modify a row that already exists. "
                "Safe to run on every deploy."
            ),
        )

    def handle(self, *args, **options):
        fixture = Path(settings.BASE_DIR) / "spacemarches" / (options["fixture"] or FIXTURE_RELATIVE)
        if not fixture.is_file():
            raise CommandError(f"Fixture not found: {fixture}")

        with open(fixture, encoding="utf-8") as fp:
            data = json.load(fp)

        ids_in_fixture = set()
        created = updated = kept = 0
        dry = options["dry_run"]
        create_only = bool(options.get("create_only"))
        canonical_packs = {} if dry else ensure_canonical_design_packs()

        for row in data:
            fields = row.get("fields", row)
            entry_id = (fields.get("entry_id") or "").strip()
            if not entry_id:
                continue
            pack_slug = fields.get("pack") or ""
            sys_payload = fields.get("system") or {}
            is_st = is_storyteller_entry_payload(pack_slug, sys_payload)
            payload = {
                "source": fields.get("source") or "bubz-ep2e",
                "pack": pack_slug,
                "entry_id": entry_id,
                "name": (fields.get("name") or entry_id)[:255],
                "entry_type": fields.get("entry_type") or "",
                "category": fields.get("category") or "misc",
                "description": fields.get("description") or "",
                "reference": fields.get("reference") or "",
                "is_storyteller_only": is_st,
                "is_custom": False,
                "system": sys_payload,
            }
            if not dry:
                payload["design_pack"] = (
                    canonical_packs["ep-crb-storyteller"] if is_st else canonical_packs["ep-crb"]
                )

            exists = Ep2Entry.objects.filter(entry_id=entry_id).exists()
            if dry:
                if not exists:
                    created += 1
                elif create_only:
                    kept += 1
                else:
                    updated += 1
                ids_in_fixture.add(entry_id)
                continue

            # get_or_create under --create-only: a row that already exists is left exactly as
            # it is, which is what makes this form safe in a deploy.
            factory = (
                Ep2Entry.objects.get_or_create
                if create_only
                else Ep2Entry.objects.update_or_create
            )
            _, created_flag = factory(entry_id=entry_id, defaults=payload)
            if created_flag:
                created += 1
            elif create_only:
                kept += 1
            else:
                updated += 1
            ids_in_fixture.add(entry_id)

        if dry:
            self.stdout.write(
                f"[dry-run] would create {created}, "
                + (f"keep {kept}" if create_only else f"update {updated}")
                + f" ({len(ids_in_fixture)} rows in fixture; existing rows untouched)"
            )
            return

        if create_only:
            message = (
                f"Ep2Entry seed (create-only): {created} created, "
                f"{kept} already present and left untouched, "
                f"{len(ids_in_fixture)} total in fixture."
            )
        else:
            message = (
                f"Ep2Entry seed complete: {created} created, {updated} updated, "
                f"{len(ids_in_fixture)} total in fixture."
            )
        self.stdout.write(self.style.SUCCESS(message))
