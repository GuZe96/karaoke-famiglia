"""Sincronizzazione del testo in background (WhisperX), per i testi senza tempi.

Un lavoro alla volta. Funziona a passi e ogni errore è un messaggio leggibile: non blocca mai l'app.
"""
from __future__ import annotations

import re
import shutil
import threading

from PySide6.QtCore import QObject, Signal

from karaoke.i18n import tr
from karaoke.downloads.ytdlp_backend import DownloadError
from karaoke.library.db import Library
from karaoke.lyrics.align import match_lyrics, to_enhanced_lrc
from karaoke.lyrics.media import find_lrc

_TAGS = re.compile(r"\[[^\]]*\]|<[^>]*>")


def lyric_lines(text: str) -> list[str]:
    """Righe di testo pulite da tempi e metadati (ar:, ti: ...)."""
    out = []
    for ln in text.splitlines():
        if re.match(r"\s*\[[a-z]{2,6}:[^\]]*\]\s*$", ln, re.I):
            continue
        ln = _TAGS.sub("", ln).strip()
        if ln:
            out.append(ln)
    return out


class ProcessingManager(QObject):
    event = Signal(str)  # riga per l'attività
    step = Signal(int, str)  # id brano, passo in corso
    finished = Signal(int, bool, str)  # id brano, riuscito, messaggio
    changed = Signal()  # la libreria è cambiata

    def __init__(self, library: Library, recognizer):
        super().__init__()
        self.library, self.recognizer = library, recognizer
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._queue: list[int] = []

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, timeout: float | None = None) -> None:
        t = self._thread
        if t:
            t.join(timeout)

    def prepare(self, song_id: int) -> None:
        with self._lock:
            self._queue.append(song_id)
            if not self.busy:
                self._thread = threading.Thread(target=self._loop, name="processing", daemon=True)
                self._thread.start()

    def _loop(self) -> None:
        while True:
            with self._lock:
                if not self._queue:
                    return
                sid = self._queue.pop(0)
            try:
                msg = self.run_one(sid)
                self.finished.emit(sid, True, msg)
            except DownloadError as e:
                self.finished.emit(sid, False, str(e))
            except Exception as e:  # mai fermare l'app
                self.finished.emit(sid, False, tr("Errore inatteso: {}", e))
            self.changed.emit()

    def run_one(self, song_id: int) -> str:
        song = self.library.get(song_id)
        if song is None:
            raise DownloadError(tr("Brano non trovato."))
        return f"{song.label}: {self._sync(song)}."

    def _sync(self, song) -> str:
        media = self.library.media_path(song)
        lrc, orig, txt = find_lrc(media), media.with_suffix(".lrc.orig"), media.with_suffix(".txt")
        if orig.exists():  # un tentativo precedente ha lasciato il testo originale con i tempi: ripristinalo
            shutil.copy2(orig, media.with_suffix(".lrc"))
            return tr("ripristinato il testo originale con i tempi (non serve altro)")
        if lrc is not None:
            return tr("il testo ha già i tempi, non serve sincronizzare")
        if not txt.exists():
            raise DownloadError(tr("Manca il testo: usa prima «Cerca testo…»."))
        from karaoke.lyrics.media import read_text_guess
        lines = lyric_lines(read_text_guess(txt))
        if not lines:
            raise DownloadError(tr("Il testo è vuoto."))
        self.step.emit(song.id, tr("Sincronizzo il testo parola per parola…"))
        self.event.emit(tr("Sincronizzazione: {}", song.label))
        heard = self.recognizer.words(media, song.language[:2].lower() if song.language else None)
        timed = match_lyrics(lines, heard)
        if not any(timed):
            raise DownloadError(tr("Non sono riuscito ad allineare il testo: controlla che sia quello giusto."))
        media.with_suffix(".lrc").write_text(to_enhanced_lrc(timed), encoding="utf-8")
        return tr("testo sincronizzato")
