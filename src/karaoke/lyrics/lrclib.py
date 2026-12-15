"""Ricerca di testi su LRCLIB (https://lrclib.net), database libero di testi sincronizzati."""
from __future__ import annotations

import shutil
import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from karaoke import __version__
from karaoke.i18n import tr
from karaoke.downloads.ytdlp_backend import DownloadError

API = "https://lrclib.net/api"
UA = f"Soprano/{__version__}"


MAX_GAP = 4  # secondi di differenza oltre i quali il testo è forse di un'altra versione


@dataclass(frozen=True)
class LrcResult:
    id: int
    title: str
    artist: str
    album: str
    duration: int | None
    synced: str  # testo LRC con i tempi ("" se manca)
    plain: str

    @property
    def has_sync(self) -> bool:
        return bool(self.synced.strip())

    @property
    def duration_text(self) -> str:
        if not self.duration:
            return "?"
        m, s = divmod(int(self.duration), 60)
        return f"{m}:{s:02d}"


def _fetch(url: str) -> list | dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise DownloadError(tr("LRCLIB ha risposto con errore {}.", e.code)) from e
    except OSError as e:
        raise DownloadError(tr("Nessuna connessione a internet (o LRCLIB non risponde).")) from e
    except ValueError as e:
        raise DownloadError(tr("Risposta di LRCLIB non leggibile.")) from e


def parse_results(data: list) -> list[LrcResult]:
    out = []
    for d in data or []:
        if not isinstance(d, dict) or d.get("instrumental"):
            continue
        synced, plain = d.get("syncedLyrics") or "", d.get("plainLyrics") or ""
        if not synced.strip() and not plain.strip():
            continue
        dur = d.get("duration")
        out.append(LrcResult(int(d.get("id", 0)), d.get("trackName") or d.get("name") or "",
                             d.get("artistName") or "", d.get("albumName") or "",
                             int(dur) if dur else None, synced, plain))
    out.sort(key=lambda r: not r.has_sync)  # prima quelli con i tempi (ordine stabile)
    return out


def search(query: str, fetch=_fetch) -> list[LrcResult]:
    q = query.strip()
    if not q:
        return []
    return parse_results(fetch(f"{API}/search?" + urllib.parse.urlencode({"q": q})))


def by_duration(results: list[LrcResult], seconds: float) -> list[LrcResult]:
    """Prima i testi con i tempi, e fra questi quelli fatti per una versione lunga come il nostro brano:
    i tempi di un'altra versione (dal vivo, radio edit…) non andrebbero a tempo."""
    if seconds <= 0:
        return results
    return sorted(results, key=lambda r: (not r.has_sync, abs(r.duration - seconds) if r.duration else 1e9))


def fits(result: LrcResult, seconds: float) -> bool:
    return seconds <= 0 or not result.duration or abs(result.duration - seconds) <= MAX_GAP


def keep_copy(dest: Path) -> None:
    """Prima di riscrivere un testo, che può essere stato corretto a mano, ne resta una copia (.old, .old2, …)."""
    n, old = 1, dest.with_name(dest.name + ".old")
    while old.exists():
        n += 1
        old = dest.with_name(f"{dest.name}.old{n}")
    shutil.copy2(dest, old)


def save_for_song(media_path: Path, result: LrcResult) -> Path:
    """Scrive accanto al brano: `.lrc` se ha i tempi, altrimenti `.txt` (da sincronizzare più avanti)."""
    dest = media_path.with_suffix(".lrc" if result.has_sync else ".txt")
    if dest.exists():
        keep_copy(dest)
    dest.write_text(result.synced if result.has_sync else result.plain, encoding="utf-8")
    return dest
