"""Importazione di file, cartelle e ZIP nella libreria. Gli originali non si toccano (si copia)."""
from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

from karaoke.i18n import tr
from karaoke.library.db import SONGS_DIR, Library, make_key
from karaoke.lyrics.media import AUDIO_EXT, COMPANION_EXT, MEDIA_EXT, VIDEO_EXT

MAX_ZIP_BYTES = 4 * 1024**3
MAX_ZIP_FILES = 2000
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class ImportReport:
    imported: list[int] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [tr("{} importati", len(self.imported))]
        if self.duplicates:
            parts.append(tr("{} già presenti", len(self.duplicates)))
        if self.skipped:
            parts.append(tr("{} ignorati", len(self.skipped)))
        if self.errors:
            parts.append(tr("{} errori", len(self.errors)))
        return ", ".join(parts)


def parse_name(stem: str) -> tuple[str, str]:
    """'Artista - Titolo' -> (artista, titolo). Toglie un eventuale numero di traccia iniziale."""
    s = stem.replace("_", " ").strip()
    parts = [p.strip() for p in s.split(" - ") if p.strip()]
    if len(parts) >= 2 and parts[0].isdigit():
        parts = parts[1:]
    if len(parts) >= 2:
        return parts[0], " - ".join(parts[1:])
    return "", (parts[0] if parts else s)


def _safe_folder_name(label: str) -> str:
    name = _BAD_CHARS.sub("", label).strip(" .")[:100]
    return name or "brano"


def safe_extract_zip(zip_path: Path, dest: Path) -> list[str]:
    """Estrae solo file multimediali, LRC e CDG; ignora percorsi pericolosi e tutto il resto.
    Ritorna i nomi ignorati."""
    ignored: list[str] = []
    with zipfile.ZipFile(zip_path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_ZIP_FILES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise ValueError(tr("ZIP troppo grande"))
        for i in infos:
            parts = PurePosixPath(i.filename.replace("\\", "/")).parts
            ext = PurePosixPath(i.filename).suffix.lower()
            if (not parts or ".." in parts or parts[0] in ("/", "\\") or ":" in parts[0]
                    or ext not in MEDIA_EXT | COMPANION_EXT):
                ignored.append(i.filename)
                continue
            target = dest.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    return ignored


def _collect(path: Path, tmp: Path, report: ImportReport) -> list[Path]:
    """Elenco dei file da guardare per un percorso dato (cartella, ZIP o file)."""
    if path.is_dir():
        files = [p for p in sorted(path.rglob("*")) if p.is_file()]
    elif path.is_file():
        files = [path]
    else:
        report.errors.append(tr("{}: non trovato", path))
        return []
    out: list[Path] = []
    for f in files:
        if f.suffix.lower() == ".zip":
            dest = Path(tempfile.mkdtemp(dir=tmp))
            try:
                for name in safe_extract_zip(f, dest):
                    report.skipped.append(f"{f.name}: {name}")
                out += [p for p in sorted(dest.rglob("*")) if p.is_file()]
            except (zipfile.BadZipFile, ValueError, OSError) as e:
                report.errors.append(f"{f.name}: {e}")
        else:
            out.append(f)
    return out


def _companion(media: Path, ext: str) -> Path | None:
    for c in media.parent.iterdir():
        if c.is_file() and c.suffix.lower() == ext and c.stem.lower() == media.stem.lower():
            return c
    return None


def _unique_folder(lib: Library, name: str) -> Path:
    base = lib.songs_dir / name
    cand, n = base, 2
    while cand.exists():
        cand = lib.songs_dir / f"{name} ({n})"
        n += 1
    return cand


def import_paths(lib: Library, paths: list[str | Path],
                 progress: Callable[[int, int, str], None] | None = None,
                 cancelled: Callable[[], bool] | None = None) -> ImportReport:
    report = ImportReport()
    with tempfile.TemporaryDirectory(prefix="karaoke_imp_") as tmpdir:
        tmp = Path(tmpdir)
        files: list[Path] = []
        for p in paths:
            files += _collect(Path(p), tmp, report)
        medias = [f for f in files if f.suffix.lower() in MEDIA_EXT]
        for f in files:
            ext = f.suffix.lower()
            if ext in MEDIA_EXT or ext in COMPANION_EXT:
                continue
            report.skipped.append(f.name)  # include i formati futuri e qualunque eseguibile
        for n, media in enumerate(medias):
            if cancelled and cancelled():
                break
            if progress:
                progress(n, len(medias), media.name)
            try:
                _import_one(lib, media, report)
            except Exception as e:  # un brano rotto non ferma gli altri
                report.errors.append(f"{media.name}: {e}")
        if progress:
            progress(len(medias), len(medias), "")
    return report


def _import_one(lib: Library, media: Path, report: ImportReport) -> None:
    artist, title = parse_name(media.stem)
    label = f"{artist} - {title}" if artist else title
    if lib.has_key(make_key(artist, title)):
        report.duplicates.append(label)
        return
    ext = media.suffix.lower()
    lrc = _companion(media, ".lrc") if ext in AUDIO_EXT else None
    cdg = _companion(media, ".cdg") if ext in AUDIO_EXT else None
    kind = "video" if ext in VIDEO_EXT else ("cdg" if cdg else "audio")

    folder = _unique_folder(lib, _safe_folder_name(label))
    folder.mkdir(parents=True)
    try:
        name = f"{folder.name}{ext}"
        shutil.copy2(media, folder / name)
        if lrc:
            shutil.copy2(lrc, folder / f"{folder.name}.lrc")
        if cdg:
            shutil.copy2(cdg, folder / f"{folder.name}.cdg")
        sid = lib.add_song(title, artist, kind, f"{SONGS_DIR}/{folder.name}", name)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    if sid is None:  # corsa con un altro import
        shutil.rmtree(folder, ignore_errors=True)
        report.duplicates.append(label)
    else:
        report.imported.append(sid)
