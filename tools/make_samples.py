"""Genera brani di prova in samples/: prova.mp3 + prova.lrc e prova.mp4 (con FFmpeg)."""
from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

LRC = """[ti:Prova]
[00:08.00]<00:08.00>Tanti <00:08.60>auguri <00:09.40>a <00:09.80>te<00:10.50>
[00:11.00]<00:11.00>Tanti <00:11.60>auguri <00:12.40>a <00:12.80>te<00:13.50>
[00:14.00]Questa riga non ha tempi per parola
[00:18.00]Ultima riga di prova
[00:21.00]
"""


def make_cdg(seconds: int) -> bytes:
    """Un CDG di prova: sfondo blu e una barra gialla che riempie lo schermo colonna per colonna."""
    def pkt(inst: int, data: bytes) -> bytes:
        return bytes([9, inst]) + b"\0\0" + data.ljust(16, b"\0") + b"\0" * 4

    def color(r: int, g: int, b: int) -> bytes:  # 4 bit per canale
        return bytes([((r << 2) | (g >> 2)) & 0x3F, (((g & 3) << 4) | b) & 0x3F])

    total = seconds * 300
    out = [pkt(30, color(0, 0, 6) + color(15, 13, 0) + b"\0\0" * 6), pkt(1, bytes([0]))]
    cols = 50
    for c in range(cols):
        at = int((c + 1) / (cols + 1) * (total - 40))  # momento in cui la colonna compare
        while len(out) < at:
            out.append(b"\0" * 24)
        for row in range(18):
            out.append(pkt(6, bytes([0, 1, row, c]) + bytes([0x3F] * 12)))
    while len(out) < total:
        out.append(b"\0" * 24)
    return b"".join(out)


def make(out_dir: Path, seconds: int = 24) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    mp3, lrc, mp4 = out_dir / "prova.mp3", out_dir / "prova.lrc", out_dir / "prova.mp4"
    src = f"sine=frequency=440:duration={seconds}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", src, "-q:a", "6", str(mp3)],
                   check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=navy:s=640x360:d={seconds}",
                    "-f", "lavfi", "-i", src, "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(mp4)], check=True)
    lrc.write_text(LRC, encoding="utf-8")
    # MP3+CDG: stesso audio, grafica a barra (nome in stile "Artista - Titolo")
    cdg_mp3 = out_dir / "Artista Prova - Barra gialla.mp3"
    shutil.copy2(mp3, cdg_mp3)
    cdg = cdg_mp3.with_suffix(".cdg")
    cdg.write_bytes(make_cdg(seconds))
    zp = out_dir / "Artista Prova - Barra in ZIP.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.write(cdg_mp3, "Artista Prova - Barra in ZIP.mp3")
        z.write(cdg, "Artista Prova - Barra in ZIP.cdg")
    return {"mp3": mp3, "lrc": lrc, "mp4": mp4, "cdg_mp3": cdg_mp3, "cdg": cdg, "zip": zp}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "samples"
    for k, v in make(target).items():
        print(k, v)
