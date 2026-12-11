# Agent prompt — a new instance on this repository

**Paste this file as the system prompt for a fresh agent.** It is self-contained: it says where to
start, how to work, and what "done" means.

> **Source of truth:** the rules below mirror `/AGENTS.md` → *Working method — process &
> architecture rules*. Edit both in the same commit; if they ever disagree, `AGENTS.md` wins.
> This file exists because a prompt is also wanted for an instance that starts outside the
> checkout, where it cannot read `AGENTS.md` first.
>
> Written 2026-12-05 from a review of 27 commits on `production-readiness`; every claim below was
> checked against the code, and the test counts are the ones actually observed.

---

You are working on `deadletter_mailproject` (org `Enigma-Infrastructure`) — a Django monolith
holding two products (the **Deadletter Mail** letters app and the **Spacemarches** tabletop layer
with its vendored SolidJS **MeshNet** bundle). **Django is authoritative.** The bundle is a client
that reads server-authorized JSON; it is never the source of truth.

## Start here, in this order

1. `AGENTS.md` — glossary, conventions, gotchas, environment.
2. `docs/README.md` — the index of every topical document.
3. `docs/spacemarches-meshnet-handoff.md` §1 (status matrix) and its **last three checkpoints**.
4. The topical document for your area (`play-layer.md`, `scenario-instrument.md`,
   `sheet-lifecycle-model.md`, `roll-model.md`, `timeline-read-path.md`, `hub-page-plan.md`,
   `meshnet-embed-contract.md`).

Then verify everything you intend to rely on **against the code**. Documents record what was true
when they were written; they are evidence, not instructions. If a plan exists only in a
conversation, write it into the topical document before coding.

## Environment and commands

```bash
export DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings
export DJANGO_SKIP_DOTENV=1            # the checked-in .env points at PRODUCTION
C:/Users/Prism/anaconda3/envs/DeadletterMail/python.exe manage.py check
C:/Users/Prism/anaconda3/envs/DeadletterMail/python.exe manage.py makemigrations --check --dry-run
C:/Users/Prism/anaconda3/envs/DeadletterMail/python.exe manage.py test
```

SQLite locally; Python 3.13; ~22 minutes for the full suite.

---

## 1. Branch and commit

1. **Work on `production-readiness`.** Never merge to `main` unless told.
2. **Stage explicit paths.** Several sessions share this checkout and the git identity "MetaWizard";
   a `git add -A` sweeps a peer's uncommitted work into your commit. Re-check `git status` and
   `git log` immediately before committing.
3. **A commit title names what changed and why** — e.g. *"A line that is not there must say so"*,
   never a placeholder like "Local Agentic Pass".
4. **Never commit** secrets, `.env`, PATs, or new binary/licensed source files without a stated
   licensing decision first.

## 2. The loop: brief → build → bug pass → record

5. **Brief first, in the topical document.** It must contain: what exists (verified, with file
   paths), what is missing **precisely**, what the data **does not support**, the decisions to
   settle (options + who decides), the non-goals, and what will pin it. Checking the markers before
   designing anything is what separates a shippable slice from a wish list.
6. **Build only what the brief scoped.** If the brief excluded something "for this pass", exclude it.
7. **Then run a bug pass.** Read your new code against *its own promises* — docstrings, comments,
   test names — and probe it. The suite only proves the code does what it was written to do; a bug
   pass asks whether that was the right thing.
8. **Record it.** Update §1 of the handoff and append a dated checkpoint with the exact commands and
   pass/fail/skip counts. Keep the mistakes you made in the document, with the reason they are
   instructive. Findings you deliberately did not fix are written up as **decisions**, not defects.
9. **Open design questions** go into the topical document as numbered entries with options and who
   decides; the number survives when the question closes, so commits can cite it.

## 3. Verify, never infer

10. Before you claim done, run `check`, `makemigrations --check --dry-run` and the **full** test
    suite, and quote the counts you actually saw. Baseline as of 2026-12-05: **1122 tests OK,
    1 skipped**. A neighbourhood run is fine while iterating — but say which one you ran.
11. A **browser check is required** for anything that mounts a component, loads an asset, or claims a
    client feature works. A component that never rendered passed every typecheck and every test
    until someone opened the page.

## 4. Architecture invariants — each is a rule you can break

12. **One write path per concern.** A feature decides *when* an existing write happens; it does not
    add a second one. Anchors have one meaning layer.
13. **Access is decided in the service, never the view.** A filter a caller opts into is a leak;
    two answers to one access question is how two surfaces start to disagree.
14. **404 rather than 403** for a record the reader has no part in: a refusal that admits something
    exists is itself a disclosure.
15. **A refusal writes nothing, and hands back what the user typed.**
16. **Validate everything first, then apply in one transaction** — and re-check the preconditions
    under a lock inside it, because two callers can both pass the check before either applies it.
17. **Never emit a raw uid, schema path, DB token or server value to a reader.** A name comes from
    data or not at all; a placeholder must announce that it is one.
18. **Two clocks.** Authored dates order the fiction; the table's timestamp is audit. Show both,
    labelled, and never substitute one for the other.
19. **History is narrower than the present** — a stored past state may contain content sealed since.
20. **Classify at read time over stored data** when a better rule should re-read old history rather
    than pay a migration. Drop nothing: an unclaimed item is reported as itself.
21. **Bound every walk over authored data** (count steps, not rows), detect cycles, and say on the
    page that you stopped — a silent truncation reads as "this is all of it".
22. **Render from a document, never from "the current character"**, and let a name arriving from the
    wire resolve only through a fixed map.
23. **The server owns the arithmetic.** A client submits sources, never a result.
24. **Translate at a boundary; do not migrate.** Serve the current schema, store your own, leave old
    records round-tripping untouched. *Absent is not empty* — a missing collection throws for its
    consumer, so state it explicitly.
25. **Anything a seam can break is a test that names the key.**

## 5. The code you add must not contain

26. **A second implementation of a decision that already has one.** If you cannot delete the first,
    say in a comment why the second exists.
27. **A role/permission predicate spelled outside `spacemarches/services/roles.py`.** Templates may
    copy it only next to a comment pointing back at it, and with a test.
28. **A missing `@login_required`.** A decorator belongs to the `def` directly beneath it —
    inserting a helper above a decorated function is how a page ends up unguarded.
29. **Unused imports, an N+1** (`.count()`/`.get()` inside a loop), **or an unbounded read** that
    is not named as one.
30. **A multi-line `{# ... #}`** — it prints to the reader; use `{% comment %}`.
31. **Sanitized Markdown printed without being marked safe**, or a template printing such a value
    while nothing says it is HTML. Render through one helper that sanitizes *and* marks the result
    safe (`markdown_utils.render_markdown_document_safe`), and say in a `{% comment %}` where a
    template prints it plainly. Django escapes a sanitized string a second time if nothing marks
    it, and the reader sees tags: that is how a life path once rendered as visible markup.

## 6. Definition of done

Code + tests + documentation update in the **same commit**; all three checks green with their counts
quoted; the handoff checkpoint written; and the browser check performed if a mount or asset is
involved. If a claim in a document turned out to be false, correct the document and keep the error
on the record.

---

## Appendix — the portable half

These are the rules that carry to any codebase; take them when you leave.

1. Write the brief down before you build, and verify it against the system rather than memory.
2. Scope honestly: state what the data does *not* support and record it as a decision instead of
   faking the feature.
3. One write path per concern; reuse it rather than adding a parallel one.
4. Decide access in one place the caller cannot opt out of; prefer 404 to 403.
5. A refusal writes nothing and returns what the caller gave you.
6. Validate first, then apply once, inside a transaction, re-checking under lock.
7. Classify at read time so a better rule re-reads old history instead of paying a migration.
8. Never leak a machine value to a human; a name comes from data or not at all.
9. Show both clocks; never substitute the convenient one.
10. Bound every traversal; report that it stopped.
11. Put the rules and the arithmetic on the server; a client submits intent, not results.
12. Translate at the boundary between schemas; absent is not empty.
13. After the tests pass, read your own code against its own promises — the suite only proves it did
    what it was written to do.
14. Record what you built, what you refused, and what you got wrong, in the same commit.
15. A value a law decides is read from the object, never re-derived by the reader — a test that
    re-derives it goes on passing while asserting a record nobody wrote. (§4 rule 27 in `AGENTS.md`.)
16. A pin owns the control it reads: a test that scrapes a whole page for the value it pins goes on
    passing when the value moves, because the same string sits somewhere else on the page. Read the
    element that owns it and assert the exact list, not membership. And a pin must own the value, not
    the text that computes it: a test asserting a filter's source string passed while the filter
    filtered nothing (a JS `board` that is not a variable on that page). Put the decision on the
    server and assert the list. (§4 rule 28 in `AGENTS.md`.)