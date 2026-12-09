from repoferry.qtcompat.QtCore import Qt, Signal
from repoferry.qtcompat.QtGui import QColor
from repoferry.qtcompat.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QLabel, QMessageBox, QProgressBar, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .strings import tr


class Card(QFrame):
    def __init__(self, parent=None, shadow=False):
        super().__init__(parent)
        self.setObjectName("card")
        if shadow:
            fx = QGraphicsDropShadowEffect(self)
            fx.setBlurRadius(18); fx.setOffset(0, 2); fx.setColor(QColor(0, 0, 0, 60))
            self.setGraphicsEffect(fx)


class StatCard(Card):
    def __init__(self, title, value="0"):
        super().__init__(shadow=True)
        lay = QVBoxLayout(self)
        t = QLabel(title); t.setObjectName("muted")
        self.value = QLabel(str(value)); self.value.setObjectName("stat")
        lay.addWidget(t); lay.addWidget(self.value)

    def set_value(self, v):
        self.value.setText(str(v))


class StateStack(QStackedWidget):
    """Content with proper loading / error / empty states."""
    retry = Signal()
    LOADING, ERROR, EMPTY, CONTENT = range(4)

    def __init__(self, content, empty_text="", parent=None):
        super().__init__(parent)
        load = QWidget(); l = QVBoxLayout(load); l.setAlignment(Qt.AlignCenter)
        lab = QLabel(tr("Loading…")); lab.setAlignment(Qt.AlignCenter)
        bar = QProgressBar(); bar.setRange(0, 0); bar.setMaximumWidth(260); bar.setTextVisible(False)
        l.addWidget(lab); l.addWidget(bar, alignment=Qt.AlignCenter)
        err = QWidget(); e = QVBoxLayout(err); e.setAlignment(Qt.AlignCenter)
        self.error_label = QLabel(); self.error_label.setObjectName("error"); self.error_label.setWordWrap(True)
        self.error_label.setAlignment(Qt.AlignCenter)
        btn = QPushButton(tr("Retry")); btn.clicked.connect(self.retry.emit)
        e.addWidget(self.error_label); e.addWidget(btn, alignment=Qt.AlignCenter)
        emp = QWidget(); m = QVBoxLayout(emp)
        self.empty_label = QLabel(empty_text); self.empty_label.setObjectName("muted"); self.empty_label.setAlignment(Qt.AlignCenter)
        m.addWidget(self.empty_label)
        for w in (load, err, emp, content):
            self.addWidget(w)
        self.setCurrentIndex(self.CONTENT)

    def set_loading(self): self.setCurrentIndex(self.LOADING)
    def set_content(self): self.setCurrentIndex(self.CONTENT)

    def set_error(self, msg):
        self.error_label.setText(str(msg)); self.setCurrentIndex(self.ERROR)

    def set_empty(self, msg=None):
        if msg: self.empty_label.setText(msg)
        self.setCurrentIndex(self.EMPTY)


def page_header(title, subtitle=""):
    w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(2)
    h = QLabel(title); h.setObjectName("h1"); lay.addWidget(h)
    if subtitle:
        s = QLabel(subtitle); s.setObjectName("muted"); s.setWordWrap(True); lay.addWidget(s)
    return w


def confirm(parent, state, title, text, force=False):
    """Confirmation dialog for sensitive operations (can be disabled in Settings unless force=True)."""
    if not force and state is not None and not state.setting("confirm", True):
        return True
    return QMessageBox.question(parent, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
