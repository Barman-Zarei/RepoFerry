from repoferry.qtcompat.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from repoferry.core.credentials import delete_token, save_token

from ..strings import LANGUAGES, set_language, tr
from ..widgets import confirm, page_header


class SettingsPage(QWidget):
    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        outer = QVBoxLayout(self); outer.setContentsMargins(24, 24, 24, 24)
        outer.addWidget(page_header(tr("Settings"), tr("Everything is saved automatically.")))
        scroll = QScrollArea(); scroll.setWidgetResizable(True); outer.addWidget(scroll, 1)
        body = QWidget(); lay = QVBoxLayout(body); scroll.setWidget(body)

        # authentication
        g = QGroupBox(tr("GitHub authentication")); f = QVBoxLayout(g)
        hint = QLabel(tr("Use a personal access token with the repo scope (and read:org for organizations). "
                         "Tokens are kept in your operating system's secure keyring.")); hint.setObjectName("muted"); hint.setWordWrap(True)
        f.addWidget(hint)
        self.fields, self.status = {}, {}
        for role, title in (("source", tr("Source token")), ("dest", tr("Destination token"))):
            row = QHBoxLayout()
            e = QLineEdit(); e.setEchoMode(QLineEdit.Password); e.setPlaceholderText(title)
            vb = QPushButton(tr("Verify & save")); rm = QPushButton(tr("Remove"))
            st = QLabel(); st.setObjectName("muted")
            vb.clicked.connect(lambda _=False, r=role: self.verify(r)); rm.clicked.connect(lambda _=False, r=role: self.remove(r))
            row.addWidget(e, 1); row.addWidget(vb); row.addWidget(rm)
            f.addWidget(QLabel(title)); f.addLayout(row); f.addWidget(st)
            self.fields[role], self.status[role] = e, st
        self.same = QCheckBox(tr("Use the source token for the destination too")); f.addWidget(self.same)
        lay.addWidget(g)

        # appearance
        g = QGroupBox(tr("Appearance")); form = QFormLayout(g)
        self.theme = QComboBox(); self.theme.addItem(tr("Dark"), "dark"); self.theme.addItem(tr("Light"), "light")
        self.theme.setCurrentIndex(0 if state.setting("theme", "dark") == "dark" else 1)
        self.theme.currentIndexChanged.connect(lambda _: state.set_setting("theme", self.theme.currentData()))
        self.lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        self.lang.currentIndexChanged.connect(lambda _: (set_language(self.lang.currentData()), state.set_setting("language", self.lang.currentData())))
        form.addRow(tr("Theme"), self.theme); form.addRow(tr("Language"), self.lang); lay.addWidget(g)

        # network / retry
        g = QGroupBox(tr("Network and retries")); form = QFormLayout(g)
        self.retries = QSpinBox(); self.retries.setRange(0, 10); self.retries.setValue(int(state.setting("retries", 3)))
        self.retries.valueChanged.connect(lambda v: state.set_setting("retries", v))
        self.base = QLineEdit(state.setting("api_base", "https://api.github.com"))
        self.base.editingFinished.connect(lambda: state.set_setting("api_base", self.base.text().strip() or "https://api.github.com"))
        note = QLabel(tr("Retry and API settings apply the next time an account is verified.")); note.setObjectName("muted")
        form.addRow(tr("Retries per request"), self.retries); form.addRow(tr("API base URL"), self.base); form.addRow(note)
        lay.addWidget(g)

        # backup
        g = QGroupBox(tr("Backup")); form = QFormLayout(g)
        self.backup = QCheckBox(tr("Back up the application database before each migration"))
        self.backup.setChecked(bool(state.setting("backup_enabled", False)))
        self.backup.toggled.connect(lambda v: state.set_setting("backup_enabled", v))
        self.bdir = QLineEdit(state.setting("backup_dir", "")); self.bdir.setPlaceholderText(tr("Default application folder"))
        self.bdir.editingFinished.connect(lambda: state.set_setting("backup_dir", self.bdir.text().strip()))
        browse = QPushButton(tr("Browse…")); browse.clicked.connect(self._browse)
        now = QPushButton(tr("Back up now")); now.clicked.connect(self._backup_now)
        self.bstatus = QLabel(); self.bstatus.setObjectName("muted"); self.bstatus.setWordWrap(True)
        r = QHBoxLayout(); r.addWidget(self.bdir, 1); r.addWidget(browse)
        form.addRow(self.backup); form.addRow(tr("Folder"), r); form.addRow(now); form.addRow(self.bstatus); lay.addWidget(g)

        # preferences
        g = QGroupBox(tr("Preferences")); v = QVBoxLayout(g)
        self.confirm = QCheckBox(tr("Ask for confirmation before cancelling a running migration"))
        self.confirm.setChecked(bool(state.setting("confirm", True)))
        self.confirm.toggled.connect(lambda x: state.set_setting("confirm", x)); v.addWidget(self.confirm); lay.addWidget(g)
        lay.addStretch()
        state.accounts_changed.connect(self._refresh_status); self._refresh_status()

    def _refresh_status(self):
        for role in ("source", "dest"):
            a = self.state.accounts[role]
            self.status[role].setText(tr("Connected as @{login}", login=a["login"]) if a else tr("Not connected"))

    def verify(self, role):
        token = self.fields["source" if (role == "dest" and self.same.isChecked()) else role].text().strip()
        if not token:
            self.status[role].setText(tr("Enter a token first.")); return
        self.status[role].setText(tr("Verifying…"))

        def ok(acc):
            where = save_token(role, token)
            self.status[role].setText(tr("Connected as @{login} (stored in {where})", login=acc["login"],
                                         where=tr("OS keyring") if where == "keyring" else tr("memory for this session only")))
            self.fields[role].clear()

        self.state.connect_account(role, token, ok, lambda m: self.status[role].setText(tr("Failed: {m}", m=m)))

    def remove(self, role):
        if confirm(self, self.state, tr("Remove token"), tr("Remove the stored token and disconnect this account?"), force=True):
            delete_token(role); self.state.disconnect_account(role)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, tr("Backup folder"))
        if d:
            self.bdir.setText(d); self.state.set_setting("backup_dir", d)

    def _backup_now(self):
        try:
            self.bstatus.setText(tr("Saved: {p}", p=self.state.backup_now()))
        except Exception as e:
            self.bstatus.setText(tr("Backup failed: {m}", m=str(e)))
