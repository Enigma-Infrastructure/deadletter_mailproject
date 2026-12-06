"""Service layer for Eclipse Phase Census walkthroughs, answers, stats, and exports."""

from __future__ import annotations

import html
from typing import Any

from django.db import transaction
from django.utils import timezone

from spacemarches.markdown_utils import render_markdown_inline_safe
from spacemarches.census import (
    get_all_census_questions,
    get_census_attribution,
    get_census_chapter,
    get_census_chapters,
    get_census_meta,
    get_census_question,
    get_chapter_questions,
)
from spacemarches.models import (
    CensusAnswerState,
    CensusWalk,
    CharacterDossier,
    DossierTimelineEvent,
    EclipsePhaseCensus,
    GeneratedCharacter,
)


def _normalize_entry_voice(raw_voice: str, default_voice: str = "first_person") -> str:
    cleaned = str(raw_voice or "").strip().lower()
    if cleaned in ("first_person", "first-person", "1st", "first"):
        return "first_person"
    if cleaned in ("omniscient", "third_person", "third-person", "3rd"):
        return "omniscient"
    return "omniscient" if str(default_voice).lower() == "omniscient" else "first_person"


def _normalize_model_voice(raw_voice: str) -> str:
    cleaned = str(raw_voice or "").strip().upper()
    if cleaned == EclipsePhaseCensus.VOICE_OMNISCIENT or cleaned == "OMNISCIENT":
        return EclipsePhaseCensus.VOICE_OMNISCIENT
    return EclipsePhaseCensus.VOICE_FIRST_PERSON


def _default_entry_voice_for(census: EclipsePhaseCensus) -> str:
    return (
        "omniscient"
        if census.narrative_voice == EclipsePhaseCensus.VOICE_OMNISCIENT
        else "first_person"
    )


def normalize_census_record(
    record: Any,
    *,
    default_voice: str = "first_person",
) -> dict[str, Any]:
    if not isinstance(record, dict):
        return {"answer": "", "voice": default_voice, "updated_at": ""}
    return {
        "answer": str(record.get("answer") or ""),
        "voice": _normalize_entry_voice(str(record.get("voice") or ""), default_voice=default_voice),
        "updated_at": str(record.get("updated_at") or ""),
    }


def create_census(
    user,
    *,
    character_name: str = "",
    narrative_voice: str = EclipsePhaseCensus.VOICE_FIRST_PERSON,
    dossier: CharacterDossier | None = None,
    character: GeneratedCharacter | None = None,
    show_sexuality_sections: bool = True,
    show_sensitive_appendix: bool = False,
) -> EclipsePhaseCensus:
    """Create a Census. ``user=None`` yields an unclaimed census bound to the browser session."""
    actor_pk = getattr(user, "pk", None) if user is not None else None
    if dossier is not None:
        owns_dossier = dossier.user_id is None or (actor_pk and dossier.user_id == actor_pk)
        if not owns_dossier and not (
            getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)
        ):
            raise ValueError("Selected Character Dossier is not accessible to this user.")
    if character is not None and (actor_pk is None or character.user_id != actor_pk):
        raise ValueError("Selected Character Sheet does not belong to this user.")

    resolved_name = (character_name or "").strip()
    if not resolved_name and dossier is not None:
        resolved_name = dossier.character_name
    if not resolved_name and character is not None:
        resolved_name = character.character_name
    if not resolved_name:
        raise ValueError("Character name is required to initialize an Eclipse Phase Census.")

    if character is not None and dossier is None and character.dossier_id:
        dossier = character.dossier

    census = EclipsePhaseCensus.objects.create(
        user=user if actor_pk else None,
        dossier=dossier,
        character=character,
        character_name=resolved_name[:160],
        narrative_voice=_normalize_model_voice(narrative_voice),
        responses={},
        show_sexuality_sections=bool(show_sexuality_sections),
        show_sensitive_appendix=bool(show_sensitive_appendix),
    )
    if dossier is not None and actor_pk:
        from spacemarches.services.character_cross_sync import backfill_linked_census_and_dossier

        backfill_linked_census_and_dossier(census, dossier)
    return census


def _walk_order(census: EclipsePhaseCensus) -> list[dict[str, Any]]:
    """The walk's order: the document's own, with this census's opt-ins applied.

    The schema keeps one flat, authored ``questions`` list and every question names its chapter, so
    the order is the document's rather than one kept here -- and a prompt the reader has not opted
    into (an appendix, a sexuality section) is not on the walk at all.
    """
    return get_all_census_questions(
        include_sexuality=bool(census.show_sexuality_sections),
        include_appendix=bool(census.show_sensitive_appendix),
        answerable_only=True,
    )


def _position_after(census: EclipsePhaseCensus, question_id: str) -> tuple[str, str]:
    """``(chapter_id, question_id)`` of the next prompt in document order, or ``("", "")`` at the end."""
    order = _walk_order(census)
    ids = [str(item["id"]) for item in order]
    if question_id not in ids:
        return ("", "")
    index = ids.index(question_id) + 1
    if index >= len(order):
        return ("", "")
    nxt = order[index]
    return (str(nxt.get("chapter_id") or ""), str(nxt["id"]))


def current_walk(census: EclipsePhaseCensus, controller=None) -> CensusWalk | None:
    """The active walk for this census and controller, if one is going.

    An anonymous controller (``None``) finds the anonymous walk. Because SQLite and MySQL both treat
    NULLs as distinct, the table's one-active-walk constraint cannot deduplicate that case; this
    picks the most recently touched one, and the field's help text says so rather than pretending.
    """
    walks = CensusWalk.objects.filter(census=census, status=CensusWalk.STATUS_ACTIVE)
    actor_pk = getattr(controller, "pk", None) if controller is not None else None
    walks = walks.filter(controller_id=actor_pk) if actor_pk else walks.filter(controller__isnull=True)
    return walks.order_by("-updated_at", "-id").first()


def start_walk(census: EclipsePhaseCensus, controller=None) -> CensusWalk:
    """The walk this controller is on, opened at the first prompt if it does not exist yet."""
    walk = current_walk(census, controller)
    if walk is not None:
        return walk
    order = _walk_order(census)
    first = order[0] if order else {}
    actor_pk = getattr(controller, "pk", None) if controller is not None else None
    return CensusWalk.objects.create(
        census=census,
        controller=controller if actor_pk else None,
        chapter_id=str(first.get("chapter_id") or ""),
        question_id=str(first.get("id") or ""),
    )


def walk_head(
    census: EclipsePhaseCensus,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Where a walk that has not started would begin -- the head of the order, read only.

    Asked so a page can say where a reader *would* start without creating anything: an
    unstarted walk is not a walk, and a GET must not be the thing that writes one. Uses the
    same order the walk itself uses, so the two cannot disagree about the first prompt.
    """
    order = _walk_order(census)
    if not order:
        return None, None
    first = order[0]
    return get_census_chapter(first["chapter_id"]), dict(first)


def walk_payload(walk: CensusWalk | None) -> dict[str, Any] | None:
    """What a caller may be told about a walk: the walk, and nothing that is not the walk."""
    if walk is None:
        return None
    return {
        "id": walk.pk,
        "chapter_id": walk.chapter_id,
        "question_id": walk.question_id,
        "tick": walk.tick,
        "status": walk.status,
        "controller_id": walk.controller_id,
        "started_at": walk.started_at.isoformat() if walk.started_at else "",
        "completed_at": walk.completed_at.isoformat() if walk.completed_at else "",
    }


def _advance_walk(
    census: EclipsePhaseCensus, question: dict[str, Any], *, controller=None
) -> CensusWalk | None:
    """Move the walk past the prompt just answered: answering *is* advancing.

    A walk only ever moves forward. Answering a prompt *behind* the cursor is a look back at an
    earlier answer rather than a step, so the position stays where it was -- the tick still counts
    the answer, because the tick says "answers taken on this walk" and that is what happened.
    """
    order = _walk_order(census)
    ids = [str(item["id"]) for item in order]
    if not ids:
        return None
    walk = start_walk(census, controller)
    answered = str(question["id"])
    if answered not in ids:
        return walk
    cursor = ids.index(walk.question_id) if walk.question_id in ids else len(ids)
    if ids.index(answered) >= cursor:
        chapter_id, question_id = _position_after(census, answered)
        walk.chapter_id = chapter_id
        walk.question_id = question_id
        if not question_id:
            walk.status = CensusWalk.STATUS_COMPLETED
            walk.completed_at = timezone.now()
    walk.tick = walk.tick + 1
    walk.save(
        update_fields=["chapter_id", "question_id", "tick", "status", "completed_at", "updated_at"]
    )
    return walk


def _completed_chapters(census: EclipsePhaseCensus) -> list[dict[str, Any]]:
    """Chapters whose every answerable prompt is answered -- the existing judgement, reused.

    ``compute_census_stats`` already decides what "complete" means for a chapter. Asking it again
    here, rather than counting a second way, is what keeps one answer to one question.
    """
    return [
        chapter
        for chapter in compute_census_stats(census)["chapters"]
        if chapter.get("is_enabled")
        and chapter.get("total_questions")
        and chapter.get("answered_count") == chapter.get("total_questions")
    ]


def _clearance_for(census: EclipsePhaseCensus) -> str:
    """The line never says more than the census does -- the Q24(a) rule, asked again."""
    if census.protection == GeneratedCharacter.PROTECTION_ST_ONLY:
        return DossierTimelineEvent.CLEARANCE_ST_ONLY
    if census.protection == GeneratedCharacter.PROTECTION_SECRET:
        return DossierTimelineEvent.CLEARANCE_SECRET
    return DossierTimelineEvent.CLEARANCE_NONE


def _record_chapter_anchor(
    census: EclipsePhaseCensus, walk: CensusWalk, chapter: dict[str, Any]
) -> DossierTimelineEvent | None:
    """One line per completed chapter. A census with no dossier has no rail, and writes nothing."""
    if census.dossier_id is None:
        return None
    number = str(chapter.get("number") or "").strip()
    title = str(chapter.get("title") or "").strip()
    name = f"{number} {title}".strip() or str(chapter.get("id") or "")
    return DossierTimelineEvent.objects.create(
        dossier=census.dossier,
        character=census.character if census.character_id else None,
        kind=DossierTimelineEvent.KIND_CENSUS,
        title=f"Census: {name}"[:200],
        body=(
            f"Census chapter completed for {census.character_name}: {name} "
            f"({chapter.get('answered_count')} of {chapter.get('total_questions')} prompts answered)."
        ),
        # A questionnaire has no authored fiction date; the rail shows the audit clock instead.
        occurred_on=None,
        sort_order=walk.tick,
        clearance_kind=_clearance_for(census),
        is_published=True,
    )


def save_census_answer(
    census: EclipsePhaseCensus,
    question_id: str,
    answer: str,
    *,
    voice: str = "",
    propagate: bool = True,
    controller=None,
    advance_walk: bool = True,
) -> dict[str, Any]:
    """Save or clear one answer -- and record that it happened. The only path that answers.

    Three writes happen together, in one transaction: the answer *state* (the history), the
    materialised ``responses`` block (what every page, export and test reads), and the walk's
    position and tick. The census row is locked first, because the revision is derived from the
    states already stored and two callers can both read the same maximum before either writes it.

    A refusal writes nothing and hands back what the caller typed, as everywhere else here.
    """
    q = get_census_question(question_id)
    if q is None:
        raise ValueError(f"Unknown Eclipse Phase Census question id '{question_id}'.")
    if not q.get("answerable", True):
        raise ValueError(
            f"Census section '{question_id}' is informational only and does not accept an answer."
        )

    cleaned_answer = (answer or "").strip()
    default_voice = _default_entry_voice_for(census)
    norm_voice = _normalize_entry_voice(voice, default_voice=default_voice)
    actor_pk = getattr(controller, "pk", None) if controller is not None else None
    anchored: list[str] = []
    walk: CensusWalk | None = None

    with transaction.atomic():
        locked = EclipsePhaseCensus.objects.select_for_update().get(pk=census.pk)
        responses = dict(locked.responses or {}) if isinstance(locked.responses, dict) else {}

        last_revision = (
            CensusAnswerState.objects.filter(census=locked)
            .order_by("-revision")
            .values_list("revision", flat=True)
            .first()
        )
        state = CensusAnswerState.objects.create(
            census=locked,
            question_id=str(q["id"]),
            revision=int(last_revision or 0) + 1,
            answer=cleaned_answer,  # "" is a clear, and a clear is a state too
            voice=norm_voice,
            recorded_by=controller if actor_pk else None,
        )
        if cleaned_answer:
            responses[str(q["id"])] = {
                "answer": cleaned_answer,
                "voice": norm_voice,
                "updated_at": state.recorded_at.isoformat(),
            }
        else:
            responses.pop(str(q["id"]), None)
        locked.responses = responses
        locked.save(update_fields=["responses", "updated_at"])

        # A backfill is not a reader walking the questionnaire: the cross-sync callers pass
        # advance_walk=False, so moving a value between a dossier and a census leaves the
        # cursor and the rail alone. The state above is still written: the answer did change.
        walk = _advance_walk(locked, q, controller=controller) if advance_walk else None
        if walk is not None:
            already = [str(item) for item in (walk.anchored_chapters or [])]
            for chapter in _completed_chapters(locked):
                chapter_id = str(chapter.get("id") or "")
                if not chapter_id or chapter_id in already:
                    continue
                if _record_chapter_anchor(locked, walk, chapter) is not None:
                    already.append(chapter_id)
                    anchored.append(chapter_id)
            if anchored:
                walk.anchored_chapters = already
                walk.save(update_fields=["anchored_chapters", "updated_at"])

        # The caller's instance is kept honest without a second read: every page renders from it.
        census.responses = responses
        census.updated_at = locked.updated_at

    synced_dossier_qid = None
    if cleaned_answer and propagate and census.dossier_id:
        from spacemarches.services.character_cross_sync import sync_census_answer_to_dossier

        synced_dossier_qid = sync_census_answer_to_dossier(census, str(q["id"]), cleaned_answer)

    return {
        "question_id": str(q["id"]),
        "answered": bool(cleaned_answer),
        "answer": cleaned_answer,
        "voice": norm_voice,
        "updated_at": state.recorded_at.isoformat() if cleaned_answer else "",
        "revision": state.revision,
        "walk": walk_payload(walk),
        "anchored_chapters": anchored,
        "synced_dossier_qid": synced_dossier_qid,
    }


def compute_census_stats(census: EclipsePhaseCensus) -> dict[str, Any]:
    responses = census.responses if isinstance(census.responses, dict) else {}
    include_sexuality = bool(census.show_sexuality_sections)
    include_appendix = bool(census.show_sensitive_appendix)

    def _is_answered(qid: str) -> bool:
        rec = responses.get(qid)
        return isinstance(rec, dict) and bool(str(rec.get("answer", "")).strip())

    chapters = get_census_chapters(include_appendix=True)
    chapter_stats: list[dict[str, Any]] = []
    total_answerable = 0
    total_answered = 0

    for ch in chapters:
        ch_included = include_appendix or not ch.get("is_appendix")
        qs = get_chapter_questions(
            ch["id"],
            include_sexuality=include_sexuality,
            include_appendix=True,
            answerable_only=True,
        )
        q_count = len(qs)
        a_count = sum(1 for q in qs if _is_answered(q["id"]))
        pct = int(round((a_count / q_count) * 100)) if q_count else 0
        if ch_included:
            total_answerable += q_count
            total_answered += a_count
        chapter_stats.append(
            {
                "id": ch["id"],
                "number": ch["number"],
                "title": ch["title"],
                "description": ch["description"],
                "is_appendix": bool(ch.get("is_appendix")),
                "is_enabled": ch_included,
                "answered_count": a_count,
                "total_questions": q_count,
                "completion_percent": pct,
            }
        )

    overall_pct = int(round((total_answered / total_answerable) * 100)) if total_answerable else 0
    return {
        "answered_count": total_answered,
        "total_questions": total_answerable,
        "completion_percent": overall_pct,
        "chapters": chapter_stats,
    }


def export_census_markdown(census: EclipsePhaseCensus, *, include_unanswered: bool = False) -> str:
    meta = get_census_meta()
    responses = census.responses if isinstance(census.responses, dict) else {}
    default_voice = _default_entry_voice_for(census)
    include_sexuality = bool(census.show_sexuality_sections)
    include_appendix = bool(census.show_sensitive_appendix)

    lines = [
        f"# Eclipse Phase Character Questionnaire: {census.character_name}",
        f"_{meta.get('source_credits') or '(Original By ShadowDragon8685 / Edited Copy by GearheadLydia)'}_",
        "",
        f"- **Default Narrative Voice:** {census.get_narrative_voice_display()}",
        f"- **Owner:** {census.user}",
    ]
    if census.dossier_id and census.dossier:
        lines.append(f"- **Linked Operational Dossier:** {census.dossier.character_name}")
    if census.character_id and census.character:
        lines.append(f"- **Linked Point-Buy Sheet:** {census.character.character_name}")
    lines.append("")

    if include_unanswered and meta.get("intro_paragraphs"):
        lines.extend(["## Introduction", ""])
        for p in meta["intro_paragraphs"]:
            lines.extend([p, ""])

    chapters = get_census_chapters(include_appendix=include_appendix)
    any_written = False

    for ch in chapters:
        qs = get_chapter_questions(
            ch["id"],
            include_sexuality=include_sexuality,
            include_appendix=include_appendix,
            answerable_only=False,
        )
        chapter_items: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
        for q in qs:
            if not q.get("answerable", True):
                if include_unanswered:
                    chapter_items.append((q, None))
                continue
            rec = responses.get(q["id"])
            norm = normalize_census_record(rec, default_voice=default_voice)
            if norm["answer"].strip():
                chapter_items.append((q, norm))
            elif include_unanswered:
                chapter_items.append((q, None))

        if not chapter_items:
            continue

        any_written = True
        heading_line = f"## Appendix: {ch['title']}" if ch.get("is_appendix") else f"## {ch['number']} — {ch['title']}"
        lines.extend([heading_line, ""])
        if ch.get("is_appendix") and meta.get("appendix_notice"):
            for p in meta["appendix_notice"]:
                lines.extend([f"> {p}", ""])

        for q, norm in chapter_items:
            disp_id = q.get("display_id") or q["id"]
            voice_tag = ""
            if norm is not None:
                vlabel = "First-person" if norm["voice"] == "first_person" else "Omniscient"
                voice_tag = f" _({vlabel})_"
            lines.append(f"### {disp_id}: {q['heading']}{voice_tag}")
            lines.append("")
            if q.get("primer"):
                lines.append(q["primer"])
                lines.append("")
            if norm is not None:
                lines.append(norm["answer"].strip())
                lines.append("")
            elif include_unanswered:
                lines.append("_[Unanswered]_")
                lines.append("")

    if not any_written:
        lines.extend(["_No Census questions answered yet._", ""])

    lines.extend(["---", "", "## Attribution & Creative Commons Notice", ""])
    lines.append(get_census_attribution())
    lines.append("")
    for p in meta.get("legal_notice", []):
        lines.extend([p, ""])
    return "\n".join(lines)


def export_census_html(census: EclipsePhaseCensus, *, include_unanswered: bool = False) -> str:
    meta = get_census_meta()
    responses = census.responses if isinstance(census.responses, dict) else {}
    default_voice = _default_entry_voice_for(census)
    include_sexuality = bool(census.show_sexuality_sections)
    include_appendix = bool(census.show_sensitive_appendix)
    stats = compute_census_stats(census)

    parts: list[str] = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{html.escape(census.character_name)} — Eclipse Phase Census</title>",
        "<style>",
        "body { font-family: system-ui, -apple-system, Segoe UI, sans-serif; max-width: 860px; margin: 2rem auto; padding: 0 1.25rem; line-height: 1.55; color: #1a1f29; background: #f8f9fb; }",
        "header { border-bottom: 2px solid #2b3446; padding-bottom: 1rem; margin-bottom: 1.5rem; }",
        "h1 { margin: 0 0 0.25rem; font-size: 1.75rem; }",
        "h2 { margin-top: 2rem; border-bottom: 1px solid #cbd5e1; padding-bottom: 0.3rem; font-size: 1.25rem; }",
        ".meta { color: #475569; font-size: 0.9rem; margin: 0.25rem 0; }",
        ".card { background: #ffffff; border: 1px solid #dbe2ea; border-radius: 8px; padding: 1rem 1.15rem; margin: 0.9rem 0; }",
        ".q-head { font-weight: 700; margin: 0 0 0.45rem; }",
        ".q-id { font-family: ui-monospace, monospace; background: #e2e8f0; padding: 0.1rem 0.4rem; border-radius: 4px; margin-right: 0.4rem; }",
        ".primer { color: #334155; font-size: 0.92rem; white-space: pre-line; margin: 0 0 0.7rem; }",
        ".answer { background: #f1f5f9; border-left: 3px solid #334155; padding: 0.65rem 0.85rem; white-space: pre-line; margin: 0; }",
        ".voice { font-size: 0.78rem; color: #475569; font-weight: 500; margin-left: 0.5rem; }",
        "footer { margin-top: 2.5rem; border-top: 1px solid #cbd5e1; padding-top: 1rem; font-size: 0.82rem; color: #475569; }",
        "</style>",
        "</head>",
        "<body>",
        "<header>",
        f"<h1>Eclipse Phase Character Questionnaire: {html.escape(census.character_name)}</h1>",
        f'<p class="meta">{render_markdown_inline_safe(meta.get("source_credits") or "")}</p>',
        (
            f'<p class="meta">Voice: <strong>{html.escape(census.get_narrative_voice_display())}</strong> '
            f"&middot; Progress: <strong>{stats['answered_count']}/{stats['total_questions']} "
            f"({stats['completion_percent']}%)</strong></p>"
        ),
        "</header>",
    ]

    for ch in get_census_chapters(include_appendix=include_appendix):
        qs = get_chapter_questions(
            ch["id"],
            include_sexuality=include_sexuality,
            include_appendix=include_appendix,
            answerable_only=False,
        )
        items: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
        for q in qs:
            if not q.get("answerable", True):
                if include_unanswered:
                    items.append((q, None))
                continue
            norm = normalize_census_record(responses.get(q["id"]), default_voice=default_voice)
            if norm["answer"].strip():
                items.append((q, norm))
            elif include_unanswered:
                items.append((q, None))
        if not items:
            continue
        h2_text = f"Appendix: {html.escape(ch['title'])}" if ch.get("is_appendix") else f"{html.escape(ch['number'])} &mdash; {html.escape(ch['title'])}"
        parts.append(f"<h2>{h2_text}</h2>")
        for q, norm in items:
            disp_id = html.escape(str(q.get("display_id") or q["id"]))
            heading = html.escape(str(q["heading"]))
            voice_html = ""
            if norm is not None:
                vlabel = "First-person" if norm["voice"] == "first_person" else "Omniscient"
                voice_html = f'<span class="voice">({html.escape(vlabel)})</span>'
            parts.append('<article class="card">')
            parts.append(f'<p class="q-head"><span class="q-id">{disp_id}</span>{heading}{voice_html}</p>')
            if q.get("primer"):
                parts.append(f'<p class="primer">{html.escape(str(q["primer"]))}</p>')
            if norm is not None:
                parts.append(f'<div class="answer">{html.escape(norm["answer"].strip())}</div>')
            else:
                parts.append('<p class="meta"><em>Unanswered</em></p>')
            parts.append("</article>")

    parts.append("<footer>")
    parts.append(f"<p><strong>Attribution:</strong> {render_markdown_inline_safe(get_census_attribution())}</p>")
    for p in meta.get("legal_notice", []):
        parts.append(f"<p>{html.escape(p)}</p>")
    parts.extend(["</footer>", "</body>", "</html>"])
    return "\n".join(parts)


def export_census_json(census: EclipsePhaseCensus) -> dict[str, Any]:
    meta = get_census_meta()
    stats = compute_census_stats(census)
    responses = census.responses if isinstance(census.responses, dict) else {}
    default_voice = _default_entry_voice_for(census)
    include_sexuality = bool(census.show_sexuality_sections)
    include_appendix = bool(census.show_sensitive_appendix)

    answered_entries = []
    for q in get_all_census_questions(
        include_sexuality=include_sexuality,
        include_appendix=include_appendix,
        answerable_only=True,
    ):
        norm = normalize_census_record(responses.get(q["id"]), default_voice=default_voice)
        if not norm["answer"].strip():
            continue
        answered_entries.append(
            {
                "id": q["id"],
                "display_id": q.get("display_id") or q["id"],
                "chapter_id": q["chapter_id"],
                "heading": q["heading"],
                "answer": norm["answer"],
                "voice": norm["voice"],
                "updated_at": norm["updated_at"],
            }
        )

    return {
        "schema_version": meta["schema_version"],
        "title": meta["title"],
        "subtitle": meta["subtitle"],
        "license": meta["license"],
        "attribution_notice": meta["attribution_notice"],
        "character_name": census.character_name,
        "slug": census.slug,
        "narrative_voice": census.narrative_voice,
        "show_sexuality_sections": include_sexuality,
        "show_sensitive_appendix": include_appendix,
        "stats": stats,
        "responses": answered_entries,
    }
