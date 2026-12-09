import os
import time

from repoferry.qtcompat.QtCore import QObject, QStandardPaths, QThreadPool, Signal

from repoferry.core.credentials import load_token
from repoferry.core.engine import MigrationEngine
from repoferry.core.github_api import GitHubClient
from repoferry.core.models import validate_options
from repoferry.core.storage import Store

from .strings import tr
from .workers import AsyncCall, EngineBridge

ROLES = ("source", "dest")
RESUMABLE = ("interrupted", "failed", "cancelled")


def default_dir():
    d = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or os.path.expanduser("~/.repoferry")
    os.makedirs(d, exist_ok=True)
    return d


class AppState(QObject):
    """Single source of truth shared by all pages."""
    accounts_changed = Signal()
    settings_changed = Signal()
    job_state = Signal(str)

    def __init__(self, db_path=None, parent=None):
        super().__init__(parent)
        self.store = Store(db_path or os.path.join(default_dir(), "repoferry.db"))
        self.store.mark_interrupted()
        self.accounts = {r: None for r in ROLES}
        self.bridge = EngineBridge(self)
        self.bridge.received.connect(self._on_event)
        self.async_ = AsyncCall(self)
        self.engine = None
        self.current_job = None
        self.job_status = "idle"

    # settings -----------------------------------------------------------
    def setting(self, key, default=None):
        return self.store.get_setting(key, default)

    def set_setting(self, key, value):
        self.store.set_setting(key, value)
        self.settings_changed.emit()

    # accounts -----------------------------------------------------------
    def connect_account(self, role, token, on_ok=None, on_err=None):
        base = self.setting("api_base", "https://api.github.com")
        retries = int(self.setting("retries", 3))

        def work():
            c = GitHubClient(token, base=base, retries=retries)
            me = c.me()
            return {"login": me["login"], "orgs": [o["login"] for o in c.orgs()], "client": c}

        def ok(acc):
            self.accounts[role] = acc
            self.accounts_changed.emit()
            if on_ok: on_ok(acc)

        self.async_.run(work, ok, on_err)

    def disconnect_account(self, role):
        self.accounts[role] = None
        self.accounts_changed.emit()

    def load_saved_accounts(self):
        for r in ROLES:
            tok = load_token(r)
            if tok:
                self.connect_account(r, tok)

    def client(self, role):
        a = self.accounts.get(role)
        return a["client"] if a else None

    def owners(self, role):
        a = self.accounts.get(role)
        if not a:
            return []
        return [(a["login"], False)] + [(o, True) for o in a["orgs"]]

    # jobs ---------------------------------------------------------------
    def is_running(self):
        return bool(self.engine and self.engine.running)

    def start_migration(self, repos, src_owner, src_is_org, dest_owner, dest_is_org, options):
        if self.is_running():
            raise RuntimeError(tr("A migration is already running."))
        if not (self.client("source") and self.client("dest")):
            raise RuntimeError(tr("Connect both accounts in Settings first."))
        if not repos:
            raise ValueError(tr("Select at least one repository."))
        problems = validate_options(options)
        if problems:
            raise ValueError("; ".join(problems))
        if self.setting("backup_enabled", False):
            try:
                self.backup_now()
            except Exception:
                pass  # a failed backup must not block the migration
        cfg = {"options": sorted(options), "repos": repos, "src_owner": src_owner, "src_is_org": src_is_org,
               "dest_owner": dest_owner, "dest_is_org": dest_is_org}
        job_id = self.store.create_job(src_owner, dest_owner, cfg)
        self._launch(job_id, cfg)
        return job_id

    def resume_job(self, job_id):
        if self.is_running():
            raise RuntimeError(tr("A migration is already running."))
        job = self.store.get_job(job_id)
        if not job or "repos" not in job["config"]:
            raise ValueError(tr("This job cannot be resumed."))
        if not (self.client("source") and self.client("dest")):
            raise RuntimeError(tr("Connect both accounts in Settings first."))
        self._launch(job_id, job["config"])
        return job_id

    def _launch(self, job_id, cfg):
        self.engine = MigrationEngine(self.client("source"), self.client("dest"), self.store, emit=self.bridge.push)
        self.current_job = job_id
        self.engine.start(job_id, cfg["repos"], cfg["dest_owner"], cfg["dest_is_org"], set(cfg["options"]))

    def pause(self):
        if self.engine: self.engine.pause()

    def resume(self):
        if self.engine: self.engine.resume()

    def cancel(self):
        if self.engine: self.engine.cancel()

    def _on_event(self, e):
        if e.get("type") == "state":
            self.job_status = e["state"]
            self.job_state.emit(e["state"])

    # backup -------------------------------------------------------------
    def backup_now(self):
        d = self.setting("backup_dir") or os.path.join(default_dir(), "backups")
        os.makedirs(d, exist_ok=True)
        return self.store.backup(os.path.join(d, time.strftime("repoferry-%Y%m%d-%H%M%S.db")))

    # shutdown -----------------------------------------------------------
    def shutdown(self):
        if self.engine and self.engine.running:
            self.engine.cancel()
            self.engine.join(10)
        QThreadPool.globalInstance().waitForDone(3000)
