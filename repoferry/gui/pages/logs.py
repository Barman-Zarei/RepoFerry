import csv
import time

from repoferry.qtcompat.QtCore import QTimer
from repoferry.qtcompat.QtGui import QColor
from repoferry.qtcompat.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit,
                               QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..strings import tr
from ..widgets import StateStack, page_header

COLORS = {"ERROR": "#ff7b7b", "WARNING": "#f5b73d"}


class LogsPage(QWidget):
    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state, self.rows, self._dirty = state, [], False
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24); lay.setSpacing(12)
        lay.addWidget(page_header(tr("Logs"), tr("Timestamped events from every migration.")))
        bar = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText(tr("Search logs…")); self.search.setClearButtonEnabled(True)
        self.level = QComboBox(); self.level.addItem(tr("All levels"), None)
        for l in ("INFO", "WARNING", "ERROR"):
            self.level.addItem(l, l)
        self.export = QPushButton(tr("Export…"))
        bar.addWidget(self.search, 1); bar.addWidget(self.level); bar.addWidget(self.export); lay.addLayout(bar)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Time"), tr("Level"), tr("Job"), tr("Message")])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False); self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.stack = StateStack(self.table, tr("No log entries."))
        self.detail = QPlainTextEdit(); self.detail.setReadOnly(True); self.detail.setMaximumHeight(110)
        self.detail.setPlaceholderText(tr("Select a row to see the full message and error details."))
        lay.addWidget(self.stack, 1); lay.addWidget(self.detail)
        self.search.textChanged.connect(self.refresh); self.level.currentIndexChanged.connect(self.refresh)
        self.export.clicked.connect(self._export_dialog)
        self.table.itemSelectionChanged.connect(self._show_detail)
        state.bridge.received.connect(lambda e: setattr(self, "_dirty", self._dirty or e.get("type") == "log"))
        self.timer = QTimer(self); self.timer.timeout.connect(self._poll); self.timer.start(700)
        self.refresh()

    def _poll(self):
        if self._dirty and self.isVisible():
            self._dirty = False; self.refresh()

    def refresh(self, *_):
        self.rows = self.state.store.logs(level=self.level.currentData(), text=self.search.text().strip() or None)[-5000:]
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            vals = (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["ts"])), r["level"], f"#{r['job_id']}", r["message"])
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if r["level"] in COLORS: it.setForeground(QColor(COLORS[r["level"]]))
                self.table.setItem(i, c, it)
        self.stack.set_content() if self.rows else self.stack.set_empty()
        self.table.scrollToBottom()

    def _show_detail(self):
        r = self.table.currentRow()
        self.detail.setPlainText(self.rows[r]["message"] if 0 <= r < len(self.rows) else "")

    def export_to(self, path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            if path.endswith(".csv"):
                w = csv.writer(f); w.writerow(["time", "level", "job", "message"])
                for r in self.rows:
                    w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["ts"])), r["level"], r["job_id"], r["message"]])
            else:
                for r in self.rows:
                    f.write(f'{time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["ts"]))} [{r["level"]}] #{r["job_id"]} {r["message"]}\n')

    def _export_dialog(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Export logs"), "repoferry.log", "Log (*.log);;CSV (*.csv)")
        if path: self.export_to(path)

    def showEvent(self, e):
        super().showEvent(e); self.refresh()
