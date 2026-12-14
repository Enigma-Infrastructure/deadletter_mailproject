"""The deploy script, pinned (`deploy.sh`).

The script is production infrastructure that lives **outside the checkout** on the server
(`/home/enigma/app/deploy.sh`), with the repository's copy as its source. That means a change here
does not reach production until it is copied by hand, which is the rule `docs/README.md` records --
and it also means nothing on the server will catch a regression introduced here. These pins are that
catch.

Two of them are about the failure this script can cause *silently*, which is why they are worth
having at all:

* `manage.py` falls back to the **development** settings when `DJANGO_SETTINGS_MODULE` is unset, and
  the development settings hard-code sqlite at `BASE_DIR/db.sqlite3` and ignore `DJANGO_DB_*`
  entirely. A deploy that ran with the wrong settings would open a fresh, empty database inside the
  checkout and serve it, while every step below reported success. The systemd units load the same
  `.env`, so a `.env` missing the line would start the running application the same way.
* Nothing that writes **authored content** runs from a deploy. This script runs after every pull,
  so a seed in it would load content on each deploy -- an editorial decision made once, silently, as
  a side effect of shipping code. It matters because all five `seed_*` commands use
  `update_or_create` in their plain form: the risk is not a duplicate row, it is a reset of
  hand-edited titles, descriptions, colours, sort orders, severities, difficulties, rez values,
  prerequisites and `is_active` flags. The seeds are a deliberate act (PRODUCTION_DEPLOYMENT.md,
  section 6). The one command that writes rows and stays is `provision_dossier_hubs`, which has no
  overwrite path at all -- it queries for characters with no hub and creates.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = Path(settings.BASE_DIR) / "deploy.sh"

GOOD_ENV = "\n".join(
    [
        "DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings_production",
        "DJANGO_DEBUG=false",
        "DJANGO_DB_ENGINE=django.db.backends.mysql",
        "DJANGO_DB_NAME=enigma_deadletter",
        "DJANGO_DB_USER=enigma_dlapp",
        "DJANGO_DB_PASSWORD=secret",
        "",
    ]
)


class TheScriptItselfTests(SimpleTestCase):
    """Static: the shape of the script, checked without running it."""

    def setUp(self):
        self.source = SCRIPT.read_text(encoding="utf-8")

    def test_the_deploy_script_loads_no_content(self):
        # This replaces an earlier pin that required every seed line to carry `--create-only`. The
        # decision moved: a deploy that runs after every pull should load no content at all, not
        # load it more carefully. This pin would have caught the seeding either way.
        for line in self.source.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            self.assertNotIn(
                "manage.py seed_",
                stripped,
                "the deploy loads content; the seeds are a manual trigger: %s" % stripped,
            )

    def test_the_hub_repair_stays_in_the_deploy(self):
        # A decision, not an oversight. `provision_dossier_hubs` writes rows, but it derives them
        # from a character that already exists and has no overwrite path, so the gap a deploy could
        # open -- a character with no hub page, which 404s -- is closed by the deploy that opens it.
        self.assertIn("manage.py provision_dossier_hubs", self.source)

    def test_the_settings_are_pinned_to_production(self):
        self.assertIn(
            "DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings_production", self.source
        )

    def test_debug_is_refused(self):
        self.assertIn("DJANGO_DEBUG=true", self.source)

    def test_the_environment_is_validated_before_the_box_is_touched(self):
        # The guard must run before the pull: a deploy that has already fetched and checked out
        # before it discovers the environment is wrong has already changed the box.
        guard = self.source.find("Validating the production environment")
        pull = self.source.find("git fetch origin")
        self.assertNotEqual(guard, -1, "the environment guard is gone")
        self.assertNotEqual(pull, -1, "the pull is gone")
        self.assertLess(guard, pull, "the guard runs after the pull; it should run before it")

    def test_the_backup_is_taken_before_the_migrations(self):
        # A nightly dump is not a pre-deploy one: the deploy runs the host's own backup first.
        backup = self.source.find('"$BACKUP_SCRIPT"')
        migrate = self.source.find("manage.py migrate")
        self.assertNotEqual(backup, -1, "the backup step is gone")
        self.assertNotEqual(migrate, -1, "the migrate is gone")
        self.assertLess(backup, migrate, "the backup must be taken before the migration")
        self.assertNotIn(
            "mysqldump",
            self.source,
            "the deploy script has grown its own dump; the host already has backup.sh",
        )

    def test_the_deploy_script_never_handles_the_database_password(self):
        # The credentials belong to backup.sh (and to the app's own settings), not here.
        self.assertNotIn("DJANGO_DB_PASSWORD", self.source)

    def test_it_restarts_both_units(self):
        self.assertIn("systemctl restart deadletter-web deadletter-discord", self.source)

    def test_the_script_says_it_is_the_source_of_the_running_copy(self):
        # `docs/README.md`: the copy that runs lives outside the checkout, so a pull does not update
        # it. The script has to say so, or the next person deploys a stale one.
        self.assertIn("the copy that runs lives outside the checkout", self.source)


class TheGuardTests(SimpleTestCase):
    """Functional: the guard is run, not asserted about."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bash = shutil.which("bash")
        if not cls.bash:
            raise cls.skipTest("bash is not available on this machine")

    def _run(self, env_lines=None, argument=None):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            (app / "src").mkdir(parents=True)
            if env_lines is not None:
                (app / ".env").write_text(env_lines, encoding="utf-8")
            command = [self.bash, str(SCRIPT)]
            if argument:
                command.append(argument)
            result = subprocess.run(
                command,
                env={**os.environ, "APP_DIR": str(app), "SRC_DIR": str(app / "src")},
                capture_output=True,
                text=True,
                timeout=120,
            )
            return result.returncode, result.stdout + result.stderr

    def test_a_missing_env_stops_the_deploy(self):
        code, output = self._run(env_lines=None)
        self.assertNotEqual(code, 0)
        self.assertIn("not found", output)

    def test_a_settings_module_that_is_not_production_stops_the_deploy(self):
        code, output = self._run(env_lines="DJANGO_DEBUG=false\n")
        self.assertNotEqual(code, 0)
        self.assertIn("must set DJANGO_SETTINGS_MODULE", output)

    def test_debug_true_stops_the_deploy(self):
        code, output = self._run(
            env_lines=GOOD_ENV.replace("DJANGO_DEBUG=false", "DJANGO_DEBUG=true")
        )
        self.assertNotEqual(code, 0)
        self.assertIn("DEBUG=true", output)

    def test_an_unset_database_engine_stops_the_deploy(self):
        code, output = self._run(
            env_lines="\n".join(
                line for line in GOOD_ENV.splitlines() if not line.startswith("DJANGO_DB_ENGINE")
            )
            + "\n"
        )
        self.assertNotEqual(code, 0)
        self.assertIn("DJANGO_DB_ENGINE", output)

    def test_a_valid_environment_is_not_blocked_by_the_guard(self):
        # The guard must refuse the bad and allow the good: a guard that blocks everything is not a
        # guard, it is an outage. This run fails later (there is no git repository in a temporary
        # directory), and that is the point -- it got past the environment.
        code, output = self._run(env_lines=GOOD_ENV)
        self.assertNotIn("ERROR:", output)
        self.assertIn("settings: deadletter_mailproject.settings_production", output)
