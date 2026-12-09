# The sign-in surface

One login for the three front doors (Deadletter Mail, Spacemarches, the forums), and the pages a
reader meets on the way in: sign in, create an account, the Discord door, and the two palm-grease
pages the site used to hand out. Read with `docs/registration-validation.md` (the letters
registration batch this retires) and `docs/account-layout-validation.md` (the one-card layout).

## 1. What exists (verified against the code, 2026-12-10)

**allauth owns the two live pages** (allauth 65.23.0).

| Path | Name | Renders |
|---|---|---|
| `/accounts/login/` | `account_login` (the name `login` also resolves here) | `templates/account/login.html` |
| `/accounts/signup/` | `account_signup` | `templates/account/signup.html` |

Both extend `templates/account/_auth_shell.html`, which declares its own head from
`accounts/theme.py` (attribute, prepaint, stylesheet, palette engine) and says on the card which
palette the page is wearing. `allauth.urls` is included **before** `django.contrib.auth.urls`, so
Django's own `LoginView`/`LoginView`-shaped patterns at the same path never win: the name `login`
still resolves to `/accounts/login/`, and that path is allauth's page. `registration/login.html`
existed for Django's view and **no view renders it** — the old letters login surface, kept in the
tree but unreachable.

**The old letters path.** `accounts.views.register` at `/accounts/register/` (name `register`) with
`templates/registration/register.html` — "Join Deadletter", four privacy paragraphs, a QR
`?source=` code, a view-level rate limit, `participant_status="pending"`, an explicit
`login(request, user, backend=...)`, and a redirect to `/accounts/status/`. Its contract is written
down in `docs/registration-validation.md`.

**Everything that pointed at it** (all via `reverse('register')`): `templates/base.html` (topbar),
`templates/deadletter_info.html` (the Deadletter home page's "Register for an account"),
`templates/people/request_thanks.html` (post-submission prompt), `spacemarches/templates/spacemarches/portal.html`
("Create Account"), `spacemarches/templates/spacemarches/_spacemarches_header.html` (the
Spacemarches header), `spacemarches/views.py` (`register_url` in the portal context), and
`templates/account/login.html` ("Legacy registration").

**The Discord door.** allauth's `discord` provider is configured from `DISCORD_CLIENT_ID` /
`DISCORD_CLIENT_SECRET` (empty in a local checkout). The only door is a plain text link,
`{% provider_login_url 'discord' %}` → `Continue with Discord`, sitting **below** the form on both
pages. `provider_login_url` carries the request's `next` parameter itself, so a board or a sheet
gets its reader back. There is no Discord artwork anywhere in the repo (`static/img` holds one
JPEG).

**Settings that decide the shape of this** (`deadletter_mailproject/settings.py`): `LOGIN_URL =
"/accounts/login/"`, `LOGIN_REDIRECT_URL = "/letters/desk/"`, `ACCOUNT_SIGNUP_FIELDS =
["username*", "email*", "password1*"]` (no `password2`, no visibility choice),
`ACCOUNT_SIGNUP_REDIRECT_URL` **unset** (so a signup lands on `/letters/desk/`),
`SOCIALACCOUNT_AUTO_SIGNUP = True`, `ACCOUNT_EMAIL_VERIFICATION = "optional"`,
`ACCOUNT_RATE_LIMITS["signup"] = "10/h/ip"`.

**What allauth's signup does not do that the old page did:** set a registration source, offer the
two visibility defaults, or reset privilege fields explicitly (it need not — its form accepts
neither `is_staff` nor `participant_status`, which is why the old form's explicit resets existed).
`User.participant_status` defaults to `"pending"` on the model, so a new account is still pending
either way.

## 2. What is missing precisely

1. **"Sign in to mark" is a dead control.** On the hex canvas an anonymous reader gets
   `<button disabled>Sign in to mark</button>` (`simulspace_hex.html`, `claimButtonHtml`). A
   button that says "sign in" and cannot be pressed is worse than no button: nothing on the page
   offers the door.
2. **The chrome's Register buttons point at the retiring page.** The topbar, the Deadletter home
   page, the Spacemarches header, the portal card, and the post-submission prompt all send a
   reader into the letters registration flow, whose copy talks about letters and privacy staging
   rather than "one login for the three front doors".
3. **The Discord door is a text link, and it is below the form.** A reader who arrives with a
   Discord identity — which is how most Spacemarches players arrive — reads a form first.

## 3. What the data does not support

- **The QR source code has no home on the new page.** allauth's signup form has no `source` field
  and no hook reads `?source=` (that needs a custom adapter). Attribution is dropped, not hidden:
  `docs/registration-validation.md` is the record and this file notes it as a loss.
- **The two visibility defaults.** The old form let a new account choose request/body visibility;
  the new form does not. The model defaults are `public`, and Preferences still changes them.
- **Discord cannot be exercised locally.** With no client id/secret, only the built URL and the
  rendered button can be checked; the OAuth round trip needs real credentials.
- **No Discord asset exists in the repo**, so the mark is either drawn here or fetched (see A4).

## 4. Decisions (closed 2026-12-10, user)

- **A1 — `/accounts/register/` redirects to `/accounts/signup/`.** One registration surface. The
  URL and its name stay (bookmarks, QR links, and every template that reverses `register` keep
  resolving); a signed-in visitor keeps landing on their own status page, which is what the old
  view did. **Losses, on the record:** the `?source=` attribution, the view-level rate limit (the
  allauth `signup` budget replaces it), the choice of visibility defaults at sign-up, and the page's
  copy (kept in §5).
- **A2 — every Register link points at `{% url 'account_signup' %}`**, carrying `?next=` where the
  reader should come back (`account_login`/`account_signup` both honour it). The
  "Legacy registration" line on the sign-in page goes: there is no second door any more.
- **A3 — a new account lands on `/accounts/status/`.** `ACCOUNT_SIGNUP_REDIRECT_URL` is set to that
  path, so the behaviour `docs/registration-validation.md` records ("registration starts pending,
  signs the new account in, and redirects to /accounts/status/") survives the move off the old view.
  Without it, signup falls through to `LOGIN_REDIRECT_URL` (`/letters/desk/`), which is a different
  promise.
- **A4 — the Discord door is a button, above the form.** Discord's blurple, the official mark drawn
  **inline as SVG** next to the wordmark, with an "or" divider under it, on both pages.
  *Licensing decision (required by the house rules before adding third-party artwork):* Discord's
  brand guidelines permit the unaltered mark on a third-party sign-in/OAuth button, which is
  exactly this use; nothing is recoloured, cropped, or animated, and no binary asset is committed —
  the mark is drawn in the template, so the repository carries a path, not a file. If the design
  ever needs a Discord wordmark lockup, that is a fresh decision.
- **A5 — the two retired templates are deleted, their copy kept here.** `registration/register.html`
  and `registration/login.html` no longer describe anything true (one is unreachable, the other is
  about to be). Their text is in §5, which is what "saved for later" means for a future
  Deadletter-specific join page. *(Engineer's call, given A1 and A2.)*
- **A6 — the hex canvas offers the door.** "Sign in to mark" becomes a link to
  `/accounts/login/?next=<the board>`, built in the view (one place computes it) and handed to the
  template, so the JS never assembles a URL. The signed-out reader is sent to sign in and returns
  to the board they were reading.

## 5. The retired copy (saved for later)

`templates/registration/register.html` — the Deadletter letters registration page, retired by A1/A5:

> ## Join Deadletter
>
> Registration starts pending. An organizer must approve your account for participant access. Event
> codes provide attribution only.
>
> Choose defaults for future submissions. Body visibility cannot broaden a restricted request.
> Automated restrictions may narrow visibility.
>
> Under the privacy policy, social addresses and delivery locations require approved-participant or
> authorized organizer access. Website settings cannot prevent people handling printed letters from
> reading, photographing, or sharing them.
>
> Integrated privacy enforcement is still under development. Registration does not mean every
> existing route is protected.
>
> **Create pending account**

`templates/registration/login.html` — the old letters sign-in surface, unreachable since allauth
took the path:

> ## Log in
>
> Sign in to write, carry, and read letters. *(Spacemarches surface: "Sign in to open your
> {{ surface }} dossiers and sheets.")*
>
> **Log in**
>
> New here? Create an account. Registration starts pending organizer approval — signing in is not
> participant approval.

Two lines of that copy still live on pages that render: the Deadletter home page keeps its own
accounts paragraph (`templates/deadletter_info.html`), and the pending-approval sentence is asserted
by `accounts/test_navigation.py`.

## 6. What will pin it

- `/accounts/register/` answers 302 to `/accounts/signup/` for an anonymous visitor, and to
  `/accounts/status/` for a signed-in one; nothing that reverses `register` breaks.
- A signup through `/accounts/signup/` creates a **pending** account, signs it in, and lands it on
  `/accounts/status/`; `is_staff`/`is_superuser`/`is_collaborator` stay false and no privilege field
  is accepted.
- Every Register link in the chrome resolves to `/accounts/signup/`, and the sign-in page has no
  link to the retired page.
- The sign-in and sign-up pages carry the Discord door **above** the form, with an `svg` mark, the
  provider URL, and the reader's `next` preserved.
- An anonymous visitor reading a hex canvas is offered a **link** to sign in carrying `next=<board>`
  (never a disabled button), and following it returns to that board after signing in.
- No test or template still names `registration/register.html` or `registration/login.html`.

## 7. As built (2026-12-10)

### What landed

| Decision | Where it went |
|---|---|
| A1 | `accounts/views.py` — `register()` is now two redirects (anonymous → `account_signup`, signed-in → `participant_status`) with the losses named in its docstring; every import the old form needed (`RegistrationForm`, `RegistrationSource`, `transaction`, `login`) is gone from the module. The URL and its name stay, so `accounts/urls.py` is untouched. |
| A2 | `templates/base.html`, `templates/deadletter_info.html`, `templates/people/request_thanks.html`, `spacemarches/templates/spacemarches/portal.html`, `spacemarches/templates/spacemarches/_spacemarches_header.html`, `spacemarches/views.py` (`register_url`, the MeshNet generator's boot payload) all point at `account_signup`. The `Legacy registration` line is off the sign-in page. |
| **A2 amendment (decided while building)** | **No Register link carries `next`.** A3 promises a new account its status page, and allauth honours `next` over `ACCOUNT_SIGNUP_REDIRECT_URL`, so a `?next=` on the *registration* link would quietly overwrite the promise A3 exists to keep. `next` is a sign-in concern: the canvas door (A6) and the chrome's Log in link carry it, the Register links do not. The header's old `?next={{ request.get_full_path }}` was dropped for the same reason. |
| A3 | `settings.py` — `ACCOUNT_SIGNUP_REDIRECT_URL = "/accounts/status/"`, with the comment explaining that without it signup falls through to `LOGIN_REDIRECT_URL` (`/letters/desk/`), a different promise. |
| A4 | `templates/account/_discord_door.html` (new, included by both pages), the `.ei-discord-btn` / `.ei-auth-or` rules in `templates/account/_auth_shell.html`. One file, two pages: the door is not written out twice. The Discord mark is the official silhouette path inline, `fill-rule="evenodd"` so the eyes are holes, `currentColor` white on blurple `#5865F2`. No binary asset added. |
| A5 | `templates/registration/register.html` and `templates/registration/login.html` deleted (`git rm`); §5 above keeps both verbatim. `AGENTS.md`'s template-naming section now names the live three. |
| A6 | `spacemarches/hex_views.py` computes `sign_in_url` once in `hex_canvas` (`reverse('account_login') + '?next=' + urlencode(get_full_path())`); `simulspace_hex.html` interpolates it into an `<a>`. `spacemarches/static/spacemarches/spacemarches-theme.css` gained `a.sm-btn` alongside `button.sm-btn` — the shared button rule was `button.sm-btn`, so a link-styled-as-button was unstyled until the selector named both (one rule, not a local copy). |

### Verification

```
manage.py check                                → System check identified no issues (0 silenced)
manage.py makemigrations --check --dry-run     → No changes detected
manage.py test --parallel 4                    → Ran 1466 tests in 296.462s, OK (skipped=1)
```

Neighbourhood runs while building (each the whole module named):

| Run | Result |
|---|---|
| `test accounts.test_navigation accounts.test_registration accounts.test_account_layout letters.test_privacy_intake` | Ran 39 tests in 6.475s, OK |
| `test accounts.test_hardening accounts.test_auth_theme accounts.test_deadletter_palette` | Ran 31 tests in 4.986s, OK |
| `test spacemarches.test_hex_edit` | Ran 44 tests in 70.134s, OK |
| `test spacemarches.test_hex_layout spacemarches.test_hex_bingo spacemarches.test_hex_edit` (before the two door tests) | Ran 171 tests in 72.901s, OK |

What pins each promise:

- **A1** — `test_registration.py::test_the_retired_path_sends_readers_to_the_one_signup_page`
  (GET **and** POST redirect to `account_signup`; a signed-in reader still gets `participant_status`),
  plus `SignInDoorTests::test_no_template_reverses_the_retired_path`, which walks
  `templates/` and `spacemarches/templates/` and fails if any file still says `{% url 'register' %}`,
  and `test_the_retired_templates_are_gone`, which asks the loader for each deleted template and
  expects `TemplateDoesNotExist`.
- **A3** — `test_registration_is_pending_and_ignores_privilege_fields` (302 to `/accounts/status/`,
  `participant_status == 'pending'`, no privilege field accepted, signed in),
  `test_the_signup_budget_is_the_rate_limit_that_replaced_the_old_one` (asserts
  `ACCOUNT_RATE_LIMITS['signup'] == '10/h/ip'`, `ACCOUNT_SIGNUP_REDIRECT_URL == '/accounts/status/'`,
  and that the old `registration` entry is gone).
- **A4** — `SignInDoorTests::test_the_discord_door_is_a_button_above_the_form_on_both_pages`
  (anchor index < `<form` index on both pages, `<svg>` inside the anchor, provider id in the href),
  and `test_the_discord_door_keeps_the_reader_next` (the door's href carries the request's `next`,
  decoded before comparing).
- **A5** — the two loader tests above; `accounts.test_account_layout` now walks `('login',
  'account_signup')` for both the one-card and the invalid-form assertions, and
  `accounts.test_deadletter_palette`'s `PALETTE_PAGES` says `account_signup` (the page that renders
  the palette is the signup page, because the register path no longer renders anything).
- **A6** — `HexCanvasSignInDoorTests` in `spacemarches/test_hex_edit.py`: no
  `disabled>Sign in to mark` anywhere in the page, `sign_in_url` starts with
  `/accounts/login/?next=`, contains the board code, and the rendered HTML holds exactly
  `href="<sign_in_url>"` — the view's bytes, not something the JS built.

### Browser check

Done against a **second dev server on `localhost:8012`**: the pane's own browser already had a
session on `127.0.0.1:8011`, and a different origin gets no cookie from it, so this check was
anonymous **without signing the user out** of their own session. Observed in the DOM (screenshots
are not readable in this session, so every claim below is a DOM or computed-style reading):

- **`/accounts/login/`** — `a.ei-discord-btn` before `form`; `href=/accounts/discord/login/`;
  `getComputedStyle` → `background-color: rgb(88, 101, 242)` (#5865F2) and `display: flex`;
  `svg[viewBox="0 0 127.14 96.36"]` with `path[fill-rule=evenodd]`, 21px wide; divider text `OR`;
  `Legacy registration` absent; one `main .ei-auth-card`; `h1` “Sign In”.
- **`/accounts/signup/?next=/spacemarches/hex/XY8KOG/`** — door before the form; the door's own
  `href` ends `?next=%2Fspacemarches%2Fhex%2FXY8KOG%2F`; the form's fields are exactly
  `csrfmiddlewaretoken, username, email, password1, next` (no `source`, no visibility); submit says
  “Create Account”.
- **The canvas** (scratch board `XY8KOG`, R5, 91 tiles, anonymous): the board the reader sees is the
  **JS-drawn** one — `renderBoard(boardData)` runs at the end of the template's IIFE and replaces the
  server SVG — so this is a check of the D19/D20 mirror, not just of the server renderer:
  `Green-B` reads **“Trace & / Counter-Hack / an Intruder”** on three lines (the bug report's
  example used to render `Trace & Co…` on one), the 68-character custom title reads three lines with
  only the last ending `…`, and “Mesh Node” stays one line at font 9. Geometry: cell
  `size ≈ 36.9`, selector baseline `cy − 12.54` (= `size · COORD_OFFSET`), first label line at
  `cy − 8.76` — i.e. `size·(−0.34) + 7·0.25 + 2.0`, a **3.74px** gap under the selector's own
  descent (1.75) plus the 2px gap D20 specifies.
- **The drawer**, tile `Green-B`: **no buttons at all** in `.hex-drawer-foot`, and
  `<a href="/accounts/login/?next=%2Fspacemarches%2Fhex%2FXY8KOG%2F">Sign in to mark</a>`.
  Following it lands on `/accounts/login/?next=%2F…` with `input[name=next]` =
  `/spacemarches/hex/XY8KOG/` and the Discord door carrying the same `next` — so the return trip
  after signing in is wired end to end.
- **The chrome**: the anonymous header now shows `Register → /accounts/signup/` and
  `Log in → /accounts/login/?next=/spacemarches/hex/XY8KOG/`.

### Not done, deliberately

- **The OAuth round trip** needs real `DISCORD_CLIENT_ID` / `DISCORD_CLIENT_SECRET`; with both unset
  locally only the built URL and the rendered button can be checked (§3 above). What the door does
  after Discord answers is allauth's code, unchanged by this work.
- **A visual/design review of the mark.** The path is the official Discord silhouette and the layout
  is flex + blurple as specified, but nobody has *looked* at it on screen in this session: screenshots
  are not readable here. Worth one glance on `/accounts/login/` before this goes public.
- **`?source=` attribution.** Recorded as a loss in A1, not hidden: no adapter was written.
