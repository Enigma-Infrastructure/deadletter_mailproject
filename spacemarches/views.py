import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.staticfiles import finders
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods, require_POST

from .http import json_response_with_etag
from .markdown_utils import (
    render_markdown_document_safe,
    render_markdown_inline_safe,
    render_markdown_safe,
)
from .models import (
    ArchiveEntry,
    CharacterDossier,
    DossierRelation,
    Sheet,
    SheetEntry,
    DesignPack,
    DiscordLink,
    DossierTimelineEvent,
    EclipsePhaseCensus,
    Ep2Entry,
    ForumPost,
    ForumThread,
    GeneratedCharacter,
    ProtectionAccessLog,
    SheetRevision,
    Situation,
    SituationParticipant,
    TestRecord,
)

from .services import (
    roles,
    roll_service,
    sheet_stat_service,
    situation_service,
    success_test,
    wrap_service,
)
from .services.condition_service import durable_conditions
from .services.wrap_service import ParticipantOutcome
from .templatetags.sm_display import cleared_value
from .census import (
    get_all_census_questions,
    get_census_attribution,
    get_census_chapter,
    get_census_chapters,
    get_census_meta,
    get_census_question,
    get_chapter_questions,
)
from .services.census_service import (
    compute_census_stats,
    create_census,
    current_walk,
    walk_head,
    export_census_html,
    export_census_json,
    export_census_markdown,
    normalize_census_record,
    save_census_answer,
)
from .questionnaire import (
    get_all_questions,
    get_attribution_notice,
    get_categories,
    get_children,
    get_core_questions,
    get_question,
    get_question_temporal_defaults,
)
from .contract_support import hydratable_violations
from .selectors import get_user_spacemarches_summary
from .services.character_cross_sync import (
    CENSUS_TO_DOSSIER_MAP,
    DOSSIER_TO_CENSUS_MAP,
    backfill_linked_census_and_dossier,
    build_sheet_prompt_context,
    compute_pending_sheet_changes,
    get_census_question_sheet_hint,
    get_dossier_question_sheet_hint,
    get_primary_linked_character_for_census,
    get_primary_linked_character_for_dossier,
)
from .services.clearance_service import (
    bucket_payload,
    character_overlays_payload,
    character_rail_nodes,
    submit_cipher,
    timeline_event_readable,
)
from .services.dossier_hub_service import build_dossier_hub
from .services.dossier_index_service import dossier_sections, index_letters
from .services.entry_version_service import history_of, revise_entry, version_of
from .services.sheet_history_service import rail_counts, sheet_history
from .services.sheet_entry_service import resolve_entry, sheet_of, store_document
from .services.timeline_graph_service import anchor_family
from .services.sheet_embed_service import (
    SheetNotEditable,
    SheetNotVisible,
    add_hand_line,
    apply_aptitude_template,
    change_hand_line,
    remove_hand_line,
    save_sheet_document,
    sheet_embed_allowed,
    sheet_embed_payload,
    sheet_lines,
    sheet_visibility,
    upgrade_line,
)
from .services.content_kind_service import sheet_kind_choices
from .services.design_condition_service import cost_phrase, trait_costs
from .services.design_pack_service import find_designs
from .services.sheet_render_service import render_sheet
from .bucket_views import handle_bucket_unlock_post, overlay_stubs_for_publication
from .services.character_sync_service import (
    APTITUDE_TEMPLATES,
    export_generated_character_html,
    export_generated_character_markdown,
    get_sheet_morph_choices,
    get_sheet_rep_choices,
    get_sheet_skill_pack_choices,
    link_character_to_dossier,
    save_generated_character,
    save_unclaimed_character,
    serialize_generated_character,
    summary_for_export,
    table_design_names,
    update_sheet_profile_fields,
)
from .services.character_card_service import card_payload
from .services.dossier_service import (
    ENTRY_KIND_CHARACTER_CREATION,
    ENTRY_KIND_CHOICES,
    ENTRY_KIND_POST_ACTION_REPORT,
    STARDATE_ERA_AUTO,
    STARDATE_ERA_CHOICES,
    STARDATE_ERA_POST_FALL,
    _normalize_existing_record,
    compute_dossier_stats,
    ensure_dossier_for_character,
    export_dossier_markdown,
    generate_discord_link_code,
    get_dossier_progression_summary,
    reassign_dossier_control,
    save_dossier_answer,
)
from .services.design_pack_service import (
    can_edit_design_pack,
    may_read_storyteller_content,
    create_custom_design_pack,
    create_or_update_custom_entry,
    ensure_canonical_design_packs,
    export_design_pack_payload,
    get_design_packs_with_counts,
    import_design_pack_payload,
    serialize_design_pack,
    visible_design_packs_qs,
    visible_ep2_entries_qs,
)
from .services.ep2_csv_service import MAX_BYTES as MAX_CSV_BYTES
from .services.ep2_csv_service import CsvImportRefused, import_csv
from .services.ep2_service import (
    extract_ep2_highlights,
    format_ep2_system_json,
    format_pack_label,
    get_ep2_catalog_summary,
    get_ep2_source_url,
    order_ep2_queryset,
    sanitize_ep2_html,
    strip_ep2_text,
)
from .services.game_sync_service import load_agent_save, sync_agent_save
from .services.meshnet_adapter_service import get_meshnet_packs_payload
from .services.protection_service import (
    clear_secret,
    is_secret_unlockable,
    is_unlocked,
    log_protection_access,
    mark_unlocked,
    protection_state,
    set_secret,
    verify_secret,
)
from .services.dossier_relation_service import (
    KIND_CHOICES as RELATION_KIND_CHOICES,
    SEAL_CHOICES as RELATION_SEAL_CHOICES,
    add_relation,
    hidden_relation_count,
    may_edit_relations,
    relation_targets_for,
    relations_for,
    remove_relation,
)

User = get_user_model()


# --------------------------------------------------
# Public Portal, Archives & Forum Reading
# --------------------------------------------------


def about_page(request):
    """High-level About page: what Spacemarches is, what Eclipse Phase is,
    attribution, onboarding, and the FAQ/Get-involved shells."""
    return render(request, "spacemarches/about.html")


def portal(request):
    """Public landing portal for Spacemarches."""
    recent_archives = ArchiveEntry.objects.filter(is_public=True).order_by("-created_at")[:5]
    recent_threads = ForumThread.objects.filter(is_public=True).select_related("author")[:5]
    summary = get_user_spacemarches_summary(request.user)
    ep2_summary = get_ep2_catalog_summary()
    return render(
        request,
        "spacemarches/portal.html",
        {
            "recent_archives": recent_archives,
            "recent_threads": recent_threads,
            "summary": summary,
            "ep2_summary": ep2_summary,
            # The play layer is Storyteller territory, so the portal offers it to the people
            # who have it and says nothing to anyone else.
            "is_st": _is_st(request.user),
            "is_admin": _is_admin(request.user),
        },
    )


def _archive_hub_url(request, sheet) -> str:
    """The hub URL for an archived character, for a viewer who may open it. Empty otherwise.

    A hub is gated (owner, storyteller, staff), so the archive only offers it to viewers who
    would actually get in. Everyone else keeps the publication, which is what the archive is
    showing them in the first place.
    """
    user = getattr(request, "user", None)
    if sheet.dossier_id is None or user is None or not user.is_authenticated:
        return ""
    is_st = bool(getattr(user, "is_st", False))
    if sheet.user_id == user.pk:
        return reverse("spacemarches:dossier_hub", kwargs={"slug": sheet.dossier.slug})
    if user.is_staff or user.is_superuser or is_st:
        return reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": sheet.dossier.pk})
    return ""


def archive_list(request):
    """Public declassified lore/containment archives strictly filtered by is_public=True,
    plus completed public-review sheets surfaced as public review publications."""
    entries = ArchiveEntry.objects.filter(is_public=True).order_by("-created_at")
    public_sheets = (
        GeneratedCharacter.objects.filter(
            public_view=True,
            status=GeneratedCharacter.STATUS_COMPLETED,
            user__isnull=False,
        )
        .select_related("user", "dossier")
        .order_by("-updated_at")
    )
    # Every character brings its own record now, so an entry that leads into one leads somewhere
    # the reader can act. Computed here rather than in the template because the access rule is
    # the server's, not the template's.
    public_sheets = list(public_sheets)
    for sheet in public_sheets:
        sheet.viewer_hub_url = _archive_hub_url(request, sheet)
    return render(
        request,
        "spacemarches/archive_list.html",
        {"entries": entries, "public_sheets": public_sheets},
    )


def archive_detail(request, slug: str):
    """Detail view for a single declassified archive entry."""
    entry = get_object_or_404(ArchiveEntry, slug=slug, is_public=True)
    related_threads = entry.forum_threads.filter(is_public=True).select_related("author")
    return render(
        request,
        "spacemarches/archive_detail.html",
        {
            "entry": entry,
            "rendered_body": render_markdown_safe(entry.body),
            "related_threads": related_threads,
        },
    )


def forum_list(request):
    """Public read-only list of forum threads (with creation form available if logged in)."""
    threads = (
        ForumThread.objects.filter(is_public=True)
        .select_related("author", "related_archive")
        .order_by("-created_at")
    )
    public_archives = ArchiveEntry.objects.filter(is_public=True).order_by("title")
    return render(
        request,
        "spacemarches/forum_list.html",
        {
            "threads": threads,
            "public_archives": public_archives,
        },
    )


def forum_detail(request, slug: str):
    """Public read access for a forum thread and its public posts."""
    thread = get_object_or_404(ForumThread, slug=slug, is_public=True)
    posts = thread.posts.filter(is_public=True).select_related("author").order_by("created_at")
    rendered_posts = [
        {"post": post, "rendered_body": render_markdown_safe(post.body)}
        for post in posts
    ]
    return render(
        request,
        "spacemarches/forum_detail.html",
        {
            "thread": thread,
            "rendered_body": render_markdown_safe(thread.body),
            "rendered_posts": rendered_posts,
        },
    )


@login_required
@require_POST
def forum_new(request):
    """Authenticated endpoint to open a new forum thread."""
    title = (request.POST.get("title") or "").strip()
    body = (request.POST.get("body") or "").strip()
    archive_slug = (request.POST.get("related_archive") or "").strip()

    if not title or not body:
        messages.error(request, "Thread title and body are required.")
        return redirect("spacemarches:forum_list")

    related_archive = None
    if archive_slug:
        related_archive = ArchiveEntry.objects.filter(slug=archive_slug, is_public=True).first()

    thread = ForumThread.objects.create(
        title=title[:255],
        author=request.user,
        related_archive=related_archive,
        is_public=True,
        body=body,
    )
    return redirect("spacemarches:forum_detail", slug=thread.slug)


@login_required
@require_POST
def forum_reply(request, slug: str):
    """Authenticated endpoint to post a reply on an existing public thread."""
    thread = get_object_or_404(ForumThread, slug=slug, is_public=True)
    body = (request.POST.get("body") or "").strip()
    if not body:
        messages.error(request, "Reply text cannot be empty.")
        return redirect("spacemarches:forum_detail", slug=thread.slug)

    ForumPost.objects.create(
        thread=thread,
        author=request.user,
        is_public=True,
        body=body,
    )
    return redirect("spacemarches:forum_detail", slug=thread.slug)


# --------------------------------------------------
# Public Point-Buy v2 Generator, Terminal & Cloud Save Sync (mesh-net)
# --------------------------------------------------


def _resolve_meshnet_bundle() -> dict[str, Any]:
    """Locate compiled MeshNet entry JS and CSS files inside static/spacemarches/assets/."""
    assets_dir = Path(settings.BASE_DIR) / "spacemarches" / "static" / "spacemarches" / "assets"
    js_entry = ""
    css_entries: list[str] = []
    if assets_dir.is_dir():
        index_js = sorted(assets_dir.glob("index-*.js"))
        if index_js:
            js_entry = f"spacemarches/assets/{index_js[0].name}"
        elif (assets_dir / "index.js").is_file():
            js_entry = "spacemarches/assets/index.js"
        for css_file in sorted(assets_dir.glob("index-*.css")):
            css_entries.append(f"spacemarches/assets/{css_file.name}")
        if not css_entries and (assets_dir / "index.css").is_file():
            css_entries.append("spacemarches/assets/index.css")
    return {
        "ready": bool(js_entry),
        "js_entry": js_entry,
        "css_entries": css_entries,
    }


def _build_generator_boot_payload(request, *, route_url: str) -> dict[str, Any]:
    """Build client bootstrap payload for the MeshNet Point-Buy v2 generator."""
    is_auth = bool(request.user and request.user.is_authenticated)
    saved_characters: list[dict[str, Any]] = []
    dossiers: list[dict[str, Any]] = []
    if is_auth:
        chars = GeneratedCharacter.objects.filter(user=request.user).select_related("dossier").order_by("-updated_at")
        saved_characters = [serialize_generated_character(c, include_raw=False) for c in chars]
        user_dossiers = CharacterDossier.objects.filter(user=request.user).order_by("-updated_at")
        dossiers = [
            {
                "id": d.pk,
                "character_name": d.character_name,
                "slug": d.slug,
                "url": reverse("spacemarches:dossier_hub", kwargs={"slug": d.slug}),
            }
            for d in user_dossiers
        ]

    return {
        "authenticated": is_auth,
        "username": request.user.username if is_auth else "",
        "login_url": f"{reverse('login')}?next={route_url}",
        # Register carries no ``next`` (A3): a new account lands on its own status page. The
        # old path /accounts/register/ is kept resolving as a redirect, so a client that still
        # has it works, but the payload points at the one registration surface.
        "register_url": reverse('account_signup'),
        "portal_url": reverse("spacemarches:portal"),
        "roster_url": reverse("spacemarches:character_roster"),
        "dossier_list_url": reverse("spacemarches:dossier_list"),
        "characters_api_url": reverse("spacemarches:api_characters"),
        "ep2_api_url": reverse("spacemarches:api_ep2_data"),
        "ep2_meta_api_url": reverse("spacemarches:api_ep2_meta"),
        "meshnet_packs_api_url": reverse("spacemarches:api_meshnet_packs"),
        "packs_url": reverse("spacemarches:design_pack_list"),
        "compendium_url": reverse("spacemarches:compendium_list"),
        "lifepath_url": reverse("spacemarches:lifepath"),
        "saved_characters": saved_characters,
        "dossiers": dossiers,
        "initial_load_id": (request.GET.get("load") or "").strip(),
        "initial_external_id": (request.GET.get("external_id") or "").strip(),
    }


def generator(request):
    """Public MeshNet / Point-Buy v2 character generator: anonymous users build & export; logged-in users sync & link Dossiers."""
    route_url = request.path or reverse("spacemarches:meshnet")
    bundle = _resolve_meshnet_bundle()
    boot = _build_generator_boot_payload(request, route_url=route_url)
    initial_save = (
        load_agent_save(request.user, slot_name=(request.GET.get("slot") or "auto").strip() or "auto")
        if request.user.is_authenticated
        else {"exists": False, "slot_name": "auto", "raw_state": {}, "clearance_summary": {}, "updated_at": None}
    )
    return render(
        request,
        "spacemarches/terminal.html",
        {
            "is_public_generator": True,
            "slot_name": initial_save["slot_name"],
            "initial_save": initial_save,
            "generator_boot": boot,
            "meshnet_bundle": bundle,
        },
    )


@login_required
def terminal(request):
    """Authenticated shell hosting the mesh-net bundle, cloud save bridge, and character sync."""
    slot_name = (request.GET.get("slot") or "auto").strip() or "auto"
    saved = load_agent_save(request.user, slot_name=slot_name)
    bundle = _resolve_meshnet_bundle()
    boot = _build_generator_boot_payload(request, route_url=reverse("spacemarches:terminal"))
    return render(
        request,
        "spacemarches/terminal.html",
        {
            "is_public_generator": False,
            "slot_name": saved["slot_name"],
            "initial_save": saved,
            "generator_boot": boot,
            "meshnet_bundle": bundle,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def api_sync(request):
    """JSON endpoint hydrating or saving mesh-net localStorage state for the logged-in user."""
    if request.method == "GET":
        slot_name = request.GET.get("slot", "auto")
        data = load_agent_save(request.user, slot_name=slot_name)
        return JsonResponse(data)

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({"error": "JSON payload must be an object."}, status=400)

    slot_name = payload.get("slot_name", "auto")
    raw_state = payload.get("raw_state")
    clearance_summary = payload.get("clearance_summary", {})

    if raw_state is None:
        return JsonResponse({"error": "Missing raw_state field."}, status=400)

    try:
        slot, created = sync_agent_save(
            request.user,
            slot_name=slot_name,
            raw_state=raw_state,
            clearance_summary=clearance_summary,
        )
    except ValueError as err:
        return JsonResponse({"error": str(err)}, status=400)

    return JsonResponse(
        {
            "status": "ok",
            "created": created,
            "slot_name": slot.slot_name,
            "updated_at": slot.updated_at.isoformat(),
        }
    )


def _sheet_tool_catalog_context() -> dict[str, Any]:
    return {
        "skill_pack_choices": get_sheet_skill_pack_choices(),
        "rep_choices": get_sheet_rep_choices(),
        "morph_choices": get_sheet_morph_choices(),
        "aptitude_templates": APTITUDE_TEMPLATES,
    }


@login_required
def character_roster(request):
    """Authenticated Django roster of generated EP2E characters with Dossier matching and exports."""
    if request.method == "POST":
        uploaded = request.FILES.get("character_json") or request.FILES.get("character_file")
        if uploaded is None:
            messages.error(request, "Select a Point-Buy JSON or Life-Path Markdown export file to import.")
            return redirect("spacemarches:character_roster")
        if uploaded.size > 2_000_000:
            messages.error(request, "Uploaded file exceeds 2 MB limit.")
            return redirect("spacemarches:character_roster")
        filename = (uploaded.name or "").lower()
        is_markdown = filename.endswith(".md") or filename.endswith(".markdown")
        try:
            if is_markdown:
                text = uploaded.read().decode("utf-8")
                from .services.lifepath_import import save_lifepath_import

                char = save_lifepath_import(
                    request.user,
                    text,
                    dossier_id=request.POST.get("dossier_id") or None,
                )
                messages.success(request, f"Imported {char.character_name} from the Life-Path export to your Spacemarches account.")
            else:
                raw_data = json.loads(uploaded.read().decode("utf-8"))
                if not isinstance(raw_data, dict):
                    raise ValueError("Character JSON root must be an object.")
                char, _ = save_generated_character(
                    request.user,
                    raw_data=raw_data,
                    dossier_id=request.POST.get("dossier_id") or None,
                )
                messages.success(request, f"Saved {char.character_name} to your Spacemarches account.")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as err:
            messages.error(request, str(err))
        return redirect("spacemarches:character_roster")

    characters = list(
        GeneratedCharacter.objects.filter(user=request.user)
        .select_related("dossier")
        .prefetch_related("censuses", "dossier__censuses")
        .order_by("-updated_at")
    )
    dossiers = list(CharacterDossier.objects.filter(user=request.user).order_by("-updated_at"))
    skill_pack_choices = get_sheet_skill_pack_choices()
    character_rows = []
    for ch in characters:
        pending = compute_pending_sheet_changes(ch)
        sheet_ctx = build_sheet_prompt_context(ch)
        character_rows.append(
            {
                "sheet": ch,
                "pending": pending,
                "sheet_context": sheet_ctx,
                # The card is a **format** (D102): the roster is a *morph card*, and says so in one
                # word. The stored summary is enough for it -- morphs were never culled -- so the
                # roster costs no document build.
                "card": card_payload(ch.summary or {}, "morph"),
            }
        )
    return render(
        request,
        "spacemarches/character_roster.html",
        {
            "characters": characters,
            "character_rows": character_rows,
            "dossiers": dossiers,
            **_sheet_tool_catalog_context(),
            "voice_choices": CharacterDossier.NARRATIVE_VOICE_CHOICES,
        },
    )


@login_required
def character_export(request, pk: int):
    """Download a saved GeneratedCharacter as HTML, JSON, or Markdown."""
    qs = GeneratedCharacter.objects.select_related("dossier")
    if _is_admin(request.user):
        character = get_object_or_404(qs, pk=pk)
    else:
        character = get_object_or_404(qs, pk=pk, user=request.user)

    fmt = (request.GET.get("format") or "html").strip().lower()
    base_name = slugify(character.character_name) or f"character-{character.pk}"
    if fmt == "json":
        # The sheet as the record holds it now, not the copy `raw_data` froze when it was converted:
        # a player downloading their character is asking for the character they have.
        payload = json.dumps(sheet_stat_service.raw_document(character), indent=2)
        resp = HttpResponse(payload, content_type="application/json; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{base_name}-point-buy.json"'
        return resp
    if fmt in {"md", "markdown"}:
        md_text = export_generated_character_markdown(character)
        resp = HttpResponse(md_text, content_type="text/markdown; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{base_name}-sheet.md"'
        return resp
    html_text = export_generated_character_html(character)
    resp = HttpResponse(html_text, content_type="text/html; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{base_name}-sheet.html"'
    return resp


@login_required
@require_POST
def character_link_dossier(request, pk: int):
    """Link, unlink, or create-and-link a CharacterDossier for a GeneratedCharacter."""
    character = get_object_or_404(GeneratedCharacter, pk=pk, user=request.user)
    create_new = request.POST.get("create_dossier") in {"1", "true", "yes"}
    dossier_id = request.POST.get("dossier_id")
    voice = (request.POST.get("narrative_voice") or CharacterDossier.VOICE_FIRST_PERSON).strip()
    next_url = (request.POST.get("next") or "").strip()

    try:
        dossier = link_character_to_dossier(
            request.user,
            character,
            dossier_id=dossier_id,
            create_dossier=create_new,
            narrative_voice=voice,
        )
        if dossier is None:
            messages.success(request, f"Unlinked dossier from {character.character_name}.")
        else:
            messages.success(request, f"Linked {character.character_name} to dossier {dossier.character_name}.")
    except ValueError as err:
        messages.error(request, str(err))

    if next_url.startswith("/spacemarches/") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect("spacemarches:character_roster")


@login_required
@require_POST
def character_sync_profile(request, pk: int):
    """Update core Point-Buy profile / skillPack options directly from Census, Dossier, or Roster."""
    qs = GeneratedCharacter.objects.select_related("dossier")
    if _is_admin(request.user):
        character = get_object_or_404(qs, pk=pk)
    else:
        character = get_object_or_404(qs, pk=pk, user=request.user)

    wants_json = (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in (request.content_type or "")
    )
    if "application/json" in (request.content_type or ""):
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)
    else:
        payload = request.POST

    acknowledge_only = str(payload.get("action") or "").strip() == "acknowledge"
    skill_packs: dict[str, str] = {}
    for slot in ("background", "career", "interest", "faction"):
        key = f"skill_pack_{slot}"
        if key in payload:
            skill_packs[slot] = str(payload.get(key) or "")

    kwargs: dict[str, Any] = {
        "acknowledge_only": acknowledge_only,
        "sync_linked_names": str(payload.get("sync_linked_names", "1")).strip() not in {"0", "false", "no"},
        "sync_to_narratives": str(payload.get("sync_to_narratives", "0")).strip().lower() in {"1", "true", "on", "yes"},
        "source": str(payload.get("source") or "web").strip()[:32],
    }
    for param, kw in (
        ("character_name", "character_name"),
        ("full_name", "full_name"),
        ("concept", "concept"),
        ("ego_type", "ego_type"),
        ("gender", "gender"),
        ("muse_name", "muse_name"),
        ("description", "description"),
        ("languages", "languages"),
        ("primary_morph", "primary_morph"),
        ("aptitude_template", "aptitude_template"),
    ):
        if param in payload:
            val = payload.get(param)
            kwargs[kw] = val if isinstance(val, list) else str(val or "")
    if "flex_points" in payload and str(payload.get("flex_points") or "").strip() != "":
        try:
            kwargs["flex_points"] = int(payload.get("flex_points"))
        except (TypeError, ValueError):
            pass
    aptitudes: dict[str, int] = {}
    if isinstance(payload.get("aptitudes"), dict):
        for k, v in payload["aptitudes"].items():
            try:
                aptitudes[str(k).lower()] = int(v)
            except (TypeError, ValueError):
                pass
    for k in ("cog", "int", "ref", "sav", "som", "wil"):
        pkey = f"aptitude_{k}"
        if pkey in payload and str(payload.get(pkey) or "").strip() != "":
            try:
                aptitudes[k] = int(payload.get(pkey))
            except (TypeError, ValueError):
                pass
    if aptitudes:
        kwargs["aptitudes"] = aptitudes

    reps: dict[str, int] = {}
    if isinstance(payload.get("reputations"), dict):
        for rname, rval in payload["reputations"].items():
            try:
                reps[str(rname)] = int(rval)
            except (TypeError, ValueError):
                pass
    for r_opt in get_sheet_rep_choices():
        rkey = f"rep_{r_opt['key']}"
        rname_key = f"rep_{r_opt['name']}"
        raw_val = payload.get(rkey) if rkey in payload else payload.get(rname_key)
        if raw_val is not None and str(raw_val).strip() != "":
            try:
                reps[r_opt["name"]] = int(raw_val)
            except (TypeError, ValueError):
                pass
    if reps:
        kwargs["reputations"] = reps

    if "motivation_cause" in payload and str(payload.get("motivation_cause") or "").strip():
        kwargs["motivation_primary"] = {
            "cause": str(payload.get("motivation_cause") or "").strip(),
            "support_cause": str(payload.get("motivation_support", "1")).strip().lower() not in {"0", "false", "no"},
        }
    if skill_packs:
        kwargs["skill_packs"] = skill_packs

    try:
        updated_char, changed_fields = update_sheet_profile_fields(request.user, character, **kwargs)
    except ValueError as err:
        if wants_json:
            return JsonResponse({"error": str(err)}, status=400)
        messages.error(request, str(err))
        next_url = str(payload.get("next") or "").strip()
        if next_url.startswith("/spacemarches/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect("spacemarches:character_roster")

    if wants_json:
        return JsonResponse(
            {
                "status": "ok",
                "changed_fields": changed_fields,
                "character": serialize_generated_character(updated_char, include_raw=False),
                "sheet_context": build_sheet_prompt_context(updated_char),
                "pending_sheet_changes": compute_pending_sheet_changes(updated_char),
            }
        )

    if acknowledge_only:
        messages.info(request, f"Marked '{updated_char.character_name}' sheet as synced with current Census/Dossier.")
    elif changed_fields:
        messages.success(
            request,
            f"Updated sheet '{updated_char.character_name}' ({', '.join(changed_fields)}).",
        )
    else:
        messages.info(request, f"Sheet '{updated_char.character_name}' is already up to date.")

    next_url = str(payload.get("next") or "").strip()
    if next_url.startswith("/spacemarches/") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect("spacemarches:character_roster")


@login_required
@require_POST
def character_notes(request, pk: int):
    """Save free-form notes/history for a saved sheet (owned by the user)."""
    character = get_object_or_404(GeneratedCharacter, pk=pk, user=request.user)
    notes = (request.POST.get("notes") or "")
    if len(notes) > 20000:
        messages.error(request, "Notes are limited to 20,000 characters.")
        return redirect("spacemarches:character_roster")
    character.notes = notes
    character.save(update_fields=["notes", "updated_at"])
    messages.success(request, f"Notes saved for {character.character_name}.")
    return redirect("spacemarches:character_roster")


@login_required
@require_POST
def character_delete(request, pk: int):
    """Delete a saved GeneratedCharacter owned by the user."""
    character = get_object_or_404(GeneratedCharacter, pk=pk, user=request.user)
    name = character.character_name
    character.delete()
    messages.success(request, f"Removed {name} from cloud saves.")
    return redirect("spacemarches:character_roster")


# --- Protection / finalize / public review ---

@login_required
@require_POST
def character_complete(request, pk: int):
    """Toggle a sheet between Draft and Completed. Completion is a soft, reviewable state."""
    character = get_object_or_404(GeneratedCharacter, pk=pk, user=request.user)
    new_status = (request.POST.get("status") or "").strip()
    if new_status not in {GeneratedCharacter.STATUS_DRAFT, GeneratedCharacter.STATUS_COMPLETED}:
        messages.error(request, "Unknown status.")
        return redirect("spacemarches:character_roster")
    if character.status != new_status:
        character.status = new_status
        character.completed_at = timezone.now() if new_status == GeneratedCharacter.STATUS_COMPLETED else None
        character.save(update_fields=["status", "completed_at", "updated_at"])
        messages.success(request, f"{character.character_name} is now {new_status}.")
    next_url = (request.POST.get("next") or "").strip()
    if next_url.startswith("/spacemarches/"):
        return redirect(next_url)
    return redirect("spacemarches:character_roster")


@login_required
@require_POST
def character_public_toggle(request, pk: int):
    """Toggle the public-review flag on a completed sheet."""
    character = get_object_or_404(GeneratedCharacter, pk=pk, user=request.user)
    new_value = request.POST.get("public_view") in {"1", "true", "on", "yes"}
    character.public_view = new_value
    character.save(update_fields=["public_view", "updated_at"])
    messages.success(request, f"Public review is now {'on' if new_value else 'off'}.")
    next_url = (request.POST.get("next") or "").strip()
    if next_url.startswith("/spacemarches/"):
        return redirect(next_url)
    return redirect("spacemarches:character_roster")


@login_required
@require_POST
def character_protection(request, pk: int):
    """Set the protection lock on a sheet, or unlock it with the cipher."""
    character = get_object_or_404(GeneratedCharacter, pk=pk, user=request.user)
    action = (request.POST.get("action") or "save").strip()

    if action == "unlock":
        answer = (request.POST.get("answer") or "").strip()
        if not verify_secret(character, answer):
            messages.error(request, "Incorrect answer — the lock held.")
            return redirect("spacemarches:character_roster")
        mark_unlocked(request, "character", character.pk)
        messages.success(request, f"Authenticated — {character.character_name} is unlocked.")
        next_url = (request.POST.get("next") or "").strip()
        if next_url.startswith("/spacemarches/"):
            return redirect(next_url)
        return redirect("spacemarches:character_roster")

    protection = (request.POST.get("protection") or "none").strip()
    if protection not in {choice[0] for choice in GeneratedCharacter.PROTECTION_CHOICES}:
        protection = GeneratedCharacter.PROTECTION_NONE

    puzzle_prompt = (request.POST.get("secret_puzzle_prompt") or "").strip()
    answer = (request.POST.get("secret_answer") or "").strip()

    character.protection = protection
    character.save(update_fields=["protection", "updated_at"])

    if protection == GeneratedCharacter.PROTECTION_SECRET:
        set_secret(character, puzzle_prompt, answer)
        messages.success(request, f"Secret lock armed for {character.character_name}.")
    else:
        clear_secret(character)
        messages.success(request, f"Protection set to {protection} for {character.character_name}.")
    next_url = (request.POST.get("next") or "").strip()
    if next_url.startswith("/spacemarches/"):
        return redirect(next_url)
    return redirect("spacemarches:character_roster")


@login_required
@require_POST
def dossier_protection(request, slug: str):
    """Set the protection lock on a dossier, or unlock it with the cipher."""
    dossier = get_object_or_404(CharacterDossier, slug=slug, user=request.user)
    action = (request.POST.get("action") or "save").strip()

    if action == "unlock":
        answer = (request.POST.get("answer") or "").strip()
        if not verify_secret(dossier, answer):
            messages.error(request, "Incorrect answer — the lock held.")
            return redirect("spacemarches:dossier_hub", slug=dossier.slug)
        mark_unlocked(request, "dossier", dossier.pk)
        messages.success(request, f"Authenticated — dossier unlocked.")
        return redirect("spacemarches:dossier_hub", slug=dossier.slug)

    protection = (request.POST.get("protection") or "none").strip()
    if protection not in {choice[0] for choice in GeneratedCharacter.PROTECTION_CHOICES}:
        protection = GeneratedCharacter.PROTECTION_NONE

    puzzle_prompt = (request.POST.get("secret_puzzle_prompt") or "").strip()
    answer = (request.POST.get("secret_answer") or "").strip()

    dossier.protection = protection
    dossier.save(update_fields=["protection", "updated_at"])

    if protection == GeneratedCharacter.PROTECTION_SECRET:
        set_secret(dossier, puzzle_prompt, answer)
        messages.success(request, f"Secret lock armed for {dossier.character_name}.")
    else:
        clear_secret(dossier)
        messages.success(request, f"Protection set to {protection}.")
    return redirect("spacemarches:dossier_hub", slug=dossier.slug)


def _document_gone_to_rows(character):
    """D72: the save pipeline froze ``raw_data``, so the document it derived goes to the rows.

    ``store_document=False`` leaves the normalized document on the instance in memory; this puts it
    where the sheet's own rules say it belongs -- the rows when the character has a hub to own them,
    and ``raw_data`` when it does not.
    """
    document = character.raw_data if isinstance(character.raw_data, dict) else None
    if document:
        store_document(character, document)
    return character


@require_http_methods(["GET", "POST"])
def api_characters(request):
    """JSON endpoint listing or saving/importing Point-Buy v2 characters.

    Authenticated POST: owned-only, existing behavior, plus batch import.
    Anonymous POST: immediate-save of a session-bound unclaimed
    character (never public); claimed on login by the session binding.
    Anonymous GET: returns the unclaimed session-bound records.
    """
    if request.method == "GET":
        if not request.user.is_authenticated:
            bound_pks = [
                int(pk)
                for pk in (request.session.get("unclaimed_character_ids") or [])
                if str(pk).isdigit()
            ]
            chars = GeneratedCharacter.objects.filter(pk__in=bound_pks, user__isnull=True).order_by("-updated_at")
            return JsonResponse(
                {
                    "characters": [serialize_generated_character(c, include_raw=False) for c in chars],
                    "dossiers": [],
                    "claimed": False,
                }
            )
        chars = GeneratedCharacter.objects.filter(user=request.user).select_related("dossier").order_by("-updated_at")
        dossiers = CharacterDossier.objects.filter(user=request.user).order_by("-updated_at")
        return JsonResponse(
            {
                "characters": [serialize_generated_character(c, include_raw=False) for c in chars],
                "claimed": True,
                "dossiers": [
                    {
                        "id": d.pk,
                        "character_name": d.character_name,
                        "slug": d.slug,
                        "url": reverse("spacemarches:dossier_hub", kwargs={"slug": d.slug}),
                    }
                    for d in dossiers
                ],
            }
        )

    if not request.user.is_authenticated:
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)
        if not isinstance(payload, dict):
            return JsonResponse({"error": "JSON payload must be an object."}, status=400)
        raw_data = payload.get("raw_data")
        if raw_data is None:
            return JsonResponse({"error": "Missing raw_data field."}, status=400)
        try:
            char, created = save_unclaimed_character(
                request.session,
                external_id=str(payload.get("external_id") or ""),
                character_name=str(payload.get("character_name") or ""),
                source_system=str(payload.get("source_system") or GeneratedCharacter.SOURCE_POINT_BUY_V2),
                raw_data=raw_data,
            )
        except ValueError as err:
            return JsonResponse({"error": str(err)}, status=400)
        request.session.modified = True
        return JsonResponse(
            {
                "status": "ok",
                "created": created,
                "claimed": False,
                "character": serialize_generated_character(char, include_raw=False),
            }
        )

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({"error": "JSON payload must be an object."}, status=400)

    # Support batch import (e.g., migrating anonymous IndexedDB drafts on login)
    if isinstance(payload.get("characters"), list):
        saved_items = []
        for entry in payload["characters"][:25]:
            if not isinstance(entry, dict) or not isinstance(entry.get("raw_data"), dict):
                continue
            try:
                char, created = save_generated_character(
                    request.user,
                    external_id=str(entry.get("external_id") or ""),
                    character_name=str(entry.get("character_name") or ""),
                    source_system=str(entry.get("source_system") or GeneratedCharacter.SOURCE_POINT_BUY_V2),
                    raw_data=entry.get("raw_data"),
                    dossier_id=entry.get("dossier_id"),
                    store_document=False,
                )
                saved_items.append(
                    serialize_generated_character(_document_gone_to_rows(char), include_raw=False)
                )
            except ValueError as err:
                return JsonResponse({"error": str(err)}, status=400)
        return JsonResponse({"status": "ok", "characters": saved_items})

    raw_data = payload.get("raw_data")
    if raw_data is None:
        return JsonResponse({"error": "Missing raw_data field."}, status=400)

    try:
        char, created = save_generated_character(
            request.user,
            external_id=str(payload.get("external_id") or ""),
            character_name=str(payload.get("character_name") or ""),
            source_system=str(payload.get("source_system") or GeneratedCharacter.SOURCE_POINT_BUY_V2),
            raw_data=raw_data,
            dossier_id=payload.get("dossier_id"),
            character_pk=payload.get("id"),
            store_document=False,
        )
        _document_gone_to_rows(char)
    except ValueError as err:
        return JsonResponse({"error": str(err)}, status=400)

    return JsonResponse(
        {
            "status": "ok",
            "created": created,
            "character": serialize_generated_character(char, include_raw=False),
        }
    )


@login_required
@require_http_methods(["GET", "DELETE"])
def api_character_detail(request, pk: int):
    """Fetch full raw_data (for hydrating MeshNet IndexedDB) or delete a saved character."""
    character = get_object_or_404(GeneratedCharacter.objects.select_related("dossier"), pk=pk, user=request.user)
    if request.method == "DELETE":
        character.delete()
        return JsonResponse({"status": "deleted"})
    return JsonResponse({"character": serialize_generated_character(character, include_raw=True)})


@login_required
@require_POST
def api_character_link_dossier(request, pk: int):
    """JSON endpoint matching or creating a CharacterDossier for a GeneratedCharacter."""
    character = get_object_or_404(GeneratedCharacter.objects.select_related("dossier"), pk=pk, user=request.user)
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({"error": "JSON payload must be an object."}, status=400)

    try:
        link_character_to_dossier(
            request.user,
            character,
            dossier_id=payload.get("dossier_id"),
            create_dossier=bool(payload.get("create_dossier")),
            narrative_voice=str(payload.get("narrative_voice") or CharacterDossier.VOICE_FIRST_PERSON),
        )
    except ValueError as err:
        return JsonResponse({"error": str(err)}, status=400)

    character.refresh_from_db()
    return JsonResponse(
        {
            "status": "ok",
            "character": serialize_generated_character(character, include_raw=False),
        }
    )


# --------------------------------------------------
# Authenticated Interactive Character Dossiers & Discord Link
# --------------------------------------------------


def _is_admin(user) -> bool:
    """Site-wide admin privilege (staff or superuser). Distinct from is_st (Storyteller)."""
    return roles.is_admin(user)


def _is_st(user) -> bool:
    """Storyteller privilege - required to view ST-only sections."""
    return roles.is_storyteller(user)


def _get_accessible_dossier(user, *, slug: str = "", pk: int | None = None) -> CharacterDossier:
    """The dossier this viewer may open, or a 404.

    A Storyteller is not a site admin -- `_is_admin` is staff and superusers -- but the clearance
    model already grants them ST-only content, which is unreachable if they cannot open the page
    that holds it: the hub decides sheet and section visibility with `_is_st` in this very file.
    So the record is reachable by whoever its protection names. Writing is a separate check and
    still belongs to the owner.
    """
    can_reach_others = _is_admin(user) or _is_st(user)
    if pk is not None:
        if can_reach_others:
            return get_object_or_404(CharacterDossier.objects.select_related("user", "invited_by"), pk=pk)
        return get_object_or_404(CharacterDossier.objects.select_related("user", "invited_by"), pk=pk, user=user)

    owned = CharacterDossier.objects.select_related("user", "invited_by").filter(user=user, slug=slug).first()
    if owned is not None:
        return owned
    if can_reach_others:
        any_match = (
            CharacterDossier.objects.select_related("user", "invited_by")
            .filter(slug=slug)
            .order_by("-updated_at")
            .first()
        )
        if any_match is not None:
            return any_match
    raise Http404("Character dossier not found.")


@login_required
@require_http_methods(["GET", "POST"])
def dossier_list(request):
    """List the user's character dossiers, create a new dossier, and manage Discord link code."""
    if request.method == "POST":
        character_name = (request.POST.get("character_name") or "").strip()
        # D89 (2026-12-16): a voice is a log detail -- how people talk about a character when
        # answering questions -- so it is read only where a character is born (the character door
        # below). The record door's rows take the default, and the door does not ask for one.
        narrative_voice = (request.POST.get("narrative_voice") or CharacterDossier.VOICE_FIRST_PERSON).strip()
        if narrative_voice not in {CharacterDossier.VOICE_FIRST_PERSON, CharacterDossier.VOICE_OMNISCIENT}:
            narrative_voice = CharacterDossier.VOICE_FIRST_PERSON

        if not character_name:
            messages.error(request, "Character name is required.")
            return redirect("spacemarches:dossier_list")

        if (request.POST.get("intent") or "record").strip().lower() == "character":
            # The door the character path needs (D79): the character comes first and its hub
            # follows, which is the order `ensure_dossier_for_character` was written for -- "A
            # character is provisioned a hub when it comes into being". The not-a-character
            # record below keeps the other order, because a location or a threat is not a
            # character that has lost its sheet: it is a record with no character at all.
            character = GeneratedCharacter.objects.create(
                user=request.user,
                character_name=character_name[:160],
                source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
                status=GeneratedCharacter.STATUS_DRAFT,
            )
            dossier = ensure_dossier_for_character(character, narrative_voice=narrative_voice)
            # Deliberately no Sheet row: a sheet starts from its first written line (D77), so the
            # new character's sheet page opens on the editor with nothing on it yet.
            return redirect("spacemarches:dossier_hub", slug=dossier.slug)

        base_slug = slugify(character_name)[:140] or "character"
        slug = base_slug
        counter = 1
        while CharacterDossier.objects.filter(slug=slug).exists():
            counter += 1
            slug = f"{base_slug[:140]}-{counter}"

        record_kind = request.POST.get("record_kind") or CharacterDossier.RECORD_CHARACTER
        if record_kind not in dict(CharacterDossier.RECORD_KIND_CHOICES):
            record_kind = CharacterDossier.RECORD_CHARACTER
        dossier = CharacterDossier.objects.create(
            user=request.user,
            character_name=character_name[:160],
            slug=slug,
            # D89: no voice here. This door is for a record with no character behind it, and a
            # voice is a log detail about a character -- the row keeps the default, and nothing
            # shows it until a character is behind the record.
            record_kind=record_kind,
        )
        # The hub, not the questionnaire: the hub is the record's front page and its first
        # instrument is "Begin questionnaire", so this is the same click with the model visible.
        return redirect("spacemarches:dossier_hub", slug=dossier.slug)

    dossiers = list(
        CharacterDossier.objects.filter(user=request.user)
        .prefetch_related("generated_characters")
        .order_by("-updated_at")
    )
    # The sheets belong on the character's own card. The character is the record and a sheet is
    # one of its surfaces, so making a reader leave for a separate inventory to find the sheet
    # they were just looking at is the split the hub exists to close.
    dossier_cards = [
        {
            "dossier": dossier,
            "stats": compute_dossier_stats(dossier),
            "sheets": list(dossier.generated_characters.all()),
        }
        for dossier in dossiers
    ]
    # D84: the page's outer division is the record kind, and inside a section the sub-division is
    # the letter an index would file the title under. One lens for the whole page rather than one
    # per section -- a reader who asks for S wants every S they hold -- and a single character
    # only, because a longer string asks for something the index cannot answer.
    requested_letter = (request.GET.get("letter") or "").strip()
    letter = requested_letter.upper() if len(requested_letter) == 1 else None
    sections = dossier_sections(dossier_cards, letter=letter)
    shown_total = sum(section["shown"] for section in sections)
    gm_dossier_cards = []
    # D89: the roster is the GM's list, and the GM is the table's staff -- `is_st`, not site
    # admin. `roles.runs_the_play_layer` is the predicate the play layer already uses, and it
    # exposes nothing new: `_get_accessible_dossier` already admits an ST to any record's hub,
    # so the roster only lists what the ST could already open by slug. The scope stays
    # site-wide by Ari's choice; a pack-scoped roster needs a record -> pack relation that does
    # not exist yet (section 85.6).
    can_see_roster = roles.runs_the_play_layer(request.user)
    if can_see_roster:
        other_dossiers = list(
            CharacterDossier.objects.filter(Q(user__isnull=True) | ~Q(user=request.user))
            .select_related("user", "invited_by")
            .prefetch_related("generated_characters")
            .order_by("-updated_at")
        )
        gm_dossier_cards = [
            {
                "dossier": dossier,
                "stats": compute_dossier_stats(dossier),
                "sheets": list(dossier.generated_characters.all()),
            }
            for dossier in other_dossiers
        ]
    discord_link = DiscordLink.objects.filter(user=request.user).first()
    return render(
        request,
        "spacemarches/dossier_list.html",
        {
            "dossier_cards": dossier_cards,
            "sections": sections,
            "dossier_letter": letter,
            "dossier_letters": index_letters(dossier_cards),
            "dossier_shown_total": shown_total,
            "gm_dossier_cards": gm_dossier_cards,
            "can_see_roster": can_see_roster,
            "discord_link": discord_link,
            "voice_choices": CharacterDossier.NARRATIVE_VOICE_CHOICES,
            "record_kind_choices": CharacterDossier.RECORD_KIND_CHOICES,
        },
    )


@login_required
@require_POST
def generate_discord_code(request):
    """Generate or refresh a one-time Discord link code for the logged-in user."""
    code = generate_discord_link_code(request.user)
    messages.success(request, f"Generated Discord link code: {code}. Run /link {code} in Discord.")
    return redirect("spacemarches:dossier_list")


def _build_question_node(
    question: dict,
    responses: dict,
    private_keys: set[str],
    include_sensitive: bool,
    *,
    sheet_ctx: dict[str, Any] | None = None,
    has_linked_census: bool = False,
) -> dict:
    qid = question["id"]
    raw_entry = responses.get(qid)
    has_entry = isinstance(raw_entry, dict) and bool(str(raw_entry.get("answer", "")).strip())
    norm = _normalize_existing_record(raw_entry) if has_entry else {}
    temporal_defaults = get_question_temporal_defaults(qid)

    raw_revs = raw_entry.get("revisions", []) if isinstance(raw_entry, dict) else []
    revisions = [
        _normalize_existing_record(rev)
        for rev in reversed(raw_revs)
        if isinstance(rev, dict) and str(rev.get("answer", "")).strip()
    ]

    direct_children = get_children(qid, include_sensitive=include_sensitive)
    child_nodes = []
    for child in direct_children:
        child_node = _build_question_node(
            child,
            responses,
            private_keys,
            include_sensitive,
            sheet_ctx=sheet_ctx,
            has_linked_census=has_linked_census,
        )
        child_nodes.append(child_node)

    return {
        "id": qid,
        "parent_id": question.get("parent_id"),
        "tier": question.get("tier"),
        "category": question.get("category"),
        "prompt": question.get("prompt"),
        "lore_text": question.get("lore_text"),
        "temporal_scope": temporal_defaults["temporal_scope"],
        "temporal_scope_label": temporal_defaults["temporal_scope_label"],
        "default_stardate_era": temporal_defaults["default_stardate_era"],
        "default_sol_number": temporal_defaults["default_sol_number"],
        "answer": norm.get("answer", ""),
        "is_answered": has_entry,
        "updated_at": norm.get("updated_at", ""),
        "entry_kind": norm.get("entry_kind", ""),
        "entry_kind_label": norm.get("entry_kind_label", ""),
        "stardate_era": norm.get("stardate_era", ""),
        "stardate_era_label": norm.get("stardate_era_label", ""),
        "sol_number": norm.get("sol_number", ""),
        "sol_date": norm.get("sol_date", ""),
        "version": norm.get("version", 0),
        "version_label": norm.get("version_label", ""),
        "session_tag": norm.get("version_label", ""),
        "source": norm.get("source", ""),
        "revisions": revisions,
        "revision_count": len(revisions),
        "is_gm_only": qid in private_keys,
        "synced_census_qid": DOSSIER_TO_CENSUS_MAP.get(qid) if has_linked_census else None,
        "sheet_hint": get_dossier_question_sheet_hint(qid, sheet_ctx),
        "children": child_nodes,
    }


def _log_st_only_access(request, dossier: CharacterDossier) -> None:
    """Log ST-only access when the viewer is a Storyteller."""
    if (dossier.protection or "none") != GeneratedCharacter.PROTECTION_ST_ONLY:
        return
    if not _is_st(request.user):
        return
    log_protection_access(
        target_kind="dossier",
        target_pk=dossier.pk,
        owner=dossier.user,
        viewer=request.user,
        protection_type=GeneratedCharacter.PROTECTION_ST_ONLY,
        note="Section view",
    )


def _dossier_hub_link(request, dossier_id: int | None) -> str:
    """The hub URL for a related dossier, but only if this viewer could open it.

    The hub is an authenticated controller page (owner or staff override), so
    public surfaces must not advertise a link that would 404.
    """
    if not dossier_id or not request.user.is_authenticated:
        return ""
    dossier = CharacterDossier.objects.filter(pk=dossier_id).first()
    if dossier is None:
        return ""
    if dossier.user_id == request.user.pk or _is_admin(request.user):
        return reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": dossier.pk})
    return ""


def _use_id_routes(dossier: CharacterDossier, request, by_id: bool) -> bool:
    """Serve pk routes for admin overrides and pk-addressed pages, slug routes otherwise."""
    return bool(by_id or dossier.user_id != request.user.pk)


def _dossier_urls(dossier: CharacterDossier, request, *, by_id: bool) -> dict[str, Any]:
    """Every route the hub and the dossier console link to, in this page's route form.

    Owners browsing their own dossier stay on the readable slug URLs; the pk routes
    are the stable form used for admin overrides, so each nested instrument page has
    both spellings and this helper keeps the two pages agreeing on which one applies.
    """
    use_id = _use_id_routes(dossier, request, by_id)
    slug, pk = dossier.slug, dossier.pk

    def per_page(name: str, **kwargs) -> str:
        """Reverse a dossier route that exists in both slug and pk spellings."""
        if use_id:
            return reverse(f"spacemarches:{name}_by_id", kwargs={"pk": pk, **kwargs})
        return reverse(f"spacemarches:{name}", kwargs={"slug": slug, **kwargs})

    def census_url(census) -> str:
        return per_page("dossier_census", census_pk=census.pk)

    def sheet_url(sheet) -> str:
        return per_page("dossier_sheet_embed", sheet_pk=sheet.pk)

    def lifepath_session_url(session) -> str:
        return reverse("spacemarches:lifepath_detail", kwargs={"session_id": session.pk})

    return {
        "route_form": "id" if use_id else "slug",
        "hub": per_page("dossier_hub"),
        "questionnaire": per_page("dossier_detail"),
        "answer": per_page("dossier_answer"),
        "export": per_page("dossier_export"),
        "toggle": per_page("dossier_toggle_sensitive"),
        "census": census_url,
        "sheet": sheet_url,
        "census_start": f"{reverse('spacemarches:census_list')}?dossier_id={pk}",
        "review": reverse("spacemarches:dossier_review_by_id", kwargs={"pk": pk}),
        "console": reverse("spacemarches:dossier_bucket_manage", kwargs={"pk": pk}),
        "roster": reverse("spacemarches:character_roster"),
        "meshnet": reverse("spacemarches:meshnet"),
        "lifepath": reverse("spacemarches:lifepath"),
        "lifepath_start": f"{reverse('spacemarches:lifepath')}?dossier={pk}",
        "lifepath_session": lifepath_session_url,
    }


def _dossier_console_context(request, dossier: CharacterDossier, *, by_id: bool) -> dict[str, Any]:
    """State shared by the dossier hub and the questionnaire console.

    Protection, per-sheet visibility (including Storyteller reads, which are logged
    here and only here), the security log, admin reassignment and the route set.
    """
    is_owner_view = dossier.user_id == request.user.pk
    primary_sheet = get_primary_linked_character_for_dossier(dossier)
    if primary_sheet is not None and not is_owner_view:
        primary_prot = protection_state(primary_sheet, request, viewer=request.user)
        if not (
            primary_prot["protection"] == GeneratedCharacter.PROTECTION_NONE
            or (primary_prot["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY and _is_st(request.user))
        ):
            primary_sheet = None
    sheet_ctx = build_sheet_prompt_context(primary_sheet)
    linked_censuses = list(dossier.censuses.order_by("-updated_at"))
    # Every walkthrough hung off this dossier, whoever ran it (the Discord flow
    # leaves ``user`` empty); the hub lists them as this character's scenario paths.
    linked_lifepath_sessions = list(dossier.lifepath_sessions.order_by("-updated_at"))

    can_admin_reassign = _is_admin(request.user)
    protection = protection_state(dossier, request, viewer=request.user)
    protected_sheets = [
        ch for ch in dossier.generated_characters.order_by("-updated_at")
        if ch.protection != GeneratedCharacter.PROTECTION_NONE
    ]
    linked_characters = list(dossier.generated_characters.order_by("-updated_at"))

    # Per-sheet protection states: owner always sees their own sheets; non-owners
    # (admin override) see protected sheets as locked cards. ST-only access is
    # logged when a Storyteller views a non-owner's sheet.
    sheet_states = []
    primary_state = None
    for ch in linked_characters:
        state = protection_state(ch, request, viewer=request.user)
        # One opinion about this sheet's visibility, held by the service that answers the
        # embed page: the hub links only what that service would open.
        visible = sheet_embed_allowed(ch, request, request.user)
        if (
            not is_owner_view
            and state["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY
            and _is_st(request.user)
        ):
            log_protection_access(
                target_kind="character", target_pk=ch.pk, owner=ch.user,
                viewer=request.user,
                protection_type=GeneratedCharacter.PROTECTION_ST_ONLY, note="Section view",
            )
        item = {
            "sheet": ch,
            "visible": visible,
            "protection": state,
            # A `Sheet` row is not the same thing as a character, and the card has to say
            # which it means: `sheet_of` queries on purpose, because the reverse accessor
            # can answer with a stale cache (D77).
            "has_sheet": sheet_of(ch) is not None,
            # The card is a format and the location chooses its kind (D102): a record's character
            # list is a *morph-and-gear* card. Only a viewer who may read the sheet reaches this
            # card -- a sealed sheet shows its seal instead.
            "card": card_payload(summary_for_export(ch), "morph-gear"),
        }
        if primary_sheet is not None and ch.pk == primary_sheet.pk:
            primary_state = item
        sheet_states.append(item)

    linked_sheet_pks = [ch.pk for ch in linked_characters]
    log_q = Q(target_kind=ProtectionAccessLog.TARGET_DOSSIER, target_pk=dossier.pk)
    if linked_sheet_pks:
        log_q |= Q(target_kind=ProtectionAccessLog.TARGET_CHARACTER, target_pk__in=linked_sheet_pks)
    access_log = (
        list(
            ProtectionAccessLog.objects.filter(log_q)
            .select_related("viewer")
            .order_by("-created_at")[:20]
        )
        if is_owner_view
        else []
    )

    available_characters = (
        list(
            GeneratedCharacter.objects.filter(user=request.user)
            .exclude(dossier=dossier)
            .order_by("-updated_at")
        )
        if dossier.user_id == request.user.pk
        else []
    )

    pending_sheet_changes = (
        compute_pending_sheet_changes(primary_sheet, dossier=dossier)
        if primary_sheet is not None
        else {"has_pending": False, "count": 0, "items": [], "suggested_name": ""}
    )

    # D85: the rows carry their direction already; the panel reads them as two groups so the
    # template never has to work out which end of a sentence it is looking at.
    relation_rows = relations_for(dossier, request, request.user)
    return {
        "urls": _dossier_urls(dossier, request, by_id=by_id),
        "is_owner_view": is_owner_view,
        "is_admin_override": dossier.user_id != request.user.pk,
        "primary_sheet": primary_sheet,
        # Both facts the sheets card needs about the character it leads with are already in
        # `sheet_states`: whether a `Sheet` row exists, and whether this viewer may read it
        # (the embed service's opinion, not the hub's).
        "primary_has_sheet": bool(primary_state) and primary_state["has_sheet"],
        "relations": relation_rows,
        "outgoing_relations": [row for row in relation_rows if row["outgoing"]],
        # D87: a tag is not an incoming row -- it carries no name and no kind, and the panel gives
        # it its own list so it can never be read as a link the reader may follow.
        "incoming_relations": [
            row for row in relation_rows if not row["outgoing"] and not row["anonymous"]
        ],
        "anonymous_relations": [row for row in relation_rows if row["anonymous"]],
        "relation_targets": relation_targets_for(dossier, request, request.user),
        "relation_kind_choices": RELATION_KIND_CHOICES,
        "relation_seal_choices": RELATION_SEAL_CHOICES,
        "hidden_relation_count": hidden_relation_count(dossier, request.user),
        "can_edit_relations": may_edit_relations(dossier, request.user),
        # The hub's copy says "character" for a character and "record" otherwise (D83).
        "record_noun": (
            "character"
            if dossier.record_kind == CharacterDossier.RECORD_CHARACTER
            else "record"
        ),
        "primary_visible": bool(primary_state) and primary_state["visible"],
        "sheet_context": sheet_ctx,
        "pending_sheet_changes": pending_sheet_changes,
        "linked_censuses": linked_censuses,
        "linked_lifepath_sessions": linked_lifepath_sessions,
        "can_start_census": is_owner_view and dossier.user_id is not None,
        "protection": protection,
        "protected_sheets": protected_sheets,
        "linked_characters": linked_characters,
        "sheet_states": sheet_states,
        "linked_completed_sheets": [
            ch for ch in linked_characters
            if ch.status == GeneratedCharacter.STATUS_COMPLETED and ch.public_view
        ],
        "access_log": access_log,
        "available_characters": available_characters,
        "can_admin_reassign": can_admin_reassign,
        "reassign_users": list(User.objects.order_by("username")) if can_admin_reassign else [],
        "dossier_reassign_url": (
            reverse("spacemarches:dossier_reassign_by_id", kwargs={"pk": dossier.pk})
            if can_admin_reassign
            else ""
        ),
    }


def _render_dossier_hub(request, dossier: CharacterDossier, *, by_id: bool = False):
    """The character's holding cell: identity, governance, and the exploration menu."""
    _log_st_only_access(request, dossier)
    console = _dossier_console_context(request, dossier, by_id=by_id)
    stats = compute_dossier_stats(dossier)
    hub = build_dossier_hub(
        request,
        dossier,
        console=console,
        urls=console["urls"],
        stats=stats,
    )
    viewer = request.user if request.user.is_authenticated else None
    return render(
        request,
        "spacemarches/dossier_hub.html",
        {
            **console,
            "dossier": dossier,
            "stats": stats,
            "hub": hub,
            "situation_appearances": _character_situations(request, dossier),
            "rail": _character_rail(request, console["primary_sheet"], dossier=dossier),
            "primary_sheet_embed_url": (
                console["urls"]["sheet"](console["primary_sheet"])
                if console["primary_sheet"] is not None
                and sheet_embed_allowed(console["primary_sheet"], request, viewer)
                else ""
            ),
            # D115.2: the line editor as an instrument of the hub. It is the owner's page -- the
            # lines page refuses anyone else -- so the hub offers it to the owner alone rather than
            # to everyone and a 403 later.
            "primary_sheet_lines_url": (
                reverse(
                    "spacemarches:dossier_sheet_lines",
                    kwargs={
                        "slug": dossier.slug,
                        "sheet_pk": console["primary_sheet"].pk,
                    },
                )
                if console["primary_sheet"] is not None
                and sheet_embed_allowed(console["primary_sheet"], request, viewer)
                and console["is_owner_view"]
                else ""
            ),
            "stats_embed": _stats_embed_payload(request, console["primary_sheet"]),
            "attribution_notice": get_attribution_notice(),
            "rendered_attribution": mark_safe(render_markdown_inline_safe(get_attribution_notice())),
        },
    )


def _character_rail(request, character, *, dossier: CharacterDossier | None = None) -> dict[str, Any] | None:
    """This character's history as a rail: its retained saves and the nodes written about them.

    Owner and table only, the same rule a stored state gets everywhere (`character_sheet_revision`):
    a state may predate a sub-sheet that has since been sealed, so history is narrower than the
    sheet. The hub is already gated to those viewers and this asks again rather than assuming --
    the door that decides is `sheet_visibility`, and a second opinion here would be a second
    authorization rule.

    It is the *primary* sheet's rail, because a rail belongs to one character's record. A dossier
    that holds two sheets has two histories, and each is reachable from its own sheet.
    """
    if character is None:
        return None
    viewer = request.user if request.user.is_authenticated else None
    try:
        clearance = sheet_visibility(character, request, viewer)
    except SheetNotVisible:
        return None
    if not (clearance["is_owner"] or roles.runs_the_play_layer(viewer)):
        return None

    history = sheet_history(
        character,
        nodes=character_rail_nodes(character, request, viewer, render=render_markdown_safe),
        state_url=lambda revision: reverse(
            "spacemarches:character_sheet_revision",
            kwargs={"pk": character.pk, "revision": revision},
        ),
        # A node's own page, so a rail line can be opened -- and so the fork it points at can be
        # walked to from the line, which is the only thing a graph has to do.
        node_url=(
            (lambda anchor_pk: reverse(
                "spacemarches:dossier_anchor", kwargs={"slug": dossier.slug, "pk": anchor_pk}
            ))
            if dossier is not None
            else None
        ),
        # D91: the rail names the designs it describes from the same table the sheet reads, so a
        # corpus row is called the same thing on both surfaces of one character.
        names=table_design_names(),
    )
    return {"lines": history, "counts": rail_counts(history), "character": character}


def _character_situations(request, dossier: CharacterDossier) -> list[dict[str, Any]]:
    """Where this character has been, for the people who run the play layer.

    Filtered by what this viewer may read, not by their role: a player sees the scenes they were
    in and not the ones they were not, and the page this links to enforces the same rule, so the
    panel cannot offer a door that answers 404. The link runs one way today -- the cast list of a
    situation already reaches each character's hub.
    """
    sheet_pks = list(dossier.generated_characters.values_list("pk", flat=True))
    if not sheet_pks:
        return []

    readable = situation_service.readable_situations(request.user)
    appearances: list[dict[str, Any]] = []
    seen: set[int] = set()
    for participant in (
        SituationParticipant.objects.filter(character_id__in=sheet_pks, situation__in=readable)
        .select_related("situation")
        .order_by("-situation__updated_at")
    ):
        situation = participant.situation
        if situation.pk in seen:
            continue  # one character is one row per situation; the newest is what is shown
        seen.add(situation.pk)
        appearances.append({"situation": situation, "role": participant.role, "rolls": 0})

    # The counts in one query rather than one per scene: this panel is on every character hub, so
    # a ``.count()`` inside the loop above is a query per appearance. ``order_by()`` clears the
    # model's ordering, which would otherwise drag every ordered column into the grouping.
    counts = dict(
        TestRecord.objects.filter(situation_id__in=seen)
        .order_by()
        .values_list("situation_id")
        .annotate(rolls=Count("id"))
    )
    for row in appearances:
        row["rolls"] = counts.get(row["situation"].pk, 0)
    return appearances


def _render_dossier_detail(request, dossier: CharacterDossier, *, by_id: bool = False):
    _log_st_only_access(request, dossier)
    responses = dossier.responses if isinstance(dossier.responses, dict) else {}
    private_keys = set(dossier.private_keys or [])
    include_sensitive = bool(dossier.show_sensitive_appendix)

    console = _dossier_console_context(request, dossier, by_id=by_id)
    urls = console["urls"]
    primary_sheet = console["primary_sheet"]
    sheet_ctx = console["sheet_context"]
    core_nodes = [
        _build_question_node(
            q,
            responses,
            private_keys,
            include_sensitive,
            sheet_ctx=sheet_ctx,
            has_linked_census=bool(console["linked_censuses"]),
        )
        for q in get_core_questions()
    ]
    all_questions = get_all_questions(include_sensitive=include_sensitive)
    categories = get_categories(include_sensitive=include_sensitive)
    stats = compute_dossier_stats(dossier)
    progression = get_dossier_progression_summary(dossier)

    default_entry_kind = (
        ENTRY_KIND_POST_ACTION_REPORT
        if stats["answered_count"] > 0
        else ENTRY_KIND_CHARACTER_CREATION
    )
    default_stardate_era = (
        STARDATE_ERA_POST_FALL
        if stats["answered_count"] > 0
        else STARDATE_ERA_AUTO
    )

    return render(
        request,
        "spacemarches/dossier_detail.html",
        {
            **console,
            "dossier": dossier,
            **_sheet_tool_catalog_context(),
            "core_nodes": core_nodes,
            "core_question_count": len(core_nodes),
            "all_question_count": len(all_questions),
            "categories": categories,
            "stats": stats,
            "progression": progression,
            "entry_kind_choices": ENTRY_KIND_CHOICES,
            "stardate_era_choices": STARDATE_ERA_CHOICES,
            "default_entry_kind": default_entry_kind,
            "default_stardate_era": default_stardate_era,
            "default_sol_number": progression["latest_sol_number"],
            "attribution_notice": get_attribution_notice(),
            "rendered_attribution": mark_safe(render_markdown_inline_safe(get_attribution_notice())),
            "dossier_answer_url": urls["answer"],
            "dossier_export_url": urls["export"],
            "dossier_toggle_url": urls["toggle"],
        },
    )


@login_required
def dossier_hub(request, slug: str):
    """The holding cell: one character, its governance, and the explorations of it."""
    dossier = _get_accessible_dossier(request.user, slug=slug)
    return _render_dossier_hub(request, dossier, by_id=False)


@login_required
def dossier_anchor(request, slug: str, pk: int):
    """One node on a dossier's narrative rail, on its own page, with the paths it links to.

    The rail is a set of lines; a line that cannot be opened is a line a reader can only look at.
    This is the page a line opens onto: what was written, when the fiction says it happened, the
    state a note is about, the node this one branched from and the nodes that branch off it.

    Reached through the hub's door, so clearance is asked where it is always asked
    (`_get_accessible_dossier`), and then the node's own two questions are asked: whether its
    existence is this viewer's to know (`timeline_event_readable` -- an unpublished node that is
    not theirs is *absent*, so the URL 404s rather than confessing that a draft exists), and
    whether its words are readable (`clearance_state` through `serialize_timeline_event`, which
    stubs a sealed node and keeps its date and its marker). 404 rather than 403 throughout, for the
    reason the rest of these doors give: a 403 tells a stranger that the record is there.
    """
    dossier = _get_accessible_dossier(request.user, slug=slug)
    viewer = request.user
    event = get_object_or_404(
        DossierTimelineEvent.objects.select_related("character", "dossier", "parent"),
        pk=pk,
        dossier=dossier,
    )
    if not timeline_event_readable(event, request, viewer):
        raise Http404("That entry is its author's alone.")

    family = anchor_family(event, request, viewer, render=render_markdown_safe)

    # A note is what one save *meant*, so the page has to be able to open the save -- but only for
    # a viewer who may read that character's history at all, which is the rule every state link
    # keeps (`character_sheet_revision`): owner and table, never the wider audience the current
    # sheet may have.
    state = None
    if event.is_note_on_a_state:
        try:
            clearance = sheet_visibility(event.character, request, viewer)
        except SheetNotVisible:
            clearance = None
        if clearance is not None and (
            clearance["is_owner"] or roles.runs_the_play_layer(viewer)
        ):
            state = {
                "character": event.character,
                "revision": event.revision,
                "url": reverse(
                    "spacemarches:character_sheet_revision",
                    kwargs={"pk": event.character_id, "revision": event.revision},
                ),
            }

    return render(
        request,
        "spacemarches/anchor_detail.html",
        {
            "dossier": dossier,
            **family,
            "event": event,
            "state": state,
            "hub_url": reverse("spacemarches:dossier_hub", kwargs={"slug": dossier.slug}),
        },
    )


@login_required
def dossier_hub_by_id(request, pk: int):
    """Primary-key hub, supporting admin access to unclaimed or player-owned dossiers."""
    dossier = _get_accessible_dossier(request.user, pk=pk)
    return _render_dossier_hub(request, dossier, by_id=True)


@login_required
def dossier_detail(request, slug: str):
    """The profile questionnaire: the character's intake interview, one prompt at a time."""
    dossier = _get_accessible_dossier(request.user, slug=slug)
    return _render_dossier_detail(request, dossier, by_id=False)


@login_required
def dossier_detail_by_id(request, pk: int):
    """Primary-key questionnaire view supporting admin access to unclaimed or player-owned dossiers."""
    dossier = _get_accessible_dossier(request.user, pk=pk)
    return _render_dossier_detail(request, dossier, by_id=True)


def _nested_census_or_404(dossier: CharacterDossier, census_pk: int) -> EclipsePhaseCensus:
    """A census reached through its character's hub must actually belong to it."""
    return get_object_or_404(EclipsePhaseCensus, pk=census_pk, dossier=dossier)


@login_required
def dossier_census(request, slug: str, census_pk: int):
    """A census page nested under its character's hub (slug form)."""
    dossier = _get_accessible_dossier(request.user, slug=slug)
    _nested_census_or_404(dossier, census_pk)
    return census_detail(request, census_pk)


@login_required
def dossier_census_by_id(request, pk: int, census_pk: int):
    """A census page nested under its character's hub (primary-key form)."""
    dossier = _get_accessible_dossier(request.user, pk=pk)
    _nested_census_or_404(dossier, census_pk)
    return census_detail(request, census_pk)


SHEET_EMBED_ENTRY = "spacemarches/meshnet-embed/meshnet-embed.js"

# D116: `STATS_EMBED_ENTRY` lived here, and the hub was its only reader. The stats bundle is still
# vendored and still described by the contract fixture's `mounts.stats` entry; nothing mounts it.


def _sheet_embed_assets_available() -> bool:
    """Whether the built sheet component was vendored with this deployment.

    The page ships the server-rendered sheet either way: a deployment that has not
    built or copied the bundle is still a working deployment, it just has no
    client-side editing.
    """
    return finders.find(SHEET_EMBED_ENTRY) is not None


def _document_can_mount_the_sheet_component(document) -> bool:
    """Whether the sheet component can start on the document we would hand it.

    D107 made this a guard rather than a fixture: a sheet page shipped 2.9MB of JavaScript that
    could not start, behind a fallback that made it look like it had not hydrated yet.

    Measured 2026-12-17 (docs/mesh-app.md section 118) for the original fault: the vendored
    bundle's own schema requires ``pointBuy.config`` -- ``config: Config.ref`` in its model, read
    out of the bundle -- and ours was served **empty**, in the dev records and in the bundled
    fixture alike. With nothing to build that node from, the model throws before it renders
    anything:

        [meshnet-embed] could not mount TypeError: Cannot read properties of undefined (reading 'nodes')

    **D108 gave the server that block to state** -- the point-buy economics are a ruleset constant,
    not per-character data, so a record that carries no config is given one on the way out. The
    question this guard asks is therefore no longer about one key: it is the declaration's
    question. The contract names everything the component reads, and the document we serve is one
    the server has already put right, so what is left for the guard to say is a document that is
    malformed rather than merely old.
    """
    return not hydratable_violations(document)


def _trait_ladders(character) -> dict[str, str]:
    """The traits a sheet holds, with the cost ladder the entry states, keyed by the row's label.

    The row's own reference is the join -- never the name: a name is not an identity (section
    127.1), and the traits this table cannot resolve simply state nothing.
    """
    ladders: dict[str, str] = {}
    for line in sheet_lines(character):
        if line["kind"] != SheetEntry.KIND_TRAIT or not line["reference"]:
            continue
        costs = trait_costs(resolve_entry(line["reference"]))
        phrase = cost_phrase(costs)
        if phrase:
            ladders[line["label"]] = phrase
    return ladders


def _stats_embed_payload(request, character) -> dict | None:
    """The character's numbers for the hub, as much of them as this viewer may have.

    The hub is the authoritative record, so the numbers belong on it rather than a click away.
    What a viewer gets is decided by the same service that feeds the sheet endpoint: the raw
    document goes to the sheet's **owner alone**, and everyone else receives the cleared summary.
    The hub renders that summary -- the same `merged` dict the sheet page's own summary is built
    from -- so a number cannot differ between the page that edits it and the record that shows it.

    **D116: this used to hand the owner the vendored stats component instead.** Ari, 2026-12-22:
    *"'The Record Itself' (as displayed on the dossier page) shows all the skills as ???,
    motiviations as '+' and Ego traits as ???"*. The component names a design by resolving its uid
    against a catalogue baked into the bundle, and our ids are not in it, so it rendered its own
    translated "unknown": the document's uids against the summary's names, on one page. The
    component stays on the sheet page, where its controls and save wiring are the editor; the hub
    renders the record.

    Read-only by construction: this section has no endpoint, no token and no save path.
    """
    if character is None:
        return None
    viewer = request.user if request.user.is_authenticated else None
    try:
        payload = sheet_embed_payload(character, request, viewer)
    except SheetNotVisible:
        return None

    sheet = payload.get("sheet") or {}
    fields = dict(payload.get("merged") or {})
    # D116.1: a skill's number is on the **line**, not in the summary. The summary keeps names,
    # because a name is what a document states; the number a sheet spent is the row's own
    # (`points`), and Ari, 2026-12-22: *"make sure that traits & skills show their skill
    # numbers"*. The join is by name and it is a read: nothing stored changes, so the sheet page's
    # summary and the hub's readout stay one fact.
    numbers = {
        line["label"]: line["points"]
        for line in sheet_lines(character)
        if line["points"] is not None
    }
    # Ari, 2026-12-22: *"Cost vs level/tier are two different conditions."* So a trait does not get
    # a bare number beside a skill's value -- it gets the ladder the entry states, named. The join
    # is by the row's **reference**, never by name: a name is not an identity (section 127.1).
    ladders = _trait_ladders(character)
    for key, value in list(fields.items()):
        if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
            numbered = [f"{name} {numbers[name]}" if name in numbers else name for name in value]
            if key == "traits" and ladders:
                numbered = [
                    f"{name} ({ladders[name]})" if name in ladders else name for name in numbered
                ]
            if numbered != value:
                fields[key] = numbered
    return {
        # The cleared summary, as rows the server already rendered for the sheet page. A sealed
        # block never appears here, because it was never in this dict.
        "fields": fields,
        "source_label": sheet.get("source_label", ""),
    }


def _merged_rows(merged) -> list[dict]:
    """The cleared summary as rows the template can draw, and as a list so it can say it is empty.

    What a value *looks like* on a page is not decided here: ``templatetags.sm_display
    .cleared_value`` owns that, because half a dozen templates ask the same question and two
    answers to "is this a mapping or a string" is how two surfaces start to disagree. This keeps
    only what the loop needs -- a list, so ``{% empty %}`` can tell a sheet with no summarized
    fields from a sheet that did not render, and the one key drawn separately below the loop
    rather than as a row.
    """
    return [
        {"key": key, "display": cleared_value(value)}
        for key, value in (merged or {}).items()
        if key != "secret_overlays_applied"
    ]


def _render_sheet_embed(request, character: GeneratedCharacter):
    """Render one sheet as an embedded component, cleared for this viewer.

    The same service that feeds the JSON endpoint feeds this page, so there is a
    single authorization choke point: what the template renders is exactly what
    the viewer is entitled to read.
    """
    viewer = request.user if request.user.is_authenticated else None
    try:
        payload = sheet_embed_payload(character, request, viewer)
    except SheetNotVisible as err:
        raise Http404(str(err))

    if request.method == "POST":
        # A sealed sub-sheet on this sheet unlocks through the dossier's cipher path,
        # the same verification used by every other publication surface.
        if character.dossier_id:
            handled = handle_bucket_unlock_post(request, character.dossier, redirect_to=request.path)
            if handled is not None:
                return handled
        return redirect(request.path)

    # The server's own read of the very document the component is about to be handed, so a
    # reader whose script never runs gets the sheet itself instead of a list of fields. Same
    # document, so this fallback cannot drift from what the bundle draws -- and where the
    # bundle's own editor is the one showing it, the fragment is replaced rather than doubled.
    document = payload.get("document") or {}
    # D90: the table's names go in with the document, so a line this site holds a row for is named
    # on the sheet rather than shown as a placeholder (docs/play-layer.md Q19). One query here, and
    # the renderer itself stays a pure function of what it is handed.
    sheet_read_html = (
        mark_safe(render_sheet(document, character=character, names=table_design_names()))
        if document
        else ""
    )

    clearance = payload["clearance"]
    if clearance["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY and not clearance["is_owner"]:
        log_protection_access(
            target_kind=ProtectionAccessLog.TARGET_CHARACTER,
            target_pk=character.pk,
            owner=character.user,
            viewer=viewer,
            protection_type=GeneratedCharacter.PROTECTION_ST_ONLY,
            note="Embedded sheet view",
        )

    # The lookup is a query on this page rather than an endpoint of its own: one field matching a
    # design's name, its pack and its description, and the page renders the matches itself.
    design_query = (request.GET.get("q") or "").strip()
    # The lookup is about the compendium and never was about the sheet, so it answers before anything
    # has been written to one -- which is when a person most needs it.
    design_matches = find_designs(design_query) if clearance["is_owner"] and design_query else []
    for match in design_matches:
        match["add_url"] = reverse(
            "spacemarches:dossier_sheet_line_add",
            kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
        )
        # D99: a template's "Add" is an "Apply" -- the six numbers it assigns are the whole point of
        # it, and one line cannot carry six. It posts to its own route, which writes all six.
        if match.get("applies_template"):
            match["apply_url"] = reverse(
                "spacemarches:dossier_sheet_apply_template",
                kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
            )

    # The sheet's own lines, read once for the editor below. D94 also read them for an erratum door
    # here; D115 moved errata to the compendium, where the fact belongs, so the editor is the only
    # surface that asks.
    sheet_rows = sheet_lines(character) if clearance["is_owner"] else []

    return render(
        request,
        "spacemarches/dossier_sheet_embed.html",
        {
            "character": character,
            "dossier": character.dossier,
            "payload": payload,
            # What the vendored component hydrates from, in the shape *it* declares:
            # `{document, editable}`. The page's own `payload` is the whole authorized
            # payload, whose `editable` sits under `clearance` -- handing that to the
            # component unchanged made every reader read-only, owner included, because
            # `payload.editable` was never there to find.
            "component_payload": {
                "document": payload.get("document") or {},
                "editable": bool(clearance.get("editable")),
            },
            "sheet": payload["sheet"],
            "summary": payload["sheet"]["summary"],
            "merged": payload["merged"],
            "merged_rows": _merged_rows(payload["merged"]),
            "overlays": payload["overlays"],
            "locked_overlays": payload["locked_overlays"],
            "clearance": clearance,
            "is_owner": clearance["is_owner"],
            "sheet_api_url": reverse("spacemarches:api_character_sheet", kwargs={"pk": character.pk}),
            "review_url": reverse("spacemarches:character_review_by_id", kwargs={"pk": character.pk}),
            # Where the standalone app lives, so a design link can leave this page.
            "sheet_embed_app_url": getattr(settings, "MESHNET_APP_URL", "") or "",
            # The bundle ships only when the document can mount it (D107). A reader who is not the
            # owner has no document at all, and no editor either -- so this also stops serving them
            # 2.9MB of JavaScript they cannot start.
            "sheet_embed_assets": _sheet_embed_assets_available()
            and _document_can_mount_the_sheet_component(payload.get("document")),
            "sheet_read_html": sheet_read_html,
            "dossier_hub_url": _dossier_hub_link(request, character.dossier_id),
            # The editor, and the lookup that fills it. Both are the owner's: the page already knows
            # who owns the sheet, and the writers refuse anyone else anyway.
            "editor_lines": [
                {
                    **line,
                    "points_url": reverse(
                        "spacemarches:dossier_sheet_line_points",
                        kwargs={
                            "slug": character.dossier.slug,
                            "sheet_pk": character.pk,
                            "line_id": line["id"],
                        },
                    ),
                    "remove_url": reverse(
                        "spacemarches:dossier_sheet_line_remove",
                        kwargs={
                            "slug": character.dossier.slug,
                            "sheet_pk": character.pk,
                            "line_id": line["id"],
                        },
                    ),
                    # D115.1: the opt-in upgrade. A line that is behind carries the entry's active
                    # name beside its own, and this is where a person takes it.
                    "upgrade_url": reverse(
                        "spacemarches:dossier_sheet_line_upgrade",
                        kwargs={
                            "slug": character.dossier.slug,
                            "sheet_pk": character.pk,
                            "line_id": line["id"],
                        },
                    ),
                }
                for line in (sheet_rows if clearance["is_owner"] else [])
            ],
            "design_query": design_query,
            "design_matches": design_matches,
            # D110: the select is the table's, in the sheet's own order, so it cannot drift from the
            # vocabulary the writers read (docs/mesh-app.md section 121). `sheet_kind_choices()`
            # returns the list itself -- the brackets that used to hold the comprehension are gone.
            "sheet_kinds": sheet_kind_choices(),
            # Every URL the editor posts to names the character, and so does the page's own URL.
            # A sheet is derivable from its character -- `Sheet.character` is a one-to-one and
            # `sheet_of` is the one resolver -- so there is no second addressing to keep in step.
            # It is also the only spelling that works before a sheet exists, which is the whole
            # point of the editor being here on a record with nothing in it yet.
            "sheet_page_url": _sheet_page_url(character),
            "sheet_line_add_url": reverse(
                "spacemarches:dossier_sheet_line_add",
                kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
            ),
        },
    )


def _sheet_for_edit(slug, sheet_pk):
    """The sheet a hand-written change is aimed at, and the character wearing it.

    Found by the dossier's slug and the **character's** id -- the pair every page and form in this
    family carries, whatever the parameter is called -- so a line cannot be written to a character
    the person was not looking at. The owner rule is the writers' (404 for a sheet they may not see,
    403 for one they may read and not change); this only finds the character and its sheet, and the
    sheet may be None, because a first hand-written line starts one.
    """
    dossier = get_object_or_404(CharacterDossier, slug=slug)
    character = get_object_or_404(GeneratedCharacter, pk=sheet_pk, dossier=dossier)
    return sheet_of(character), character


def _sheet_page_url(character) -> str:
    """The page a character's sheet is read and edited on.

    Takes the **character**, not the sheet, because that is what the page's own route resolves and
    what every form in this family posts to. It used to take a sheet and pass `sheet.pk`, which the
    page then read as a character's id: correct only while the two rows happened to share a number,
    and a 404 after every successful write once they did not (D77).
    """
    if character is None or character.dossier_id is None:
        return ""
    return reverse(
        "spacemarches:dossier_sheet_embed",
        kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
    )


def _hand_change(request, slug, sheet_pk, change):
    """Run one hand-written change and answer with the sheet's own page.

    The refusals are the writers' own: a sheet the viewer may not see is a 404, one they may read and
    not change is a 403, and a line that is not on this sheet is a 404 too. A value the writer will
    not accept is a message and the page again.
    """
    _sheet, character = _sheet_for_edit(slug, sheet_pk)
    try:
        change(character)
    except SheetNotVisible as err:
        raise Http404(str(err))
    except SheetNotEditable as err:
        return HttpResponseForbidden(str(err))
    except SheetEntry.DoesNotExist:
        raise Http404("That line is not on this sheet.")
    except ValueError as err:
        messages.error(request, str(err))
    return redirect(_sheet_page_url(character))


@require_http_methods(["POST"])
def dossier_sheet_line_add(request, slug, sheet_pk):
    """Add one line to a sheet by hand, from the sheet's own page. Owner only.

    The body is a kind, a name and a number -- or a design id, when the person picked one from the
    lookup on the same page. What it writes is one row (`add_hand_line`), so the lines nobody touched
    keep their own source and their own link.
    """
    name = (request.POST.get("name") or "").strip()
    reference = (request.POST.get("reference") or "").strip()
    points = (request.POST.get("points") or "").strip()

    def change(character):
        add_hand_line(
            character,
            request,
            request.user,
            kind=request.POST.get("kind") or "",
            reference=reference,
            payload={"name": name} if name else {},
            points=int(points) if points else None,
        )

    return _hand_change(request, slug, sheet_pk, change)


@require_http_methods(["POST"])
def dossier_sheet_apply_template(request, slug, sheet_pk):
    """Apply an aptitude template to a sheet: the six aptitudes, and the trope. Owner only.

    D99. The lookup offers a template with "Apply" rather than "Add" because a template is not a line:
    it states the six the document's own aptitudes are made of, and records which approach they came
    from. What it writes is measured from the document, not trusted from the form -- the body carries
    the design the person picked and nothing else.
    """
    reference = (request.POST.get("reference") or "").strip()

    def change(character):
        apply_aptitude_template(character, request, request.user, reference=reference)

    return _hand_change(request, slug, sheet_pk, change)


@require_http_methods(["POST"])
def dossier_sheet_line_points(request, slug, sheet_pk, line_id):
    """Change one line's points. Owner only.

    One line, and only that line: the writer holds part of a sheet, so the other lines' sources and
    links are untouched.
    """
    points = (request.POST.get("points") or "").strip()

    def change(character):
        change_hand_line(
            character,
            request,
            request.user,
            line_id,
            fields={"points": int(points) if points else None},
        )

    return _hand_change(request, slug, sheet_pk, change)


@require_http_methods(["POST"])
def dossier_sheet_line_upgrade(request, slug, sheet_pk, line_id):
    """Take the entry's active version into a line that is behind. Owner only, and opt-in.

    Ari, 2026-12-22: *"An optional upgrade makes sense."* The upgrade is the line's own act rather
    than the entry's: an erratum never rewrites a sheet, and the person holding the sheet decides
    when to take it. A line that names no entry has nothing to take, and says so.
    """

    def change(character):
        upgrade_line(character, request, request.user, line_id)

    return _hand_change(request, slug, sheet_pk, change)


@require_http_methods(["POST"])
def dossier_sheet_line_remove(request, slug, sheet_pk, line_id):
    """Take one line off a sheet. Owner only."""
    def change(character):
        remove_hand_line(character, request, request.user, line_id)

    return _hand_change(request, slug, sheet_pk, change)


@login_required
@require_http_methods(["POST"])
def character_sheet_continue(request, pk: int, revision: int):
    """Continue from a past state: a new revision holding that state, on top of the latest.

    Branch, not rewrite (§63.10): the state that was recorded stays exactly as it was, and the person
    lands on the sheet's own page -- where the editor is -- with the state they chose now the live one.
    The write is the same save the embedded component posts to, extended by one argument so the new
    revision records which state it came from. A per-line writer would be a second write path for a
    whole-document change, and a fork replaces every line.

    The refusals are the writer's own, as everywhere in this family: 404 for a viewer with no part in
    the record, 403 for one who may read it and not change it.
    """
    character = get_object_or_404(
        GeneratedCharacter.objects.select_related("dossier", "user"),
        pk=pk,
    )
    recorded = get_object_or_404(SheetRevision, character=character, revision=revision)
    document = recorded.document if isinstance(recorded.document, dict) else {}
    if not document:
        raise Http404("That revision has no document to continue from.")
    try:
        save_sheet_document(character, request, request.user, document, from_revision=revision)
    except SheetNotVisible as err:
        raise Http404(str(err))
    except SheetNotEditable as err:
        return HttpResponseForbidden(str(err))
    messages.success(
        request, f"Continued from revision {revision}: its state is the sheet's now."
    )
    sheet = sheet_of(character)
    if sheet is None:
        raise Http404("That character has no sheet to continue into.")
    return redirect(
        reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": character.dossier.slug, "sheet_pk": sheet.pk},
        )
    )


@login_required
@require_http_methods(["GET"])
def character_sheet_revision(request, pk: int, revision: int):
    """One sheet as it was at one revision: the authoritative read, of a past state.

    A revision is a document, so it renders through the same renderer the live sheet does
    (`services/sheet_render_service.py`) and looks like a sheet rather than a row in a
    history table. No bundle, no component, no bundle's cooperation: this is what a link to
    a state has to be able to do.

    Read-only, and deliberately **narrower than the embed**: owner and table only. A revision
    taken before a hidden sub-sheet was sealed still contains that sub-sheet, so serving
    history to everyone who may read the *current* sheet would hand out the state the owner
    chose to hide. History is not a publication surface; the current sheet is.

    A reader with no part in the record gets 404 rather than 403, for the reason the rest of
    these doors give: a 403 tells a stranger that the record is there. A reader who is not
    signed in at all gets the sign-in redirect the rest of this family gives -- the answer is
    the same for every pk, so it discloses nothing, and the decorator is what keeps this page
    shut if the check below is ever loosened.
    """
    character = get_object_or_404(
        GeneratedCharacter.objects.select_related("dossier", "user"),
        pk=pk,
    )
    viewer = request.user if request.user.is_authenticated else None
    try:
        clearance = sheet_visibility(character, request, viewer)
    except SheetNotVisible as err:
        raise Http404(str(err))
    if not (clearance["is_owner"] or roles.runs_the_play_layer(viewer)):
        raise Http404("A sheet's revision history is not public.")

    recorded = get_object_or_404(
        SheetRevision.objects.select_related("saved_by"),
        character=character,
        revision=revision,
    )
    numbers = sorted(character.sheet_revisions.values_list("revision", flat=True))
    earlier = [number for number in numbers if number < revision]
    later = [number for number in numbers if number > revision]
    # The marker the document carries about itself, shown next to the number the row is filed
    # under. They are written by different code and a reader comparing a past state to a record
    # deserves to see them agree rather than be told that they do.
    document = recorded.document if isinstance(recorded.document, dict) else {}
    marker = document.get("revision")

    return render(
        request,
        "spacemarches/sheet_revision.html",
        {
            "character": character,
            "sheet_revision": recorded,
            "sheet_read_html": mark_safe(
                render_sheet(
                    document,
                    character=character,
                    revision=recorded,
                    names=table_design_names(),
                )
            ),
            "document_marker": marker,
            "marker_mismatch": marker is not None and marker != revision,
            "revision_count": len(numbers),
            "previous_revision": earlier[-1] if earlier else None,
            "next_revision": later[0] if later else None,
            "revision_url": reverse(
                "spacemarches:character_sheet_revision",
                kwargs={"pk": character.pk, "revision": revision},
            ),
            # Continuing from this state is the owner's, and the template shows the button only then.
            # The action itself is refused by the writer, not by a second copy of the rule here.
            "can_fork": clearance["is_owner"],
            "continue_url": reverse(
                "spacemarches:character_sheet_continue",
                kwargs={"pk": character.pk, "revision": revision},
            ),
            "review_url": reverse("spacemarches:character_review_by_id", kwargs={"pk": character.pk}),
            "dossier_hub_url": _dossier_hub_link(request, character.dossier_id),
        },
    )


@require_http_methods(["GET"])
@login_required
def dossier_sheet_lines(request, slug: str, sheet_pk: int):
    """The sheet's lines as a page of their own -- the line editor as a hub instrument (D115.2).

    The sheet page keeps the builder (the component); the editor -- the lookup, the add form, and
    the list of lines with their numbers, where each came from and any erratum it is behind -- moves
    here, so the record's hub can offer it as an instrument of its own. The write endpoints do not
    move: this page posts to the same ones the sheet page has always posted to.

    Owner only. A sheet the viewer may not see is a 404 and one they may read but not change is a
    403 -- the same two answers the sheet page gives, because it is the same sheet.
    """
    _sheet, character = _sheet_for_edit(slug, sheet_pk)
    try:
        visibility = sheet_visibility(character, request, request.user)
    except SheetNotVisible as err:
        raise Http404(str(err))
    if not visibility["is_owner"]:
        return HttpResponseForbidden("Only the sheet's owner can edit its lines.")
    # The editor's own guard. `sheet_visibility` answers who may read; this answers who may write,
    # and the page has already refused anyone else.
    clearance = {"is_owner": True, "editable": True}

    # The lookup is a query on this page rather than an endpoint of its own: one field matching a
    # design's name, its pack and its description, and the page renders the matches itself.
    design_query = (request.GET.get("q") or "").strip()
    design_matches = find_designs(design_query) if design_query else []
    for match in design_matches:
        match["add_url"] = reverse(
            "spacemarches:dossier_sheet_line_add",
            kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
        )
        # D99: a template's "Apply" is an "Apply" -- the six numbers it assigns are the whole point
        # of it, and one line cannot carry six. It posts to its own route, which writes all six.
        if match.get("applies_template"):
            match["apply_url"] = reverse(
                "spacemarches:dossier_sheet_apply_template",
                kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
            )

    def line_url(name, line_id):
        return reverse(
            name,
            kwargs={
                "slug": character.dossier.slug,
                "sheet_pk": character.pk,
                "line_id": line_id,
            },
        )

    return render(
        request,
        "spacemarches/dossier_sheet_lines.html",
        {
            "character": character,
            "dossier": character.dossier,
            "clearance": clearance,
            "sheet_page_url": reverse(
                "spacemarches:dossier_sheet_embed",
                kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
            ),
            "design_query": design_query,
            "design_matches": design_matches,
            "sheet_kinds": sheet_kind_choices(),
            "sheet_line_add_url": reverse(
                "spacemarches:dossier_sheet_line_add",
                kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
            ),
            "editor_lines": [
                {
                    **line,
                    "points_url": line_url("spacemarches:dossier_sheet_line_points", line["id"]),
                    "remove_url": line_url("spacemarches:dossier_sheet_line_remove", line["id"]),
                    "upgrade_url": line_url("spacemarches:dossier_sheet_line_upgrade", line["id"]),
                }
                for line in sheet_lines(character)
            ],
        },
    )


@require_http_methods(["GET", "POST"])
def dossier_sheet_embed(request, slug: str, sheet_pk: int):
    """Embedded sheet for a sheet that belongs to this dossier (slug form).

    Deliberately not ``@login_required``: the authorization is the service, not the
    decorator, so a shared public sheet can be embedded on a public page while a
    private one 404s whether or not the visitor is signed in.
    """
    character = get_object_or_404(
        GeneratedCharacter.objects.select_related("dossier", "user"),
        pk=sheet_pk,
        dossier__slug=slug,
    )
    return _render_sheet_embed(request, character)


@require_http_methods(["GET", "POST"])
def dossier_sheet_embed_by_id(request, pk: int, sheet_pk: int):
    """Embedded sheet for a sheet that belongs to this dossier (primary-key form)."""
    character = get_object_or_404(
        GeneratedCharacter.objects.select_related("dossier", "user"),
        pk=sheet_pk,
        dossier_id=pk,
    )
    return _render_sheet_embed(request, character)


def _handle_dossier_review(request, dossier: CharacterDossier, *, review_url: str):
    """Shared public read-only review handler for slug and PK dossier review routes."""
    viewer = request.user if request.user.is_authenticated else None
    # The review publishes a dossier's *public* sheets, so the list asks the publication
    # question (completed, public_view, claimed) rather than the open-the-door question. A
    # sealed sheet stays on the list on purpose: it arrives as a stub with its cipher form, and
    # dropping it here would hide the very lock the reader is meant to be able to open. What a
    # viewer may *read* is decided per sheet below, by ``protection_state``.
    review_sheets = [
        ch for ch in dossier.generated_characters.order_by("-updated_at")
        if ch.status == GeneratedCharacter.STATUS_COMPLETED
        and ch.public_view
        and ch.user_id is not None
    ]

    # POST: secret unlock attempt
    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "unlock_dossier":
            answer = (request.POST.get("answer") or "").strip()
            if verify_secret(dossier, answer):
                mark_unlocked(request, "dossier", dossier.pk)
                log_protection_access(target_kind="dossier", target_pk=dossier.pk, owner=dossier.user,
                                      viewer=request.user if request.user.is_authenticated else None,
                                      protection_type=GeneratedCharacter.PROTECTION_SECRET, note="Secret unlocked")
                return redirect(review_url)
            messages.error(request, "Incorrect answer — the lock held.")
            return redirect(review_url)
        if action == "unlock_sheet":
            sheet_pk = request.POST.get("sheet_pk")
            try:
                sheet = get_object_or_404(GeneratedCharacter, pk=sheet_pk, dossier=dossier)
            except Http404:
                return redirect(review_url)
            answer = (request.POST.get("answer") or "").strip()
            if verify_secret(sheet, answer):
                mark_unlocked(request, "character", sheet.pk)
                log_protection_access(target_kind="character", target_pk=sheet.pk, owner=sheet.user,
                                      viewer=request.user if request.user.is_authenticated else None,
                                      protection_type=GeneratedCharacter.PROTECTION_SECRET, note="Secret unlocked")
                return redirect(review_url)
            messages.error(request, "Incorrect answer — the lock held.")
            return redirect(review_url)
        # Bucket blocks (sections / timeline entries / overlays) share one cipher path.
        handled = handle_bucket_unlock_post(request, dossier, redirect_to=review_url)
        if handled is not None:
            return handled
        return redirect(review_url)

    # Resolve per-object protection state
    dossier_protection = protection_state(dossier, request, viewer=viewer)

    dossier_viewer_is_owner = viewer == dossier.user

    if (
        dossier_protection["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY
        and dossier_protection["unlocked"]
        and not dossier_viewer_is_owner
    ):
        log_protection_access(
            target_kind="dossier", target_pk=dossier.pk, owner=dossier.user,
            viewer=viewer,
            protection_type=GeneratedCharacter.PROTECTION_ST_ONLY, note="Section view",
        )

    sheet_states = []
    for ch in review_sheets:
        ch_protection = protection_state(ch, request, viewer=viewer)
        if (
            ch_protection["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY
            and ch_protection["unlocked"]
            and viewer != ch.user
        ):
            log_protection_access(
                target_kind="character", target_pk=ch.pk, owner=ch.user,
                viewer=viewer,
                protection_type=GeneratedCharacter.PROTECTION_ST_ONLY, note="Section view",
            )
        sheet_states.append(
            {
                "sheet": ch,
                "protection": ch_protection,
                # The record's review hands the card everything (D102): a review is a sheet, not a
                # list of one field. A sealed sheet shows its seal instead of the card.
                "card": card_payload(summary_for_export(ch), "full"),
            }
        )

    # The SCP bucket: sections, timeline rail and overlays (sealed ones already stripped).
    bucket = bucket_payload(dossier, request, viewer, render=render_markdown_safe)

    return render(
        request,
        "spacemarches/dossier_review.html",
        {
            "dossier": dossier,
            "dossier_protection": dossier_protection,
            "sheets": sheet_states,
            "bucket": bucket,
            "review_url": review_url,
            "is_anonymous": not request.user.is_authenticated,
            # No attribution here on purpose. This page publishes a dossier and its characters,
            # not the questionnaire or the census, and their notice credits people who had no
            # part in it -- the same reason the per-character publication prints none. Whatever
            # credit a publication owes (EP2E/MeshNet reference data is CC BY-NC-SA 4.0 per
            # spacemarches/fixtures/ATTRIBUTION.md) is its own deliberate decision, not one
            # inherited from whichever schema was nearest.
        },
    )


@require_http_methods(["GET", "POST"])
def dossier_review(request, slug: str):
    """Public read-only review surface for a dossier + its completed public sheets (slug route)."""
    matches = CharacterDossier.objects.select_related("user").filter(slug=slug)
    dossier = None
    if request.user.is_authenticated:
        dossier = matches.filter(user=request.user).first()
    if dossier is None:
        dossier = matches.order_by("-updated_at").first()
    if dossier is None:
        raise Http404("Character dossier not found.")
    review_url = reverse("spacemarches:dossier_review", kwargs={"slug": dossier.slug})
    return _handle_dossier_review(request, dossier, review_url=review_url)


@require_http_methods(["GET", "POST"])
def dossier_review_by_id(request, pk: int):
    """Unambiguous PK-based public read-only review surface for a dossier + its completed public sheets."""
    dossier = get_object_or_404(
        CharacterDossier.objects.select_related("user"),
        pk=pk,
    )
    review_url = reverse("spacemarches:dossier_review_by_id", kwargs={"pk": dossier.pk})
    return _handle_dossier_review(request, dossier, review_url=review_url)


def _handle_toggle_sensitive(request, dossier: CharacterDossier, *, by_id: bool = False):
    dossier.show_sensitive_appendix = not dossier.show_sensitive_appendix
    dossier.save(update_fields=["show_sensitive_appendix", "updated_at"])
    if by_id or dossier.user_id != request.user.pk:
        return redirect("spacemarches:dossier_detail_by_id", pk=dossier.pk)
    return redirect("spacemarches:dossier_detail", slug=dossier.slug)


@login_required
@require_POST
def dossier_toggle_sensitive(request, slug: str):
    """Explicit opt-in toggle for sensitive appendix (13d1-13d6)."""
    dossier = _get_accessible_dossier(request.user, slug=slug)
    return _handle_toggle_sensitive(request, dossier, by_id=False)


@login_required
@require_POST
def dossier_toggle_sensitive_by_id(request, pk: int):
    """Primary-key opt-in toggle for sensitive appendix (13d1-13d6)."""
    dossier = _get_accessible_dossier(request.user, pk=pk)
    return _handle_toggle_sensitive(request, dossier, by_id=True)


def _handle_dossier_answer(request, dossier: CharacterDossier, *, by_id: bool = False):
    redirect_response = (
        redirect("spacemarches:dossier_detail_by_id", pk=dossier.pk)
        if (by_id or dossier.user_id != request.user.pk)
        else redirect("spacemarches:dossier_detail", slug=dossier.slug)
    )

    content_type = (request.content_type or "").lower()
    if "application/json" in content_type:
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid JSON."}, status=400)
        question_id = payload.get("question_id", "")
        answer_text = payload.get("answer_text", "")
        session_tag = payload.get("session_tag", "")
        entry_kind = payload.get("entry_kind", "")
        stardate_era = payload.get("stardate_era", "")
        sol_date = payload.get("sol_date", "")
        privacy_only = bool(payload.get("privacy_only", False))
        raw_gm = payload.get("is_gm_only")
        is_gm_only = bool(raw_gm) if raw_gm is not None else None
        wants_json = True
    else:
        question_id = request.POST.get("question_id", "")
        answer_text = request.POST.get("answer_text", "")
        session_tag = request.POST.get("session_tag", "")
        entry_kind = request.POST.get("entry_kind", "")
        stardate_era = request.POST.get("stardate_era", "")
        sol_date = request.POST.get("sol_date", "")
        privacy_only = request.POST.get("privacy_only") in {"1", "true", "on", "yes"}
        if "is_gm_only_present" in request.POST:
            is_gm_only = request.POST.get("is_gm_only") in {"1", "true", "on", "yes"}
        elif "is_gm_only" in request.POST:
            is_gm_only = request.POST.get("is_gm_only") in {"1", "true", "on", "yes"}
        else:
            is_gm_only = None
        wants_json = request.headers.get("X-Requested-With") == "XMLHttpRequest"

    q = get_question(str(question_id).strip())
    if q is None:
        if wants_json:
            return JsonResponse({"error": f"Unknown question ID: {question_id}"}, status=400)
        messages.error(request, f"Unknown question ID: {question_id}")
        return redirect_response

    if q.get("tier") == "sensitive_appendix" and not dossier.show_sensitive_appendix:
        if wants_json:
            return JsonResponse(
                {"error": "Enable the Sensitive Appendix opt-in toggle before editing 13d questions."},
                status=400,
            )
        messages.error(request, "Enable the Sensitive Appendix opt-in toggle before editing 13d questions.")
        return redirect_response

    try:
        stats = save_dossier_answer(
            dossier,
            question_id=question_id,
            answer_text=answer_text,
            session_tag=session_tag,
            source="web",
            is_gm_only=is_gm_only,
            entry_kind=entry_kind,
            stardate_era=stardate_era,
            sol_date=sol_date,
            privacy_only=privacy_only,
        )
    except ValueError as err:
        if wants_json:
            return JsonResponse({"error": str(err)}, status=400)
        messages.error(request, str(err))
        return redirect_response

    if wants_json:
        return JsonResponse({"status": "saved", **stats})

    if privacy_only:
        messages.success(request, f"Updated GM Eyes Only privacy for [{question_id}].")
    else:
        messages.success(
            request,
            f"Saved [{question_id}] as {stats.get('version_label') or 'updated'}.",
        )
    return redirect_response


@login_required
@require_POST
def dossier_answer(request, slug: str):
    """Save an individual dossier progression update (supports JSON/fetch or standard form POST)."""
    dossier = _get_accessible_dossier(request.user, slug=slug)
    return _handle_dossier_answer(request, dossier, by_id=False)


@login_required
@require_POST
def dossier_answer_by_id(request, pk: int):
    """Primary-key dossier answer endpoint supporting admin edits to unclaimed or player dossiers."""
    dossier = _get_accessible_dossier(request.user, pk=pk)
    return _handle_dossier_answer(request, dossier, by_id=True)


def _handle_dossier_export(request, dossier: CharacterDossier):
    include_private = request.GET.get("include_private") in {"1", "true", "yes"}
    md_text = export_dossier_markdown(dossier, include_private=include_private)
    response = HttpResponse(md_text, content_type="text/markdown; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{dossier.slug}-dossier.md"'
    return response


@login_required
def dossier_export(request, slug: str):
    """Export an accessible CharacterDossier as a downloadable Markdown file."""
    dossier = _get_accessible_dossier(request.user, slug=slug)
    return _handle_dossier_export(request, dossier)


@login_required
def dossier_export_by_id(request, pk: int):
    """Primary-key Markdown export supporting admin access to unclaimed or player dossiers."""
    dossier = _get_accessible_dossier(request.user, pk=pk)
    return _handle_dossier_export(request, dossier)


@login_required
@require_POST
def dossier_reassign_by_id(request, pk: int):
    """Staff/Admin endpoint to reassign control of a dossier to a website user or unclaimed Discord ID."""
    if not _is_admin(request.user):
        raise Http404("Character dossier not found.")

    dossier = get_object_or_404(CharacterDossier.objects.select_related("user"), pk=pk)
    raw_target_user_id = (request.POST.get("target_user_id") or "").strip()
    raw_discord_id = (request.POST.get("discord_owner_id") or "").strip()

    target_user = None
    if raw_target_user_id:
        try:
            target_user = User.objects.filter(pk=int(raw_target_user_id)).first()
        except ValueError:
            target_user = None
        if target_user is None:
            messages.error(request, "Selected website user account was not found.")
            return redirect("spacemarches:dossier_hub_by_id", pk=dossier.pk)

    reassign_dossier_control(
        dossier,
        target_user=target_user,
        discord_owner_id=raw_discord_id,
    )
    messages.success(
        request,
        f"Updated control for {dossier.character_name}: {dossier.owner_display}.",
    )
    return redirect("spacemarches:dossier_hub_by_id", pk=dossier.pk)


# --------------------------------------------------
# EP2E Reference Compendium & Design Packs (Ep2Entry / DesignPack)
# --------------------------------------------------


def _truthy_param(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _filter_ep2_queryset(request):
    """Filter visible Ep2Entry queryset using shared query params.

    The Storyteller flag is narrowed here by the viewer's role, so the whole page -- the rows,
    the counts and every link the template builds from this value -- reads one truthful answer.
    A page that offered `storyteller=1` to someone the service would refuse is a promise the
    view does not keep, which is how a reader learns to distrust the rest of the page.
    """
    include_storyteller = _truthy_param(
        request.GET.get("storyteller")
    ) and may_read_storyteller_content(request.user)
    qs = visible_ep2_entries_qs(request.user, include_storyteller=include_storyteller)
    pack = (request.GET.get("pack") or "").strip()
    design_pack = (request.GET.get("design_pack") or "").strip()
    category = (request.GET.get("category") or "").strip()
    q = (request.GET.get("q") or "").strip()
    if design_pack:
        qs = qs.filter(design_pack__slug=design_pack)
    if category:
        qs = qs.filter(category=category)
    if pack:
        qs = qs.filter(pack=pack)
    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(description__icontains=q)
            | Q(reference__icontains=q)
            | Q(pack__icontains=q)
            | Q(entry_type__icontains=q)
            | Q(design_pack__name__icontains=q)
        )
    return qs, category, pack, design_pack, q, include_storyteller


def compendium_list(request):
    """Public searchable browser for seeded & custom Eclipse Phase 2e reference entries."""
    qs, selected_category, selected_pack, selected_design_pack, query, include_storyteller = _filter_ep2_queryset(request)
    browse_all = (request.GET.get("browse") or "").strip().lower() in {"1", "true", "all"} or bool(
        (request.GET.get("page") or "").strip()
    )
    has_active_filter = bool(selected_category or selected_pack or selected_design_pack or query or browse_all)
    catalog = get_ep2_catalog_summary(
        selected_category=selected_category,
        selected_design_pack=selected_design_pack,
        include_storyteller=include_storyteller,
        user=request.user,
    )

    cards = []
    page_obj = None
    total_matching = 0
    if has_active_filter:
        qs = order_ep2_queryset(qs)
        paginator = Paginator(qs, 48)
        page_obj = paginator.get_page(request.GET.get("page"))
        total_matching = paginator.count
        cards = [
            {
                "entry": entry,
                "pack_label": format_pack_label(entry.pack),
                "highlights": extract_ep2_highlights(entry)[:4],
                "excerpt": strip_ep2_text(entry.description, max_length=180),
            }
            for entry in page_obj.object_list
        ]

    return render(
        request,
        "spacemarches/compendium_list.html",
        {
            "cards": cards,
            "page_obj": page_obj,
            "total_matching": total_matching,
            "has_active_filter": has_active_filter,
            "browse_all": browse_all and not (selected_category or selected_pack or selected_design_pack or query),
            "catalog": catalog,
            "selected_category": selected_category,
            "selected_pack": selected_pack,
            "selected_design_pack": selected_design_pack,
            "include_storyteller": include_storyteller,
            # Whether the toggle may be offered at all. `include_storyteller` says what is
            # being shown; this says whether asking would ever change it.
            "may_read_storyteller": may_read_storyteller_content(request.user),
            "query": query,
        },
    )


def compendium_detail(request, entry_id: str):
    """Detailed view for a single Ep2Entry with sanitized description, stats, and raw system JSON."""
    entry = get_object_or_404(
        visible_ep2_entries_qs(request.user, include_storyteller=True),
        entry_id=entry_id,
    )
    related_entries = list(
        visible_ep2_entries_qs(request.user, include_storyteller=entry.is_storyteller_only)
        .filter(pack=entry.pack)
        .exclude(pk=entry.pk)
        .order_by("name")[:8]
    )
    return render(
        request,
        "spacemarches/compendium_detail.html",
        {
            "entry": entry,
            "pack_label": format_pack_label(entry.pack),
            "source_url": get_ep2_source_url(entry.source),
            "highlights": extract_ep2_highlights(entry),
            "rendered_description": mark_safe(sanitize_ep2_html(entry.description)),
            "system_json": format_ep2_system_json(entry),
            "related_entries": related_entries,
            # D115: the compendium's own version trail, and the door that writes one.
            "versions": history_of(entry),
            "can_revise": roles.runs_the_play_layer(request.user),
            "erratum_url": reverse(
                "spacemarches:compendium_entry_erratum", kwargs={"entry_id": entry.entry_id}
            ),
        },
    )


@require_http_methods(["POST"])
def compendium_entry_erratum(request, entry_id: str):
    """Correct one compendium entry by appending a version of it (D115).

    Ari, 2026-12-20: *"Errata is specifically regarding compendium data across game version."* and,
    on who writes one: staff and Storytellers -- `roles.runs_the_play_layer`, the same door that
    opens the official packs (D90) and edits published content everywhere else in this app.

    The write **replaces** the entry's fields, so the entry reads its active text with no join, and
    the state it superseded stays readable in the version row above it. An entry the writer cannot
    see is a 404 before the door is asked, so the two refusals never leak each other's answer.
    """
    entry = get_object_or_404(
        visible_ep2_entries_qs(request.user, include_storyteller=True),
        entry_id=entry_id,
    )
    if not roles.runs_the_play_layer(request.user):
        return HttpResponseForbidden("Only staff and Storytellers can correct compendium content.")
    # The three fields a person corrects here. `system` is a version field too, but it is the export's
    # own payload -- a raw JSON blob -- and a form that offered it would invite mangling it. Nothing
    # on this surface writes it; the service would accept it, which is what a later content tool needs.
    fields = {
        "name": (request.POST.get("name") or "").strip(),
        "description": (request.POST.get("description") or "").strip(),
        "reference": (request.POST.get("reference") or "").strip(),
    }
    note = (request.POST.get("note") or "").strip()
    if not note:
        messages.error(request, "An erratum says why the entry is being corrected.")
    else:
        try:
            revise_entry(entry, fields=fields, note=note, author=request.user)
            messages.success(request, f"Recorded version {version_of(entry)} of {entry.name}.")
        except ValueError as err:
            messages.error(request, str(err))
    return redirect("spacemarches:compendium_detail", entry_id=entry.entry_id)


@require_http_methods(["GET"])
def api_ep2_meta(request):
    """Return category, sub-pack, and DesignPack inventory counts for visible Ep2Entry records."""
    category = (request.GET.get("category") or "").strip()
    design_pack = (request.GET.get("design_pack") or "").strip()
    include_storyteller = _truthy_param(request.GET.get("storyteller"))
    return JsonResponse(
        get_ep2_catalog_summary(
            selected_category=category,
            selected_design_pack=design_pack,
            include_storyteller=include_storyteller,
            user=request.user,
        )
    )


@require_http_methods(["GET"])
def api_ep2_entries(request, entry_id: str | None = None):
    """Read-only access to Eclipse Phase 2e reference & custom pack data.

    GET /spacemarches/api/ep2/ — list/search entries.
    GET /spacemarches/api/ep2/<entry_id>/ — single entry (404 if missing).
    """
    if entry_id is not None:
        entry = get_object_or_404(
            visible_ep2_entries_qs(request.user, include_storyteller=True),
            entry_id=entry_id,
        )
        return JsonResponse(_serialize_ep2_entry(entry))

    qs, _, _, _, _, _ = _filter_ep2_queryset(request)
    total = qs.count()
    try:
        limit = min(max(int(request.GET.get("limit") or 100), 1), 500)
    except (TypeError, ValueError):
        limit = 100
    try:
        offset = max(int(request.GET.get("offset") or 0), 0)
    except (TypeError, ValueError):
        offset = 0
    entries = order_ep2_queryset(qs)[offset:offset + limit]
    return json_response_with_etag(
        request,
        {
            "count": total,
            "limit": limit,
            "offset": offset,
            "results": [_serialize_ep2_entry(e) for e in entries],
        },
    )


def _serialize_ep2_entry(entry) -> dict:
    """JSON-safe view of an Ep2Entry — the shape consumed by the MeshNet creator/export path."""
    return {
        "entry_id": entry.entry_id,
        "design_pack": entry.design_pack.slug if entry.design_pack_id else "",
        "design_pack_name": entry.design_pack.name if entry.design_pack_id else "",
        "pack": entry.pack,
        "pack_label": format_pack_label(entry.pack),
        "category": entry.category,
        "category_label": entry.get_category_display(),
        "entry_type": entry.entry_type,
        "name": entry.name,
        "description": entry.description,
        "excerpt": strip_ep2_text(entry.description, max_length=200),
        "reference": entry.reference,
        "is_storyteller_only": entry.is_storyteller_only,
        "is_custom": entry.is_custom,
        "highlights": extract_ep2_highlights(entry),
        "system": entry.system,
        "source": entry.source,
        "source_url": get_ep2_source_url(entry.source),
        "compendium_url": reverse("spacemarches:compendium_detail", kwargs={"entry_id": entry.entry_id}),
    }


def design_pack_list(request):
    """Browse official & custom DesignPacks, create custom packs, or import pack JSON."""
    ensure_canonical_design_packs()

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.get_full_path()}")
        action = (request.POST.get("action") or "").strip()
        if action == "create_pack":
            try:
                pack_obj = create_custom_design_pack(
                    request.user,
                    name=request.POST.get("name") or "",
                    slug=request.POST.get("slug") or "",
                    description=request.POST.get("description") or "",
                    is_storyteller_only=_truthy_param(request.POST.get("is_storyteller_only")),
                    is_public=_truthy_param(request.POST.get("is_public") or "on"),
                )
                messages.success(request, f"Created custom pack '{pack_obj.name}'.")
                return redirect("spacemarches:design_pack_detail", slug=pack_obj.slug)
            except ValueError as exc:
                messages.error(request, str(exc))
        elif action == "import_pack":
            raw_json = ""
            upload = request.FILES.get("pack_file")
            if upload is not None:
                if upload.size > 2 * 1024 * 1024:
                    messages.error(request, "Pack JSON file exceeds 2 MB limit.")
                    return redirect("spacemarches:design_pack_list")
                raw_json = upload.read().decode("utf-8", errors="replace")
            else:
                raw_json = request.POST.get("pack_json") or ""
            try:
                pack_obj, created_n, updated_n = import_design_pack_payload(request.user, raw_json)
                messages.success(
                    request,
                    f"Imported '{pack_obj.name}' ({created_n} created, {updated_n} updated).",
                )
                return redirect("spacemarches:design_pack_detail", slug=pack_obj.slug)
            except (ValueError, PermissionError) as exc:
                messages.error(request, str(exc))
        else:
            messages.error(request, "Unknown pack action.")

    packs = get_design_packs_with_counts(request.user, include_storyteller=True)
    official_packs = [p for p in packs if p["is_official"]]
    custom_packs = [p for p in packs if not p["is_official"]]
    return render(
        request,
        "spacemarches/design_pack_list.html",
        {
            "official_packs": official_packs,
            "custom_packs": custom_packs,
        },
    )


def design_pack_detail(request, slug: str):
    """Inspect a DesignPack and manage custom entries when permitted."""
    pack = get_object_or_404(
        visible_design_packs_qs(request.user, include_storyteller=True),
        slug=slug,
    )
    can_edit = can_edit_design_pack(request.user, pack)

    # CSV import state for the render below (C2: a refusal re-renders with the report
    # and hands back the rows it parsed — nothing is written).
    csv_errors: list[dict[str, Any]] = []
    csv_rows: list[dict[str, str]] = []
    csv_error = ""

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.get_full_path()}")
        if not can_edit:
            messages.error(request, "This design pack is read-only.")
            return redirect("spacemarches:design_pack_detail", slug=pack.slug)

        action = (request.POST.get("action") or "").strip()
        if action == "add_entry":
            try:
                entry, created_flag = create_or_update_custom_entry(
                    request.user,
                    pack,
                    {
                        "name": request.POST.get("name") or "",
                        "category": request.POST.get("category") or Ep2Entry.CATEGORY_GEAR,
                        "pack": request.POST.get("pack") or pack.slug,
                        "entry_type": request.POST.get("entry_type") or "",
                        "reference": request.POST.get("reference") or "",
                        "description": request.POST.get("description") or "",
                        "is_storyteller_only": _truthy_param(request.POST.get("is_storyteller_only")),
                        "system": request.POST.get("system_json") or "{}",
                    },
                )
                verb = "Added" if created_flag else "Updated"
                messages.success(request, f"{verb} entry '{entry.name}'.")
                return redirect("spacemarches:design_pack_detail", slug=pack.slug)
            except (ValueError, PermissionError) as exc:
                messages.error(request, str(exc))
        elif action == "import_into_pack":
            raw_json = request.POST.get("pack_json") or ""
            upload = request.FILES.get("pack_file")
            if upload is not None:
                if upload.size > 2 * 1024 * 1024:
                    messages.error(request, "Pack JSON file exceeds 2 MB limit.")
                    return redirect("spacemarches:design_pack_detail", slug=pack.slug)
                raw_json = upload.read().decode("utf-8", errors="replace")
            try:
                _, created_n, updated_n = import_design_pack_payload(
                    request.user,
                    raw_json,
                    target_pack=pack,
                )
                messages.success(request, f"Imported into '{pack.name}' ({created_n} created, {updated_n} updated).")
                return redirect("spacemarches:design_pack_detail", slug=pack.slug)
            except (ValueError, PermissionError) as exc:
                messages.error(request, str(exc))
        elif action == "import_pack_csv":
            upload = request.FILES.get("csv_file")
            if upload is None:
                csv_error = "Choose a CSV file to import."
            elif upload.size > MAX_CSV_BYTES:
                csv_error = f"CSV file exceeds {MAX_CSV_BYTES // (1024 * 1024)} MB limit."
            else:
                try:
                    # strict UTF-8: a mangled byte would silently corrupt a row (C9)
                    text = upload.read().decode("utf-8")
                except UnicodeDecodeError as exc:
                    csv_error = f"The file is not valid UTF-8: {exc}"
                else:
                    try:
                        result = import_csv(request.user, pack, text)
                    except CsvImportRefused as exc:
                        csv_errors = [err.as_dict() for err in exc.errors]
                        csv_rows = exc.rows
                        csv_error = str(exc)
                    except (PermissionError, ValueError) as exc:
                        csv_error = str(exc)
                    else:
                        messages.success(
                            request,
                            f"Imported into '{pack.name}' "
                            f"({result.created} created, {result.updated} updated).",
                        )
                        return redirect("spacemarches:design_pack_detail", slug=pack.slug)
        elif action == "delete_entry":
            entry_id = (request.POST.get("entry_id") or "").strip()
            deleted, _ = pack.entries.filter(entry_id=entry_id, is_custom=True).delete()
            if deleted:
                messages.success(request, f"Deleted entry '{entry_id}'.")
            else:
                messages.error(request, "Entry not found or cannot be deleted.")
            return redirect("spacemarches:design_pack_detail", slug=pack.slug)
        elif action == "delete_pack":
            if pack.is_official:
                messages.error(request, "Official design packs cannot be deleted.")
                return redirect("spacemarches:design_pack_detail", slug=pack.slug)
            pack_name = pack.name
            with transaction.atomic():
                pack.entries.filter(is_custom=True).delete()
                pack.delete()
            messages.success(request, f"Deleted custom pack '{pack_name}'.")
            return redirect("spacemarches:design_pack_list")

    entries = list(order_ep2_queryset(pack.entries.all())[:120])
    total_entries = pack.entries.count()
    return render(
        request,
        "spacemarches/design_pack_detail.html",
        {
            "pack": pack,
            "entries": entries,
            "total_entries": total_entries,
            "can_edit": can_edit,
            "can_delete_pack": can_edit and not pack.is_official,
            "category_choices": Ep2Entry.CATEGORY_CHOICES,
            "csv_errors": csv_errors,
            "csv_rows": csv_rows,
            "csv_error": csv_error,
        },
    )


@require_http_methods(["GET"])
def ep2_csv_template(request) -> HttpResponse:
    """Download the CSV template for the pack import (docs/ep2-content-import.md)."""
    template_path = Path(__file__).resolve().parent / "fixtures" / "ep2_import_template.csv"
    try:
        text = template_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise Http404(f"CSV template is unavailable: {exc}") from exc
    response = HttpResponse(text, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="ep2_import_template.csv"'
    return response


@require_http_methods(["GET"])
def design_pack_export(request, slug: str):
    """Download a DesignPack and its entries as portable spacemarches-design-pack/v1 JSON."""
    pack = get_object_or_404(
        visible_design_packs_qs(request.user, include_storyteller=True),
        slug=slug,
    )
    resp = JsonResponse(
        export_design_pack_payload(pack),
        json_dumps_params={"indent": 2, "ensure_ascii": False},
    )
    resp["Content-Disposition"] = f'attachment; filename="{pack.slug}.designpack.json"'
    return resp


@require_http_methods(["GET"])
def api_design_packs(request):
    """List visible DesignPacks (rulebook tiers + public/owned custom packs)."""
    include_storyteller = _truthy_param(request.GET.get("storyteller"))
    packs = get_design_packs_with_counts(request.user, include_storyteller=include_storyteller)
    return JsonResponse({"count": len(packs), "packs": packs})


@require_http_methods(["GET"])
def api_design_pack_detail(request, slug: str):
    """Return full portable JSON payload for a single visible DesignPack."""
    pack = get_object_or_404(
        visible_design_packs_qs(request.user, include_storyteller=True),
        slug=slug,
    )
    return JsonResponse(export_design_pack_payload(pack))


@require_http_methods(["GET"])
def api_meshnet_packs(request):
    """Return visible DesignPacks formatted as MeshNet DesignPackPartial payloads."""
    # The viewer's role decides whether the Storyteller pack is served (the service asks
    # `roles`); this parameter can only take it away again. The vendored bundle never sends it
    # -- the word "storyteller" does not appear in it -- so a parameter that could *add* the
    # staff's material would be a way for any caller to ask for what it may not have.
    include_storyteller = _truthy_param(request.GET.get("storyteller", "1"))
    packs = get_meshnet_packs_payload(request.user, include_storyteller=include_storyteller)
    # ~1MB of JSON that the client re-reads on every MeshNet page load: hand out an
    # ETag so a repeat visit can answer 304 instead of re-transferring it.
    return json_response_with_etag(request, {"count": len(packs), "packs": packs})


# --------------------------------------------------
# Guided Eclipse Phase Census (Community Walkthrough)
# --------------------------------------------------


def _get_accessible_census(request, pk: int) -> EclipsePhaseCensus:
    """Resolve a census for the current browser.

    Anonymous browsers may access only their session-bound unclaimed census.
    Authenticated users may access their own, and admins anything.
    """
    qs = EclipsePhaseCensus.objects.select_related("user", "dossier", "character")
    if _is_admin(request.user):
        return get_object_or_404(qs, pk=pk)
    census = get_object_or_404(qs, pk=pk)
    if request.user.is_authenticated and census.user_id == request.user.pk:
        return census
    if (
        not request.user.is_authenticated
        and census.user_id is None
        and request.session.get("census_id") == census.pk
    ):
        return census
    raise Http404("Eclipse Phase Census not found.")


def _log_census_st_only_access(request, census: EclipsePhaseCensus) -> None:
    if (census.protection or "none") != GeneratedCharacter.PROTECTION_ST_ONLY:
        return
    if not _is_st(request.user):
        return
    if request.user.is_authenticated and request.user.pk == census.user_id:
        return
    log_protection_access(
        target_kind=ProtectionAccessLog.TARGET_CENSUS,
        target_pk=census.pk,
        owner=census.user,
        viewer=request.user,
        protection_type=GeneratedCharacter.PROTECTION_ST_ONLY,
        note="Census view",
    )


def _build_census_question_nodes(
    census: EclipsePhaseCensus,
    questions: list[dict[str, Any]],
    *,
    sheet_ctx: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    responses = census.responses if isinstance(census.responses, dict) else {}
    default_voice = (
        "omniscient"
        if census.narrative_voice == EclipsePhaseCensus.VOICE_OMNISCIENT
        else "first_person"
    )
    nodes = []
    for q in questions:
        qid = q["id"]
        norm = normalize_census_record(responses.get(qid), default_voice=default_voice)
        is_answered = bool(q.get("answerable", True) and norm["answer"].strip())
        depth = 0
        pid = q.get("parent_id")
        if pid is not None:
            depth = 2 if (pid.startswith("6.1f") or pid == "6.2a" or pid.startswith("13") and len(pid) >= 3) else 1
        nodes.append(
            {
                "id": qid,
                "display_id": q.get("display_id") or qid,
                "chapter_id": q["chapter_id"],
                "parent_id": pid,
                "heading": q["heading"],
                "primer": q.get("primer") or "",
                "section_group": q.get("section_group", "main"),
                "answerable": bool(q.get("answerable", True)),
                "answer": norm["answer"],
                "voice": norm["voice"],
                "updated_at": norm["updated_at"],
                "is_answered": is_answered,
                "depth": depth,
                "synced_dossier_qid": CENSUS_TO_DOSSIER_MAP.get(qid) if census.dossier_id else None,
                "sheet_hint": get_census_question_sheet_hint(qid, sheet_ctx),
            }
        )
    return nodes


@require_http_methods(["GET", "POST"])
def census_list(request):
    """List the user's Eclipse Phase Census documents and initialize a new Census walkthrough.

    Anonymous browsers get only the session-bound unclaimed census (if any) and
    the start form, which creates an unclaimed census bound to the browser
    session. Claiming happens on login via the session binding.
    """
    is_anon_viewer = not request.user.is_authenticated
    user_dossiers = (
        list(CharacterDossier.objects.filter(user=request.user).order_by("-updated_at"))
        if not is_anon_viewer
        else []
    )
    user_characters = (
        list(GeneratedCharacter.objects.filter(user=request.user).order_by("-updated_at"))
        if not is_anon_viewer
        else []
    )

    if request.method == "POST":
        character_name = (request.POST.get("character_name") or "").strip()
        narrative_voice = (request.POST.get("narrative_voice") or EclipsePhaseCensus.VOICE_FIRST_PERSON).strip()
        dossier_id = (request.POST.get("dossier_id") or "").strip()
        character_id = (request.POST.get("character_id") or "").strip()
        show_sexuality = request.POST.get("show_sexuality_sections") != "0"
        show_appendix = _truthy_param(request.POST.get("show_sensitive_appendix"))

        dossier = None
        if dossier_id and not is_anon_viewer:
            dossier = get_object_or_404(CharacterDossier, pk=dossier_id, user=request.user)
        character = None
        if character_id and not is_anon_viewer:
            character = get_object_or_404(GeneratedCharacter, pk=character_id, user=request.user)

        try:
            census = create_census(
                request.user if not is_anon_viewer else None,
                character_name=character_name,
                narrative_voice=narrative_voice,
                dossier=dossier,
                character=character,
                show_sexuality_sections=show_sexuality,
                show_sensitive_appendix=show_appendix,
            )
        except ValueError as err:
            messages.error(request, str(err))
            return redirect("spacemarches:census_list")
        if is_anon_viewer:
            request.session["census_id"] = census.pk
            request.session.modified = True
        return redirect("spacemarches:census_detail", pk=census.pk)

    censuses = []
    if is_anon_viewer:
        bound_pk = request.session.get("census_id")
        if isinstance(bound_pk, int):
            bound = EclipsePhaseCensus.objects.filter(pk=bound_pk, user__isnull=True).first()
            if bound is not None:
                censuses = [bound]
    else:
        censuses = list(
            EclipsePhaseCensus.objects.filter(user=request.user)
            .select_related("dossier", "character")
            .order_by("-updated_at")
        )
    census_cards = [{"census": c, "stats": compute_census_stats(c)} for c in censuses]
    meta = get_census_meta()
    return render(
        request,
        "spacemarches/census_list.html",
        {
            "census_cards": census_cards,
            "dossiers": user_dossiers,
            "characters": user_characters,
            "voice_choices": EclipsePhaseCensus.NARRATIVE_VOICE_CHOICES,
            "meta": meta,
            "rendered_attribution": mark_safe(render_markdown_inline_safe(meta.get("attribution_notice") or "")),
            "rendered_source_credits": mark_safe(render_markdown_inline_safe(meta.get("source_credits") or "")),
            "prefill_dossier_id": (request.GET.get("dossier_id") or "").strip(),
            "prefill_character_id": (request.GET.get("character_id") or "").strip(),
        },
    )


def census_detail(request, pk: int):
    """Guided chapter-by-chapter Eclipse Phase Census walkthrough."""
    census = _get_accessible_census(request, pk=pk)
    _log_census_st_only_access(request, census)

    meta = get_census_meta()
    stats = compute_census_stats(census)
    chapters = stats["chapters"]
    # The walk is the census's own cursor: where this reader left off. The controller is the
    # person at the keyboard -- the owner, or a narrator answering on the character's behalf.
    controller = request.user if request.user.is_authenticated else None
    walk = current_walk(census, controller)
    walk_chapter = get_census_chapter(walk.chapter_id) if (walk and walk.chapter_id) else None
    walk_question = get_census_question(walk.question_id) if (walk and walk.question_id) else None
    if walk is None:
        # Nothing is written for a walk that has not begun; the page still says where it would
        # start, from the same order the walk itself will use.
        walk_chapter, walk_question = walk_head(census)
    include_sexuality = bool(census.show_sexuality_sections)
    include_appendix = bool(census.show_sensitive_appendix)

    is_owner_view = (
        (census.user_id is not None and census.user_id == request.user.pk)
        or (census.user_id is None and request.session.get("census_id") == census.pk)
    )
    primary_sheet = get_primary_linked_character_for_census(census)
    if primary_sheet is not None and not is_owner_view:
        primary_prot = protection_state(primary_sheet, request, viewer=request.user)
        if not (
            primary_prot["protection"] == GeneratedCharacter.PROTECTION_NONE
            or (primary_prot["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY and _is_st(request.user))
        ):
            primary_sheet = None
    sheet_ctx = build_sheet_prompt_context(primary_sheet)

    requested_chapter = (request.GET.get("chapter") or "").strip()
    valid_chapter_ids = {ch["id"] for ch in chapters}
    if requested_chapter in valid_chapter_ids:
        view_all = False
        active_chapter_id = requested_chapter
        active_chapter = get_census_chapter(active_chapter_id)
    else:
        view_all = True
        active_chapter_id = "all"
        active_chapter = None

    if view_all:
        raw_questions = get_all_census_questions(
            include_sexuality=include_sexuality,
            include_appendix=include_appendix,
            answerable_only=False,
        )
        question_nodes = _build_census_question_nodes(census, raw_questions, sheet_ctx=sheet_ctx)
        chapter_lookup = {ch["id"]: ch for ch in chapters}
        grouped_chapters = []
        for ch in chapters:
            if ch["is_appendix"] and not include_appendix:
                continue
            nodes = [n for n in question_nodes if n["chapter_id"] == ch["id"]]
            grouped_chapters.append({"chapter": ch, "nodes": nodes})
        prev_chapter = None
        next_chapter = None
    else:
        grouped_chapters = []
        raw_questions = get_chapter_questions(
            active_chapter_id,
            include_sexuality=include_sexuality,
            include_appendix=True,
            answerable_only=False,
        )
        question_nodes = _build_census_question_nodes(census, raw_questions, sheet_ctx=sheet_ctx)
        visible_chapters = [ch for ch in chapters if include_appendix or not ch["is_appendix"]]
        if active_chapter_id == "appendix" and not include_appendix:
            visible_chapters = chapters
        idx = next((i for i, ch in enumerate(visible_chapters) if ch["id"] == active_chapter_id), 0)
        prev_chapter = visible_chapters[idx - 1] if idx > 0 else None
        next_chapter = visible_chapters[idx + 1] if idx + 1 < len(visible_chapters) else None

    protection = protection_state(census, request, viewer=request.user)
    access_log = (
        list(
            ProtectionAccessLog.objects.filter(
                target_kind=ProtectionAccessLog.TARGET_CENSUS,
                target_pk=census.pk,
            )
            .select_related("viewer")
            .order_by("-created_at")[:20]
        )
        if is_owner_view
        else []
    )
    is_authed_owner = is_owner_view and request.user.is_authenticated
    user_dossiers = (
        list(CharacterDossier.objects.filter(user=request.user).order_by("-updated_at"))
        if is_authed_owner
        else []
    )
    user_characters = (
        list(GeneratedCharacter.objects.filter(user=request.user).order_by("-updated_at"))
        if is_authed_owner
        else []
    )

    return render(
        request,
        "spacemarches/census_detail.html",
        {
            "census": census,
            "meta": meta,
            "stats": stats,
            "chapters": chapters,
            "view_all": view_all,
            "active_chapter_id": "all" if view_all else active_chapter_id,
            "active_chapter": active_chapter,
            "question_nodes": question_nodes,
            "grouped_chapters": grouped_chapters,
            "prev_chapter": prev_chapter,
            "walk": walk,
            "walk_chapter": walk_chapter,
            "walk_question": walk_question,
            "next_chapter": next_chapter,
            "voice_choices": EclipsePhaseCensus.NARRATIVE_VOICE_CHOICES,
            "user_dossiers": user_dossiers,
            "user_characters": user_characters,
            "primary_sheet": primary_sheet,
            "sheet_context": sheet_ctx,
            **_sheet_tool_catalog_context(),
            "pending_sheet_changes": (
                compute_pending_sheet_changes(primary_sheet, dossier=census.dossier, census=census)
                if primary_sheet is not None
                else {"has_pending": False, "count": 0, "items": [], "suggested_name": ""}
            ),
            "is_owner_view": is_owner_view,
            "is_admin_override": not is_owner_view,
            "protection": protection,
            "access_log": access_log,
            # A census is an exploration of a character, so when it is bound to a
            # dossier the page points back up at that character's hub — provided the
            # hub would actually open for this viewer.
            "dossier_hub_url": _dossier_hub_link(request, census.dossier_id),
            "attribution_notice": get_census_attribution(),
            "rendered_attribution": mark_safe(render_markdown_inline_safe(get_census_attribution())),
            "rendered_source_credits": mark_safe(render_markdown_inline_safe(meta.get("source_credits") or "")),
        },
    )


@require_POST
def census_answer(request, pk: int):
    """Save or clear an individual Eclipse Phase Census question response (JSON or form POST)."""
    census = _get_accessible_census(request, pk=pk)
    wants_json = (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in (request.content_type or "")
    )

    if "application/json" in (request.content_type or ""):
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)
    else:
        payload = request.POST

    question_id = str(payload.get("question_id") or "").strip()
    if str(payload.get("action") or "").strip() == "clear":
        answer = ""
    else:
        answer = str(payload.get("answer_text") if "answer_text" in payload else (payload.get("answer") or ""))
    voice = str(payload.get("voice") or "").strip()
    active_chapter = str(payload.get("chapter") or "").strip()

    try:
        saved = save_census_answer(
            census,
            question_id,
            answer,
            voice=voice,
            controller=request.user if request.user.is_authenticated else None,
        )
    except ValueError as err:
        if wants_json:
            return JsonResponse({"error": str(err)}, status=400)
        messages.error(request, str(err))
        target = reverse("spacemarches:census_detail", kwargs={"pk": census.pk})
        return redirect(f"{target}?chapter={active_chapter}" if active_chapter else target)

    stats = compute_census_stats(census)
    if wants_json:
        return JsonResponse({"status": "saved", **saved, "stats": stats})

    if saved["answered"]:
        messages.success(request, f"Saved response for [{question_id}].")
    else:
        messages.info(request, f"Cleared response for [{question_id}].")
    target = reverse("spacemarches:census_detail", kwargs={"pk": census.pk})
    return redirect(f"{target}?chapter={active_chapter}" if active_chapter else target)


@require_POST
def census_settings(request, pk: int):
    """Update Census metadata, linked Dossier/Character, and optional section visibility toggles."""
    census = _get_accessible_census(request, pk=pk)
    active_chapter = (request.POST.get("chapter") or "").strip()
    action = (request.POST.get("action") or "update_settings").strip()

    if action == "toggle_sexuality":
        census.show_sexuality_sections = not census.show_sexuality_sections
        census.save(update_fields=["show_sexuality_sections", "updated_at"])
        messages.success(
            request,
            "Sensitive sexuality questions (13c, 13e) enabled."
            if census.show_sexuality_sections
            else "Sensitive sexuality questions (13c, 13e) hidden.",
        )
    elif action == "toggle_appendix":
        census.show_sensitive_appendix = not census.show_sensitive_appendix
        census.save(update_fields=["show_sensitive_appendix", "updated_at"])
        messages.success(
            request,
            "Sensitive Topics appendix enabled."
            if census.show_sensitive_appendix
            else "Sensitive Topics appendix hidden.",
        )
    elif action == "toggle_public":
        if census.user_id is None:
            messages.error(request, "Unclaimed censuses cannot be published. Log in to claim it first.")
            return redirect(reverse("spacemarches:census_detail", kwargs={"pk": census.pk}))
        census.public_view = not census.public_view
        census.save(update_fields=["public_view", "updated_at"])
        messages.success(
            request,
            f"Public review enabled for {census.character_name}."
            if census.public_view
            else f"Public review disabled for {census.character_name}.",
        )
    else:
        new_name = (request.POST.get("character_name") or "").strip()
        if new_name:
            census.character_name = new_name[:160]
        raw_voice = (request.POST.get("narrative_voice") or "").strip()
        if raw_voice in {EclipsePhaseCensus.VOICE_FIRST_PERSON, EclipsePhaseCensus.VOICE_OMNISCIENT}:
            census.narrative_voice = raw_voice

        if census.user_id == request.user.pk:
            dossier_id = (request.POST.get("dossier_id") or "").strip()
            if dossier_id:
                census.dossier = get_object_or_404(CharacterDossier, pk=dossier_id, user=request.user)
            elif "dossier_id" in request.POST:
                census.dossier = None

            character_id = (request.POST.get("character_id") or "").strip()
            if character_id:
                census.character = get_object_or_404(GeneratedCharacter, pk=character_id, user=request.user)
            elif "character_id" in request.POST:
                census.character = None

        if "show_sexuality_sections" in request.POST:
            census.show_sexuality_sections = _truthy_param(request.POST.get("show_sexuality_sections"))
        if "show_sensitive_appendix" in request.POST:
            census.show_sensitive_appendix = _truthy_param(request.POST.get("show_sensitive_appendix"))
        if "public_view" in request.POST and census.user_id is not None:
            census.public_view = _truthy_param(request.POST.get("public_view"))
        census.save()
        if census.dossier_id and census.dossier is not None:
            backfill_linked_census_and_dossier(census, census.dossier)
        messages.success(request, "Census preferences updated.")

    target = reverse("spacemarches:census_detail", kwargs={"pk": census.pk})
    return redirect(f"{target}?chapter={active_chapter}" if active_chapter else target)


@require_POST
def census_protection(request, pk: int):
    """Set the protection lock on an EclipsePhaseCensus, or unlock it with the cipher."""
    census = _get_accessible_census(request, pk=pk)
    active_chapter = (request.POST.get("chapter") or "").strip()
    target = reverse("spacemarches:census_detail", kwargs={"pk": census.pk})
    back_url = f"{target}?chapter={active_chapter}" if active_chapter else target
    action = (request.POST.get("action") or "save").strip()

    if action == "unlock":
        answer = (request.POST.get("answer") or "").strip()
        if not verify_secret(census, answer):
            messages.error(request, "Incorrect answer — the lock held.")
            return redirect(back_url)
        mark_unlocked(request, ProtectionAccessLog.TARGET_CENSUS, census.pk)
        messages.success(request, "Authenticated — Census unlocked.")
        return redirect(back_url)

    protection = (request.POST.get("protection") or "none").strip()
    if protection not in {choice[0] for choice in GeneratedCharacter.PROTECTION_CHOICES}:
        protection = GeneratedCharacter.PROTECTION_NONE

    puzzle_prompt = (request.POST.get("secret_puzzle_prompt") or "").strip()
    answer = (request.POST.get("secret_answer") or "").strip()

    census.protection = protection
    census.save(update_fields=["protection", "updated_at"])

    if protection == GeneratedCharacter.PROTECTION_SECRET:
        set_secret(census, puzzle_prompt, answer)
        messages.success(request, f"Secret lock armed for {census.character_name}.")
    else:
        clear_secret(census)
        messages.success(request, f"Protection set to {protection}.")
    return redirect(back_url)


def census_export(request, pk: int):
    """Export an accessible EclipsePhaseCensus in Markdown, HTML, or JSON format."""
    census = _get_accessible_census(request, pk=pk)
    fmt = (request.GET.get("format") or "md").strip().lower()
    include_unanswered = _truthy_param(request.GET.get("include_unanswered"))

    if fmt == "json":
        payload = export_census_json(census)
        resp = JsonResponse(payload, json_dumps_params={"indent": 2, "ensure_ascii": False})
        resp["Content-Disposition"] = f'attachment; filename="{census.slug}-census.json"'
        return resp
    if fmt == "html":
        html_text = export_census_html(census, include_unanswered=include_unanswered)
        resp = HttpResponse(html_text, content_type="text/html; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{census.slug}-census.html"'
        return resp
    md_text = export_census_markdown(census, include_unanswered=include_unanswered)
    resp = HttpResponse(md_text, content_type="text/markdown; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{census.slug}-census.md"'
    return resp


@require_http_methods(["GET", "POST"])
def character_review_by_id(request, pk: int):
    """Public read-only publication surface for a completed, public_view sheet.

    SCP-style publication page: Core — Character (sheets, timeline, reputations)
    with secret/ST-only protection honored, plus the walkthrough history.
    Unclaimed, draft, or non-public sheets never appear here.
    """
    character = get_object_or_404(
        GeneratedCharacter.objects.select_related("user", "dossier"),
        pk=pk,
    )
    viewer = request.user if request.user.is_authenticated else None
    is_owner = viewer is not None and viewer.pk == character.user_id
    if character.user_id is None:
        # Unclaimed records never appear on shared/public surfaces.
        raise Http404("Sheet is private.")
    if not character.public_view and not is_owner:
        raise Http404("Sheet is private.")
    if character.status != GeneratedCharacter.STATUS_COMPLETED and not is_owner:
        raise Http404("Sheet is private.")

    review_url = reverse("spacemarches:character_review_by_id", kwargs={"pk": character.pk})

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "unlock_character":
            answer = (request.POST.get("answer") or "").strip()
            if verify_secret(character, answer):
                mark_unlocked(request, ProtectionAccessLog.TARGET_CHARACTER, character.pk)
                log_protection_access(
                    target_kind=ProtectionAccessLog.TARGET_CHARACTER,
                    target_pk=character.pk,
                    owner=character.user,
                    viewer=viewer,
                    protection_type=GeneratedCharacter.PROTECTION_SECRET,
                    note="Secret unlocked",
                )
                return redirect(review_url)
            messages.error(request, "Incorrect answer — the lock held.")
            return redirect(review_url)
        if character.dossier_id:
            # Hidden sub-sheet overlays unlock through the dossier's cipher path.
            handled = handle_bucket_unlock_post(request, character.dossier, redirect_to=review_url)
            if handled is not None:
                return handled
        return redirect(review_url)

    protection = protection_state(character, request, viewer=viewer)
    if (
        protection["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY
        and protection["unlocked"]
        and not is_owner
    ):
        log_protection_access(
            target_kind=ProtectionAccessLog.TARGET_CHARACTER,
            target_pk=character.pk,
            owner=character.user,
            viewer=viewer,
            protection_type=GeneratedCharacter.PROTECTION_ST_ONLY,
            note="Publication view",
        )

    siblings = []
    if character.dossier_id:
        siblings = list(
            character.dossier.generated_characters.exclude(pk=character.pk)
            .filter(
                status=GeneratedCharacter.STATUS_COMPLETED,
                public_view=True,
                user__isnull=False,
            )
            .order_by("character_name")
        )

    # The card is a format and the location chooses its kind (D102): the review page hands it
    # everything. A **locked** record keeps the publication -- the stored summary -- so filling from
    # the record can never widen what a sealed sheet shows.
    summary = summary_for_export(character) if protection.get("unlocked") else (character.summary or {})
    statuses = []
    if character.status == GeneratedCharacter.STATUS_COMPLETED:
        statuses.append("Completed")
    elif character.status == GeneratedCharacter.STATUS_DRAFT:
        statuses.append("Draft")
    statuses.append("Public Review")

    return render(
        request,
        "spacemarches/character_review.html",
        {
            "character": character,
            "owner": character.user,
            "dossier": character.dossier,
            "siblings": siblings,
            "summary": summary,
            "card": card_payload(summary, "full"),
            "rep_scores": summary.get("reputations") or {},
            "rep_items": [{"key": k, "value": v} for k, v in (summary.get("reputations") or {}).items()],
            "notes": character.notes or "",
            # Rendered for a panel that prints "History & Events" as its own heading, so the
            # document's duplicate of that heading is dropped at this boundary and nothing else is
            # (the helper also marks the sanitized HTML safe -- printing it plainly is correct).
            "notes_html": ""
            if protection["locked"]
            else render_markdown_document_safe(
                character.notes or "", without_title="History & Events"
            ),
            # Hidden sub-sheets: sealed ones arrive as stubs (no label, no payload).
            "overlays": character_overlays_payload(character, request, viewer)["overlays"],
            "protection": protection,
            "is_owner": is_owner,
            "is_anonymous": not request.user.is_authenticated,
            "review_url": review_url,
            "statuses": statuses,
            "source_label": character.get_source_system_display(),
            # No attribution here on purpose. This page publishes a character, not the
            # questionnaire or the census, and their notice credits people who had no part
            # in it. Whatever credit a publication owes (EP2E/MeshNet reference data is
            # CC BY-NC-SA 4.0 per spacemarches/fixtures/ATTRIBUTION.md) is its own decision, to be
            # made deliberately rather than inherited from whichever schema was closest.
        },
    )


@require_http_methods(["GET", "POST"])
def census_review(request, pk: int):
    """Public read-only review surface for a shared EclipsePhaseCensus, honoring protection locks."""
    census = get_object_or_404(
        EclipsePhaseCensus.objects.select_related("user", "dossier", "character"),
        pk=pk,
    )
    viewer = request.user if request.user.is_authenticated else None
    is_owner = viewer is not None and viewer.pk == census.user_id
    if census.user_id is None:
        # Unclaimed censuses never appear on shared/public surfaces.
        raise Http404("Eclipse Phase Census is private.")
    if not census.public_view and not is_owner:
        raise Http404("Eclipse Phase Census is private.")

    review_url = reverse("spacemarches:census_review", kwargs={"pk": census.pk})
    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "unlock_census":
            answer = (request.POST.get("answer") or "").strip()
            if verify_secret(census, answer):
                mark_unlocked(request, ProtectionAccessLog.TARGET_CENSUS, census.pk)
                log_protection_access(
                    target_kind=ProtectionAccessLog.TARGET_CENSUS,
                    target_pk=census.pk,
                    owner=census.user,
                    viewer=viewer,
                    protection_type=GeneratedCharacter.PROTECTION_SECRET,
                    note="Secret unlocked",
                )
                return redirect(review_url)
            messages.error(request, "Incorrect answer — the lock held.")
            return redirect(review_url)
        return redirect(review_url)

    census_protection_state = protection_state(census, request, viewer=viewer)
    if (
        census_protection_state["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY
        and census_protection_state["unlocked"]
        and not is_owner
    ):
        log_protection_access(
            target_kind=ProtectionAccessLog.TARGET_CENSUS,
            target_pk=census.pk,
            owner=census.user,
            viewer=viewer,
            protection_type=GeneratedCharacter.PROTECTION_ST_ONLY,
            note="Census review view",
        )

    stats = compute_census_stats(census)
    grouped_chapters = []
    if not census_protection_state["locked"]:
        all_qs = get_all_census_questions(
            include_sexuality=bool(census.show_sexuality_sections),
            include_appendix=bool(census.show_sensitive_appendix),
            answerable_only=True,
        )
        nodes = _build_census_question_nodes(census, all_qs)
        answered_nodes = [n for n in nodes if n["is_answered"]]
        for ch in stats["chapters"]:
            if ch["is_appendix"] and not census.show_sensitive_appendix:
                continue
            ch_nodes = [n for n in answered_nodes if n["chapter_id"] == ch["id"]]
            if ch_nodes:
                grouped_chapters.append({"chapter": ch, "nodes": ch_nodes})

    meta = get_census_meta()
    return render(
        request,
        "spacemarches/census_review.html",
        {
            "census": census,
            "census_protection": census_protection_state,
            "stats": stats,
            "grouped_chapters": grouped_chapters,
            "meta": meta,
            "review_url": review_url,
            "dossier_hub_url": _dossier_hub_link(request, census.dossier_id),
            "attribution_notice": get_census_attribution(),
            "rendered_attribution": mark_safe(render_markdown_inline_safe(get_census_attribution())),
            "rendered_source_credits": mark_safe(render_markdown_inline_safe(meta.get("source_credits") or "")),
        },
    )


@require_POST
def census_delete(request, pk: int):
    """Delete an owned Eclipse Phase Census."""
    census = _get_accessible_census(request, pk=pk)
    name = census.character_name
    census.delete()
    messages.info(request, f"Removed Census '{name}'.")
    return redirect("spacemarches:census_list")


# --------------------------------------------------
# SCP-style dossier bucket API (clearance-filtered JSON)
# --------------------------------------------------


@require_http_methods(["GET", "POST"])
def api_dossier_bucket(request, pk: int):
    """Return the dossier bucket JSON for this viewer, with sealed blocks stripped.

    GET  - sections / timeline / secret overlays the viewer actually cleared.
    POST - submit ``action=cipher`` with ``target_kind`` + ``target_pk`` + ``answer``
           to try a bypass cipher (owner, ST, rep and cipher paths are all resolved
           server-side; the answer hash never leaves Django).

    Unclaimed dossiers are never served here, and unpublished blocks stay owner-only.
    """
    dossier = get_object_or_404(
        CharacterDossier.objects.select_related("user"),
        pk=pk,
    )
    viewer = request.user if request.user.is_authenticated else None
    is_owner = viewer is not None and dossier.user_id is not None and dossier.user_id == viewer.pk
    if dossier.user_id is None and not is_owner:
        # Unclaimed dossiers live only inside their own session-bound surfaces.
        raise Http404("Dossier is private.")

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action != "cipher":
            return JsonResponse({"error": "Unsupported action."}, status=400)
        target_kind = (request.POST.get("target_kind") or "").strip()
        target_pk = (request.POST.get("target_pk") or "").strip()
        answer = (request.POST.get("answer") or "").strip()
        # target_kind is a slug such as "dossier_section"; only target_pk must be numeric.
        # ``isdecimal`` for the reason the situation page's reveal guard gives: ``isdigit`` accepts
        # characters ``int`` refuses, and ``int`` is the next line.
        if not target_pk.isdecimal():
            return JsonResponse({"error": "target_pk must be numeric."}, status=400)
        target = _bucket_target(dossier, target_kind, int(target_pk))
        if target is None:
            return JsonResponse({"error": "Block not found in this bucket."}, status=404)
        if submit_cipher(target, request, viewer, answer):
            return JsonResponse(
                {
                    "status": "unlocked",
                    "target_kind": target_kind,
                    "target_pk": int(target_pk),
                    "bucket": bucket_payload(
                        dossier,
                        request,
                        viewer,
                        render=render_markdown_safe,
                    ),
                }
            )
        return JsonResponse({"status": "sealed", "error": "Incorrect cipher — the lock held."}, status=403)

    return JsonResponse(
        bucket_payload(dossier, request, viewer, render=render_markdown_safe)
    )


def _bucket_target(dossier: CharacterDossier, target_kind: str, target_pk: int):
    """Resolve a gated block inside a bucket by kind + pk (never crosses dossiers)."""
    if target_kind == ProtectionAccessLog.TARGET_DOSSIER_SECTION or target_kind == "section":
        return dossier.sections.filter(pk=target_pk).first()
    if target_kind == ProtectionAccessLog.TARGET_TIMELINE_EVENT or target_kind == "timeline":
        return dossier.timeline_events.filter(pk=target_pk).first()
    if target_kind == ProtectionAccessLog.TARGET_SECRET_OVERLAY or target_kind == "overlay":
        return dossier.secret_overlays.filter(pk=target_pk).first()
    return None


@require_http_methods(["GET"])
def api_character_secret_overlays(request, pk: int):
    """Cleared secret overlays for one character sheet (sealed ones returned as stubs).

    This is the projection a sheet endpoint should hand to MeshNet: the browser
    only ever receives overlays the viewer earned, hacked, or owns.
    """
    character = get_object_or_404(
        GeneratedCharacter.objects.select_related("user", "dossier"),
        pk=pk,
    )
    viewer = request.user if request.user.is_authenticated else None
    is_owner = viewer is not None and character.user_id is not None and character.user_id == viewer.pk
    is_st = bool(viewer is not None and getattr(viewer, "is_st", False))
    is_public = bool(
        character.user_id is not None
        and character.public_view
        and character.status == GeneratedCharacter.STATUS_COMPLETED
    )
    # Same audience as the publication page: owner, Storyteller, or a published sheet.
    if not (is_owner or is_st or is_public):
        raise Http404("Sheet is private.")
    return JsonResponse(character_overlays_payload(character, request, viewer))


@require_http_methods(["GET", "POST"])
def api_character_sheet(request, pk: int):
    """The one endpoint an embedded sheet may read from — and save to.

    MeshNet narrowed to a component means it no longer owns the data: it asks here
    and renders what comes back. Sealed overlays arrive as stubs, the editable
    document only ever travels to the sheet's owner, and a viewer with no claim on
    the sheet at all gets a 404 rather than a redacted record that still confirms it
    exists.

    A POST is a save: the body is the sheet document the component is holding, and
    ``save_sheet_document`` decides whether this viewer may write it. Django then
    answers with the *fresh* payload, so the component adopts what the server
    actually stored instead of keeping its own optimistic copy. CSRF applies as it
    does to every other POST in the project.
    """
    character = get_object_or_404(
        GeneratedCharacter.objects.select_related("user", "dossier"),
        pk=pk,
    )
    viewer = request.user if request.user.is_authenticated else None
    changes: list | None = None

    if request.method == "POST":
        try:
            submitted = json.loads(request.body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"error": "Sheet body must be JSON."}, status=400)
        # Accept either the document on its own or the whole payload echoed back.
        if isinstance(submitted, dict) and isinstance(submitted.get("document"), dict):
            submitted = submitted["document"]
        try:
            _saved, changes = save_sheet_document(character, request, viewer, submitted)
        except SheetNotVisible as err:
            raise Http404(str(err))
        except SheetNotEditable as err:
            return JsonResponse({"error": str(err)}, status=403)
        except ValueError as err:
            return JsonResponse({"error": str(err)}, status=400)
        character.refresh_from_db()

    try:
        payload = sheet_embed_payload(character, request, viewer)
    except SheetNotVisible as err:
        raise Http404(str(err))

    if payload["clearance"]["protection"] == GeneratedCharacter.PROTECTION_ST_ONLY and not payload["clearance"]["is_owner"]:
        log_protection_access(
            target_kind=ProtectionAccessLog.TARGET_CHARACTER,
            target_pk=character.pk,
            owner=character.user,
            viewer=viewer,
            protection_type=GeneratedCharacter.PROTECTION_ST_ONLY,
            note="Embedded sheet read",
        )
    if changes is not None:
        # What this save actually changed, as paths with both sides of the change:
        # the raw material a timeline classifies into events.
        payload["changes"] = changes
        payload["revision"] = (payload.get("document") or {}).get("revision")
    return JsonResponse(payload)


# --------------------------------------------------------------------------------------------
# The play layer: where play happens, and the roller that records the tests made in it.
# --------------------------------------------------------------------------------------------


def _readable_situation_or_404(request, pk):
    """A situation this viewer may open, or nothing to see.

    Not ownership: the table's staff read every situation, and a player reads the scene they are
    in. Everyone else gets a 404 rather than a 403, because a refusal that admits there is
    something here is itself a disclosure -- and the section is not a door being held shut, it is
    a room they have no part in.
    """
    situation = get_object_or_404(
        Situation.objects.select_related("parent", "created_by"), pk=pk
    )
    if not situation_service.may_read(request.user, situation):
        raise Http404("A situation is between the people who were in it.")
    return situation


@login_required
def situation_list(request):
    """Every situation this viewer may read, with what is happening inside it."""
    situations = list(
        situation_service.readable_situations(request.user)
        .select_related("parent", "created_by")
        .annotate(test_count=Count("tests"))
        .order_by("-updated_at")
    )
    active = [situation for situation in situations if situation.status == Situation.STATUS_ACTIVE]
    wrapped = [situation for situation in situations if situation.status != Situation.STATUS_ACTIVE]
    return render(
        request,
        "spacemarches/situation_list.html",
        {
            "groups": [
                {"heading": "Active", "rows": active, "note": ""},
                {
                    "heading": "Wrapped",
                    "rows": wrapped,
                    "note": (
                        "Wrapping commits what happened and keeps it readable. Nothing here is "
                        "deleted."
                    ),
                },
            ],
            "total": len(situations),
            "is_storyteller_view": roles.runs_the_play_layer(request.user),
        },
    )


def _roll_from_form(request, situation):
    """One submitted roll, read as sources rather than as a target.

    Raises ``roll_service.TestNotRecordable`` for anything that cannot be resolved honestly: an
    unknown participant, a target that is not a number, nobody named as the roller. The view
    shows the refusal instead of writing a row, because a number nobody chose is worse than no
    number at all.
    """
    data = request.POST
    participant = None
    raw_participant = (data.get("participant") or "").strip()
    if raw_participant:
        try:
            participant_pk = int(raw_participant)
        except (TypeError, ValueError):
            raise roll_service.TestNotRecordable("That is not anyone in this situation.")
        participant = (
            situation.participants.filter(pk=participant_pk).select_related("character").first()
        )
        if participant is None:
            # A participant of another situation is not a participant of this one, and a test
            # recorded in this situation has to be somebody who was in it.
            raise roll_service.TestNotRecordable("That is not anyone in this situation.")

    # A base named from a sheet. The key is "<participant_pk>:<label>" and the label is a *name*:
    # the number is resolved below, by the sheet's own reader, so the form never states the base it
    # wants recorded. Only the first colon separates, so a name that contains one survives.
    source_option = None
    raw_source = (data.get("base_source") or "").strip()
    if raw_source:
        source_pk, _, source_label = raw_source.partition(":")
        if not source_pk.strip().isdecimal():
            raise roll_service.TestNotRecordable("That is not a base from a sheet.")
        source_who = (
            situation.participants.filter(pk=int(source_pk.strip()))
            .select_related("character")
            .first()
        )
        if source_who is None or source_who.character is None:
            raise roll_service.TestNotRecordable("That is not anyone in this situation.")
        if participant is not None and participant.pk != source_who.pk:
            # Two different people named in one roll is a question this form cannot answer, and
            # guessing which one was meant is how the wrong sheet gets rolled.
            raise roll_service.TestNotRecordable(
                "That base belongs to someone else in the cast. Pick one of them and roll again."
            )
        participant = source_who
        # D119: the table is read here and passed in, the way every other sheet renderer does
        # (table_design_names's own rule). One query, and only when a source was actually named.
        names = table_design_names()
        source_option = sheet_stat_service.option_for(
            participant.character, source_label, names=names
        )
        if source_option is None:
            reason = sheet_stat_service.no_options_reason(participant.character, names=names)
            raise roll_service.TestNotRecordable(
                f"This sheet does not offer {source_label.strip()!r} to roll against. {reason}".strip()
            )

    character = participant.character if participant is not None else None
    actor_label = (data.get("actor_label") or "").strip()
    if not actor_label and participant is not None:
        actor_label = participant.label
    if character is None and not actor_label:
        raise roll_service.TestNotRecordable(
            "Name who is rolling, or pick them from the cast list."
        )

    if source_option is not None:
        # The sheet's number, not the form's. A form that states its own base is a client
        # computing a target, whatever the field is called.
        base_points = source_option.base
    else:
        raw_base = (data.get("base_points") or "").strip()
        try:
            base_points = int(raw_base) if raw_base else 0
        except (TypeError, ValueError):
            raise roll_service.TestNotRecordable(
                f"The base number has to be a whole number, not {raw_base!r}."
            )

    posted_type = (data.get("test_type") or "").strip()
    if source_option is not None and posted_type in {"", TestRecord.TEST_TYPE_OTHER}:
        # "Other" is the form's way of not saying. A source knows what it is, so it says; a posted
        # type that says something else is the storyteller's word and is left alone.
        posted_type = (
            TestRecord.TEST_TYPE_APTITUDE
            if source_option.kind == sheet_stat_service.KIND_APTITUDE
            else TestRecord.TEST_TYPE_SKILL
        )

    return roll_service.roll_and_record(
        character=character,
        situation=situation,
        actor_label=actor_label,
        test_type=(posted_type or TestRecord.TEST_TYPE_OTHER),
        # Who may read the number. The service refuses a word it does not know rather than
        # storing the roll as public because the form said something undefined.
        visibility=(data.get("visibility") or TestRecord.VISIBILITY_GM_AND_ROLLER),
        # A roll that named a source is named after it unless the storyteller said otherwise:
        # the sheet's own word for the thing is a name from data, and the row keeps it.
        label=(data.get("label") or "").strip()
        or (source_option.label if source_option is not None else ""),
        base_points=base_points,
        modifiers=roll_service.parse_modifier_lines(data.get("modifiers") or ""),
        defaulting=bool(data.get("defaulting")),
        in_fiction_time=data.get("in_fiction_time") or "",
        actor=request.user,
    )


def _wrap_outcomes_from_form(request, situation):
    """One durable outcome per participant, read out of the wrap form's per-participant selects.

    A participant left on "nothing" is simply absent from the list, which is how "came through
    unscathed" is said: their sheet is not touched, and the wrap does not pretend otherwise. The
    scene's own clock label is handed over as the authored `since`, because a durable state that
    came out of a scene began at the scene's time rather than at the table's.
    """
    outcomes = []
    for who in situation.participants.all():
        slug = (request.POST.get(f"outcome-{who.pk}") or "").strip()
        if slug:
            outcomes.append(
                ParticipantOutcome(who, condition=slug, since=situation.clock_label or "")
            )
    return outcomes


def _wrap_rows(situation, submitted):
    """The wrap form's rows, with what was chosen still chosen after a refusal.

    A refusal has to hand back what was typed, the same courtesy the roller gets: the likeliest
    refusal here is a date that is not a date, and making the table re-pick every participant
    because of it would be the surface punishing them for its own refusal. The template cannot look
    up ``outcome-<pk>`` by name, so the choice is read here, where the pk is a variable, and each
    option is told whether it is the one that was picked.
    """
    rows = []
    for who in situation.participants.all():
        chosen = ((submitted or {}).get(f"outcome-{who.pk}") or "").strip()
        rows.append(
            {
                "participant": who,
                "conditions": [
                    {"condition": condition, "chosen": condition.slug == chosen}
                    for condition in durable_conditions()
                ],
            }
        )
    return rows


def _wrap_date_from_form(request):
    """The authored in-fiction date a wrap's anchors sit at, or a refusal for a date that is not one.

    Blank is legal and means undated -- the rail has a place for a line nobody has dated. Junk is
    not silently read as blank: a wrap that wrote an anchor at no date because the form said
    "sometime" would be the surface deciding what the fiction meant.
    """
    raw = (request.POST.get("occurred_on") or "").strip()
    if not raw:
        return None
    parsed = parse_date(raw)
    if parsed is None:
        raise wrap_service.WrapRefused(f"'{raw}' is not a date.")
    return parsed


def _wrap_message(report) -> str:
    """What to tell the table about a wrap that happened."""
    rows = report["conditions"]
    if not rows:
        return "The situation is wrapped. Nobody's sheet changed, which is a thing a wrap can say."
    names = ", ".join(row["character"].character_name for row in rows)
    return f"The situation is wrapped, and {names} moved on the sheet."


@login_required
def situation_detail(request, pk):
    """A situation: its cast, the rolls made in it, and the roller that makes more."""
    situation = _readable_situation_or_404(request, pk)
    is_storyteller = roles.runs_the_play_layer(request.user)

    error = ""
    if request.method == "POST":
        if not is_storyteller:
            # The roller is the table's instrument. A player rolling their own numbers is the
            # next question, not this one, and it must not arrive here by accident. Revealing is
            # the storytellers' for the same reason: it is a decision about the table, not a
            # decision about oneself.
            raise Http404("The play layer's controls are the storyteller's seat.")

        action = (request.POST.get("action") or "").strip()
        if action in {"reveal", "hide"}:
            # A pk that is not a number is not a participant either, and filtering on it raises
            # inside the ORM: a 500 where this view promises a 404.
            #
            # ``isdecimal`` rather than ``isdigit``: ``isdigit`` is also true for characters
            # ``int`` refuses ("①", "²"), which is the same 500 one step further in. Every guard of
            # this shape in the app asks the same question, so the word is the same in all of them.
            raw_participant = (request.POST.get("participant") or "").strip()
            who = (
                situation.participants.filter(pk=raw_participant).first()
                if raw_participant.isdecimal()
                else None
            )
            if who is None:
                raise Http404("No such participant in this situation.")
            situation_service.set_revealed(who, revealed=action == "reveal")
            messages.success(
                request,
                f"{who.label} is now shown to the table."
                if action == "reveal"
                else f"{who.label} is hidden again.",
            )
            return redirect("spacemarches:situation_detail", pk=situation.pk)
        if action == "wrap":
            try:
                report = wrap_service.wrap_situation(
                    situation,
                    actor=request.user,
                    request=request,
                    outcomes=_wrap_outcomes_from_form(request, situation),
                    summary=request.POST.get("summary") or "",
                    occurred_on=_wrap_date_from_form(request),
                )
            except wrap_service.WrapRefused as exc:
                error = str(exc)
            else:
                messages.success(request, _wrap_message(report))
                return redirect("spacemarches:situation_detail", pk=situation.pk)
        else:
            # The roll is the *other* act this page posts, and it is deliberately in an `else`: a
            # refused wrap must not fall through into rolling. It did, once -- a bad date in a
            # wrap form was answered with the roller's complaint and then read the same body as a
            # roll, so a refusal could have written something.
            try:
                record = _roll_from_form(request, situation)
            except roll_service.TestNotRecordable as exc:
                error = str(exc)
            else:
                messages.success(
                    request,
                    f"{record.character or record.actor_label} rolled {record.roll} against "
                    f"{record.target}: {success_test.RESULT_LABELS.get(record.result, record.result)}.",
                )
                # Redirect after writing, so a refresh re-reads the situation instead of rolling
                # the same test a second time.
                return redirect("spacemarches:situation_detail", pk=situation.pk)

    # Who is shown what lives in the service, beside the rule the page itself is read by, so a
    # surface that forgets to filter cannot happen quietly. A player sees their own part and the
    # parts the storytellers have revealed; an extra added quietly stays quiet.
    participants = list(situation_service.cast_for(request.user, situation))
    for who in participants:
        who.is_mine = who.character is not None and who.character.user_id == request.user.pk

    tests = roll_service.visible_tests(request.user, situation)
    for record in tests:
        # The ladder's vocabulary lives in the rules, not in a choices table, so its display
        # name is read from the rules rather than from the model.
        record.result_label = success_test.RESULT_LABELS.get(record.result, record.result)

    # What the roller may be asked to roll *from*: each participant's sheet, read by the sheet's
    # own reader, which knows both stored shapes. A sheet with nothing to offer is listed with the
    # reader's own words for why, and a sheet whose skills are stored by identity is not handed a
    # plausible-looking number in place of the ones it cannot state.
    roll_sources = []
    # D119: one read of the table for the whole panel, passed to every sheet it asks about.
    names = table_design_names()
    for who in participants:
        if who.character is None:
            continue
        options = [
            {"key": f"{who.pk}:{option.label}", "label": option.label, "base": option.base}
            for option in sheet_stat_service.base_options(who.character, names=names)
        ]
        # The count to explain is the rows nothing could name, not the rows stored by identity:
        # D119 made those two different numbers, and 188 of the 191 keyed rows on this box name.
        unresolved = sheet_stat_service.unresolved_skill_count(who.character, names=names)
        if not sheet_stat_service.raw_document(who.character):
            # A character with no sheet at all has nothing to say here; one whose sheet merely
            # cannot state a number is listed below with the reader's own words for why.
            continue
        roll_sources.append(
            {
                "participant": who,
                "options": options,
                "unresolved": unresolved,
                "reason": (
                    sheet_stat_service.no_options_reason(who.character, names=names)
                    if not options
                    else ""
                ),
            }
        )

    return render(
        request,
        "spacemarches/situation_detail.html",
        {
            "situation": situation,
            "roll_sources": roll_sources,
            "chain": roll_service.situation_chain(situation),
            "participants": participants,
            "tests": tests,
            # Nested situations are the storyteller's map: a player reading their own scene has
            # no business walking down into the scene that holds it.
            "children": list(situation.children.all()) if is_storyteller else [],
            "test_types": TestRecord.TEST_TYPE_CHOICES,
            "visibilities": TestRecord.VISIBILITY_CHOICES,
            # What a wrap may commit: the durable vocabulary only, since the service refuses a
            # situational condition and a surface must not offer what the service will not take.
            "wrap_rows": _wrap_rows(situation, request.POST if error else {}),
            "is_storyteller_view": is_storyteller,
            # Handed back what was typed, so a refused roll does not make the table retype it.
            "submitted": request.POST if error else {},
            "error": error,
        },
    )

@login_required
@require_POST
def dossier_relation_add(request, slug: str):
    """Add a typed link from this record to one the reader may name."""
    source = get_object_or_404(CharacterDossier, slug=slug)
    if not may_edit_relations(source, request.user):
        raise Http404
    target_pk = request.POST.get("target", "")
    if not str(target_pk).isdigit():
        return redirect("spacemarches:dossier_hub", slug=slug)
    target = get_object_or_404(CharacterDossier, pk=target_pk)
    if protection_state(target, request, viewer=request.user)["locked"]:
        raise Http404
    try:
        add_relation(
            source=source,
            target=target,
            kind=request.POST.get("kind", ""),
            clearance_kind=request.POST.get("clearance_kind", ""),
            user=request.user,
        )
    except ValueError as err:
        # D86: a refused duplicate used to look identical to a successful add. Say why on
        # the page the redirect lands on, rather than leaving the reader to guess.
        messages.error(request, str(err))
    return redirect("spacemarches:dossier_hub", slug=slug)


@login_required
@require_POST
def dossier_relation_remove(request, slug: str, relation_pk: int):
    dossier = get_object_or_404(CharacterDossier, slug=slug)
    relation = get_object_or_404(DossierRelation, pk=relation_pk)
    try:
        remove_relation(dossier=dossier, relation=relation, viewer=request.user)
    except (PermissionError, ValueError):
        raise Http404
    return redirect("spacemarches:dossier_hub", slug=slug)
