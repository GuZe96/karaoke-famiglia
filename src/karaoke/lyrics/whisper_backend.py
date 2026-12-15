"""Riconoscimento delle parole cantate con WhisperX (tempi per parola). Solo uso locale, sul PC."""
from __future__ import annotations

import gc
from pathlib import Path

from karaoke.i18n import tr
from karaoke.downloads.ytdlp_backend import DownloadError
from karaoke.lyrics.align import TimedWord


def device_and_compute() -> tuple[str, str]:
    """GPU NVIDIA se c'è (float16, o int8 sulle schede vecchie come la GTX 970), altrimenti CPU."""
    try:
        import torch
        if torch.cuda.is_available():
            major, _ = torch.cuda.get_device_capability(0)
            return "cuda", "int8" if major < 7 else "float16"
    except Exception:
        pass
    return "cpu", "int8"


class WhisperXBackend:
    def __init__(self, model: str | None = None):
        self.model = model  # None = scelto in base alla memoria della scheda video

    def words(self, audio: Path, language: str | None = None) -> list[TimedWord]:
        try:
            try:
                return self._run(audio, language, *device_and_compute())
            except Exception as first:
                if device_and_compute()[0] == "cpu" or isinstance(first, DownloadError):
                    raise
                _free()  # la scheda ha fallito (memoria, driver…): si riprova sulla CPU
                return self._run(audio, language, "cpu", "int8")
        except DownloadError:
            raise
        except Exception as e:
            raise DownloadError(explain(e)) from e

    def _run(self, audio: Path, language: str | None, device: str, compute: str) -> list[TimedWord]:
        import whisperx
        from karaoke.separation.hardware import detect
        data = whisperx.load_audio(str(audio))
        name = self.model or (detect().whisper_model if device == "cuda" else "small")
        model = whisperx.load_model(name, device, compute_type=compute, language=language)
        try:
            res = model.transcribe(data, batch_size=4 if device == "cuda" else 1)
        finally:
            del model
            _free()
        lang = res.get("language") or language or "it"
        am, meta = whisperx.load_align_model(language_code=lang, device=device)
        try:
            aligned = whisperx.align(res["segments"], am, meta, data, device, return_char_alignments=False)
        finally:
            del am
            _free()
        out = []
        for seg in aligned.get("segments", []):
            for w in seg.get("words", []):
                if "start" in w and "end" in w:
                    out.append(TimedWord(w["word"], float(w["start"]), float(w["end"])))
        return out


def explain(e: BaseException) -> str:
    t = str(e).lower()
    if "out of memory" in t:
        return tr("Memoria della scheda video esaurita.")
    if any(k in t for k in ("getaddrinfo", "urlopen", "connection", "timed out")):
        return tr("Impossibile scaricare il modello (nessuna connessione?).")
    return tr("Sincronizzazione non riuscita: {}", str(e).strip().splitlines()[0][:160] if str(e).strip() else e.__class__.__name__)


def _free() -> None:
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
