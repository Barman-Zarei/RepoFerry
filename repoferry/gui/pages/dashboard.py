import time

from repoferry.qtcompat.QtCore import Signal
from repoferry.qtcompat.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..app_state import RESUMABLE
from ..strings import tr
from ..widgets import Card, StateStack, StatCard, page_header


class DashboardPage(QWidget):
    start_wizard = Signal()
    job_started = Signal(int)

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24); lay.setSpacing(16)
        lay.addWidget(page_header(tr("Dashboard"), tr("Overview of your accounts and migration activity.")))
        row = QHBoxLayout()
        self.c_repos, self.c_ok = StatCard(tr("Repositories migrated")), StatCard(tr("Successful operations"))
        self.c_fail, self.c_other = StatCard(tr("Failed operations")), StatCard(tr("Skipped / unsupported"))
        for c in (self.c_repos, self.c_ok, self.c_fail, self.c_other):
            row.addWidget(c)
        lay.addLayout(row)
        mid = QHBoxLayout()
        acc = Card(); a = QVBoxLayout(acc)
        t = QLabel(tr("Connected GitHub accounts")); t.setObjectName("muted")
        self.src_label, self.dst_label = QLabel(), QLabel()
        a.addWidget(t); a.addWidget(self.src_label); a.addWidget(self.dst_label)
        quick = Card(); q = QVBoxLayout(quick)
        qt = QLabel(tr("Quick start")); qt.setObjectName("muted")
        self.btn_new = QPushButton(tr("Start a new migration")); self.btn_new.setObjectName("primary")
        self.btn_resume = QPushButton(tr("Resume selected job"))
        q.addWidget(qt); q.addWidget(self.btn_new); q.addWidget(self.btn_resume)
        mid.addWidget(acc, 1); mid.addWidget(quick, 1); lay.addLayout(mid)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([tr("Job"), tr("Source → Destination"), tr("Status"), tr("Started"), tr("Finished")])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False); self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAlternatingRowColors(True)
        rt = QLabel(tr("Recent migrations")); rt.setObjectName("muted")
        self.stack = StateStack(self.table, tr("No migrations yet. Start your first one above."))
        lay.addWidget(rt); lay.addWidget(self.stack, 1)
        self.btn_new.clicked.connect(self.start_wizard.emit)
        self.btn_resume.clicked.connect(self._resume)
        self.table.itemSelectionChanged.connect(self._sel)
        for s in (state.accounts_changed, state.job_state):
            s.connect(self.refresh)
        self.refresh()

    def _fmt(self, ts):
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "—"

    def refresh(self, *_):
        st = self.state.store.stats()
        self.c_repos.set_value(self.state.store.repos_migrated()); self.c_ok.set_value(st.get("done", 0))
        self.c_fail.set_value(st.get("failed", 0)); self.c_other.set_value(st.get("skipped", 0) + st.get("unsupported", 0))
        for lab, role, name in ((self.src_label, "source", tr("Source")), (self.dst_label, "dest", tr("Destination"))):
            a = self.state.accounts[role]
            lab.setText(f"{name}: " + (f"@{a['login']}" if a else tr("not connected")))
        jobs = self.state.store.list_jobs(10)
        self.table.setRowCount(len(jobs))
        for i, j in enumerate(jobs):
            for c, v in enumerate((f"#{j['id']}", f"{j['source']} → {j['dest']}", j["status"], self._fmt(j["created"]), self._fmt(j["finished"]))):
                self.table.setItem(i, c, QTableWidgetItem(v))
        self.stack.set_content() if jobs else self.stack.set_empty()
        self._sel()

    def _selected_job(self):
        r = self.table.currentRow()
        if r < 0 or not self.table.item(r, 0): return None, None
        return int(self.table.item(r, 0).text()[1:]), self.table.item(r, 2).text()

    def _sel(self):
        jid, status = self._selected_job()
        self.btn_resume.setEnabled(jid is not None and status in RESUMABLE and not self.state.is_running())

    def _resume(self):
        jid, _ = self._selected_job()
        try:
            self.state.resume_job(jid); self.job_started.emit(jid)
        except Exception as e:
            from repoferry.qtcompat.QtWidgets import QMessageBox
            QMessageBox.warning(self, tr("Resume"), str(e))
