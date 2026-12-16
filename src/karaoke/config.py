"""Impostazioni salvate per ogni PC (audio, ritardo testo, volumi)."""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def portable_dir() -> Path | None:
    """Versione portable: se accanto all'exe c'è il file `portable.txt`, impostazioni e libreria stanno nella cartella `dati`
    accanto all'exe (si porta tutto su una chiavetta o un altro PC copiando la cartella)."""
    import sys
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
        if (base / "portable.txt").exists():
            return base / "dati"
    return None


def default_library_dir() -> Path:
    pd = portable_dir()
    return pd / "Libreria" if pd else Path.home() / "Karaoke"


def default_config_path() -> Path:
    override = os.environ.get("KARAOKE_CONFIG_DIR")
    pd = portable_dir()
    if pd and not override:
        return pd / "config.json"
    base = Path(override) if override else Path(os.environ.get("APPDATA", Path.home())) / "Soprano"
    return base / "config.json"


def migrate_old_config() -> None:
    """Il programma si chiamava «Karaoke in famiglia»: le impostazioni di allora si copiano una volta sola."""
    new = default_config_path()
    old = Path(os.environ.get("APPDATA", Path.home())) / "KaraokeFamiglia" / "config.json"
    if portable_dir() is None and old.is_file() and not new.exists():
        new.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(old, new)


@dataclass
class Settings:
    mic_mode: str = "usb"  # "usb" = microfono nel PC; "mixer" = solo musica al mixer
    mics: list | None = None  # fino a 4: {"input": nome dell'ingresso, "volume": 0-100, "muted": bool}
    mic_input_device: int | None = None  # fino alla 1.2.2: il numero dell'unico microfono (diventa il Microfono 1)
    mic_output_device: str | int | None = None  # nome (un numero fino alla 1.2.2)
    music_output_device: str = "auto"  # nome dispositivo mpv
    lyrics_delay_ms: int = 0  # >0: il testo compare più tardi
    base_volume: int = 80
    mic_volume: int = 60  # volume generale dei microfoni
    reverb: int = 25
    mic_muted: bool = False
    theme: str = "Rosso"
    language: str = ""  # "it", "en" o vuoto = lingua di Windows
    background: str = ""  # immagine di sfondo della console (vuoto = nessuna)
    background_opacity: int = 60  # 0-100: quanto si vede l'immagine
    lyrics_bg: str = "aurora"  # sfondo della finestra karaoke: classico, aurora, particelle, onde, immagine
    lyrics_bg_image: str = ""
    lyrics_case: str = "normale"  # testo karaoke: normale (com'è scritto), maiuscolo, minuscolo
    duet_auto: bool = False  # duetto automatico: righe alterne di due colori
    mic_gate: int = 30  # noise gate: 0 = spento, 100 = molto severo
    mic_feedback: bool = True  # filtro anti-ritorno
    library_dir: str = ""  # vuoto = cartella predefinita
    sites: list | None = None  # siti di basi karaoke (None = i due predefiniti)

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or default_config_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        s = cls(**{k: v for k, v in data.items() if k in known})
        s.mic_mode = s.mic_mode if s.mic_mode in ("usb", "mixer") else "usb"
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or default_config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
