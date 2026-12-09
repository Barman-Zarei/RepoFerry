from repoferry.qtcompat.QtCore import Qt, Signal
from repoferry.qtcompat.QtGui import QColor
from repoferry.qtcompat.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..strings import tr
from ..widgets import StateStack


def normalize(r):
    return {"owner": r["owner"]["login"], "name": r["name"], "private": bool(r.get("private")),
            "description": r.get("description") or "", "default_branch": r.get("default_branch") or "main",
            "has_wiki": bool(r.get("has_wiki", True))}


def full_name(r):
    return f'{r["owner"]}/{r["name"]}'


class RepoBrowser(QWidget):
    """Fetches, filters, paginates and multi-selects repositories; flags destination conflicts."""
    selection_changed = Signal(int)

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.repos, self.selected, self.conflicts = [], {}, set()
        self.page, self._ctx, self._req = 0, None, 0
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText(tr("Search repositories…")); self.search.setClearButtonEnabled(True)
        self.vis = QComboBox(); self.vis.addItems([tr("All"), tr("Public"), tr("Private")])
        self.size = QComboBox()
        for n in (10, 25, 50, 100):
            self.size.addItem(tr("{n} per page", n=n), n)
        self.size.setCurrentIndex(1)
        self.btn_all = QPushButton(tr("Select all")); self.btn_none = QPushButton(tr("Deselect all"))
        self.btn_refresh = QPushButton(tr("Refresh"))
        top.addWidget(self.search, 1)
        for w in (self.vis, self.size, self.btn_all, self.btn_none, self.btn_refresh):
            top.addWidget(w)
        lay.addLayout(top)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["", tr("Repository"), tr("Description"), tr("Visibility"),
                                              tr("Default branch"), tr("Destination")])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True); self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        for c in (0, 1, 3, 4, 5):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.stack = StateStack(self.table, tr("No repositories match."))
        lay.addWidget(self.stack, 1)
        bot = QHBoxLayout()
        self.prev = QPushButton(tr("‹ Previous")); self.next = QPushButton(tr("Next ›"))
        self.page_label = QLabel(); self.page_label.setObjectName("muted")
        self.count_label = QLabel(); self.count_label.setObjectName("muted")
        bot.addWidget(self.prev); bot.addWidget(self.next); bot.addWidget(self.page_label)
        bot.addStretch(); bot.addWidget(self.count_label)
        lay.addLayout(bot)
        self.search.textChanged.connect(self._refilter)
        self.vis.currentIndexChanged.connect(self._refilter)
        self.size.currentIndexChanged.connect(self._refilter)
        self.btn_all.clicked.connect(self.select_all); self.btn_none.clicked.connect(self.deselect_all)
        self.btn_refresh.clicked.connect(self.reload); self.stack.retry.connect(self.reload)
        self.prev.clicked.connect(lambda: self._goto(self.page - 1)); self.next.clicked.connect(lambda: self._goto(self.page + 1))
        self.table.itemChanged.connect(self._item_changed)
        self.stack.set_empty(tr("Choose accounts, then load repositories."))

    # data ---------------------------------------------------------------
    def configure(self, src_owner, src_is_org, dst_owner, dst_is_org):
        ctx = (src_owner, src_is_org, dst_owner, dst_is_org)
        changed = ctx != self._ctx
        self._ctx = ctx
        return changed

    def reload(self):
        src = self.state.client("source")
        if not src or not self._ctx:
            self.stack.set_error(tr("Connect your source account in Settings first."))
            return
        so, s_org, do, d_org = self._ctx
        dst = self.state.client("dest")
        self._req += 1
        req = self._req
        self.stack.set_loading()

        def work():
            repos = [normalize(r) for r in src.list_repos(so, s_org)]
            names = None
            if dst and do:
                try:
                    names = {r["name"].lower() for r in dst.list_repos(do, d_org)}
                except Exception:
                    names = None  # conflict detection is best-effort
            return repos, names

        def ok(res):
            if req == self._req:
                self._set_data(*res)

        def err(msg):
            if req == self._req:
                self.stack.set_error(msg)

        self.state.async_.run(work, ok, err)

    def _set_data(self, repos, dest_names):
        self.repos = repos
        self.conflicts = {full_name(r) for r in repos if dest_names and r["name"].lower() in dest_names}
        self.selected = {k: v for k, v in self.selected.items() if k in {full_name(r) for r in repos}}
        self.page = 0
        self._render()
        self.selection_changed.emit(len(self.selected))

    # view ---------------------------------------------------------------
    def _filtered(self):
        q, v = self.search.text().strip().lower(), self.vis.currentIndex()
        out = []
        for r in self.repos:
            if (v == 1 and r["private"]) or (v == 2 and not r["private"]):
                continue
            if q and q not in r["name"].lower() and q not in r["description"].lower():
                continue
            out.append(r)
        return out

    def _refilter(self):
        self.page = 0
        self._render()

    def _goto(self, p):
        self.page = p
        self._render()

    def _render(self):
        rows = self._filtered()
        size = self.size.currentData()
        pages = max(1, -(-len(rows) // size))
        self.page = max(0, min(self.page, pages - 1))
        chunk = rows[self.page * size:(self.page + 1) * size]
        self.table.blockSignals(True)
        self.table.setRowCount(len(chunk))
        for i, r in enumerate(chunk):
            key = full_name(r)
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Checked if key in self.selected else Qt.Unchecked)
            chk.setData(Qt.UserRole, r)
            self.table.setItem(i, 0, chk)
            conflict = key in self.conflicts
            vals = [r["name"], r["description"], tr("Private") if r["private"] else tr("Public"), r["default_branch"],
                    tr("Already exists") if conflict else (tr("Free") if self.conflicts or self._ctx else "")]
            for c, v in enumerate(vals, start=1):
                it = QTableWidgetItem(v); it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                if c == 5 and conflict:
                    it.setForeground(QColor("#ff7b7b"))
                self.table.setItem(i, c, it)
        self.table.blockSignals(False)
        if not self.repos:
            self.stack.set_empty(tr("This account has no repositories."))
        elif not rows:
            self.stack.set_empty(tr("No repositories match."))
        else:
            self.stack.set_content()
        self.prev.setEnabled(self.page > 0); self.next.setEnabled(self.page < pages - 1)
        self.page_label.setText(tr("Page {p} / {n} · {t} repositories", p=self.page + 1, n=pages, t=len(rows)))
        self.count_label.setText(tr("{n} selected", n=len(self.selected)))

    # selection ----------------------------------------------------------
    def _item_changed(self, item):
        if item.column() != 0:
            return
        r = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked:
            self.selected[full_name(r)] = r
        else:
            self.selected.pop(full_name(r), None)
        self.count_label.setText(tr("{n} selected", n=len(self.selected)))
        self.selection_changed.emit(len(self.selected))

    def select_all(self):
        for r in self._filtered():
            self.selected[full_name(r)] = r
        self._render(); self.selection_changed.emit(len(self.selected))

    def deselect_all(self):
        self.selected.clear()
        self._render(); self.selection_changed.emit(0)

    def selected_repos(self):
        return list(self.selected.values())

    def set_selected(self, repos):
        self.selected = {full_name(r): r for r in repos}
        self._render(); self.selection_changed.emit(len(self.selected))

    def conflicts_in_selection(self):
        return [k for k in self.selected if k in self.conflicts]
