"""Tempi per parola da un allineamento CTC.

`log_probs` trasforma l'audio in log-probabilità per fotogramma con finestre
sovrapposte; `time_lines` usa `align`/`fill_gaps` (ctc.py) per dare a ogni
parola di una riga LRC tempi affidabili, lasciando intatte le righe dubbie.
"""
from __future__ import annotations

import numpy as np

from karaoke.lyrics.ctc import align, fill_gaps, normalize
from karaoke.lyrics.lrc import Line, Word

SR = 16000          # campioni al secondo attesi dall'audio
FPS = 50            # fotogrammi al secondo del modello
HOP = 320           # campioni per fotogramma
WINDOW = 20 * SR    # durata di una finestra (campioni)
CONTEXT = 2 * SR    # contesto ai bordi della finestra
MIN_SCORE = -2.3    # punteggio minimo per fidarsi dell'allineamento
MIN_LETTERS = 6     # lettere a-z minime nella riga
MIN_SHARE = 0.6     # quota minima di parole allineate
LATE = 0.04         # i fotogrammi CTC sono in ritardo (s)
BEFORE = 0.4        # quanto guardare prima dell'inizio della riga (s)
AFTER = 0.2         # quanto guardare dopo la fine della riga (s)
MAX_LINE = 12.0     # durata massima di una riga considerata (s)
_MIN_PIECE = 400    # pezzi finali più corti di così non passano al modello


def _log_softmax(logits: np.ndarray) -> np.ndarray:
    """Log-softmax stabile sull'ultimo asse."""
    m = logits.max(axis=-1, keepdims=True)
    e = np.exp(logits - m)
    return (logits - m) - np.log(e.sum(axis=-1, keepdims=True))


def log_probs(samples: np.ndarray, run) -> np.ndarray:
    """Log-probabilità (T, V) dell'audio, fotogramma per fotogramma.

    samples: audio mono float32 a 16 kHz. run(x) riceve (1, n) e ritorna (1, t, V).
    Audio vuoto -> array (0, 0).
    """
    samples = np.asarray(samples, dtype=np.float32)
    n_total = samples.size
    if n_total == 0:
        return np.zeros((0, 0), dtype=np.float32)

    out = []
    for a in range(0, n_total, WINDOW):
        l = max(0, a - CONTEXT)
        r = min(n_total, a + WINDOW + CONTEXT)
        if r - l < _MIN_PIECE:
            continue  # pezzo finale troppo corto
        piece = samples[l:r]
        piece = (piece - piece.mean()) / np.sqrt(piece.var() + 1e-7)
        logits = np.asarray(run(piece.reshape(1, -1)))[0]  # (t, V)
        if logits.ndim != 2 or logits.shape[0] == 0:
            continue
        f0 = (a - l) // HOP
        count = (min(a + WINDOW, n_total) - a) // HOP
        if count <= 0:
            continue
        if logits.shape[0] < f0 + count:  # in fondo mancano fotogrammi: ripeti l'ultimo
            need = f0 + count - logits.shape[0]
            logits = np.concatenate([logits, np.repeat(logits[-1:], need, axis=0)])
        out.append(_log_softmax(logits[f0:f0 + count].astype(float)))
    if not out:
        return np.zeros((0, 0), dtype=np.float32)
    return np.concatenate(out, axis=0)


def _time_one(line: Line, nxt: Line | None, logp: np.ndarray, vocab: dict[str, int]):
    """Ritorna una nuova Line con i tempi, o None se l'allineamento non è affidabile."""
    if not line.words:
        return None
    bound = nxt.start if nxt is not None else line.end
    a = max(0.0, line.start - BEFORE)
    b = min(bound, line.start + MAX_LINE) + AFTER
    b = min(b, logp.shape[0] / FPS)
    f0, f1 = int(a * FPS), int(b * FPS)
    if f1 <= f0:
        return None
    win = logp[f0:f1]
    texts = [w.text for w in line.words]
    spans = align(win, texts, vocab)

    # Parole allineate, lettere e punteggio: le lettere contate sono quelle
    # delle sole parole allineate (le parole None non pesano sul minimo).
    letters = 0
    aligned = 0
    for j, s in enumerate(spans):
        if s is None:
            continue
        aligned += 1
        letters += sum(1 for c in normalize(texts[j]) if c in vocab)
    if letters < MIN_LETTERS or aligned < MIN_SHARE * len(line.words):
        return None
    vals = []
    for j, s in enumerate(spans):
        if s is None:
            continue
        for c in normalize(texts[j]):
            if c in vocab:
                # il punteggio è per carattere di parola: il massimo di logp
                # per quel carattere fra tutti i fotogrammi della sua parola.
                col = win[:, vocab[c]]
                vals.append(float(col[s[0]:s[1]].max()))
    if not vals or float(np.mean(vals)) < MIN_SCORE:
        return None

    # Tempi delle parole: l'inizio è il fotogramma trovato - LATE; la fine è
    # l'inizio della parola successiva (le note tenute si riempiono fino alla
    # parola dopo). fill_gaps sistema solo le parole non trovate (None).
    # La voce può partire anche un po' prima di line.start: i tempi di LRCLIB non sono precisi.
    a_eff = int(a * FPS) / FPS
    abs_spans = [(max(0.0, a_eff + s[0] / FPS - LATE), max(0.0, a_eff + s[1] / FPS - LATE)) if s else None for s in spans]
    first = next(t[0] for t in abs_spans if t is not None)
    filled = fill_gaps(abs_spans, first if abs_spans[0] else min(line.start, first), b)
    n = len(filled)
    ends = []
    for j in range(n):
        if j < n - 1:
            ends.append(filled[j + 1][0])  # fine = inizio della parola dopo
        else:
            e = max(filled[j][1] + 0.15, filled[j][0] + 0.2)
            if nxt is not None and nxt.start > filled[j][0]:
                e = min(e, nxt.start)
            ends.append(e)
    starts = [max(0.0, filled[j][0]) for j in range(n)]
    words = tuple(Word(starts[j], ends[j], w.text) for j, w in enumerate(line.words))
    return Line(starts[0], ends[-1], words, line.voice)


def time_lines(lines: list[Line], logp: np.ndarray, vocab: dict[str, int]):
    """Ritorna (nuova lista di righe, quante righe hanno avuto tempi veri).

    Le righe non affidabili restano lo stesso oggetto dell'originale.
    """
    if not lines:
        return [], 0
    logp = np.asarray(logp, dtype=float)
    if logp.ndim != 2 or logp.shape[0] == 0 or logp.shape[1] == 0:
        return list(lines), 0

    out: list[Line] = []
    done = 0
    for i, line in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        new = _time_one(line, nxt, logp, vocab)
        if new is None or (out and new.start < out[-1].start) or (nxt and new.start >= nxt.start):
            out.append(line)  # non affidabile o fuori ordine: originale
        else:
            out.append(new)
            done += 1
    return out, done