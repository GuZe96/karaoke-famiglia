"""Catena effetti del microfono: taglio bassi, noise gate, anti-ritorno, volume graduale, riverbero, limitatore, muto."""
from __future__ import annotations

import numpy as np
from pedalboard import HighpassFilter, Limiter, NoiseGate, Pedalboard, PeakFilter, Reverb

N_NOTCH = 6
FFT_N = 4096


class FeedbackSuppressor:
    """Cerca fischi (picchi stretti e persistenti nello spettro) e li spegne con filtri a banda stretta."""

    def __init__(self, sample_rate: int, enabled: bool = True):
        self.sr, self.enabled = sample_rate, enabled
        self.filters = [PeakFilter(cutoff_frequency_hz=1000.0, gain_db=0.0, q=10.0) for _ in range(N_NOTCH)]
        self._freqs = [0.0] * N_NOTCH
        self._buf = np.zeros(0, np.float32)
        self._last_bin, self._streak, self._next = -1, 0, 0
        self._win = np.hanning(FFT_N).astype(np.float32)

    def feed(self, mono: np.ndarray) -> None:
        if not self.enabled:
            return
        self._buf = np.concatenate([self._buf, mono])[-FFT_N * 2:]
        if len(self._buf) < FFT_N:
            return
        spec = np.abs(np.fft.rfft(self._buf[-FFT_N:] * self._win))
        self._buf = self._buf[:0]
        lo, hi = int(300 * FFT_N / self.sr), int(min(8000, self.sr / 2 - 1) * FFT_N / self.sr)
        band = spec[lo:hi]
        k = int(np.argmax(band)) + lo
        level = 20 * np.log10(spec[k] / FFT_N * 4 + 1e-9)
        ratio = 20 * np.log10(spec[k] / (np.median(band) + 1e-9))
        if level > -45 and ratio > 40 and abs(k - self._last_bin) <= 1:
            self._streak += 1
        else:
            self._streak = 1 if level > -45 and ratio > 40 else 0
        self._last_bin = k
        if self._streak >= 3:  # picco stretto e persistente: è un fischio
            self._streak = 0
            f = k * self.sr / FFT_N
            if not any(abs(f - g) < 25 for g in self._freqs if g):
                i = self._next
                self._next = (i + 1) % N_NOTCH
                self._freqs[i] = f
                self.filters[i].cutoff_frequency_hz = float(f)
                self.filters[i].gain_db = -24.0

    def set_enabled(self, on: bool) -> None:
        self.enabled = on
        if not on:
            self.reset()

    def reset(self) -> None:
        self._freqs = [0.0] * N_NOTCH
        self._streak = 0
        for f in self.filters:
            f.gain_db = 0.0


class MicProcessor:
    def __init__(self, sample_rate: int, volume: float = 0.6, reverb: float = 0.25, muted: bool = False,
                 gate: float = 0.0, feedback: bool = False):
        self.sample_rate = sample_rate
        self.volume = volume
        self.muted = muted
        self._gain = 0.0 if muted else volume  # guadagno corrente (per la rampa)
        self._reverb = Reverb(room_size=0.45, damping=0.5, wet_level=0.0, dry_level=1.0, width=1.0)
        self._limiter = Limiter(threshold_db=-3.0, release_ms=100.0)
        # il taglio sotto 100 Hz toglie rimbombo e colpi di microfono; il gate chiude tra una frase e l'altra
        self._highpass = HighpassFilter(cutoff_frequency_hz=100.0)
        self._gate = NoiseGate(threshold_db=-60.0, ratio=20.0, attack_ms=2.0, release_ms=180.0)
        self._gate_on = False
        self._fb = FeedbackSuppressor(sample_rate, feedback)
        self._board = Pedalboard([self._highpass, self._gate, *self._fb.filters, self._reverb, self._limiter])
        self.set_reverb(reverb)
        self.set_gate(gate)

    def set_reverb(self, amount: float) -> None:
        amount = min(max(amount, 0.0), 1.0)
        self._reverb.wet_level = amount * 0.4

    def set_gate(self, amount: float) -> None:
        """0 = spento; fino a 1 la soglia sale da -70 a -25 dB."""
        amount = min(max(amount, 0.0), 1.0)
        self._gate_on = amount > 0
        self._gate.threshold_db = -70.0 + amount * 45.0 if self._gate_on else -120.0

    def set_feedback(self, on: bool) -> None:
        self._fb.set_enabled(on)

    def set_volume(self, volume: float) -> None:
        self.volume = min(max(volume, 0.0), 1.0)

    def set_muted(self, muted: bool) -> None:
        self.muted = muted

    def process(self, block: np.ndarray) -> np.ndarray:
        """block: float32 (frame, canali) -> stessa forma. Il volume cambia con una rampa (niente click)."""
        target = 0.0 if self.muted else self.volume
        n = block.shape[0]
        ramp = np.linspace(self._gain, target, n, dtype=np.float32)[:, None]
        self._gain = target
        x = np.ascontiguousarray((block * ramp).T, dtype=np.float32)  # (canali, frame)
        self._fb.feed(x[0])
        y = self._board(x, self.sample_rate, reset=False)
        return np.ascontiguousarray(y.T, dtype=np.float32)
