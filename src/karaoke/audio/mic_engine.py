"""Microfono -> effetti -> uscita. Struttura per fino a 4 ingressi (un canale ciascuno)."""
from __future__ import annotations

import numpy as np
import sounddevice as sd

from .effects import MicProcessor

from karaoke.i18n import tr

MAX_MICS = 4


class MicEngine:
    def __init__(self, input_device: int, output_device: int, sample_rate: int | None = None,
                 input_channels: tuple[int, ...] = (0,), out_channels: int = 2,
                 volume: float = 0.6, reverb: float = 0.25, muted: bool = False,
                 gate: float = 0.0, feedback: bool = False):
        if not 1 <= len(input_channels) <= MAX_MICS:
            raise ValueError(tr("da 1 a {} ingressi", MAX_MICS))
        self.input_device = input_device
        self.output_device = output_device
        self.input_channels = tuple(input_channels)
        self.out_channels = out_channels
        self.sample_rate = sample_rate or int(sd.query_devices(output_device)["default_samplerate"])
        self.processors = [MicProcessor(self.sample_rate, volume, reverb, muted, gate, feedback) for _ in self.input_channels]
        self._stream: sd.Stream | None = None

    # --- controlli (valgono per tutti i microfoni) ---
    def set_volume(self, v: float) -> None:
        for p in self.processors:
            p.set_volume(v)

    def set_reverb(self, v: float) -> None:
        for p in self.processors:
            p.set_reverb(v)

    def set_gate(self, v: float) -> None:
        for p in self.processors:
            p.set_gate(v)

    def set_feedback(self, on: bool) -> None:
        for p in self.processors:
            p.set_feedback(on)

    def set_muted(self, m: bool) -> None:
        for p in self.processors:
            p.set_muted(m)

    # --- elaborazione (testabile senza dispositivi) ---
    def process_block(self, indata: np.ndarray, outdata: np.ndarray) -> None:
        outdata.fill(0.0)
        for proc, ch in zip(self.processors, self.input_channels):
            if ch >= indata.shape[1]:
                continue
            mono = proc.process(indata[:, ch:ch + 1])
            outdata += mono  # si propaga su tutti i canali di uscita

    def _callback(self, indata, outdata, frames, time, status):  # pragma: no cover - audio thread
        self.process_block(indata, outdata)

    # --- flusso ---
    def start(self) -> None:
        if self._stream is not None:
            return
        n_in = max(self.input_channels) + 1
        self._stream = sd.Stream(samplerate=self.sample_rate, blocksize=0, latency="low",
                                 device=(self.input_device, self.output_device),
                                 channels=(n_in, self.out_channels), dtype="float32",
                                 callback=self._callback)
        self._stream.start()

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    @property
    def running(self) -> bool:
        return self._stream is not None
