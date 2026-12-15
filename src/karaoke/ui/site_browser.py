"""Browser interno per i siti di basi karaoke.

Accesso e pagamento li fa l'utente sul sito. Il profilo è «off the record»: nessuna password né cookie
viene salvato su disco. Dei file che il sito fa scaricare entrano in libreria solo quelli supportati
(video, audio, LRC, CDG, ZIP): tutto il resto (es. .exe) viene rifiutato.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from karaoke.i18n import tr
from karaoke.library.db import Library
from karaoke.sites.sites import Site, download_allowed


class SiteBrowser(QDialog):
    imported = Signal(object)  # ImportReport

    def __init__(self, library: Library, site: Site, query: str = "", parent=None):
        super().__init__(parent)
        from PySide6.QtWebEngineCore import QWebEngineProfile
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.library, self.site = library, site
        self.setWindowTitle(tr("{} — accedi e scarica qui", site.name))
        self.resize(1100, 760)
        self.tmp = Path(tempfile.mkdtemp(prefix="karaoke_dl_"))
        self._pending: dict[object, Path] = {}
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.back, self.home = QPushButton(tr("Indietro")), QPushButton(tr("Sito"))
        self.addr = QLineEdit()
        self.addr.setReadOnly(True)
        for w in (self.back, self.home, self.addr):
            bar.addWidget(w)
        lay.addLayout(bar)
        self.note = QLabel(tr("Accedi e paga sul sito se serve. Qui non viene salvata nessuna password. Dai pulsanti di download del sito i file vanno in libreria da soli."))
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.profile = QWebEngineProfile(self)  # senza nome = nulla su disco
        from PySide6.QtWebEngineCore import QWebEnginePage
        self.view = QWebEngineView()
        self.view.setPage(QWebEnginePage(self.profile, self.view))
        lay.addWidget(self.view, 1)
        self.profile.downloadRequested.connect(self.on_download)
        self.view.urlChanged.connect(lambda u: self.addr.setText(u.toString()))
        self.back.clicked.connect(self.view.back)
        self.home.clicked.connect(lambda: self.view.setUrl(QUrl(site.url)))
        self.view.setUrl(QUrl(site.search_for(query) if query else site.url))

    def on_download(self, dl) -> None:
        name = dl.downloadFileName()
        if not download_allowed(name):
            dl.cancel()
            self.note.setText(tr("Rifiutato «{}»: non è un formato supportato (solo video, audio, LRC, CDG, ZIP).", name))
            return
        dl.setDownloadDirectory(str(self.tmp))
        dl.setDownloadFileName(name)
        self._pending[dl] = self.tmp / name
        dl.isFinishedChanged.connect(lambda d=dl: self._finished(d))
        dl.accept()
        self.note.setText(tr("Scarico «{}»…", name))

    def _finished(self, dl) -> None:
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest as D
        path = self._pending.pop(dl, None)
        if path is None:
            return
        if dl.state() != D.DownloadState.DownloadCompleted:
            self.note.setText(tr("Download di «{}» non riuscito.", path.name))
            return
        from karaoke.importer.importer import import_paths
        rep = import_paths(self.library, [path])
        self.note.setText(tr("«{}»: importati {}, doppioni {}, errori {}.", path.name, len(rep.imported), len(rep.duplicates), len(rep.errors) + len(rep.skipped)))
        self.imported.emit(rep)

    def done(self, r: int) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)
        super().done(r)
