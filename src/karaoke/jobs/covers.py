"""Cerca le copertine in sottofondo, un brano alla volta."""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, Signal

from karaoke.i18n import tr
from karaoke.library import covers

PAUSE = 3.0  # iTunes accetta circa 20 ricerche al minuto


class CoverFetcher(QObject):
    changed = Signal()  # salvata una copertina
    finished = Signal(str)  # riepilogo

    def __init__(self, library, parent=None):
        super().__init__(parent)
        self.library = library
        self._todo: list = []
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def fetch(self, songs) -> None:
        with self._lock:
            self._todo += songs
            if self._todo and self._thread is None:
                self._thread = threading.Thread(target=self._loop, name="covers", daemon=True)
                self._thread.start()

    def _loop(self) -> None:
        found = missing = 0
        error = ""
        while True:
            with self._lock:
                if not self._todo:
                    self._thread = None
                    break
                song = self._todo.pop(0)
            if found + missing:
                time.sleep(PAUSE)
            try:
                data = covers.find_cover(song.artist, song.title)
                if data and covers.save_cover(self.library.root / song.folder, data):
                    found += 1
                    self._emit(self.changed)
                else:
                    missing += 1
            except OSError:
                error = " " + tr("Ricerca interrotta: nessuna connessione o servizio occupato, riprova più tardi.")
                with self._lock:
                    self._todo.clear()
        self._emit(self.finished, tr("Copertine: {} trovate, {} non trovate.", found, missing) + error)

    def _emit(self, signal, *args) -> None:
        try:
            signal.emit(*args)
        except RuntimeError:  # finestra chiusa mentre si cercava
            with self._lock:
                self._todo.clear()
