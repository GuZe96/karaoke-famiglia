"""Aggiornamento automatico dalle release di GitHub (solo nell'exe).

All'avvio e poi ogni 5 minuti si guarda l'ultima release; se è più nuova si scarica e si prepara in una cartella accanto
al programma. L'installazione parte solo quando l'utente conferma il riavvio: l'exe nuovo aspetta che il vecchio si
chiuda, sostituisce i file del programma (mai la cartella `dati`) e lo riapre. Se qualcosa va storto rimette i vecchi.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from karaoke import __version__, deps

REPO = "GuZe96/soprano"
ASSET = "Soprano-portable.zip"
EVERY_MS = 5 * 60 * 1000
FLAG = "--apply-update"
PART = "_scarico-"
EXE, LIBS, FAILED = "Soprano.exe", "_internal", "errore-aggiornamento.txt"


def app_dir() -> Path:
    return Path(sys.executable).parent


def staging(app: Path) -> Path:
    return app / "_aggiornamento"


def parse_version(text: str) -> tuple[int, ...]:
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", text.strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def _latest() -> dict:
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                 headers={"User-Agent": deps.UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def find_update(release: dict, current: str = __version__) -> tuple[str, str, str, int] | None:
    """(versione, indirizzo, sha256, byte) se la release è più nuova e ha il pacchetto con la sua impronta."""
    version = parse_version(release.get("tag_name") or "")
    if not version or version <= parse_version(current) or release.get("draft") or release.get("prerelease"):
        return None
    for a in release.get("assets") or []:
        kind, _, digest = (a.get("digest") or "").partition(":")
        if a.get("name") == ASSET and kind == "sha256" and digest:
            return ".".join(map(str, version)), a["browser_download_url"], digest, a.get("size") or 0
    return None


def ready_version(app: Path) -> str:
    """Versione già scaricata e pronta da installare ("" se non c'è)."""
    try:
        version = (staging(app) / "pronto.txt").read_text().strip()
    except OSError:
        return ""
    return version if parse_version(version) > parse_version(__version__) else ""


def prepare(app: Path, version: str, url: str, sha256: str, size: int = 0, percent=lambda _p: None,
            stopped=lambda: False) -> None:
    folder = staging(app).with_suffix(".tmp")  # una versione già pronta resta usabile finché questa non è completa
    archive = app / f"{PART}{version}.zip"  # fuori dalla cartella: se la rete cade si riprende da dove era arrivato
    for old in app.glob(PART + "*"):
        if not old.name.startswith(archive.name):
            old.unlink(missing_ok=True)
    deps.download(url, archive, sha256, lambda done: percent(100 * done // size) if size else None, stopped)
    shutil.rmtree(folder, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)
    archive.unlink()
    if not (folder / "Soprano" / EXE).is_file():
        raise deps.DepsError("pacchetto senza " + EXE)
    (folder / "pronto.txt").write_text(version)
    if staging(app).exists():
        shutil.rmtree(staging(app))
    _retry(folder.rename, staging(app))


def _run(cmd: list[str], cwd: Path) -> None:
    # PyInstaller passa ai figli le sue variabili: senza azzerarle il nuovo exe userebbe le librerie di questo
    subprocess.Popen(cmd, cwd=str(cwd), env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})


def start_install(app: Path) -> None:
    """Avvia l'exe nuovo, che aspetta la chiusura di questo."""
    if not ready_version(app):  # lo si sta sostituendo con uno ancora più nuovo
        raise OSError("pacchetto non pronto")
    _run([str(staging(app) / "Soprano" / EXE), FLAG, str(app), str(os.getpid())], staging(app))


def _wait_exit(pid: int, seconds: int = 120) -> bool:
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return True  # già chiuso
    done = k.WaitForSingleObject(ctypes.c_void_p(h), seconds * 1000) == 0
    k.CloseHandle(ctypes.c_void_p(h))
    return done


def _retry(fn, *args, tries: int = 20) -> None:
    for n in range(tries):  # l'antivirus può tenere occupati i file per qualche istante
        try:
            return fn(*args)
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(0.5)


def _remove(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)


def replace_files(new: Path, app: Path, tries: int = 20) -> None:
    """Mette i file di `new` al posto di quelli in `app`. O tutto, o resta la versione di prima."""
    names = (LIBS, EXE)
    for n in names:
        _remove(app / (n + ".old"))
        _remove(app / (n + ".new"))
    moved = []
    try:
        # la parte lenta si fa a fianco: se il PC si spegne qui, il programma di prima è intero
        shutil.copytree(new / LIBS, app / (LIBS + ".new"))
        shutil.copy2(new / EXE, app / (EXE + ".new"))
        for n in names:
            _retry((app / n).rename, app / (n + ".old"), tries=tries)
            moved.append(n)
            _retry((app / (n + ".new")).rename, app / n, tries=tries)
    except OSError:
        for n in reversed(moved):
            _remove(app / n)
            (app / (n + ".old")).rename(app / n)
        for n in names:
            _remove(app / (n + ".new"))
        raise


def apply(args: list[str]) -> int:
    """Eseguito dall'exe nuovo: args = cartella del programma, processo da aspettare."""
    app, pid = Path(args[0]), int(args[1])
    if not _wait_exit(pid):
        return 1  # il programma è ancora aperto: non si tocca nulla, l'aggiornamento resta pronto
    try:
        replace_files(app_dir(), app)
    except OSError as e:
        (app / FAILED).write_text(str(e), encoding="utf-8")
    finally:  # riuscito o no, il programma si riapre
        _run([str(app / EXE)], app)
    return 0


def take_failure(app: Path) -> str:
    """Perché l'ultimo aggiornamento non è riuscito ("" se è andato bene): si dice una volta sola."""
    try:
        why = (app / FAILED).read_text(encoding="utf-8")
        (app / FAILED).unlink()
        return why
    except OSError:
        return ""


def cleanup(app: Path) -> None:
    """Dopo un aggiornamento toglie i vecchi file e il pacchetto già installato."""
    for n in (LIBS, EXE):
        try:
            _remove(app / (n + ".old"))
        except OSError:
            pass
    shutil.rmtree(staging(app).with_suffix(".tmp"), ignore_errors=True)
    for old in app.glob(PART + "*"):
        if parse_version(old.name.removeprefix(PART).partition(".zip")[0]) <= parse_version(__version__):
            old.unlink(missing_ok=True)
    if not ready_version(app):
        shutil.rmtree(staging(app), ignore_errors=True)


class Updater(QObject):
    ready = Signal(str)  # versione pronta: manca solo il riavvio
    progress = Signal(str, int)  # versione, percentuale scaricata; -1 = interrotto

    def __init__(self, app: Path, parent=None):
        super().__init__(parent)
        self.app = app
        self._thread: threading.Thread | None = None
        self._stop = self._cleaned = False
        self._told = ""
        self._timer = QTimer(self)
        self._timer.setInterval(EVERY_MS)
        self._timer.timeout.connect(self.check)

    def start(self) -> None:
        self._timer.start()
        QTimer.singleShot(3000, self.check)

    def stop(self) -> None:
        self._stop = True
        self._timer.stop()

    def check(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._work, name="updater", daemon=True)
            self._thread.start()

    def _work(self) -> None:
        if not self._cleaned:
            self._cleaned = True
            cleanup(self.app)
        try:
            found = find_update(_latest())
            have = ready_version(self.app)
            if found and parse_version(found[0]) > parse_version(have or __version__):
                shown = [-1]

                def percent(p: int) -> None:
                    if p != shown[0]:
                        shown[0] = p
                        self.progress.emit(found[0], p)
                prepare(self.app, *found, percent=percent, stopped=lambda: self._stop)
        except Exception:  # niente rete, GitHub occupato, disco pieno: si riprova fra 5 minuti
            if not self._stop:
                self.progress.emit("", -1)
        have = ready_version(self.app)
        if have and have != self._told and not self._stop:
            self._told = have
            self.ready.emit(have)
