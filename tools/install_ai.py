"""Installa il motore AI (rimozione voce + sincronizzazione) col PyTorch giusto per questo PC.

    .\\.venv\\Scripts\\python tools\\install_ai.py [--cpu]     (--cpu forza la versione senza scheda video)
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from karaoke.separation.hardware import Hardware, detect, torch_install_args  # noqa: E402


def main() -> int:
    hw = Hardware() if "--cpu" in sys.argv else detect()
    print(f"Scheda: {hw.gpu or 'nessuna NVIDIA (si userà la CPU)'}"
          + (f", capability {hw.compute}, driver {hw.driver}, {hw.vram_gb:.0f} GB" if hw.has_nvidia else ""))
    print(f"PyTorch scelto: {hw.build}")
    pip = [sys.executable, "-m", "pip", "install"]
    if subprocess.call(pip + torch_install_args(hw)) != 0:
        return 1
    return subprocess.call(pip + ["whisperx==3.8.6"])


if __name__ == "__main__":
    raise SystemExit(main())
