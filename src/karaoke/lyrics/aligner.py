"""Tempi parola per parola per i testi che hanno solo i tempi di riga (quelli di LRCLIB).

Un piccolo modello (ONNX, solo processore) ascolta il brano così com'è: nessuna separazione di voce e base. Dove non
riconosce bene la voce (urlata, coperta dalla musica, alfabeti non latini) la riga resta com'era.
Il modello (licenza CC-BY-NC-4.0, uso non commerciale) non è nel programma: si scarica la prima volta che serve.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Callable

import numpy as np

from karaoke import deps
from karaoke.downloads.ytdlp_backend import DownloadError
from karaoke.i18n import tr
from karaoke.lyrics import word_timing
from karaoke.lyrics.editor_model import to_lrc
from karaoke.lyrics.lrc import _WORD_TAG, parse_lrc

URL = ("https://huggingface.co/onnx-community/mms-300m-1130-forced-aligner-ONNX/resolve/"
       "2100fb247d8e43962eef24491597fbeb8b469531/onnx/model_q4f16.onnx")
SHA256 = "d02ba7644216c7ecf9c0189c5ee8fbebccf58e25246e69cf20e2ba21356c75ad"
SIZE = 196703176
MIN_GOOD = 0.25  # quota di righe riconosciute sotto la quale il brano non si tocca
VOCAB = {c: i for i, c in enumerate("aienoutsrmkldghybpwcvjzf'qx", 4)}


def model_path() -> Path:
    return deps.bin_dir() / "allineatore.onnx"


def only_line_times(text: str) -> bool:
    return not _WORD_TAG.search(text) and bool(parse_lrc(text))


def _samples(media: Path) -> np.ndarray:
    exe = deps.tool("ffmpeg")
    if not exe:
        raise DownloadError(tr("FFmpeg non trovato: serve per unire audio e video."))
    r = subprocess.run([exe, "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", str(word_timing.SR), "-f", "f32le", "-"],
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return np.frombuffer(r.stdout[:len(r.stdout) // 4 * 4], np.float32)


class Aligner:
    """Ritorna il testo con i tempi delle parole, righe sistemate e righe totali."""

    def retime(self, media: Path, text: str, step: Callable[[str], None], stopped: Callable[[], bool]) -> tuple[str, int, int]:
        path = model_path()
        if not path.is_file():
            def progress(done: int) -> None:
                step(tr("Scarico il modello per i tempi delle parole: {}% (solo la prima volta)", 100 * done // SIZE))
            try:
                deps.download(URL, path, SHA256, progress, stopped)
            except deps.DepsError as e:
                raise DownloadError(str(e)) from e
        import onnxruntime as ort
        step(tr("Sincronizzo il testo parola per parola…"))
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))  # la musica deve continuare senza scatti
        session = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])

        def run(x: np.ndarray) -> np.ndarray:
            if stopped():
                raise deps.Stopped()
            return session.run(None, {"input_values": x})[0]
        lines = parse_lrc(text).lines
        timed, good = word_timing.time_lines(lines, word_timing.log_probs(_samples(media), run), VOCAB)
        if good < MIN_GOOD * len(lines):  # poche righe qua e là: più facile che siano indovinate per caso
            return text, 0, len(lines)
        return to_lrc(timed), good, len(lines)
