"""Web views for the EP2e Life-Path Character Creator.

Anonymous-allowed: anonymous browsers drive the wizard with an unclaimed
LifepathSession row bound to the browser's Django session cookie. Saving a
finished Life-Path to the Roster requires a login -- finalize redirects anon
walkthroughs to the export download instead of creating a GeneratedCharacter.
"""
from __future__ import annotations

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .models import LifepathSession, LifepathTable
from .services.lifepath_service import (
    STEP_TITLES,
    CAREER_TO_GEAR_PACK,
    REP_NETWORKS,
    SKILL_LINKED_APTITUDE,
    apply_step15_gear_packs,
    compute_final_sheet,
    finalize_and_export_session,
    get_choice_options_for_pending,
    perform_step_roll,
    reallocate_step15_overflow,
    render_lifepath_summary_markdown,
    resolve_pending_choice,
    skip_optional_step,
    start_lifepath_session,
    use_flex_reroll,
)


def _bind_browser_session(request, session):
    """Bind the browser to a Life-Path session via the session cookie."""
    from .claim import bind_lifepath

    bind_lifepath(request.session, session.pk)
    request.session.modified = True


def _bound_lifepath_pks(request) -> list[int]:
    """Session pks this browser has bound itself (unclaimed records)."""
    return [int(x) for x in (request.session.get("lifepath_ids") or []) if str(x).isdigit()]


def _get_lifepath_session_for_browser(request, session_id):
    """Return the session if this browser may view it, else None.

    Owned (authed) sessions are always viewable by their owner. Unclaimed
    sessions are viewable only by the browser that started them (the cookie
    binding). A walkthrough attached to a dossier is viewable by that dossier's
    owner -- the walkthrough is an exploration of *their* character, whatever
    route created it (the Discord flow leaves ``user`` empty). Anything else ->
    None so callers can 404.
    """
    try:
        session = LifepathSession.objects.select_related("dossier").get(pk=session_id)
    except LifepathSession.DoesNotExist:
        return None
    if session.status == LifepathSession.STATUS_ARCHIVED:
        return None
    if request.user.is_authenticated and session.user_id == request.user.pk:
        return session
    if _viewer_owns_dossier(request, session):
        return session
    if session.user_id is None and session.pk in _bound_lifepath_pks(request):
        return session
    return None


def _viewer_owns_dossier(request, session) -> bool:
    """True when the walkthrough hangs off a dossier owned by the signed-in viewer."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not session.dossier_id:
        return False
    return session.dossier.user_id == user.pk


def _dossier_for_request(request, pk):
    """Attach target for a walkthrough: only a dossier the requester owns.

    Returns None when the id is missing, malformed, or belongs to someone else,
    so a crafted parameter can never hang a session off another player's dossier.
    """
    try:
        dossier_pk = int(pk)
    except (TypeError, ValueError):
        return None
    if not request.user.is_authenticated:
        return None
    from .models import CharacterDossier

    return CharacterDossier.objects.filter(pk=dossier_pk, user=request.user).first()


def _lifepath_session_or_404(request, session_id):
    session = _get_lifepath_session_for_browser(request, session_id)
    if session is None:
        raise Http404("Life-Path session not found.")
    return session


def _lifepath_index_sessions(request):
    """Sessions this browser may see on the index page, most recent first.

    Authenticated browsers see their own non-archived sessions plus any
    unclaimed (anonymous) session they started and still have bound to their
    browser -- that is the "continue my anonymous walkthrough" path. An
    unclaimed session with no browser binding is not listed.
    """
    sessions = []
    if request.user.is_authenticated:
        sessions = list(
            LifepathSession.objects.filter(
                user=request.user,
                status__in=[
                    LifepathSession.STATUS_IN_PROGRESS,
                    LifepathSession.STATUS_COMPLETED,
                ],
            ).order_by("-updated_at")
        )
        # Plus any walkthrough attached to one of this viewer's dossiers -- the
        # Discord-created ones that carry no ``user``.
        attached = list(
            LifepathSession.objects.filter(
                dossier__user=request.user,
                status__in=[
                    LifepathSession.STATUS_IN_PROGRESS,
                    LifepathSession.STATUS_COMPLETED,
                ],
            ).order_by("-updated_at")
        )
        for session in attached:
            if all(s.pk != session.pk for s in sessions):
                sessions.append(session)

    bound_pks = _bound_lifepath_pks(request)
    if bound_pks:
        unclaimed_bound = list(
            LifepathSession.objects.filter(
                pk__in=bound_pks,
                user__isnull=True,
            ).exclude(status=LifepathSession.STATUS_ARCHIVED)
        )
        for session in unclaimed_bound:
            if all(s.pk != session.pk for s in sessions):
                sessions.append(session)

    sessions.sort(key=lambda s: s.updated_at, reverse=True)
    return sessions


def _overflow_forms(sheet):
    """One reassignment form per overflow: active skills, Know skills, and rep networks.

    EP rules: no final stat may exceed 80; points over 80 roll over to another skill.
    Active skill points may go to Active or Know skills; Know skill points may only
    go to other Know skills; rep points roll over between rep networks.
    """
    overflow_forms = []
    sheet_skills = set(sheet.get("active_skills", {}).keys())
    sheet_knows = set(sheet.get("know_skills", {}).keys())

    for ov in sheet.get("skill_overflows") or []:
        excess = int(ov.get("excess") or 0)
        total = int(ov.get("total") or 0)
        if excess <= 0:
            continue
        if ov.get("is_know"):
            # EP: Know skill points must roll over to other Know skills.
            src = ov["skill"].replace("Know:", "").strip()
            options = [
                {"value": f"Know: {k}", "label": f"Know: {k}"}
                for k in sorted(sheet_knows)
                if k.lower() != src.lower()
            ]
            overflow_forms.append({
                "source": ov["skill"],
                "kind": "know",
                "excess": excess,
                "total": total,
                "options": options,
            })
        else:
            # EP: Active skill points may go to Active or Know skills.
            targets = set(sheet_skills) | set(SKILL_LINKED_APTITUDE)
            options = [
                {"value": s, "label": s}
                for s in sorted(targets)
                if s.lower() != ov["skill"].lower()
            ]
            for k in sorted(sheet_knows):
                options.append({"value": f"Know: {k}", "label": f"Know: {k}"})
            overflow_forms.append({
                "source": ov["skill"],
                "kind": "skill",
                "excess": excess,
                "total": total,
                "options": options,
            })

    for ov in sheet.get("rep_overflows") or []:
        excess = int(ov.get("excess") or 0)
        total = int(ov.get("total") or 0)
        if excess <= 0:
            continue
        options = [
            {"value": r, "label": r}
            for r in REP_NETWORKS
            if r != ov["rep"]
        ]
        overflow_forms.append({
            "source": ov["rep"],
            "kind": "rep",
            "excess": excess,
            "total": total,
            "options": options,
        })

    return overflow_forms


def _lifepath_context(session):
    """Build the template context for the wizard page."""
    state = session.state or {}
    pending_choices = state.get("pending_choices") or []
    pending_sub_rolls = state.get("pending_sub_rolls") or []
    active_choice = pending_choices[0] if pending_choices else None
    choice_options = get_choice_options_for_pending(active_choice) if active_choice else []

    active_slug = ""
    if pending_sub_rolls:
        active_slug = pending_sub_rolls[0].get("table_slug", "")
    elif not active_choice:
        active_slug = state.get("active_table_slug") or ""

    table = None
    table_entries = []
    if active_slug:
        table = LifepathTable.objects.filter(slug=active_slug, is_active=True).first()
        if table is not None:
            table_entries = list(table.entries.filter(is_active=True).order_by("sort_order", "id"))

    camp_packs = []
    prof_packs = []
    if session.current_step >= 15:
        camp_tbl = LifepathTable.objects.filter(slug="gear-pack-campaign", is_active=True).first()
        prof_tbl = LifepathTable.objects.filter(slug="gear-pack-profession", is_active=True).first()
        if camp_tbl:
            camp_packs = list(camp_tbl.entries.filter(is_active=True).order_by("sort_order", "id"))
        if prof_tbl:
            prof_packs = list(prof_tbl.entries.filter(is_active=True).order_by("sort_order", "id"))

    sheet = compute_final_sheet(state)
    history = list(reversed(state.get("history") or []))
    skipped_steps = set((state.get("flags") or {}).get("skip_steps") or [])

    steps = []
    current = int(session.current_step)
    for n in range(1, 16):
        title = STEP_TITLES.get(n, f"Step {n}")
        short = title.split(": ", 1)[1] if ": " in title else title
        if n < current:
            status = "done"
        elif n == current:
            status = "current"
        else:
            status = "upcoming"
        if n in skipped_steps:
            status = "skipped"
        steps.append({"n": n, "status": status, "title": title, "short_title": short})

    is_step_13 = current == 13 and table is None and not pending_sub_rolls
    is_step_14 = current == 14 and table is not None and not pending_sub_rolls
    is_step_15 = current >= 15 and not pending_sub_rolls and not pending_sub_rolls

    rerolls = int(state.get("flex_rerolls_remaining", 0))
    can_reroll = (
        session.status == LifepathSession.STATUS_IN_PROGRESS
        and bool(state.get("step_snapshot"))
        and bool(state.get("last_roll"))
        and rerolls > 0
    )

    return {
        "session": session,
        "state": state,
        "sheet": sheet,
        "active_choice": active_choice,
        "choice_options": choice_options,
        "pending_sub_rolls": pending_sub_rolls,
        "active_slug": active_slug,
        "table": table,
        "table_entries": table_entries,
        "camp_packs": camp_packs,
        "prof_packs": prof_packs,
        "history": history,
        "steps": steps,
        "current_step": current,
        "step_title": STEP_TITLES.get(current, f"Step {current}"),
        "step_short": (STEP_TITLES.get(current, f"Step {current}").split(": ", 1)[1] if ": " in STEP_TITLES.get(current, "") else STEP_TITLES.get(current, f"Step {current}")),
        "can_reroll": can_reroll,
        "flex_rerolls": rerolls,
        "is_step_13": is_step_13,
        "is_step_14": is_step_14,
        "is_step_15": is_step_15,
        "is_completed": session.status == LifepathSession.STATUS_COMPLETED,
        "is_in_progress": session.status == LifepathSession.STATUS_IN_PROGRESS,
        "skip_steps": skipped_steps,
        "step13_campaigns": [
            {"slug": "firewall-event", "label": "🎲 Firewall Event"},
            {"slug": "gatecrashing-event", "label": "🎲 Gatecrashing Event"},
            {"slug": "crime-event", "label": "🎲 Crime Event"},
        ],
        "career_recommended_pack": CAREER_TO_GEAR_PACK.get((sheet.get("career") or "").split(" — ")[0].strip(), ""),
        "overflow_forms": _overflow_forms(sheet),
        "skill_overflow_count": len(sheet.get("skill_overflows") or []),
        "rep_overflow_count": len(sheet.get("rep_overflows") or []),
    }


def lifepath_index(request):
    """Life-Path home: existing sessions + the New walkthrough form.

    ``?dossier=<pk>`` (the hub's "start a walkthrough" route) pre-aims the form at
    that character: the form carries the dossier through to ``lifepath_start``.
    """
    dossier = _dossier_for_request(request, request.GET.get("dossier"))
    return render(
        request,
        "spacemarches/lifepath_index.html",
        {"sessions": _lifepath_index_sessions(request), "dossier": dossier},
    )


@require_POST
def lifepath_start(request):
    """Start a new Life-Path session and land on its walkthrough.

    ``dossier`` (posted by the dossier hub) attaches the walkthrough to the
    character it explores; it is honoured only for a dossier the requester owns.
    """
    name = (request.POST.get("character_name") or "").strip() or "Unnamed Lifepath Ego"
    hardcore = request.POST.get("hardcore_flex") in {"1", "true", "on", "yes"}
    dossier = _dossier_for_request(request, request.POST.get("dossier"))
    session = start_lifepath_session(
        character_name=name,
        user=request.user if request.user.is_authenticated else None,
        hardcore_flex=hardcore,
        dossier=dossier,
    )
    _bind_browser_session(request, session)
    return redirect("spacemarches:lifepath_detail", session_id=session.pk)


def lifepath_wizard(request, session_id):
    """Render the Life-Path walkthrough for one specific session."""
    session = _lifepath_session_or_404(request, session_id)
    ctx = _lifepath_context(session)
    return render(request, "spacemarches/lifepath_wizard.html", ctx)


@require_POST
def lifepath_roll(request, session_id):
    """Roll (or choose from) the active table.

    roll_only=1 forces a random roll regardless of any chosen_entry_code in
    the POST (the “Roll” button is always random). bypass_choice=1 marks a
    deliberate “Bypass: Choose Selection” in the events/history for auditing.
    """
    session = _lifepath_session_or_404(request, session_id)
    table_slug = (request.POST.get("table_slug") or "").strip() or None
    force_roll = request.POST.get("roll_only") in {"1", "true", "on"}
    bypass = request.POST.get("bypass_choice") in {"1", "true", "on"}
    chosen_entry_code = (request.POST.get("chosen_entry_code") or "").strip() or None
    if force_roll:
        chosen_entry_code = None
    elif bypass and not chosen_entry_code:
        messages.error(request, "Choose a row first, then click Bypass: Choose Selection.")
        return redirect("spacemarches:lifepath_detail", session_id=session.pk)
    try:
        perform_step_roll(session, table_slug=table_slug, chosen_entry_code=chosen_entry_code, bypass=bypass)
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("spacemarches:lifepath_detail", session_id=session.pk)


@require_POST
def lifepath_choice(request, session_id):
    """Resolve a pending choice (player pick, auto roll, or keep).

    auto=1 always random-rolls. bypass_choice=1 records a deliberate
    “Bypass: Choose Selection” in the events/history for auditing.
    """
    session = _lifepath_session_or_404(request, session_id)
    auto = request.POST.get("auto") in {"1", "true", "on"}
    keep = request.POST.get("keep") in {"1", "true", "on"}
    bypass = request.POST.get("bypass_choice") in {"1", "true", "on"}
    val = (request.POST.get("value") or "").strip()
    try:
        if auto:
            resolve_pending_choice(session, auto_roll=True)
        elif keep:
            resolve_pending_choice(session, selected_value="keep")
        else:
            if bypass and not val:
                messages.error(request, "Choose a value first, then click Bypass: Choose Selection.")
                return redirect("spacemarches:lifepath_detail", session_id=session.pk)
            resolve_pending_choice(session, selected_value=val, bypass=bypass)
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("spacemarches:lifepath_detail", session_id=session.pk)


@require_POST
def lifepath_skip(request, session_id):
    """Skip an optional step (13/14)."""
    session = _lifepath_session_or_404(request, session_id)
    step_before = session.current_step
    try:
        skip_optional_step(session)
        messages.success(request, f"Skipped Step {step_before}.")
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("spacemarches:lifepath_detail", session_id=session.pk)


@require_POST
def lifepath_reroll(request, session_id):
    """Spend 1 Ego Flex charge to revert the last step and re-roll."""
    session = _lifepath_session_or_404(request, session_id)
    try:
        use_flex_reroll(session)
        messages.success(request, "Flex reroll spent. You can roll again.")
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("spacemarches:lifepath_detail", session_id=session.pk)


@require_POST
def lifepath_gear_packs(request, session_id):
    """Pick Step 15 gear packs and up to 3 motivations."""
    session = _lifepath_session_or_404(request, session_id)
    campaign_pack = (request.POST.get("campaign_pack") or "").strip() or None
    profession_pack = (request.POST.get("profession_pack") or "").strip() or None
    motivations = [m.strip() for m in request.POST.getlist("motivations") if m.strip()]
    try:
        apply_step15_gear_packs(
            session,
            campaign_pack_title=campaign_pack,
            profession_pack_title=profession_pack,
            selected_motivations=motivations or None,
        )
        messages.success(request, "Gear packs and motivations saved.")
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("spacemarches:lifepath_detail", session_id=session.pk)


@require_POST
def lifepath_overflow(request, session_id):
    """Move excess points above 80 to another stat field (EP Step 15 rule).

    Active skill points may go to Active or Know skills; Know skill points may only
    roll over to other Know skills; rep points may only roll over to rep networks.
    """
    session = _lifepath_session_or_404(request, session_id)
    source = (request.POST.get("source") or "").strip()
    target = (request.POST.get("target") or "").strip()
    amount_raw = (request.POST.get("amount") or "").strip()
    amount = None
    if amount_raw:
        try:
            amount = int(amount_raw)
        except ValueError:
            amount = None
    if not source or not target:
        messages.error(request, "Pick a target field to move the overflow to.")
        return redirect("spacemarches:lifepath_detail", session_id=session.pk)
    try:
        reallocate_step15_overflow(session, source_name=source, target_name=target, amount=amount)
        messages.success(request, f"Moved excess from {source} to {target}.")
    except ValueError as err:
        messages.error(request, str(err))
    return redirect("spacemarches:lifepath_detail", session_id=session.pk)


@require_POST
def lifepath_finalize(request, session_id):
    """Finalize the walkthrough: the roster (authed) or the unclaimed save (anon)."""
    session = _lifepath_session_or_404(request, session_id)
    name = (request.POST.get("character_name") or "").strip() or session.character_name
    try:
        session, gen_char = finalize_and_export_session(
            session,
            user=request.user if request.user.is_authenticated else None,
            character_name=name,
        )
    except ValueError as err:
        messages.error(request, str(err))
        return redirect("spacemarches:lifepath_detail", session_id=session.pk)
    if gen_char is None:
        # D118: the record already has a character, so this walkthrough minted nothing. Its
        # chronology is on the rail as a fork, and "saved as X" would name a character this
        # session did not produce.
        messages.success(
            request,
            "This walkthrough is kept as a fork: the record already has a character, so this "
            "chronology was added to its timeline instead of replacing it.",
        )
        return redirect("spacemarches:lifepath_detail", session_id=session.pk)
    if not request.user.is_authenticated:
        messages.success(
            request,
            f"Saved '{gen_char.character_name}' to the site as an unclaimed record (not public). "
            "Log in to claim it and keep editing — or download the .md export.",
        )
        return redirect("spacemarches:lifepath_detail", session_id=session.pk)
    messages.success(request, f"Life Path saved as '{gen_char.character_name}'. It's in your Character Roster.")
    return redirect("spacemarches:character_roster")


def lifepath_export(request, session_id):
    """Download the Life-Path sheet as Markdown."""
    session = _lifepath_session_or_404(request, session_id)
    cname, md_text = session.character_name, render_lifepath_summary_markdown(session)
    fname = f"{slugify(cname) or 'lifepath'}-sheet.md"
    response = HttpResponse(md_text, content_type="text/markdown; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{fname}"'
    return response
