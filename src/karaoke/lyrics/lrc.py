"""Lettura di file LRC (anche formato esteso con tempi per parola) e cursore del testo."""
from __future__ import annotations

import bisect
import math
import re
from dataclasses import dataclass, field, replace

_LINE_TAG = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
_WORD_TAG = re.compile(r"<(\d+):(\d+(?:[.:]\d+)?)>")
# voci: «M:» (1), «F:» (2), «D:» o «v3:» (3 = tutti insieme); «v1:», «v2:» come M ed F
_VOICE = re.compile(r"^\s*(?:(M|F|D)|v([123]))\s*:\s*", re.I)
VOICE_TAGS = {1: "M", 2: "F", 3: "D"}
_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\s*\]", re.I | re.M)

DEFAULT_LAST_LINE = 4.0  # durata della riga finale se non nota (s)
LONG_PAUSE = 6.0  # pausa minima per mostrare il conto alla rovescia (s)
COUNTDOWN_FROM = 5  # secondi di conto alla rovescia
PREVIEW_AFTER = 1.0  # dopo quanti secondi dalla fine mostrare la riga seguente


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str
    steps: tuple[tuple[float, float], ...] = ()  # sillabe: (istante, parte della parola già cantata 0..1)

    def fill(self, t: float) -> float:
        """Quanta parola è cantata all'istante t (0..1)."""
        t0, f0 = self.start, 0.0
        if t <= t0:
            return 0.0
        for t1, f1 in (*self.steps, (self.end, 1.0)):
            if t < t1:
                return f0 + (f1 - f0) * (t - t0) / (t1 - t0)
            t0, f0 = t1, f1
        return 1.0


@dataclass(frozen=True)
class Line:
    start: float
    end: float
    words: tuple[Word, ...]
    voice: int = 0  # 0 = nessuna indicazione; 1, 2 = cantanti; 3 = insieme

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass
class Lyrics:
    lines: list[Line] = field(default_factory=list)
    starts: list[float] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.lines)


def _secs(m: str, s: str) -> float:
    return int(m) * 60 + float(s.replace(":", "."))


def _plain_words(text: str, start: float, end: float) -> list[Word]:
    parts = text.split()
    if not parts:
        return []
    total = sum(len(p) for p in parts)
    dur = max(end - start, 0.0)
    out, t = [], start
    for p in parts:
        d = dur * len(p) / total
        out.append(Word(t, t + d, p))
        t += d
    return out


def _enhanced_words(body: str, line_start: float, line_end: float) -> list[Word]:
    """Parole da testo con tag <mm:ss.xx>. Un tag seguito da nulla chiude la parola precedente."""
    pieces = _WORD_TAG.split(body)  # [testo0, m, s, testo1, m, s, testo2, ...]
    segs: list[tuple[float, str]] = []
    if pieces[0].strip():
        segs.append((line_start, pieces[0]))
    for i in range(1, len(pieces), 3):
        segs.append((_secs(pieces[i], pieces[i + 1]), pieces[i + 2]))
    words: list[Word] = []
    glued = False  # il pezzo di prima finiva senza spazio: questo è la sillaba dopo della stessa parola
    for i, (t, txt) in enumerate(segs):
        nxt = segs[i + 1][0] if i + 1 < len(segs) else line_end
        nxt = max(nxt, t)
        # una "parola" tra due tag può contenere più parole separate da spazi
        new = _plain_words(txt, t, nxt)
        if new and glued and not txt[0].isspace():
            words[-1] = _join(words[-1], new.pop(0))
        words.extend(new)
        glued = bool(txt) and not txt[-1].isspace()
    return words


def _join(a: Word, b: Word) -> Word:
    """Due sillabe della stessa parola: il riempimento passa per l'inizio della seconda."""
    k = len(a.text) / (len(a.text) + len(b.text))
    steps = tuple((t, f * k) for t, f in a.steps) + ((b.start, k),)
    return Word(a.start, b.end, a.text + b.text, steps)


def parse_lrc(text: str) -> Lyrics:
    offset = 0.0
    m = _OFFSET.search(text)
    if m:
        offset = int(m.group(1)) / 1000.0  # positivo = testo prima

    entries: list[tuple[float, str, int]] = []
    for raw in text.splitlines():
        raw = raw.strip().lstrip("﻿")
        tags = []
        pos = 0
        while True:
            mt = _LINE_TAG.match(raw, pos)
            if not mt:
                break
            tags.append(_secs(mt.group(1), mt.group(2)))
            pos = mt.end()
        if not tags:
            continue
        body = raw[pos:]
        voice = 0
        mv = _VOICE.match(body)
        if mv:
            voice = {"M": 1, "F": 2, "D": 3}[mv.group(1).upper()] if mv.group(1) else int(mv.group(2))
            body = body[mv.end():]
        for t in tags:
            entries.append((t - offset, body, voice))
    entries.sort(key=lambda e: e[0])

    lines: list[Line] = []
    for i, (start, body, voice) in enumerate(entries):
        if not _WORD_TAG.sub("", body).strip():
            continue  # riga vuota: serve solo da fine della precedente
        nxt = entries[i + 1][0] if i + 1 < len(entries) else None
        plain_len = len(_WORD_TAG.sub("", body).strip())
        cap = start + max(2.0, 0.4 * plain_len)
        if _WORD_TAG.search(body):
            tail = nxt if nxt is not None else cap
            words = _enhanced_words(body, start, max(tail, start))
            end = words[-1].end if words else start
            if nxt is not None:
                end = max(end, min(nxt, cap))
        else:
            end = min(nxt, cap) if nxt is not None else start + DEFAULT_LAST_LINE
            words = _plain_words(body, start, end)
        if words:
            lines.append(Line(start, end, tuple(words), voice))
    return Lyrics(lines, [ln.start for ln in lines])


@dataclass(frozen=True)
class CursorState:
    main: Line | None  # riga grande (in corso, o prossima durante le pause)
    upcoming: Line | None  # riga sotto
    fills: tuple[float, ...]  # riempimento 0..1 per ogni parola di `main`
    countdown: int | None  # 3,2,1 prima dell'attacco, altrimenti None
    # pagina di due righe: restano a schermo finché finiscono entrambe, poi cambiano insieme
    top: Line | None = None
    bottom: Line | None = None
    top_fills: tuple[float, ...] = ()
    bottom_fills: tuple[float, ...] = ()


EMPTY = CursorState(None, None, (), None)


def with_page(st: CursorState, lines: list[Line], m: int) -> CursorState:
    """Aggiunge la pagina (righe 2k e 2k+1) che contiene la riga `m`, quella in corso o la prossima."""
    a = m - (m % 2)
    top = lines[a]
    bottom = lines[a + 1] if a + 1 < len(lines) else None
    zeros = lambda ln: (0.0,) * len(ln.words) if ln else ()  # noqa: E731
    ones = lambda ln: (1.0,) * len(ln.words) if ln else ()  # noqa: E731
    if m == a:
        tf, bf = st.fills, zeros(bottom)
    else:
        tf, bf = ones(top), st.fills
    return CursorState(st.main, st.upcoming, st.fills, st.countdown, top, bottom, tuple(tf), tuple(bf))


class LyricsCursor:
    def __init__(self, lyrics: Lyrics):
        self.lyrics = lyrics

    def state(self, t: float) -> CursorState:
        ly = self.lyrics
        if not ly:
            return EMPTY
        idx = bisect.bisect_right(ly.starts, t) - 1  # riga in corso o ultima iniziata
        n = len(ly.lines)

        if idx < 0:
            first = ly.lines[0]
            st = CursorState(first, ly.lines[1] if n > 1 else None,
                             (0.0,) * len(first.words), self._countdown(t, first.start, None))
            return with_page(st, ly.lines, 0)

        cur = ly.lines[idx]
        nxt = ly.lines[idx + 1] if idx + 1 < n else None
        if nxt is not None and t >= cur.end + PREVIEW_AFTER:
            # pausa: mostra già la prossima riga
            after = ly.lines[idx + 2] if idx + 2 < n else None
            st = CursorState(nxt, after, (0.0,) * len(nxt.words), self._countdown(t, nxt.start, cur.end))
            return with_page(st, ly.lines, idx + 1)
        return with_page(CursorState(cur, nxt, tuple(self._fills(cur, t)), None), ly.lines, idx)

    @staticmethod
    def _fills(line: Line, t: float) -> list[float]:
        return [w.fill(t) for w in line.words]

    @staticmethod
    def _countdown(t: float, next_start: float, prev_end: float | None) -> int | None:
        remaining = next_start - t
        if remaining <= 0 or remaining > COUNTDOWN_FROM:
            return None
        gap = next_start - (prev_end if prev_end is not None else 0.0)
        if gap < LONG_PAUSE:
            return None
        return max(1, math.ceil(remaining))


def alternate_voices(lyrics: Lyrics) -> Lyrics:
    """Duetto automatico: righe alterne con colori diversi (solo se il testo non ha già indicazioni M:/F:/D:)."""
    if not lyrics or any(ln.voice for ln in lyrics.lines):
        return lyrics
    lines = [replace(ln, voice=1 + i % 2) for i, ln in enumerate(lyrics.lines)]
    return Lyrics(lines, list(lyrics.starts))
