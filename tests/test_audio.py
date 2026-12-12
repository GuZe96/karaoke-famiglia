import numpy as np
import pytest

from karaoke.audio.devices import make_test_tone
from karaoke.audio.effects import MicProcessor
from karaoke.audio.mic_engine import MicEngine

SR = 48000


def sine(n=4800, amp=0.5):
    return (amp * np.sin(2 * np.pi * 440 * np.arange(n) / SR)).astype(np.float32)[:, None]


def run(proc, block, times=5):
    for _ in range(times):
        out = proc.process(block)
    return out


def test_muted_is_silent_after_ramp():
    p = MicProcessor(SR, volume=1.0, reverb=0.0, muted=True)
    assert np.abs(run(p, sine())).max() < 1e-4


def test_unmute_has_no_click():
    p = MicProcessor(SR, volume=0.8, reverb=0.0, muted=True)
    run(p, sine(), 2)
    p.set_muted(False)
    out = p.process(sine())
    assert abs(out[0, 0]) < 0.05  # parte dal silenzio, sale gradualmente
    assert np.abs(run(p, sine())).max() > 0.2


def test_volume_scales():
    lo = np.abs(run(MicProcessor(SR, volume=0.2, reverb=0.0), sine())).max()
    hi = np.abs(run(MicProcessor(SR, volume=0.8, reverb=0.0), sine())).max()
    assert hi > lo * 2


def test_limiter_caps_output():
    p = MicProcessor(SR, volume=1.0, reverb=0.0)
    out = run(p, sine(amp=1.0) * 4.0, 10)
    assert np.abs(out).max() <= 1.0


def test_reverb_adds_tail():
    block = np.zeros((4800, 1), np.float32)
    block[:100] = 0.5
    dry = MicProcessor(SR, 1.0, 0.0)
    wet = MicProcessor(SR, 1.0, 1.0)
    dry.process(block), wet.process(block)
    silence = np.zeros_like(block)
    assert np.abs(dry.process(silence)).max() < 1e-4
    assert np.abs(wet.process(silence)).max() > 1e-4


def test_shape_preserved_stereo():
    out = MicProcessor(SR).process(np.zeros((256, 2), np.float32))
    assert out.shape == (256, 2) and out.dtype == np.float32


def test_engine_mixes_channels_to_stereo(monkeypatch):
    import karaoke.audio.mic_engine as me
    monkeypatch.setattr(me.sd, "query_devices", lambda d=None, k=None: {"default_samplerate": SR})
    eng = MicEngine(0, 1, input_channels=(0, 2), volume=1.0, reverb=0.0)
    indata = np.zeros((4800, 3), np.float32)
    indata[:, 0] = sine()[:, 0]
    out = np.zeros((4800, 2), np.float32)
    for _ in range(3):
        eng.process_block(indata, out)
    assert np.abs(out[:, 0]).max() > 0.1 and np.allclose(out[:, 0], out[:, 1])


def test_engine_rejects_more_than_four_mics():
    with pytest.raises(ValueError):
        MicEngine(0, 1, sample_rate=SR, input_channels=(0, 1, 2, 3, 4))


def test_engine_controls_apply_to_all():
    eng = MicEngine(0, 1, sample_rate=SR, input_channels=(0, 1))
    eng.set_muted(True)
    eng.set_volume(0.3)
    assert all(p.muted and p.volume == 0.3 for p in eng.processors)


def test_test_tone():
    t = make_test_tone(SR, 0.5)
    assert len(t) == SR // 2 and abs(t[0]) < 0.01 and np.abs(t).max() <= 0.2


def noise(n, amp, seed=0):
    return (amp * np.random.default_rng(seed).standard_normal(n)).astype(np.float32)[:, None]


def test_gate_silences_quiet_noise_but_passes_voice():
    p = MicProcessor(SR, 1.0, 0.0, gate=0.5)
    hiss = run(p, noise(4800, 0.0004), 10)
    assert np.abs(hiss).max() < 0.002
    voice = run(p, sine(amp=0.5), 10)
    assert np.abs(voice).max() > 0.3


def test_gate_off_passes_quiet_noise():
    p = MicProcessor(SR, 1.0, 0.0, gate=0.0)
    assert np.abs(run(p, noise(4800, 0.0004), 10)).max() > 0.002


def test_feedback_suppressor_kills_a_persistent_howl():
    t = np.arange(4800)
    p = MicProcessor(SR, 1.0, 0.0, feedback=True)
    howl = lambda off: (0.3 * np.sin(2 * np.pi * 2500 * (t + off) / SR)).astype(np.float32)[:, None]  # noqa: E731
    first = np.abs(p.process(howl(0))).max()
    for i in range(1, 12):
        out = p.process(howl(i * 4800))
    assert first > 0.2 and np.abs(out[-2000:]).max() < 0.1


def test_feedback_leaves_normal_voice_range_alone():
    p = MicProcessor(SR, 1.0, 0.0, feedback=True)
    out = run(p, noise(4800, 0.1), 12)  # rumore largo: nessun picco stretto
    assert np.abs(out).max() > 0.1 and p._fb._freqs == [0.0] * 6
