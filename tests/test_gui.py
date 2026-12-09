import threading
import time

import pytest
from repoferry.qtcompat.QtCore import QCoreApplication, QThread
from repoferry.qtcompat.QtWidgets import QApplication

from repoferry.gui.app_state import AppState
from repoferry.gui.main_window import MainWindow
from repoferry.gui.pages.config_panel import ConfigPanel
from repoferry.gui.pages.logs import LogsPage
from repoferry.gui.pages.monitor import MonitorPage
from repoferry.gui.pages.reports import ReportsPage
from repoferry.gui.pages.repo_browser import RepoBrowser
from repoferry.gui.pages.wizard import WizardPage
from repoferry.gui.widgets import StateStack
from tests.test_engine import Fake, ISSUES


@pytest.fixture(scope="session")
def app():
    import gc
    a = QApplication.instance() or QApplication([])
    yield a
    from repoferry.qtcompat.QtCore import QEvent, QThreadPool
    QThreadPool.globalInstance().waitForDone(3000)
    for w in a.topLevelWidgets():
        w.close(); w.deleteLater()
    for _ in range(3):
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete); QCoreApplication.processEvents(); gc.collect()


def wait_until(cond, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


class GHFake(Fake):
    def __init__(self, repos=(), fail=False, **kw):
        super().__init__(**kw)
        self._repos, self._fail = list(repos), fail

    def list_repos(self, owner=None, is_org=False):
        if self._fail:
            raise RuntimeError("boom: API unreachable")
        return [{"owner": {"login": "a"}, "name": n, "private": i % 2 == 0, "description": f"desc {n}",
                 "default_branch": "main"} for i, n in enumerate(self._repos)]


def connect(state, src, dst):
    state.accounts["source"] = {"login": "a", "orgs": ["org1"], "client": src}
    state.accounts["dest"] = {"login": "b", "orgs": [], "client": dst}
    state.accounts_changed.emit()


@pytest.fixture
def state(app):
    s = AppState(":memory:")
    yield s
    s.shutdown(); s.deleteLater()


REPO = {"owner": "a", "name": "r", "private": True, "default_branch": "main"}


def test_main_window_and_navigation(app, state):
    w = MainWindow(state); w.show()
    assert w.nav.count() == 9 and w.stack.count() == 9
    for i in range(9):
        w.nav.setCurrentRow(i)
        assert w.stack.currentIndex() == i
    w.show_page("settings"); assert w.stack.currentWidget() is w.settings
    w.close()


def test_repository_selection_filter_pagination_conflicts(app, state):
    b = RepoBrowser(state)
    names = [f"repo{i:02d}" for i in range(25)]
    b._set_data([{"owner": "a", "name": n, "private": i % 2 == 0, "description": "", "default_branch": "main",
                  "has_wiki": True} for i, n in enumerate(names)], {"repo03"})
    assert b.size.currentData() == 25
    b.size.setCurrentIndex(0)                       # 10 per page
    assert b.table.rowCount() == 10 and not b.next.isHidden() and b.next.isEnabled() and not b.prev.isEnabled()
    b.next.click(); b.next.click()
    assert b.table.rowCount() == 5 and not b.next.isEnabled()
    b.search.setText("repo03"); assert b.table.rowCount() == 1
    assert b.table.item(0, 5).text() == "Already exists" and b.conflicts_in_selection() == []
    b.search.setText(""); b.vis.setCurrentIndex(2)  # private only
    assert all(r["private"] for r in b._filtered())
    b.vis.setCurrentIndex(0); b.select_all(); assert len(b.selected_repos()) == 25
    b.deselect_all(); assert b.selected_repos() == []
    from repoferry.qtcompat.QtCore import Qt
    b.table.item(0, 0).setCheckState(Qt.Checked); assert len(b.selected_repos()) == 1


def test_configuration_validation(app):
    c = ConfigPanel()
    assert c.problems() == []
    c.set_options({"branches"}); assert c.problems() and c.problem_label.text()
    c.set_options({"issue_comments"}); assert c.problems()
    c.set_options(set()); assert c.problems()
    c.set_options({"git_history", "issues", "allow_existing"}); assert c.problems() == [] and "allow_existing" in c.options()
    assert c.boxes["discussions"].toolTip()


def test_async_callbacks_run_on_gui_thread(app, state):
    seen = {}
    def work():
        seen["worker"] = threading.get_ident(); return 42
    state.async_.run(work, lambda r: seen.update(result=r, cb=threading.get_ident()))
    assert wait_until(lambda: "cb" in seen)
    assert seen["result"] == 42 and seen["worker"] != seen["cb"] == threading.get_ident()


def test_error_handling_and_states(app, state):
    connect(state, GHFake(fail=True), GHFake())
    b = RepoBrowser(state); b.configure("a", False, "b", False); b.reload()
    assert b.stack.currentIndex() == StateStack.LOADING
    assert wait_until(lambda: b.stack.currentIndex() == StateStack.ERROR)
    assert "unreachable" in b.stack.error_label.text()
    state.accounts["source"]["client"] = GHFake(repos=["x", "y"])
    b.stack.retry.emit(); assert wait_until(lambda: b.stack.currentIndex() == StateStack.CONTENT)
    assert b.table.rowCount() == 2
    b2 = RepoBrowser(state); b2._set_data([], None); assert b2.stack.currentIndex() == StateStack.EMPTY


def test_wizard_gating_and_flow(app, state):
    wz = WizardPage(state)
    assert not wz.next.isEnabled()                   # no account connected
    connect(state, GHFake(repos=["r1", "r2"]), GHFake(repos=["r2"]))
    assert wz.next.isEnabled(); wz.next.click(); assert wz.next.isEnabled(); wz.next.click()
    assert wz.stack.currentIndex() == 2 and not wz.next.isEnabled()      # needs a selection
    assert wait_until(lambda: wz.browser.table.rowCount() == 2)
    wz.browser.select_all(); assert wz.next.isEnabled()
    wz.next.click(); wz.config.set_options(set()); assert not wz.next.isEnabled()
    wz.config.set_options({"labels"}); wz.next.click()
    assert "r2" in wz.review.toPlainText() and "already exist" in wz.review.toPlainText()
    wz.next.click(); assert wz.start_btn.isEnabled()


def run_job(state, src, dst, options, repos=None):
    connect(state, src, dst)
    return state.start_migration(repos or [REPO], "a", False, "b", False, options)


def test_progress_updates_and_report(app, state):
    mon = MonitorPage(state); logs = LogsPage(state); rep = ReportsPage(state)
    src = Fake(data={"/repos/a/r/issues": ISSUES, "/repos/a/r/labels": [{"name": "x", "color": "f"}]})
    jid = run_job(state, src, Fake(), {"labels", "issues", "discussions"})
    assert wait_until(lambda: state.job_status == "completed")
    assert mon.bar.value() == mon.bar.maximum() == 3 and mon.done == 3 and mon.items.rowCount() == 3
    assert "Completed" in mon.status.text() and not mon.b_pause.isEnabled()
    assert "[INFO]" in mon.log.toPlainText()
    logs.refresh(); assert logs.table.rowCount() > 0
    logs.search.setText("labels"); assert 0 < logs.table.rowCount() < len(state.store.logs())
    logs.level.setCurrentIndex(3); assert logs.table.rowCount() == 0 and logs.stack.currentIndex() == StateStack.EMPTY
    rep.refresh(); assert rep.report["summary"]["unsupported"] == 1


def test_duplicate_job_prevented_and_pause_resume(app, state):
    src = Fake(data={"/repos/a/r/issues": ISSUES}); src.delay = 0.15
    mon = MonitorPage(state)
    run_job(state, src, Fake(), {"issues"})
    with pytest.raises(RuntimeError):
        state.start_migration([REPO], "a", False, "b", False, {"issues"})
    assert wait_until(lambda: mon.b_pause.isEnabled())
    state.pause(); assert wait_until(lambda: mon.b_resume.isEnabled() and not mon.b_pause.isEnabled())
    state.resume(); assert wait_until(lambda: state.job_status == "completed")


def test_cancel_then_resume_has_no_duplicates(app, state):
    src = Fake(data={"/repos/a/r/issues": ISSUES}); src.delay = 0.15
    dst = Fake()
    jid = run_job(state, src, dst, {"issues"})
    assert wait_until(lambda: any(c[0] == "post" for c in dst.calls))
    state.cancel()
    assert wait_until(lambda: state.job_status == "cancelled" and not state.is_running())
    assert state.store.get_job(jid)["status"] == "cancelled"
    src.delay = 0
    state.resume_job(jid)
    assert wait_until(lambda: state.job_status == "completed")
    issue_posts = [c for c in dst.calls if c[0] == "post" and c[1].endswith("/issues")]
    assert len(issue_posts) == 3                      # each issue exactly once


def test_interrupted_jobs_marked_on_startup(app, tmp_path):
    db = str(tmp_path / "s.db")
    s1 = AppState(db); jid = s1.store.create_job("a", "b", {"repos": [], "options": []}); s1.store.set_job_status(jid, "running")
    s1.store.close()
    s2 = AppState(db); assert s2.store.get_job(jid)["status"] == "interrupted"


def test_settings_persist_and_backup(app, tmp_path):
    db = str(tmp_path / "s.db")
    s = AppState(db); s.set_setting("theme", "light"); s.set_setting("backup_dir", str(tmp_path))
    p = s.backup_now(); assert p.endswith(".db")
    s.store.close()
    assert AppState(db).setting("theme") == "light"
