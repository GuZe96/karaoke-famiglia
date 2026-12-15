"""Programmi che Soprano usa ma non contiene (libmpv, FFmpeg, Deno): si scaricano da soli al primo avvio.

Stanno in una cartella a parte, così gli aggiornamenti del programma restano piccoli e non li riscaricano.
Indirizzi e impronte SHA-256 sono in deps.json, scritto da tools/make_deps.py: un file diverso viene rifiutato.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from karaoke import __version__
from karaoke.config import portable_dir
from karaoke.i18n import tr

MANIFEST = Path(__file__).with_name("deps.json")
UA = f"Soprano/{__version__}"


class DepsError(RuntimeError):
    pass


class Stopped(RuntimeError):
    pass


def bin_dir() -> Path:
    return (portable_dir() or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Soprano") / "bin"


def tool(name: str) -> str | None:
    """Percorso di un programma (ffmpeg, ffprobe, deno): prima il nostro, poi quello installato sul PC."""
    own = bin_dir() / f"{name}.exe"
    return str(own) if own.is_file() else shutil.which(name)


def activate() -> None:
    """libmpv e FFmpeg si cercano nel PATH."""
    os.environ["PATH"] = str(bin_dir()) + os.pathsep + os.environ.get("PATH", "")


def _present(item: dict) -> bool:
    if not getattr(sys, "frozen", False):  # dai sorgenti vanno bene anche quelli già installati
        from karaoke.player.mpv_player import libmpv_available
        if all(libmpv_available() if f.endswith(".dll") else tool(Path(f).stem) for f in item["files"]):
            return True
    mark = bin_dir() / f"{item['name']}.sha256"
    return (mark.is_file() and mark.read_text() == item["sha256"]
            and all((bin_dir() / f).is_file() for f in item["files"]))


def missing() -> list[dict]:
    return [i for i in json.loads(MANIFEST.read_text(encoding="utf-8")) if not _present(i)]


def download(url: str, dest: Path, sha256: str, progress: Callable[[int], None], stopped: Callable[[], bool]) -> None:
    """Scarica in `dest` solo se l'impronta è quella attesa. progress riceve i byte scaricati finora."""
    if not url.startswith("https://"):
        raise DepsError(tr("Indirizzo non supportato."))
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    digest, done = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r, \
                open(part, "wb") as f:
            while chunk := r.read(1 << 18):
                if stopped():
                    raise Stopped()
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(done)
        if digest.hexdigest() != sha256:
            raise DepsError(tr("Il file scaricato non è quello atteso: riprova."))
        part.replace(dest)
    except OSError as e:
        raise DepsError(tr("Download non riuscito: {}", e)) from e
    finally:
        part.unlink(missing_ok=True)


def install(item: dict, progress: Callable[[int], None], stopped: Callable[[], bool]) -> None:
    folder = bin_dir()
    archive = folder / f"{item['name']}.zip"
    download(item["url"], archive, item["sha256"], progress, stopped)
    try:
        with zipfile.ZipFile(archive) as z:
            for name in item["files"]:  # solo i file previsti, per nome: il resto dello zip si ignora
                tmp = folder / (name + ".new")
                with z.open(name) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out)
                tmp.replace(folder / name)
        (folder / f"{item['name']}.sha256").write_text(item["sha256"])
    except OSError as e:
        raise DepsError(tr("Download non riuscito: {}", e)) from e
    finally:
        archive.unlink(missing_ok=True)
