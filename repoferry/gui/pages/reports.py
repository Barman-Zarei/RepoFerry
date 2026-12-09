import os
import tempfile

from repoferry.qtcompat.QtCore import Qt, QUrl
from repoferry.qtcompat.QtGui import QDesktopServices
from repoferry.qtcompat.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QPushButton, QSplitter, QTableWidget,
                               QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget, QHeaderView)

from repoferry.core.report import build_report, render_html, write_html, write_json

from ..strings import tr
from ..widgets import StateStack, page_header


class ReportsPage(QWidget):
    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state, self.report, self.jobs = state, None, []
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24); lay.setSpacing(12)
        lay.addWidget(page_header(tr("Reports"), tr("Summary, failures, unsupported attributes and verification for each job.")))
        bar = QHBoxLayout()
        self.b_json, self.b_html, self.b_open = QPushButton(tr("Save JSON…")), QPushButton(tr("Save HTML…")), QPushButton(tr("Open in browser"))
        for b in (self.b_json, self.b_html, self.b_open):
            bar.addWidget(b)
        bar.addStretch(); lay.addLayout(bar)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Job"), tr("Source → Destination"), tr("Status"), tr("Started")])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False); self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.preview = QTextBrowser()
        split = QSplitter(); split.setOrientation(Qt.Vertical)
        split.addWidget(self.table); split.addWidget(self.preview); split.setSizes([180, 420])
        self.stack = StateStack(split, tr("No reports yet. Run a migration first."))
        lay.addWidget(self.stack, 1)
        self.table.itemSelectionChanged.connect(self._select)
        self.b_json.clicked.connect(lambda: self._save("json")); self.b_html.clicked.connect(lambda: self._save("html"))
        self.b_open.clicked.connect(self._open)
        state.job_state.connect(lambda s: self.refresh() if s in ("completed", "failed", "cancelled") else None)
        self._buttons(); self.refresh()

    def _buttons(self):
        for b in (self.b_json, self.b_html, self.b_open):
            b.setEnabled(self.report is not None)

    def refresh(self, *_):
        import time
        self.jobs = self.state.store.list_jobs(100)
        self.table.setRowCount(len(self.jobs))
        for i, j in enumerate(self.jobs):
            for c, v in enumerate((f"#{j['id']}", f"{j['source']} → {j['dest']}", j["status"],
                                   time.strftime("%Y-%m-%d %H:%M", time.localtime(j["created"])))):
                self.table.setItem(i, c, QTableWidgetItem(v))
        self.stack.set_content() if self.jobs else self.stack.set_empty()
        if self.jobs and self.table.currentRow() < 0:
            self.table.selectRow(0)

    def _select(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.jobs):
            self.report = build_report(self.state.store, self.jobs[r]["id"])
            self.preview.setHtml(render_html(self.report))
        self._buttons()

    def save_json(self, path): write_json(self.report, path)
    def save_html(self, path): write_html(self.report, path)

    def _save(self, kind):
        path, _ = QFileDialog.getSaveFileName(self, tr("Save report"), f"report.{kind}", f"*.{kind}")
        if path: (self.save_json if kind == "json" else self.save_html)(path)

    def _open(self):
        path = os.path.join(tempfile.gettempdir(), f"repoferry-report-{self.report['job']['id']}.html")
        write_html(self.report, path)
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
