import html

from repoferry.qtcompat.QtCore import Signal
from repoferry.qtcompat.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout,
                               QWidget)

from repoferry.core.models import RESOURCE_BY_KEY, Support

from ..strings import tr
from ..widgets import Card, confirm, page_header
from .config_panel import ConfigPanel
from .repo_browser import RepoBrowser

STEPS = ["Source", "Destination", "Repositories", "Resources", "Review", "Start"]


class AccountStep(QWidget):
    changed = Signal()
    open_settings = Signal()

    def __init__(self, state, role, title, hint):
        super().__init__()
        self.state, self.role = state, role
        lay = QVBoxLayout(self)
        lay.addWidget(page_header(title, hint))
        card = Card(); c = QVBoxLayout(card)
        self.status = QLabel(); self.status.setWordWrap(True)
        self.combo = QComboBox()
        lab = QLabel(tr("Account or organization")); lab.setObjectName("muted")
        btn = QPushButton(tr("Manage accounts in Settings")); btn.clicked.connect(self.open_settings.emit)
        for w in (self.status, lab, self.combo, btn):
            c.addWidget(w)
        lay.addWidget(card); lay.addStretch()
        self.combo.currentIndexChanged.connect(lambda _: self.changed.emit())
        state.accounts_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        acc = self.state.accounts[self.role]
        self.combo.blockSignals(True); self.combo.clear()
        if acc:
            self.status.setText(tr("Connected as @{login}", login=acc["login"]))
            for login, is_org in self.state.owners(self.role):
                self.combo.addItem(login + (tr("  (organization)") if is_org else tr("  (personal)")), (login, is_org))
        else:
            self.status.setText(tr("No account connected. Add an access token in Settings."))
        self.combo.blockSignals(False)
        self.changed.emit()

    def owner(self):
        return self.combo.currentData() if self.state.accounts[self.role] else None


class WizardPage(QWidget):
    started = Signal(int)
    open_settings = Signal()

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self._browser_key = None
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24); lay.setSpacing(14)
        lay.addWidget(page_header(tr("Migration Wizard"), tr("Move repositories and their data between GitHub accounts in six steps.")))
        chips = QHBoxLayout(); self.chips = []
        for i, s in enumerate(STEPS, start=1):
            c = QLabel(f"{i}  {tr(s)}"); c.setObjectName("chip"); c.setProperty("active", False)
            self.chips.append(c); chips.addWidget(c)
        chips.addStretch(); lay.addLayout(chips)
        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        self.src = AccountStep(state, "source", tr("Select the source account"), tr("Repositories are copied from here."))
        self.dst = AccountStep(state, "dest", tr("Select the destination account or organization"), tr("Repositories are created here."))
        self.browser = RepoBrowser(state); self.config = ConfigPanel()
        self.review = QTextBrowser()
        start = QWidget(); sl = QVBoxLayout(start); sl.addWidget(page_header(tr("Ready to migrate"), tr("Start the job; you can watch it live in the monitor.")))
        self.start_btn = QPushButton(tr("Start migration")); self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._start); self.start_note = QLabel(); self.start_note.setObjectName("error")
        sl.addWidget(self.start_btn); sl.addWidget(self.start_note); sl.addStretch()
        for w in (self.src, self.dst, self.browser, self.config, self.review, start):
            self.stack.addWidget(w)
        nav = QHBoxLayout()
        self.back = QPushButton(tr("Back")); self.next = QPushButton(tr("Next")); self.next.setObjectName("primary")
        nav.addWidget(self.back); nav.addStretch(); nav.addWidget(self.next); lay.addLayout(nav)
        self.back.clicked.connect(lambda: self.go(self.stack.currentIndex() - 1))
        self.next.clicked.connect(lambda: self.go(self.stack.currentIndex() + 1))
        for sig in (self.src.changed, self.dst.changed, self.browser.selection_changed, self.config.changed, state.job_state):
            sig.connect(self._update_nav)
        self.src.open_settings.connect(self.open_settings.emit); self.dst.open_settings.connect(self.open_settings.emit)
        self.go(0)

    # navigation ---------------------------------------------------------
    def _can_next(self):
        i = self.stack.currentIndex()
        if i == 0: return self.src.owner() is not None
        if i == 1: return self.dst.owner() is not None
        if i == 2: return len(self.browser.selected) > 0
        if i == 3: return not self.config.problems()
        return True

    def _update_nav(self, *_):
        i = self.stack.currentIndex()
        self.back.setEnabled(i > 0)
        self.next.setVisible(i < len(STEPS) - 1); self.next.setEnabled(self._can_next())
        self.start_btn.setEnabled(not self.state.is_running())
        self.start_note.setText(tr("A migration is already running.") if self.state.is_running() else "")

    def go(self, i):
        i = max(0, min(i, len(STEPS) - 1))
        self.stack.setCurrentIndex(i)
        for k, c in enumerate(self.chips):
            c.setProperty("active", k == i); c.style().unpolish(c); c.style().polish(c)
        if i == 2: self._prepare_browser()
        if i == 4: self._render_review()
        self._update_nav()

    def _prepare_browser(self):
        so, do = self.src.owner(), self.dst.owner()
        if not so or not do: return
        key = (so, do)
        self.browser.configure(so[0], so[1], do[0], do[1])
        if key != self._browser_key:
            self._browser_key = key
            self.browser.selected.clear()
            self.browser.reload()

    def set_selection(self, repos):
        self.browser.set_selected(repos); self._update_nav()

    def set_options(self, opts):
        self.config.set_options(opts)

    # review / start -----------------------------------------------------
    def _render_review(self):
        e = html.escape
        so, do = self.src.owner(), self.dst.owner()
        repos, opts = self.browser.selected_repos(), self.config.options()
        res = [RESOURCE_BY_KEY[k] for k in sorted(opts) if k in RESOURCE_BY_KEY]
        lines = [f"<h2>{e(tr('Review'))}</h2>",
                 f"<p><b>{e(tr('Source'))}:</b> {e(so[0] if so else '—')}<br><b>{e(tr('Destination'))}:</b> {e(do[0] if do else '—')}</p>",
                 f"<p><b>{e(tr('Repositories'))} ({len(repos)}):</b> {e(', '.join(r['name'] for r in repos[:30]))}"
                 + (" …" if len(repos) > 30 else "") + "</p>", f"<p><b>{e(tr('Resources'))}:</b></p><ul>"]
        for r in res:
            tag = {Support.FULL: "", Support.PARTIAL: f" — <i>{e(tr('partial'))}</i>",
                   Support.UNSUPPORTED: f" — <b>{e(tr('not supported'))}</b>"}[r.support]
            lines.append(f"<li>{e(tr(r.label))}{tag}</li>")
        lines.append("</ul>")
        conflicts = self.browser.conflicts_in_selection()
        if conflicts and "allow_existing" not in opts:
            lines.append(f"<p style='color:#ff7b7b'><b>{e(tr('Conflicts'))}:</b> " + e(", ".join(conflicts)) +
                         f"<br>{e(tr('These already exist at the destination and will fail unless you allow reusing them.'))}</p>")
        self.review.setHtml("".join(lines))

    def _start(self):
        so, do = self.src.owner(), self.dst.owner()
        repos = self.browser.selected_repos()
        if not confirm(self, self.state, tr("Start migration"),
                       tr("Migrate {n} repositories from {s} to {d}?", n=len(repos), s=so[0], d=do[0]), force=True):
            return
        try:
            job = self.state.start_migration(repos, so[0], so[1], do[0], do[1], self.config.options())
        except Exception as ex:
            self.start_note.setText(str(ex)); return
        self.started.emit(job)
