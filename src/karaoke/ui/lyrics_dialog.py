"""Ricerca del testo di un brano su LRCLIB, con anteprima."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from karaoke.lyrics import lrclib
from karaoke.ui.downloads_tab import Task


class LyricsSearchDialog(QDialog):
    def __init__(self, query: str, search_fn=lrclib.search, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cerca testo (LRCLIB)")
        self.resize(900, 520)
        self._search_fn = search_fn
        self._tasks: list[Task] = []
        self.results: list[lrclib.LrcResult] = []
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.query = QLineEdit(query)
        self.go = QPushButton("Cerca")
        top.addWidget(self.query, 1)
        top.addWidget(self.go)
        v.addLayout(top)
        split = QSplitter(Qt.Horizontal)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Titolo", "Artista", "Durata", "Tempi"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 200)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        split.addWidget(self.tree)
        split.addWidget(self.preview)
        split.setSizes([480, 400])
        v.addWidget(split, 1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Usa questo testo")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.go.clicked.connect(self.run_search)
        self.query.returnPressed.connect(self.run_search)
        self.tree.currentItemChanged.connect(self._show)
        self.tree.itemDoubleClicked.connect(lambda *_: self.accept())

    def run_search(self) -> None:
        self.msg.setText("Cerco…")
        t = Task(lambda: self._search_fn(self.query.text()))
        self._tasks.append(t)

        def done(res, err):
            self._tasks.remove(t)
            self.fill(res or [], err)
        t.result.connect(done)
        t.start()

    def fill(self, results: list[lrclib.LrcResult], err: str = "") -> None:
        self.results = results
        self.tree.clear()
        for i, r in enumerate(results):
            it = QTreeWidgetItem([r.title, r.artist, r.duration_text, "sì" if r.has_sync else "no (solo testo)"])
            it.setData(0, Qt.UserRole, i)
            self.tree.addTopLevelItem(it)
        if results:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.msg.setText(err or ("" if results else "Nessun testo trovato: prova a cambiare le parole, "
                                 "oppure importa a mano un file .lrc."))

    def _show(self, cur, _prev=None) -> None:
        if cur is None:
            self.preview.clear()
            return
        r = self.results[cur.data(0, Qt.UserRole)]
        self.preview.setPlainText(r.synced if r.has_sync else r.plain)

    def chosen(self) -> lrclib.LrcResult | None:
        it = self.tree.currentItem()
        return self.results[it.data(0, Qt.UserRole)] if it else None
