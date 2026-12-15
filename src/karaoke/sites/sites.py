"""Siti di basi karaoke: elenco modificabile e filtro dei file scaricati dal browser interno."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import quote, urlparse

from karaoke.i18n import tr
from karaoke.lyrics.media import COMPANION_EXT, MEDIA_EXT

# solo questi file entrano in libreria; mai eseguibili
ACCEPTED_DOWNLOAD_EXT = MEDIA_EXT | COMPANION_EXT | {".zip"}


@dataclass(frozen=True)
class Site:
    name: str
    url: str
    search_url: str  # contiene {titolo}

    def search_for(self, text: str) -> str:
        return self.search_url.replace("{titolo}", quote(text.strip()))


PRESETS = [
    Site("Karaoke Version", "https://www.karaoke-version.com",
         "https://www.karaoke-version.com/karaoke/search.html?query={titolo}"),
    Site("SongService", "https://www.songservice.it",
         "https://songservice.it/mlivecatalogsearch/result/?q={titolo}"),
]


def validate_site(name: str, url: str, search_url: str) -> str:
    """Ritorna il messaggio d'errore, oppure '' se va bene."""
    if not name.strip():
        return tr("Manca il nome.")
    for label, u in ((tr("L'indirizzo del sito"), url), (tr("L'indirizzo di ricerca"), search_url)):
        p = urlparse(u.strip())
        if p.scheme not in ("http", "https") or not p.netloc:
            return tr("{} deve iniziare con https:// (o http://).", label)
    if "{titolo}" not in search_url:
        return tr("L'indirizzo di ricerca deve contenere {titolo}.")
    return ""


def sites_from_settings(raw: list[dict] | None) -> list[Site]:
    if raw is None:
        return list(PRESETS)
    out = []
    for d in raw:
        try:
            s = Site(str(d["name"]), str(d["url"]), str(d["search_url"]))
        except (KeyError, TypeError):
            continue
        if not validate_site(s.name, s.url, s.search_url):
            out.append(s)
    return out


def sites_to_settings(sites: list[Site]) -> list[dict]:
    return [asdict(s) for s in sites]


def download_allowed(file_name: str) -> bool:
    return Path(file_name).suffix.lower() in ACCEPTED_DOWNLOAD_EXT
