import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["KARAOKE_CONFIG_DIR"] = str(Path(__file__).parent / ".cfg")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


@pytest.fixture(autouse=True)
def italian(monkeypatch):
    """I test leggono i testi italiani, qualunque sia la lingua del PC."""
    monkeypatch.setattr("karaoke.i18n.system_language", lambda: "it")
    monkeypatch.setattr("karaoke.i18n._lang", "it")


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    """Nei test il modello per i tempi delle parole non si scarica."""
    monkeypatch.setattr("karaoke.lyrics.aligner.Aligner.retime", lambda self, media, text, others, step, stopped: (text, 0, 1))


@pytest.fixture(autouse=True)
def no_online_covers(monkeypatch):
    """Nei test nessuna copertina si cerca su internet."""
    monkeypatch.setattr("karaoke.library.covers._get", lambda url: b"{}")
