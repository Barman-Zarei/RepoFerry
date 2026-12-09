import time

from repoferry.qtcompat.QtCore import QTimer, Qt
from repoferry.qtcompat.QtGui import QColor
from repoferry.qtcompat.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit,
                               QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..strings import tr
from ..widgets import Card, confirm, page_header

STATE_TEXT = {"idle": "Idle", "running": "Running", "paused": "Paused", "completed": "Completed",
              "failed": "Finished with errors", "cancelled": "Cancelled"}


class MonitorPage(QWidget):
    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.done = self.failed = self.skipped = 0
        self._elapsed, self._mark, self._status = 0.0, time.monotonic(), "idle"
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24); lay.setSpacing(14)
        lay.addWidget(page_header(tr("Live Migration Monitor"), tr("Progress updates arrive in real time; the interface never blocks.")))
        card = Card(); g = QGridLayout(card)
        self.status = QLabel(tr("Idle")); self.status.setObjectName("h1")
        self.bar = QProgressBar(); self.bar.setRange(0, 1); self.bar.setValue(0)
        self.bar.setFormat(tr("%v / %m steps (%p%)"))
        self.repo = QLabel("—"); self.stage = QLabel("—"); self.activity = QLabel(tr("No migration running."))
        self.elapsed = QLabel("00:00:00"); self.counts = QLabel()
        rows = ((tr("Overall progress"), self.bar), (tr("Current repository"), self.repo), (tr("Current stage"), self.stage),
                (tr("Current activity"), self.activity), (tr("Elapsed time"), self.elapsed), (tr("Results"), self.counts))
        g.addWidget(self.status, 0, 0, 1, 2)
        for i, (k, w) in enumerate(rows, start=1):
            lab = QLabel(k); lab.setObjectName("muted")
            g.addWidget(lab, i, 0); g.addWidget(w, i, 1)
        g.setColumnStretch(1, 1)
        lay.addWidget(card)
        btns = QHBoxLayout()
        self.b_pause = QPushButton(tr("Pause")); self.b_resume = QPushButton(tr("Resume"))
        self.b_cancel = QPushButton(tr("Cancel")); self.b_cancel.setObjectName("danger")
        for b in (self.b_pause, self.b_resume, self.b_cancel):
            btns.addWidget(b)
        btns.addStretch(); lay.addLayout(btns)
        self.items = QTableWidget(0, 4)
        self.items.setHorizontalHeaderLabels([tr("Repository"), tr("Resource"), tr("Status"), tr("Details")])
        self.items.setEditTriggers(QAbstractItemView.NoEditTriggers); self.items.verticalHeader().setVisible(False)
        self.items.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumBlockCount(5000)
        lay.addWidget(self.items, 2); lay.addWidget(self.log, 2)
        self.b_pause.clicked.connect(state.pause)
        self.b_resume.clicked.connect(state.resume)
        self.b_cancel.clicked.connect(self._cancel)
        state.bridge.received.connect(self._on_event)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(1000)
        self._update_counts(); self._buttons()

    def reset(self):
        self.done = self.failed = self.skipped = 0
        self.items.setRowCount(0); self.log.clear(); self.bar.setRange(0, 1); self.bar.setValue(0)
        self.repo.setText("—"); self.stage.setText("—"); self._elapsed = 0; self._update_counts()

    def _cancel(self):
        if confirm(self, self.state, tr("Cancel migration"),
                   tr("Cancel the running migration? Completed steps are kept and the job can be resumed later.")):
            self.state.cancel()

    def _buttons(self):
        s = self._status
        self.b_pause.setEnabled(s == "running"); self.b_resume.setEnabled(s == "paused")
        self.b_cancel.setEnabled(s in ("running", "paused"))

    def _update_counts(self):
        self.counts.setText(tr("{d} completed · {f} failed · {s} skipped", d=self.done, f=self.failed, s=self.skipped))

    def _tick(self):
        if self._status == "running":
            t = self._elapsed + (time.monotonic() - self._mark)
            self.elapsed.setText(time.strftime("%H:%M:%S", time.gmtime(t)))

    def _on_event(self, e):
        t = e.get("type")
        if "elapsed" in e:
            self._elapsed, self._mark = e["elapsed"], time.monotonic()
            self.elapsed.setText(time.strftime("%H:%M:%S", time.gmtime(self._elapsed)))
        if t == "state":
            if e["state"] == "running" and self._status in ("idle", "completed", "failed", "cancelled") and e["elapsed"] < 2:
                self.reset()
            self._status = e["state"]
            self.status.setText(tr(STATE_TEXT.get(e["state"], e["state"])))
            if e["state"] in ("completed", "failed", "cancelled"):
                self.activity.setText(tr("Finished."))
            self._buttons()
        elif t == "progress":
            self.bar.setRange(0, max(1, e["total"])); self.bar.setValue(e["done"])
        elif t == "repo":
            self.repo.setText(e["repo"])
        elif t == "stage":
            self.stage.setText(e["stage"]); self.activity.setText(f'{e["repo"]} — {e["stage"]}…')
        elif t == "item":
            st = e["status"]
            self.done += st == "done"; self.failed += st == "failed"; self.skipped += st == "skipped"
            self._update_counts()
            r = self.items.rowCount(); self.items.insertRow(r)
            for c, v in enumerate((e["repo"], e["stage"], st, e.get("detail", ""))):
                it = QTableWidgetItem(v)
                if c == 2:
                    it.setForeground(QColor({"done": "#3ecf8e", "failed": "#ff7b7b"}.get(st, "#f5b73d")))
                self.items.setItem(r, c, it)
            self.items.scrollToBottom()
        elif t == "log":
            self.log.appendPlainText(f'{time.strftime("%H:%M:%S")} [{e["level"]}] {e["message"]}')
