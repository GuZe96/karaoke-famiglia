"""Modifica dei tempi di un testo LRC: sposta una riga o tutte, cambia il testo, riscrive il file (formato a parole)."""
from __future__ import annotations

from karaoke.lyrics.lrc import VOICE_TAGS, Line, Word, _plain_words, parse_lrc


def load_lines(lrc_text: str) -> list[Line]:
    return list(parse_lrc(lrc_text).lines)


def _shift(line: Line, delta: float) -> Line:
    return Line(max(line.start + delta, 0.0), max(line.end + delta, 0.0),
                tuple(Word(max(w.start + delta, 0.0), max(w.end + delta, 0.0), w.text) for w in line.words), line.voice)


def shift_all(lines: list[Line], delta: float) -> list[Line]:
    return [_shift(ln, delta) for ln in lines]


def shift_from(lines: list[Line], index: int, delta: float) -> list[Line]:
    """Sposta la riga `index` e tutte le successive (utile quando il testo è in ritardo solo da un certo punto)."""
    return lines[:index] + [_shift(ln, delta) for ln in lines[index:]]


def set_start(lines: list[Line], index: int, start: float) -> list[Line]:
    """Porta l'inizio della riga a `start` spostando anche le sue parole."""
    out = list(lines)
    out[index] = _shift(out[index], start - out[index].start)
    return out


def set_text(lines: list[Line], index: int, text: str) -> list[Line]:
    ln = lines[index]
    words = _plain_words(text, ln.start, ln.end)
    out = list(lines)
    out[index] = Line(ln.start, ln.end, tuple(words), ln.voice) if words else ln
    return out


def delete_line(lines: list[Line], index: int) -> list[Line]:
    return lines[:index] + lines[index + 1:]


def _stamp(t: float) -> str:
    t = max(t, 0.0)
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def to_lrc(lines: list[Line]) -> str:
    out = []
    for ln in sorted(lines, key=lambda x: x.start):
        if not ln.words:
            continue
        body = " ".join(f"<{_stamp(w.start)}>{w.text}" for w in ln.words)
        tag = f"{VOICE_TAGS[ln.voice]}: " if ln.voice in VOICE_TAGS else ""
        out.append(f"[{_stamp(ln.start)}]{tag}{body}<{_stamp(ln.words[-1].end)}>")
    return "\n".join(out) + "\n"
