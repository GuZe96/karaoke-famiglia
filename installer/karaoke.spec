# PyInstaller: .\.venv\Scripts\python -m PyInstaller installer\karaoke.spec --noconfirm
# Per la versione portable completa usare installer\build.ps1.
import shutil
import sysconfig
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
datas, binaries, hidden = [], [], []
for pkg in ("yt_dlp", "yt_dlp_ejs", "pedalboard", "sounddevice", "mpv", "qrcode"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
binaries += [(str(p), ".") for p in (root / "vendor").glob("*.dll")]  # libmpv-2.dll

# FFmpeg e Deno per i download: copiati da questo PC in bin\, così sull'altro non serve installare nulla
for tool in ("ffmpeg", "ffprobe", "deno"):
    found = shutil.which(tool, path=sysconfig.get_path("scripts")) or shutil.which(tool)
    if not found:
        raise SystemExit(f"{tool}.exe non trovato: serve per costruire l'app")
    binaries.append((found, "bin"))

a = Analysis([str(root / "src" / "karaoke" / "__main__.py")], pathex=[str(root / "src")],
             binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["torch", "torchaudio", "torchvision", "whisperx", "tkinter", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="KaraokeFamiglia", console=False,
          icon=str(root / "installer" / "karaoke.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="KaraokeFamiglia")
