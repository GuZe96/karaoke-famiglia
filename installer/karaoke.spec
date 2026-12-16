# PyInstaller: .\.venv\Scripts\python -m PyInstaller installer\karaoke.spec --noconfirm
# Per la versione portable completa usare installer\build.ps1.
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
datas += [(str(root / "src" / "karaoke" / "deps.json"), "karaoke"), (str(root / "LICENSE"), "."),
          (str(root / "src" / "karaoke" / "fonts"), "karaoke/fonts")]
# libmpv, FFmpeg e Deno non si includono: li scarica il programma al primo avvio (src/karaoke/deps.py)

a = Analysis([str(root / "src" / "karaoke" / "__main__.py")], pathex=[str(root / "src")],
             binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["torch", "torchaudio", "torchvision", "whisperx", "tkinter", "pytest", "deno"])
# pesi morti di Qt WebEngine: strumenti per sviluppatori
a.datas = [d for d in a.datas if "devtools_resources" not in d[0]]
a.binaries = [x for x in a.binaries if "devtools_resources" not in x[0]]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Soprano", console=False,
          icon=str(root / "installer" / "soprano.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="Soprano")
