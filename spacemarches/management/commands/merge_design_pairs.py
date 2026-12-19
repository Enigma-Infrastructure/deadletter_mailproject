"""Merge the rows that name one design twice, one rule at a time, report-first (D111.1).

The brief is ``docs/mesh-app.md`` section 127.8, and the rules below are the ones written there:

* ``stub`` -- same pack, same name, exactly two rows, one of them stating nothing at all (`entry_type`
  blank and `system` empty). Measured 2026-12-19: **11 pairs, all in `weapon-accessories`**, and **no**
  cluster where a stub shares its name with more than one row.
* ``article`` -- a `special` row against an `exovirus_substrain` row whose names differ only by a leading
  article. Measured: **5 pairs, 5 of 5**, and `The Swarm` has no partner.

Ari's ruling is which side survives (section 127.8, verbatim): *"The Django sided row should take
priority."* That is a row whose id is in **our** spelling -- pack first, which the corpus import writes
(`ep-crb:arm-slide`, `ep-crb:exovirusSubstrain:mzNLyQNo0TsHPt11`) -- and the other side of both lanes is
a bare key, which is a document's third segment. The losing id is recorded as an `Ep2EntryAlias`, which
is what keeps `exovirusSubstrain:ep-crb:CDptVOs010Jfdrpi` -- the spelling two premade characters state --
resolving after the merge.

Nothing is guessed. A cluster that is not exactly 1:1, a pair whose row our lane owns states nothing, and
anything `entry_alias_service.refusals` objects to is **reported**, and a report changes nothing.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from spacemarches.models import Ep2Entry, SheetEntry
from spacemarches.services.entry_alias_service import SUPERSEDED_KEY, corpus_text, merge_pair, refusals
from spacemarches.services.sheet_entry_service import _candidate_keys

RULES = ("article", "stub")

#: Which side's text wins, per lane. `keep` refuses a pair whose two texts differ; `corpus` is the
#: ruling of 2026-12-19 -- "the corpus text wins" -- and it applies only where the two texts are
#: demonstrably one text.
TEXT_RULES = {"article": "corpus", "stub": "keep"}

#: The played kinds are the ones a document names a design by, and the only shape our lane writes.
OUR_PREFIX = "ep-crb:"


def norm(name: str) -> str:
    """The name a pair is keyed on: case, spacing, and a leading article a corpus row drops."""
    text = " ".join(str(name or "").split()).lower()
    for article in ("the ", "a ", "an "):
        if text.startswith(article):
            return text[len(article):]
    return text


def is_stub(row: Ep2Entry) -> bool:
    """A row that states nothing: no `entry_type` and no `system`. The `misc` lane's shape."""
    return not str(row.entry_type or "").strip() and not (row.system or {})


def ours(row: Ep2Entry) -> bool:
    """Whether this row's id is in our table's spelling -- two or three parts, `ep-crb:` first."""
    parts = str(row.entry_id or "").split(":")
    return len(parts) in (2, 3) and parts[0] == OUR_PREFIX.rstrip(":")


def references_for(row: Ep2Entry, counter: Counter) -> int:
    """How many stored sheet lines spell this row. The report states it, so a merge can be judged."""
    return sum(counter.get(key, 0) for key in _candidate_keys(row.entry_id))


def text_shape(loser: Ep2Entry, survivor: Ep2Entry) -> str:
    """How the two texts sit together, so a ruling can be judged in one line.

    Measured 2026-12-19: the corpus's text and our row's text are **two variants of one text** -- the same
    opening, then they part. 'Beast' and 'Haunter' are prefixes of one another; 'Architect', 'Stranger'
    and 'Xenomorph' agree for 319, 319 and 365 characters and then differ. So this is neither a truncation
    nor two different designs: it is one text written twice, which is why the ruling (2026-12-19) can be
    "the corpus's text wins" rather than a refusal.

    Corrected in place 2026-12-19: the section 129.4 wording called this "one text at two lengths", and
    for three of the five the survivor's text is **not** a contiguous prefix of the corpus's -- it is a
    variant that agrees for a while and then diverges.
    """
    mine = " ".join(str(survivor.description or "").split())
    theirs = corpus_text(loser)
    if not (mine and theirs):
        return ""
    if theirs.startswith(mine):
        how = "the survivor's text is a prefix of the corpus's"
    elif mine.startswith(theirs):
        how = "the corpus's text is a prefix of the survivor's"
    else:
        at = next((index for index in range(min(len(mine), len(theirs))) if mine[index] != theirs[index]), 0)
        how = "the same text until char %d" % at
    return "survivor %d chars, corpus %d chars, %s" % (len(mine), len(theirs), how)


def describe(row: Ep2Entry) -> str:
    system = sorted((row.system or {}).keys())
    return "%s (%s, system: %s)" % (
        row.entry_id, row.entry_type or "no entry_type", ", ".join(system) or "none")


def _pair(pack, name, loser, survivor, aliases, counters, text_rule="keep"):
    return {
        "pack": pack,
        "name": name,
        "loser": loser,
        "survivor": survivor,
        "aliases": aliases,
        "text_rule": text_rule,
        "refusals": refusals(loser, survivor, text_rule=text_rule),
        "cites": (references_for(loser, counters), references_for(survivor, counters)),
    }


def stub_pairs(counters, text_rule="keep") -> tuple[list[dict], list[dict]]:
    """Same pack, same name, exactly two rows, one of them stating nothing."""
    groups: dict[tuple, list] = defaultdict(list)
    for row in Ep2Entry.objects.select_related("design_pack").all():
        groups[(row.pack, norm(row.name))].append(row)

    pairs: list[dict] = []
    refused: list[dict] = []
    for (pack, name), members in sorted(groups.items()):
        stubs = [m for m in members if is_stub(m)]
        if not stubs:
            continue
        if len(members) != 2 or len(stubs) != 1:
            refused.append({
                "pack": pack, "name": name, "rows": members,
                "reason": "a row that states nothing shares its name with %d rows" % (len(members) - 1),
            })
            continue
        stub = stubs[0]
        other = [m for m in members if not is_stub(m)][0]
        if not ours(other):
            refused.append({
                "pack": pack, "name": name, "rows": members,
                "reason": "the survivor our lane owns states nothing; the other row states the design",
            })
            continue
        pairs.append(_pair(pack, name, stub, other, [stub.entry_id], counters, text_rule=text_rule))
    return pairs, refused


def article_pairs(counters, text_rule="corpus") -> tuple[list[dict], list[dict]]:
    """A `special` row against the sub-strain whose name differs only by a leading article."""
    index: dict[str, list] = defaultdict(list)
    for row in Ep2Entry.objects.filter(category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN):
        index[norm(row.name)].append(row)

    pairs: list[dict] = []
    refused: list[dict] = []
    for row in Ep2Entry.objects.filter(category=Ep2Entry.CATEGORY_SPECIAL).order_by("name"):
        found = index.get(norm(row.name), [])
        if len(found) != 1:
            refused.append({
                "pack": row.pack, "name": row.name, "rows": [row] + found,
                "reason": "found %d sub-strains named the same, and a pair has to be 1:1" % len(found),
            })
            continue
        survivor = found[0]
        if not ours(survivor):
            refused.append({
                "pack": row.pack, "name": row.name, "rows": [row, survivor],
                "reason": "the sub-strain is not in our table's id spelling, so there is no survivor to prefer",
            })
            continue
        # The id a document states is `type:pack:key` with the *corpus* key as its third segment, and
        # `_candidate_keys` reduces that to exactly this bare key -- so the alias is what keeps
        # `exovirusSubstrain:ep-crb:<key>` resolving after the merge.
        pairs.append(_pair(row.pack, row.name, row, survivor, [row.entry_id], counters, text_rule=text_rule))
    return pairs, refused


FINDERS = {"stub": stub_pairs, "article": article_pairs}


class Command(BaseCommand):
    help = "Merge rows that name one design twice -- report-first, one rule per run (D111.1)."

    def add_arguments(self, parser):
        parser.add_argument("--rule", choices=RULES, required=True,
                            help="stub: a row that states nothing beside its twin; article: a sub-strain "
                                 "and its article-less corpus row")
        parser.add_argument("--apply", action="store_true",
                            help="write the pairs this report names; the default is a report that changes nothing")
        parser.add_argument("--limit", type=int, default=0, help="report at most this many pairs (0 = all)")

    def handle(self, *args, **options):
        rule = options["rule"]
        text_rule = TEXT_RULES[rule]
        counters = Counter(SheetEntry.objects.exclude(reference="").values_list("reference", flat=True))
        pairs, refused = FINDERS[rule](counters, text_rule)
        if options["limit"]:
            pairs = pairs[: options["limit"]]

        self.stdout.write("merge_design_pairs --rule %s%s" % (rule, " --apply" if options["apply"] else ""))
        self.stdout.write("%d pair(s), %d refused" % (len(pairs), len(refused)))
        for index, pair in enumerate(pairs, start=1):
            self.stdout.write("  %d. %s / %r" % (index, pair["pack"], pair["name"]))
            self.stdout.write("       survivor  %s" % describe(pair["survivor"]))
            self.stdout.write("       merged    %s   (%d references, survivor has %d)"
                              % (describe(pair["loser"]), pair["cites"][0], pair["cites"][1]))
            self.stdout.write("       alias     %s" % ", ".join(pair["aliases"]))
            shape = text_shape(pair["loser"], pair["survivor"])
            if shape:
                self.stdout.write("       text      %s" % shape)
            if pair["text_rule"] == "corpus" and not pair["refusals"]:
                self.stdout.write("       text rule the corpus's text wins; the survivor's is kept under system[%r]"
                                  % SUPERSEDED_KEY)
            if pair["refusals"]:
                self.stdout.write("       REFUSED   %s" % "; ".join(pair["refusals"]))
        for entry in refused:
            self.stdout.write("  refused: %s / %r -- %s (ids: %s)"
                              % (entry["pack"], entry["name"], entry["reason"],
                                 ", ".join(row.entry_id for row in entry["rows"])))

        if not options["apply"]:
            self.stdout.write("report only: nothing was written. Add --apply to merge these pairs.")
            return

        merged = skipped = 0
        for pair in pairs:
            if pair["refusals"]:
                skipped += 1
                self.stdout.write("  skipped %r: %s" % (pair["name"], "; ".join(pair["refusals"])))
                continue
            note = "merge_design_pairs --rule %s, 2026-12-19" % rule
            try:
                with transaction.atomic():
                    merge_pair(pair["loser"], pair["survivor"], note=note,
                               extra_aliases=pair["aliases"][1:], text_rule=pair["text_rule"])
            except ValueError as error:
                raise CommandError("the pair stopped after the report: %s" % error)
            merged += 1
        self.stdout.write("merged %d pair(s), skipped %d" % (merged, skipped))
