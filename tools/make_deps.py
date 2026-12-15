"""Prepara gli zip di libmpv, FFmpeg e Deno da caricare nella release «librerie» e ne scrive le impronte in deps.json.

    .\\.venv\\Scripts\\python tools\\make_deps.py

Va rilanciato solo per passare a versioni nuove: in quel caso si alza TAG e si carica tutto in una release nuova,
segnata come pre-release (altrimenti l'aggiornamento automatico la prenderebbe per una versione del programma).
"""
import hashlib
import json
import shutil
import sysconfig
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO, TAG = "GuZe96/karaoke-famiglia", "librerie-1"
OUT = ROOT / "release" / TAG


def find(name: str) -> Path:
    if name.endswith(".dll"):
        return ROOT / "vendor" / name
    found = shutil.which(name, path=sysconfig.get_path("scripts")) or shutil.which(name)
    if not found:
        raise SystemExit(f"{name} non trovato")
    return Path(found)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    items = []
    for name, files in (("libmpv", ["libmpv-2.dll"]), ("ffmpeg", ["ffmpeg.exe", "ffprobe.exe"]), ("deno", ["deno.exe"])):
        dest = OUT / f"{name}.zip"
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f in files:
                z.write(find(f), f)
        data = dest.read_bytes()
        items.append({"name": name, "files": files, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                      "url": f"https://github.com/{REPO}/releases/download/{TAG}/{dest.name}"})
        print(dest, f"{len(data) / 1e6:.0f} MB")
    (ROOT / "src" / "karaoke" / "deps.json").write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
