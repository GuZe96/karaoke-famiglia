"""Elenco dispositivi audio (WASAPI) e prova audio."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import sounddevice as sd


@dataclass(frozen=True)
class DeviceInfo:
    index: int
    name: str
    max_input: int
    max_output: int
    sample_rate: float


def _wasapi_index() -> int | None:
    for i, api in enumerate(sd.query_hostapis()):
        if "WASAPI" in api["name"]:
            return i
    return None


def list_devices() -> list[DeviceInfo]:
    wasapi = _wasapi_index()
    out = []
    for i, d in enumerate(sd.query_devices()):
        if wasapi is not None and d["hostapi"] != wasapi:
            continue
        out.append(DeviceInfo(i, d["name"], d["max_input_channels"], d["max_output_channels"],
                              d["default_samplerate"]))
    return out


def input_devices() -> list[DeviceInfo]:
    return [d for d in list_devices() if d.max_input > 0]


def output_devices() -> list[DeviceInfo]:
    return [d for d in list_devices() if d.max_output > 0]


def make_test_tone(sample_rate: int, seconds: float = 1.0, freq: float = 440.0) -> np.ndarray:
    t = np.arange(int(sample_rate * seconds)) / sample_rate
    tone = 0.2 * np.sin(2 * np.pi * freq * t)
    fade = np.minimum(1.0, np.minimum(t, seconds - t) / 0.05)
    return (tone * fade).astype(np.float32)


def play_test_tone(device: int | None) -> None:
    """Suona un breve La (non bloccante)."""
    info = sd.query_devices(device, "output")
    sr = int(info["default_samplerate"])
    mono = make_test_tone(sr)
    chans = min(2, info["max_output_channels"]) or 1
    sd.play(np.repeat(mono[:, None], chans, axis=1), sr, device=device)
