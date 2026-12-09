import os
import sys

from repoferry.qtcompat.QtCore import QUrl
from repoferry.qtcompat.QtGui import QDesktopServices
from repoferry.qtcompat.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

import repoferry
from repoferry import APP_NAME, LICENSE_NAME, PROJECT_URL, __version__

from ..strings import tr
from ..widgets import Card, page_header

ROOT = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _open_file(name):
    p = os.path.join(ROOT, name)
    if os.path.exists(p):
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))


class AboutPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24); lay.setSpacing(14)
        lay.addWidget(page_header(APP_NAME, tr("Migrate GitHub repositories and their data between accounts and organizations.")))
        card = Card(); c = QVBoxLayout(card)
        c.addWidget(QLabel(tr("Version: {v}", v=__version__)))
        c.addWidget(QLabel(tr("License: {l}", l=LICENSE_NAME)))
        c.addWidget(QLabel(tr("Built with Python, Qt for Python and the GitHub REST API.")))
        lay.addWidget(card)
        links = [(tr("Documentation (README)"), lambda: _open_file("README.md")),
                 (tr("License text"), lambda: _open_file("LICENSE")),
                 (tr("How to contribute"), lambda: _open_file("CONTRIBUTING.md")),
                 (tr("GitHub REST API reference"), lambda: QDesktopServices.openUrl(QUrl("https://docs.github.com/en/rest")))]
        if PROJECT_URL:
            links.append((tr("Project repository"), lambda: QDesktopServices.openUrl(QUrl(PROJECT_URL))))
        for text, fn in links:
            b = QPushButton(text); b.clicked.connect(fn); lay.addWidget(b)
        lay.addStretch()
