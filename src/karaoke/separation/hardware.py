"""Rileva la scheda video e dice quale PyTorch serve (per la sincronizzazione dei testi): l'app funziona su qualsiasi PC (NVIDIA recente, NVIDIA vecchia,
AMD/Intel/senza GPU = CPU, più lenta)."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
from dataclasses import dataclass

from karaoke.i18n import tr

CU128 = "https://download.pytorch.org/whl/cu128"  # NVIDIA recenti (anche RTX 50), driver >= 570
CU126 = "https://download.pytorch.org/whl/cu126"  # NVIDIA vecchie (Maxwell/Pascal, es. GTX 970) o driver meno recenti
CPU = "https://download.pytorch.org/whl/cpu"
TORCH_VERSION = "2.8.0"  # WhisperX richiede torch 2.8


@dataclass(frozen=True)
class Hardware:
    gpu: str = ""
    compute: float = 0.0  # capability CUDA, p.es. 5.2 (GTX 970), 12.0 (RTX 50)
    driver: float = 0.0
    vram_gb: float = 0.0

    @property
    def has_nvidia(self) -> bool:
        return bool(self.gpu)

    @property
    def build(self) -> str:
        """cu128, cu126 o cpu."""
        if not self.has_nvidia:
            return "cpu"
        if self.compute < 7.5 or self.driver < 570:
            return "cu126" if self.driver >= 528 or self.driver == 0 else "cpu"
        return "cu128"

    @property
    def index_url(self) -> str:
        return {"cu128": CU128, "cu126": CU126, "cpu": CPU}[self.build]

    @property
    def whisper_model(self) -> str:
        return "small" if self.build == "cpu" or self.vram_gb < 6 else "medium"


def parse_nvidia_smi(out: str) -> Hardware:
    """Prima riga di: nvidia-smi --query-gpu=name,compute_cap,driver_version,memory.total --format=csv,noheader,nounits"""
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 4 and parts[0]:
            try:
                return Hardware(parts[0], float(parts[1]), float(parts[2]), float(parts[3]) / 1024)
            except ValueError:
                return Hardware(parts[0])
    return Hardware()


def detect() -> Hardware:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return Hardware()
    try:
        r = subprocess.run([exe, "--query-gpu=name,compute_cap,driver_version,memory.total",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return Hardware()
    return parse_nvidia_smi(r.stdout) if r.returncode == 0 else Hardware()


def torch_install_args(hw: Hardware) -> list[str]:
    """Argomenti di pip per installare il PyTorch giusto per questo PC."""
    if hw.build == "cpu":
        pk = [f"torch=={TORCH_VERSION}", f"torchaudio=={TORCH_VERSION}"]
    else:
        pk = [f"torch=={TORCH_VERSION}", f"torchaudio=={TORCH_VERSION}", "torchvision==0.23.0"]
    return [*pk, "--index-url", hw.index_url]


def ai_status() -> tuple[bool, str]:
    """(pronto, messaggio) — l'app parte comunque anche senza il motore AI."""
    missing = [m for m in ("torch", "whisperx") if importlib.util.find_spec(m) is None]
    if missing:
        return False, tr("Il motore AI non è installato su questo PC (mancano: {}). "
                         "Esegui:  .\\.venv\\Scripts\\python tools\\install_ai.py", ", ".join(missing))
    return True, ""
