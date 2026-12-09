import base64
import os
import subprocess
import tempfile
import threading
import time

from .github_api import GitHubError
from .models import RESOURCE_BY_KEY, Support, validate_options

STAGES = ["repo", "git", "labels", "milestones", "issues", "pulls", "releases", "wiki"]


class Cancelled(Exception):
    pass


class MigrationEngine:
    """Runs a migration job on a background thread. UI-agnostic: talks to the
    outside world only through the `emit(event_dict)` callback."""

    def __init__(self, src, dst, store, emit=None, workdir=None, git_bin="git",
                 src_web="https://github.com", dst_web="https://github.com"):
        self.src, self.dst, self.store = src, dst, store
        self.emit = emit or (lambda e: None)
        self.workdir = workdir or tempfile.gettempdir()
        self.git_bin = git_bin
        self.src_web, self.dst_web = src_web.rstrip("/"), dst_web.rstrip("/")
        self._thread = None
        self._guard = threading.Lock()
        self._gate = threading.Event()
        self._gate.set()
        self._cancel = threading.Event()
        self.job_id = None
        self._done = self._total = 0
        self._started = 0.0

    # ---- public control ------------------------------------------------
    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, job_id, repos, dest_owner, dest_is_org, options):
        problems = validate_options(options)
        if problems:
            raise ValueError("; ".join(problems))
        with self._guard:
            if self.running:
                raise RuntimeError("A migration job is already running.")
            self._cancel.clear(); self._gate.set()
            self._thread = threading.Thread(
                target=self._run, args=(job_id, repos, dest_owner, dest_is_org, set(options)), daemon=True)
            self._thread.start()

    def pause(self):
        self._gate.clear(); self._event("state", state="paused")

    def resume(self):
        self._gate.set(); self._event("state", state="running")

    def cancel(self):
        self._cancel.set(); self._gate.set()

    def join(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    # ---- internals ------------------------------------------------------
    def _event(self, kind, **data):
        data.update(type=kind, job_id=self.job_id, elapsed=time.time() - self._started if self._started else 0)
        self.emit(data)

    def _log(self, level, msg):
        for t in (self.src.token, self.dst.token):
            if t:
                msg = msg.replace(t, "***")
        self.store.add_log(self.job_id, level, msg)
        self._event("log", level=level, message=msg)

    def _checkpoint(self):
        self._gate.wait()
        if self._cancel.is_set():
            raise Cancelled()

    def _enabled_stages(self, opts):
        on = {"repo"}
        if "git_history" in opts: on.add("git")
        for k in ("labels", "milestones", "issues", "pulls", "releases", "wiki"):
            if k in opts: on.add(k)
        return [s for s in STAGES if s in on]

    def _run(self, job_id, repos, dest_owner, dest_is_org, opts):
        self.job_id = job_id
        self._started = time.time()
        stages = self._enabled_stages(opts)
        self._total = len(repos) * len(stages)
        self._done = 0
        self.store.set_job_status(job_id, "running")
        self._event("state", state="running")
        failed = False
        try:
            for r in repos:
                src_owner, name = r["owner"], r["name"]
                key = f"{src_owner}/{name}"
                self._event("repo", repo=key)
                repo_ok = True
                for st in stages:
                    self._checkpoint()
                    if not repo_ok:
                        self.store.set_item(job_id, key, st, "skipped", "repository creation failed")
                        self._advance(key, st); continue
                    ok = self._stage(key, st, lambda st=st: getattr(self, "_s_" + st)(
                        src_owner, name, r, dest_owner, dest_is_org, opts, key))
                    failed |= not ok
                    if st == "repo" and not ok:
                        repo_ok = False
                    self._advance(key, st)
                for k in sorted(opts):
                    info = RESOURCE_BY_KEY.get(k)
                    if info and info.support is Support.UNSUPPORTED:
                        self.store.set_item(job_id, key, k, "unsupported", info.note)
            status = "failed" if failed else "completed"
        except Cancelled:
            status = "cancelled"
            self._log("WARNING", "Migration cancelled by user.")
        except Exception as e:  # unexpected
            status = "failed"
            self._log("ERROR", f"Unexpected error: {e}")
        self.store.set_job_status(job_id, status)
        self._event("state", state=status)

    def _advance(self, repo, stage):
        self._done += 1
        self._event("progress", done=self._done, total=self._total, repo=repo, stage=stage)

    def _stage(self, repo, stage, fn):
        if self.store.item_status(self.job_id, repo, stage) == "done":
            self._log("INFO", f"{repo}: {stage} already done, skipping (resume).")
            return True
        self.store.set_item(self.job_id, repo, stage, "running")
        self._event("stage", repo=repo, stage=stage)
        try:
            detail = fn() or ""
            status = "skipped" if detail.startswith("skipped") else "done"
            self.store.set_item(self.job_id, repo, stage, status, detail)
            self._log("INFO", f"{repo}: {stage} {status}. {detail}")
            self._event("item", repo=repo, stage=stage, status=status, detail=detail)
            return True
        except Cancelled:
            self.store.set_item(self.job_id, repo, stage, "pending", "cancelled")
            raise
        except Exception as e:
            self.store.set_item(self.job_id, repo, stage, "failed", str(e))
            self._log("ERROR", f"{repo}: {stage} failed: {e}")
            self._event("item", repo=repo, stage=stage, status="failed", detail=str(e))
            return False

    # ---- stages ---------------------------------------------------------
    def _s_repo(self, so, name, r, do, is_org, opts, key):
        if self.dst.repo_exists(do, name):
            if "allow_existing" not in opts:
                raise GitHubError(f"Destination {do}/{name} already exists")
            return "reused existing destination"
        self.dst.create_repo(do, is_org, name, r.get("private", True), r.get("description"))
        return "created"

    def _s_git(self, so, name, r, do, is_org, opts, key):
        refspecs = []
        if "branches" in opts: refspecs.append("+refs/heads/*:refs/heads/*")
        if "tags" in opts: refspecs.append("+refs/tags/*:refs/tags/*")
        if not refspecs:
            b = r.get("default_branch", "main")
            refspecs.append(f"+refs/heads/{b}:refs/heads/{b}")
        tmp = tempfile.mkdtemp(dir=self.workdir, prefix="ghm-")
        try:
            self._git(["clone", "--bare", f"{self.src_web}/{so}/{name}.git", tmp], self.src.token)
            self._git(["push", f"{self.dst_web}/{do}/{name}.git", *refspecs], self.dst.token, cwd=tmp)
        finally:
            import shutil; shutil.rmtree(tmp, ignore_errors=True)
        return "history pushed"

    def _git(self, args, token, cwd=None):
        cmd = [self.git_bin]
        if token:
            b = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            cmd += ["-c", f"http.extraheader=Authorization: basic {b}"]
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        p = subprocess.Popen(cmd + args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        while True:
            try:
                out, _ = p.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                if self._cancel.is_set():
                    p.kill(); p.wait(); raise Cancelled()
        if p.returncode != 0:
            raise RuntimeError(f"git {args[0]} failed: {(out or '').strip()[-300:]}")

    def _s_labels(self, so, name, r, do, is_org, opts, key):
        have = {l["name"].lower() for l in self.dst.paginate(f"/repos/{do}/{name}/labels")}
        n = 0
        for l in self.src.paginate(f"/repos/{so}/{name}/labels"):
            self._checkpoint()
            if l["name"].lower() in have:
                continue
            self.dst.post(f"/repos/{do}/{name}/labels", json={
                "name": l["name"], "color": l["color"], "description": l.get("description") or ""})
            n += 1
        return f"{n} labels created"

    def _s_milestones(self, so, name, r, do, is_org, opts, key):
        have = {m["title"] for m in self.dst.paginate(f"/repos/{do}/{name}/milestones", {"state": "all"})}
        n = 0
        for m in self.src.paginate(f"/repos/{so}/{name}/milestones", {"state": "all"}):
            self._checkpoint()
            if m["title"] in have:
                continue
            body = {"title": m["title"], "state": m["state"], "description": m.get("description") or ""}
            if m.get("due_on"): body["due_on"] = m["due_on"]
            self.dst.post(f"/repos/{do}/{name}/milestones", json=body)
            n += 1
        return f"{n} milestones created"

    def _s_issues(self, so, name, r, do, is_org, opts, key):
        return self._copy_issues(so, name, do, opts, key, pulls=False)

    def _s_pulls(self, so, name, r, do, is_org, opts, key):
        return self._copy_issues(so, name, do, opts, key, pulls=True)

    def _copy_issues(self, so, name, do, opts, key, pulls):
        kind = "pull" if pulls else "issue"
        ms = {m["title"]: m["number"] for m in self.dst.paginate(f"/repos/{do}/{name}/milestones", {"state": "all"})}
        src_path = f"/repos/{so}/{name}/" + ("pulls" if pulls else "issues")
        items = self.src.paginate(src_path, {"state": "all", "sort": "created", "direction": "asc"})
        n = 0
        for it in items:
            if not pulls and "pull_request" in it:
                continue
            self._checkpoint()
            if self.store.map_get(self.job_id, key, kind, it["number"]):
                continue
            user = (it.get("user") or {}).get("login", "unknown")
            head = f"_Originally {'PR' if pulls else 'issue'} #{it['number']} by @{user} on {it.get('created_at', '')}_\n\n"
            if pulls:
                head += f"_Branches: `{it['head']['ref']}` → `{it['base']['ref']}`" + (", merged" if it.get("merged_at") else "") + "_\n\n"
            payload = {"title": ("[PR] " if pulls else "") + it["title"], "body": head + (it.get("body") or ""),
                       "labels": [l["name"] for l in it.get("labels", [])]}
            mt = (it.get("milestone") or {}).get("title")
            if mt in ms: payload["milestone"] = ms[mt]
            new = self.dst.post(f"/repos/{do}/{name}/issues", json=payload)
            if "issue_comments" in opts:
                for c in self.src.paginate(f"/repos/{so}/{name}/issues/{it['number']}/comments"):
                    self._checkpoint()
                    cu = (c.get("user") or {}).get("login", "unknown")
                    self.dst.post(f"/repos/{do}/{name}/issues/{new['number']}/comments", json={
                        "body": f"_Comment by @{cu} on {c.get('created_at', '')}_\n\n{c.get('body') or ''}"})
            if it.get("state") == "closed":
                self.dst.patch(f"/repos/{do}/{name}/issues/{new['number']}", json={"state": "closed"})
            self.store.map_set(self.job_id, key, kind, it["number"], new["number"])
            n += 1
        return f"{n} {kind}s migrated"

    def _s_releases(self, so, name, r, do, is_org, opts, key):
        have = {x["tag_name"] for x in self.dst.paginate(f"/repos/{do}/{name}/releases")}
        n = 0
        rels = sorted(self.src.paginate(f"/repos/{so}/{name}/releases"), key=lambda x: x.get("created_at", ""))
        for x in rels:
            self._checkpoint()
            if x["tag_name"] in have:
                continue
            self.dst.post(f"/repos/{do}/{name}/releases", json={
                "tag_name": x["tag_name"], "name": x.get("name") or x["tag_name"], "body": x.get("body") or "",
                "draft": x.get("draft", False), "prerelease": x.get("prerelease", False)})
            n += 1
        return f"{n} releases created (assets not copied)"

    def _s_wiki(self, so, name, r, do, is_org, opts, key):
        if not r.get("has_wiki", True):
            return "skipped: source has no wiki"
        tmp = tempfile.mkdtemp(dir=self.workdir, prefix="ghm-wiki-")
        try:
            self._git(["clone", "--bare", f"{self.src_web}/{so}/{name}.wiki.git", tmp], self.src.token)
            self._git(["push", f"{self.dst_web}/{do}/{name}.wiki.git", "+refs/heads/*:refs/heads/*"],
                      self.dst.token, cwd=tmp)
        finally:
            import shutil; shutil.rmtree(tmp, ignore_errors=True)
        return "wiki pushed"
