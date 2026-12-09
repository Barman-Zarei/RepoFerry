import subprocess, threading, time
import pytest
from repoferry.core.engine import MigrationEngine
from repoferry.core.github_api import GitHubError
from repoferry.core.models import validate_options
from repoferry.core.report import build_report, write_html, write_json
from repoferry.core.storage import Store


class Fake:
    def __init__(self, token="tok", existing=(), data=None):
        self.token, self.existing, self.data, self.calls = token, set(existing), data or {}, []
        self.delay = 0
    def repo_exists(self, o, n): return f"{o}/{n}" in self.existing
    def create_repo(self, o, is_org, n, private, desc): self.calls.append(("create", o, n)); self.existing.add(f"{o}/{n}")
    def paginate(self, path, params=None):
        for x in self.data.get(path.split("?")[0], []):
            time.sleep(self.delay); yield x
    def post(self, path, **kw): self.calls.append(("post", path)); return {"number": len(self.calls)}
    def patch(self, path, **kw): self.calls.append(("patch", path)); return {}
    def get(self, path, **kw): return {}


REPO = {"owner": "a", "name": "r", "private": True, "default_branch": "main"}
ISSUES = [{"number": i, "title": f"t{i}", "body": "b", "state": "closed" if i == 1 else "open",
           "labels": [], "user": {"login": "u"}, "created_at": "2020"} for i in (1, 2, 3)]


def make(src=None, dst=None, events=None):
    st = Store()
    e = MigrationEngine(src or Fake(data={"/repos/a/r/issues": ISSUES, "/repos/a/r/labels": [{"name": "bug", "color": "fff"}]}),
                        dst or Fake(), st, emit=(events.append if events is not None else None))
    return e, st


def run(e, st, opts, jid=None):
    jid = jid or st.create_job("a", "b", {"options": list(opts)})
    e.start(jid, [REPO], "b", False, opts); e.join(5)
    return jid


def test_validation():
    assert validate_options([]) and validate_options(["branches"]) and validate_options(["issue_comments"])
    assert not validate_options(["git_history", "branches", "issues"])


def test_full_flow_and_events():
    ev = []; e, st = make(events=ev)
    jid = run(e, st, {"labels", "issues"})
    assert st.get_job(jid)["status"] == "completed"
    assert [i["status"] for i in st.items(jid)] == ["done"] * 3
    assert any(x["type"] == "progress" and x["done"] == x["total"] for x in ev)


def test_conflict_detected_and_reported(tmp_path):
    e, st = make(dst=Fake(existing={"b/r"}))
    jid = run(e, st, {"labels"})
    assert st.get_job(jid)["status"] == "failed"
    rep = build_report(st, jid)
    assert rep["summary"]["failed"] == 1 and rep["summary"]["skipped"] == 1
    write_json(rep, tmp_path / "r.json"); write_html(rep, tmp_path / "r.html")
    assert "Failed" in (tmp_path / "r.html").read_text()


def test_unsupported_reported():
    e, st = make(); jid = run(e, st, {"labels", "discussions"})
    assert build_report(st, jid)["summary"]["unsupported"] == 1


def test_duplicate_job_prevented():
    src = Fake(data={"/repos/a/r/issues": ISSUES}); src.delay = 0.2
    e, st = make(src=src)
    jid = st.create_job("a", "b", {"options": ["issues"]})
    e.start(jid, [REPO], "b", False, {"issues"})
    with pytest.raises(RuntimeError):
        e.start(jid, [REPO], "b", False, {"issues"})
    e.cancel(); e.join(5)


def test_pause_resume_cancel():
    src = Fake(data={"/repos/a/r/issues": ISSUES}); src.delay = 0.05
    e, st = make(src=src)
    jid = st.create_job("a", "b", {"options": ["issues"]})
    e.start(jid, [REPO], "b", False, {"issues"})
    e.pause(); time.sleep(0.4)
    n = len(e.dst.calls); time.sleep(0.4)
    assert len(e.dst.calls) <= n + 1          # paused: no progress
    e.resume(); e.join(5)
    assert st.get_job(jid)["status"] == "completed"
    # cancel
    e2, st2 = make(src=src); jid2 = st2.create_job("a", "b", {"options": ["issues"]})
    e2.start(jid2, [REPO], "b", False, {"issues"}); time.sleep(0.07); e2.cancel(); e2.join(5)
    assert st2.get_job(jid2)["status"] == "cancelled"


def test_resume_skips_done_and_no_duplicate_issues():
    e, st = make()
    jid = st.create_job("a", "b", {"options": ["issues"]})
    st.set_item(jid, "a/r", "repo", "done"); st.map_set(jid, "a/r", "issue", 1, 10)
    e.start(jid, [REPO], "b", False, {"issues"}); e.join(5)
    posts = [c for c in e.dst.calls if c[0] == "post"]
    assert len(posts) == 2 and not any(c[0] == "create" for c in e.dst.calls)


def test_error_in_stage_is_isolated():
    class Boom(Fake):
        def post(self, path, **kw):
            if "labels" in path: raise GitHubError("422", 422)
            return super().post(path, **kw)
    src = Fake(data={"/repos/a/r/labels": [{"name": "x", "color": "f"}], "/repos/a/r/issues": ISSUES})
    e, st = make(src=src, dst=Boom()); jid = run(e, st, {"labels", "issues"})
    status = {i["stage"]: i["status"] for i in st.items(jid)}
    assert status["labels"] == "failed" and status["issues"] == "done"


def test_git_history_local(tmp_path):
    def sh(*a, cwd=None): subprocess.run(a, cwd=cwd, check=True, capture_output=True)
    base = tmp_path / "web"; (base / "a").mkdir(parents=True); (base / "b").mkdir()
    work = tmp_path / "w"; sh("git", "init", "-b", "main", str(work))
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "c1", cwd=work)
    sh("git", "tag", "v1", cwd=work)
    sh("git", "clone", "--bare", str(work), str(base / "a" / "r.git")); sh("git", "init", "--bare", str(base / "b" / "r.git"))
    st = Store(); url = f"file://{base}"
    e = MigrationEngine(Fake(), Fake(), st, workdir=str(tmp_path), src_web=url, dst_web=url)
    jid = st.create_job("a", "b", {}); e.start(jid, [REPO], "b", False, {"git_history", "branches", "tags"}); e.join(20)
    assert st.get_job(jid)["status"] == "completed", st.logs(jid)
    out = subprocess.run(["git", "-C", str(base / "b" / "r.git"), "tag"], capture_output=True, text=True).stdout
    assert "v1" in out
