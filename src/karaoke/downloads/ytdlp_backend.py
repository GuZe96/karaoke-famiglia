"""Ricerca e download da YouTube con yt-dlp (+ FFmpeg + Deno).

I termini di YouTube vietano i download non autorizzati: usare solo contenuti per cui si ha il diritto
o il permesso.
"""
from __future__ import annotations

import glob
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

YT_URL = re.compile(r"^(https?://)?(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/\S+$", re.I)


def is_youtube_url(text: str) -> bool:
    return bool(YT_URL.match(text.strip()))


class Cancelled(Exception):
    pass


class DownloadError(Exception):
    """Errore già scritto in modo leggibile per l'utente."""


@dataclass(frozen=True)
class SearchResult:
    title: str
    duration: int | None  # secondi
    channel: str
    url: str

    @property
    def duration_text(self) -> str:
        if not self.duration:
            return "?"
        m, s = divmod(int(self.duration), 60)
        return f"{m}:{s:02d}"


class Downloader(Protocol):
    def search(self, query: str, limit: int = 8) -> list[SearchResult]: ...
    def info(self, url: str) -> SearchResult: ...
    def download(self, url: str, dest_dir: Path, base_name: str,
                 progress: Callable[[float, str], None], cancelled: Callable[[], bool],
                 fmt: str = "video", height: int = 0) -> Path: ...


def video_format(height: int = 0) -> str:
    cap = f"[height<={int(height)}]" if height else ""
    return f"bv*{cap}[ext=mp4]+ba[ext=m4a]/bv*{cap}+ba/b{cap}/b"


def friendly_error(exc: BaseException) -> str:
    """Traduce gli errori di yt-dlp in frasi comprensibili."""
    t = str(exc).lower()
    rules = [
        (("unable to download webpage", "getaddrinfo", "network is unreachable", "timed out",
          "connection reset", "name or service", "failed to resolve", "urlopen error", "connection aborted"),
         "Nessuna connessione a internet (o il sito non risponde)."),
        (("video unavailable", "this video is not available", "no longer available", "has been removed",
          "private video"), "Il video non è più disponibile."),
        (("sign in to confirm your age", "age-restricted", "confirm your age"),
         "Il video richiede l'accesso per l'età: non si può scaricare."),
        (("sign in to confirm", "not a bot"), "YouTube chiede un controllo: riprova più tardi."),
        (("copyright", "blocked it on copyright", "not made this video available in your country"),
         "Il video è bloccato (diritti o paese)."),
        (("ffmpeg", "ffprobe"), "FFmpeg non trovato: serve per unire audio e video."),
        (("deno", "javascript runtime", "js runtime", "n challenge", "signature"),
         "Motore JavaScript (Deno) mancante o downloader da aggiornare: usa «Aggiorna downloader»."),
        (("unsupported url",), "Indirizzo non supportato."),
        (("http error 403", "http error 429"), "Il sito ha rifiutato la richiesta: riprova più tardi."),
        (("no space left", "errno 28"), "Spazio su disco esaurito."),
    ]
    for keys, msg in rules:
        if any(k in t for k in keys):
            return msg
    first = str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__
    return f"Download non riuscito: {first[:160]}"


def bundled(name: str) -> str | None:
    """Programma incluso nell'exe (vedi installer/karaoke.spec)."""
    if not getattr(sys, "frozen", False):
        return None
    p = Path(sys._MEIPASS) / "bin" / f"{name}.exe"
    return str(p) if p.is_file() else None


def find_deno() -> str | None:
    if found := bundled("deno"):
        return found
    found = shutil.which("deno")
    if found:
        return found
    try:
        import deno
        return deno.find_deno_bin()
    except Exception:
        return None


def find_ffmpeg() -> str | None:
    return bundled("ffmpeg") or shutil.which("ffmpeg")


class YtDlpDownloader:
    def _opts(self, **extra) -> dict:
        deno = find_deno()
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 20,
                "retries": 3, "ignoreerrors": False, **extra}
        if deno:
            opts["js_runtimes"] = {"deno": {"path": deno}}
        ff = find_ffmpeg()
        if ff:
            opts["ffmpeg_location"] = str(Path(ff).parent)
        return opts

    @staticmethod
    def _result(e: dict) -> SearchResult:
        url = e.get("webpage_url") or e.get("url") or ""
        if url and not url.startswith("http") and e.get("id"):
            url = f"https://www.youtube.com/watch?v={e['id']}"
        return SearchResult(e.get("title") or "?", int(e["duration"]) if e.get("duration") else None,
                            e.get("channel") or e.get("uploader") or "", url)

    def search(self, query: str, limit: int = 8) -> list[SearchResult]:
        from yt_dlp import YoutubeDL
        try:
            with YoutubeDL(self._opts(extract_flat=True)) as y:
                data = y.extract_info(f"ytsearch{limit}:{query}", download=False)
        except Exception as e:
            raise DownloadError(friendly_error(e)) from e
        return [self._result(e) for e in (data or {}).get("entries", []) if e]

    def info(self, url: str) -> SearchResult:
        from yt_dlp import YoutubeDL
        try:
            with YoutubeDL(self._opts()) as y:
                return self._result(y.extract_info(url, download=False))
        except Exception as e:
            raise DownloadError(friendly_error(e)) from e

    def download(self, url, dest_dir, base_name, progress, cancelled, fmt="video", height=0) -> Path:
        from yt_dlp import YoutubeDL
        dest_dir.mkdir(parents=True, exist_ok=True)

        def hook(d):
            if cancelled():
                raise Cancelled()
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                frac = (d.get("downloaded_bytes") or 0) / total if total else 0.0
                eta = d.get("eta")
                progress(frac, f"{frac * 100:.0f}%" + (f", ancora {int(eta)} s" if eta is not None else ""))
            elif d.get("status") == "finished":
                progress(1.0, "elaborazione…")

        common = dict(outtmpl=str(dest_dir / f"{base_name}.%(ext)s"), progress_hooks=[hook], continuedl=True)
        if fmt == "mp3":
            opts = self._opts(format="bestaudio/best", postprocessors=[
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}], **common)
        else:
            opts = self._opts(format=video_format(height), merge_output_format="mp4", **common)
        try:
            with YoutubeDL(opts) as y:
                y.download([url])
        except Cancelled:
            raise
        except Exception as e:
            if cancelled():
                raise Cancelled() from e
            raise DownloadError(friendly_error(e)) from e
        files = sorted(p for p in dest_dir.glob(f"{glob.escape(base_name)}.*") if p.suffix not in (".part", ".ytdl"))
        if not files:
            raise DownloadError("Download terminato ma il file non c'è.")
        return files[0]


def update_downloader() -> str:
    """«Aggiorna downloader»: aggiorna yt-dlp (e il suo componente per YouTube) con pip."""
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise DownloadError("Aggiornamento non riuscito: " + (r.stderr.strip().splitlines() or ["?"])[-1])
    out = subprocess.run([sys.executable, "-c", "import yt_dlp;print(yt_dlp.version.__version__)"],
                         capture_output=True, text=True)
    return out.stdout.strip()
