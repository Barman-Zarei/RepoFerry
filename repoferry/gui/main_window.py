from repoferry.qtcompat.QtCore import Qt
from repoferry.qtcompat.QtWidgets import QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QStackedWidget, QWidget

from repoferry import APP_NAME

from .pages.about import AboutPage
from .pages.config_panel import ConfigPanel
from .pages.dashboard import DashboardPage
from .pages.logs import LogsPage
from .pages.monitor import MonitorPage
from .pages.repo_browser import RepoBrowser
from .pages.reports import ReportsPage
from .pages.settings import SettingsPage
from .pages.wizard import WizardPage
from .strings import set_language, tr
from .theme import stylesheet
from .widgets import page_header, confirm
from repoferry.qtcompat.QtWidgets import QComboBox, QHBoxLayout as HB, QLabel, QPushButton, QVBoxLayout


class BrowserPage(QWidget):
    """Standalone repository browser with its own owner selectors."""
    def __init__(self, state, on_send):
        super().__init__()
        self.state = state
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24)
        lay.addWidget(page_header(tr("Repository Browser"), tr("Browse, search and select repositories, then send them to the wizard.")))
        bar = HB()
        self.so, self.do = QComboBox(), QComboBox()
        load = QPushButton(tr("Load repositories")); send = QPushButton(tr("Send selection to wizard")); send.setObjectName("primary")
        for l, w in ((tr("Source"), self.so), (tr("Destination"), self.do)):
            bar.addWidget(QLabel(l)); bar.addWidget(w, 1)
        bar.addWidget(load); bar.addWidget(send); lay.addLayout(bar)
        self.browser = RepoBrowser(state); lay.addWidget(self.browser, 1)
        load.clicked.connect(self.load); send.clicked.connect(lambda: on_send(self.browser.selected_repos()))
        state.accounts_changed.connect(self.refresh); self.refresh()

    def refresh(self):
        for combo, role in ((self.so, "source"), (self.do, "dest")):
            combo.clear()
            for login, is_org in self.state.owners(role):
                combo.addItem(login, (login, is_org))

    def load(self):
        s, d = self.so.currentData(), self.do.currentData()
        if s:
            self.browser.configure(s[0], s[1], d[0] if d else None, d[1] if d else False)
            self.browser.reload()


class ConfigPage(QWidget):
    def __init__(self, on_apply):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 24, 24, 24)
        lay.addWidget(page_header(tr("Migration Configuration"), tr("Choose which resources to migrate. Unsupported and partial resources are marked.")))
        self.panel = ConfigPanel(); lay.addWidget(self.panel, 1)
        b = QPushButton(tr("Apply to wizard")); b.setObjectName("primary"); b.clicked.connect(lambda: on_apply(self.panel.options()))
        lay.addWidget(b)


class MainWindow(QMainWindow):
    def __init__(self, state):
        super().__init__()
        self.state = state
        self.setWindowTitle(APP_NAME); self.resize(1280, 820)
        set_language(state.setting("language", "en"))
        root = QWidget(); h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        self.nav = QListWidget(); self.nav.setObjectName("nav"); self.nav.setFixedWidth(230)
        self.stack = QStackedWidget(); h.addWidget(self.nav); h.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.dashboard = DashboardPage(state); self.wizard = WizardPage(state)
        self.browser_page = BrowserPage(state, self._send_selection)
        self.config_page = ConfigPage(lambda o: (self.wizard.set_options(o), self.show_page("wizard")))
        self.monitor = MonitorPage(state); self.logs = LogsPage(state); self.reports = ReportsPage(state)
        self.settings = SettingsPage(state); self.about = AboutPage()
        self.pages = {}
        for key, icon, title, w in (("dashboard", "⌂", "Dashboard", self.dashboard), ("wizard", "⇄", "Migration Wizard", self.wizard),
                                    ("browser", "☰", "Repository Browser", self.browser_page), ("config", "☑", "Configuration", self.config_page),
                                    ("monitor", "▶", "Live Monitor", self.monitor), ("logs", "≣", "Logs", self.logs),
                                    ("reports", "▤", "Reports", self.reports), ("settings", "⚙", "Settings", self.settings),
                                    ("about", "ⓘ", "About", self.about)):
            it = QListWidgetItem(f"{icon}   {tr(title)}"); it.setData(Qt.UserRole, key); self.nav.addItem(it)
            self.stack.addWidget(w); self.pages[key] = w
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.dashboard.start_wizard.connect(lambda: self.show_page("wizard"))
        self.dashboard.job_started.connect(self._job_started); self.wizard.started.connect(self._job_started)
        self.wizard.open_settings.connect(lambda: self.show_page("settings"))
        state.settings_changed.connect(self.apply_theme)
        state.job_state.connect(lambda s: self.statusBar().showMessage(tr("Migration {s}", s=s)))
        self.apply_theme(); self.nav.setCurrentRow(0)

    def apply_theme(self):
        app = QApplication.instance()
        if app: app.setStyleSheet(stylesheet(self.state.setting("theme", "dark")))

    def show_page(self, key):
        self.nav.setCurrentRow(list(self.pages).index(key))

    def _send_selection(self, repos):
        self.wizard.set_selection(repos); self.show_page("wizard")

    def _job_started(self, job_id):
        self.monitor.reset(); self.show_page("monitor")

    def closeEvent(self, e):
        if self.state.is_running():
            if not confirm(self, self.state, tr("Quit"), tr("A migration is running. Stop it safely and quit? It can be resumed later."), force=True):
                e.ignore(); return
        self.state.shutdown()
        e.accept()
