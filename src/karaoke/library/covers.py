"""Copertine: ricerca su iTunes e Deezer (nessuna chiave) e salvataggio come cover.jpg nella cartella del brano."""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from karaoke import __version__
from karaoke.i18n import tr

API = "https://itunes.apple.com/search"
DEEZER = "https://api.deezer.com/search"
UA = f"Soprano/{__version__}"
NAME = "cover.jpg"
MAX_BYTES = 5 * 1024 * 1024


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(MAX_BYTES)


def norm(text: str) -> str:
    """Senza parentesi, accenti, maiuscole e punteggiatura: «METALI!! (feat. X)» -> «metali»."""
    text = re.sub(r"\(.*?\)|\[.*?\]", " ", text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def pick_url(results: list, artist: str, title: str) -> str | None:
    """Solo se torna davvero: meglio la tessera colorata che la copertina di un altro."""
    a, t = norm(artist), norm(title)
    for d in results:
        ra, rt = norm(d.get("artistName", "")), norm(d.get("trackName", ""))
        url = d.get("artworkUrl100", "")
        if not (t and rt and url.startswith("https://")):
            continue
        if (a and ra and (a in ra or ra in a) and (t in rt or rt in t)) or (not a and t == rt):
            return url.replace("100x100bb", "600x600bb")
    return None


def _itunes(query: str, get) -> list[tuple[str, str, str]]:
    """(dicitura, miniatura, immagine grande)."""
    url = f"{API}?" + urllib.parse.urlencode({"term": query, "media": "music", "entity": "song",
                                              "country": "IT", "limit": 8})
    return [(f"{d.get('artistName', '')}\n{d.get('collectionName', '')}", d.get("artworkUrl100", ""),
             d.get("artworkUrl100", "").replace("100x100bb", "600x600bb")) for d in json.loads(get(url))["results"]]


def _deezer(query: str, get) -> list[tuple[str, str, str]]:
    url = f"{DEEZER}?" + urllib.parse.urlencode({"q": query, "limit": 8})
    return [(f"{d.get('artist', {}).get('name', '')}\n{d.get('album', {}).get('title', '')}",
             d.get("album", {}).get("cover_medium", ""), d.get("album", {}).get("cover_xl", ""))
            for d in json.loads(get(url))["data"]]


def candidates(query: str, get=None) -> list[tuple[str, bytes, str]]:
    """Proposte per la scelta a mano: (dicitura, miniatura, indirizzo). OSError se nessuna fonte risponde."""
    get = get or _get
    hits, failed = [], 0
    for source in (_itunes, _deezer):
        try:
            hits += source(query.strip(), get)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            failed += 1  # una fonte guasta non ferma l'altra
    if failed == 2:
        raise OSError(tr("Nessuna connessione, o servizi occupati: riprova più tardi."))
    wanted = f" {norm(query)} "

    def other_artist(hit) -> bool:
        artist = norm(hit[0].split("\n")[0])
        return not artist or f" {artist} " not in wanted
    seen: dict[str, tuple] = {}  # lo stesso disco compare per più brani
    for label, thumb, big in sorted(hits, key=other_artist):  # prima l'artista cercato
        if thumb.startswith("https://") and big.startswith("https://"):
            seen.setdefault(label.casefold(), (label, thumb, big))

    def thumb_of(hit):
        try:
            return hit[0], get(hit[1]), hit[2]
        except OSError:
            return None
    with ThreadPoolExecutor(8) as pool:
        return [x for x in pool.map(thumb_of, seen.values()) if x]


def download(url: str) -> bytes:
    return _get(url)


def find_cover(artist: str, title: str, get=None) -> bytes | None:
    """None se non c'è. Errori di rete: OSError."""
    get = get or _get
    query = urllib.parse.urlencode({"term": f"{artist} {title}".strip(), "media": "music",
                                    "entity": "song", "country": "IT", "limit": 10})
    try:
        results = json.loads(get(f"{API}?{query}"))["results"]
    except (ValueError, KeyError):
        return None
    url = pick_url(results, artist, title)
    return get(url) if url else None


def save_cover(folder: Path, data: bytes) -> bool:
    """False se non è un'immagine o la cartella del brano non c'è più."""
    img = QImage.fromData(data)
    if img.isNull() or not folder.is_dir():
        return False
    if max(img.width(), img.height()) > 600:
        img = img.scaled(600, 600, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img.save(str(folder / NAME), "JPG", 88)
