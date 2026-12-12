"""Assegna i tempi alle parole di un testo noto usando le parole riconosciute dal canto, e scrive LRC a parole."""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class TimedWord:
    text: str
    start: float
    end: float


def _norm(w: str) -> str:
    w = unicodedata.normalize("NFKD", w.lower())
    return re.sub(r"[^\w]", "", "".join(c for c in w if not unicodedata.combining(c)))


def match_lyrics(lines: list[str], heard: list[TimedWord]) -> list[list[TimedWord]]:
    """Per ogni riga del testo ritorna le sue parole con i tempi.

    Le parole che il riconoscimento ha sentito uguali prendono il loro tempo; le altre si interpolano tra
    le vicine. Se non si è sentito nulla di utile, ritorna liste vuote (la sincronizzazione è fallita)."""
    words = [(i, w) for i, ln in enumerate(lines) for w in ln.split()]
    if not words or not heard:
        return [[] for _ in lines]
    a = [_norm(w) for _, w in words]
    b = [_norm(h.text) for h in heard]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    t: list[tuple[float, float] | None] = [None] * len(words)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            if a[blk.a + k]:
                h = heard[blk.b + k]
                t[blk.a + k] = (h.start, h.end)
    if sum(x is not None for x in t) < max(2, len(words) // 5):
        return [[] for _ in lines]
    # interpola i buchi
    n = len(words)
    i = 0
    while i < n:
        if t[i] is not None:
            i += 1
            continue
        j = i
        while j < n and t[j] is None:
            j += 1
        left = t[i - 1][1] if i > 0 else None
        right = t[j][0] if j < n else None
        if left is None:
            left = (right - 0.3 * (j - i)) if right is not None else 0.0
        if right is None:
            right = left + 0.4 * (j - i)
        right = max(right, left)
        step = (right - left) / (j - i)
        for k in range(i, j):
            t[k] = (left + step * (k - i), left + step * (k - i + 1))
        i = j
    out: list[list[TimedWord]] = [[] for _ in lines]
    last = 0.0
    for (li, w), (s, e) in zip(words, t):
        s = max(s, last)  # i tempi non tornano mai indietro
        e = max(e, s)
        out[li].append(TimedWord(w, s, e))
        last = s
    return out


def _stamp(t: float) -> str:
    t = max(t, 0.0)
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:05.2f}"


def to_enhanced_lrc(timed: list[list[TimedWord]]) -> str:
    lines = []
    for ws in timed:
        if not ws:
            continue
        body = " ".join(f"<{_stamp(w.start)}>{w.text}" for w in ws)
        lines.append(f"[{_stamp(ws[0].start)}]{body}<{_stamp(ws[-1].end)}>")
    return "\n".join(lines) + "\n"
