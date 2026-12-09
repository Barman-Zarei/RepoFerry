from repoferry.qtcompat.QtCore import Signal
from repoferry.qtcompat.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from repoferry.core.models import RESOURCES, Support, validate_options

from ..strings import tr
from ..widgets import Card

RECOMMENDED = {"git_history", "branches", "tags", "labels", "milestones", "issues", "issue_comments", "releases"}
BADGES = {Support.FULL: "Supported", Support.PARTIAL: "Partial", Support.UNSUPPORTED: "Not supported"}


class ConfigPanel(QWidget):
    """Visual controls for choosing which resources to migrate."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        presets = QHBoxLayout()
        for text, fn in ((tr("Recommended"), lambda: self.set_options(RECOMMENDED)),
                         (tr("Everything supported"), lambda: self.set_options(
                             {r.key for r in RESOURCES if r.support is not Support.UNSUPPORTED})),
                         (tr("Clear"), lambda: self.set_options(set()))):
            b = QPushButton(text); b.clicked.connect(fn); presets.addWidget(b)
        presets.addStretch(); lay.addLayout(presets)
        card = Card(); grid = QGridLayout(card); grid.setColumnStretch(2, 1)
        self.boxes = {}
        for i, r in enumerate(RESOURCES):
            cb = QCheckBox(tr(r.label)); cb.toggled.connect(self._changed)
            badge = QLabel(tr(BADGES[r.support])); badge.setProperty("support", r.support.value)
            note = QLabel(tr(r.note) if r.note else ""); note.setObjectName("muted"); note.setWordWrap(True)
            if r.support is Support.UNSUPPORTED:
                cb.setToolTip(tr("Cannot be migrated. If selected, it is listed as unsupported in the report."))
            grid.addWidget(cb, i, 0); grid.addWidget(badge, i, 1); grid.addWidget(note, i, 2)
            self.boxes[r.key] = cb
        lay.addWidget(card)
        self.allow_existing = QCheckBox(tr("Reuse destination repositories that already exist"))
        self.allow_existing.toggled.connect(self._changed)
        lay.addWidget(self.allow_existing)
        self.problem_label = QLabel(); self.problem_label.setObjectName("error"); self.problem_label.setWordWrap(True)
        lay.addWidget(self.problem_label); lay.addStretch()
        self.set_options(RECOMMENDED)

    def options(self):
        o = {k for k, cb in self.boxes.items() if cb.isChecked()}
        if self.allow_existing.isChecked():
            o.add("allow_existing")
        return o

    def set_options(self, opts):
        for cb in list(self.boxes.values()) + [self.allow_existing]:
            cb.blockSignals(True)
        for k, cb in self.boxes.items():
            cb.setChecked(k in opts)
        self.allow_existing.setChecked("allow_existing" in opts)
        for cb in list(self.boxes.values()) + [self.allow_existing]:
            cb.blockSignals(False)
        self._changed()

    def problems(self):
        return validate_options(self.options())

    def _changed(self):
        self.problem_label.setText("\n".join(self.problems()))
        self.changed.emit()
