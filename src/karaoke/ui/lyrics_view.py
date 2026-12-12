"""Disegno del testo karaoke: parole colorate a tempo, riga successiva, barra, conto alla rovescia."""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from karaoke.lyrics.lrc import EMPTY, CursorState, Line
from karaoke.ui.lyrics_bg import ANIMATED, paint_background
from karaoke.ui.theme import Theme

BASE = QColor("#f2f2f2")
FILL = QColor("#ffd23f")
DIM = QColor("#8a93b8")
# colori di riempimento per voce: 1 = M, 2 = F, 3 = insieme (0 = colore del tema)
VOICE_FILL = {1: QColor("#4db8ff"), 2: QColor("#ff6bd6"), 3: QColor("#7dff9b")}


class LyricsView(QWidget):
    def __init__(self, parent=None, overlay: bool = False):
        super().__init__(parent)
        self.overlay = overlay  # sopra un video: sfondo trasparente, solo le due righe in basso con una fascia scura
        self._state: CursorState = EMPTY
        self._progress = 0.0
        self._message = ""
        self._title = ""
        self.base, self.fill, self.dim = BASE, FILL, DIM
        self.bg1, self.bg2 = QColor("#0b1030"), QColor("#1d0b3a")
        self.setMinimumSize(320, 180)
        self.bg_mode = "aurora"
        self._bg_image: QPixmap | None = None
        self._t0 = time.monotonic()
        self._anim = QTimer(self)
        self._anim.setInterval(40)
        self._anim.timeout.connect(self.update)
        if overlay:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_state(self, state: CursorState, progress: float) -> None:
        self._state, self._progress = state, min(max(progress, 0.0), 1.0)
        self.update()

    def set_background(self, mode: str, image_path: str = "") -> None:
        self.bg_mode = mode
        pix = QPixmap(image_path) if image_path else QPixmap()
        self._bg_image = pix if not pix.isNull() else None
        self._sync_anim()
        self.update()

    def _sync_anim(self) -> None:
        if self.bg_mode in ANIMATED and not self.overlay and self.isVisible():
            self._anim.start()
        else:
            self._anim.stop()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._sync_anim()

    def hideEvent(self, ev) -> None:
        self._anim.stop()
        super().hideEvent(ev)

    def set_theme(self, t: Theme) -> None:
        self.base, self.fill, self.dim = QColor(t.lyric_base), QColor(t.lyric_fill), QColor(t.lyric_dim)
        self.bg1, self.bg2 = QColor(t.lyric_bg1), QColor(t.lyric_bg2)
        self.update()

    def set_message(self, text: str) -> None:
        self._message = text
        self.update()

    def set_title(self, title: str) -> None:
        self._title = title
        self.update()

    # --- disegno ---
    def _fit_font(self, line: Line, base_px: float, max_w: float) -> QFont:
        px = base_px
        while True:
            f = QFont("Segoe UI", 10, QFont.Bold)
            f.setPixelSize(max(int(px), 8))
            if QFontMetricsF(f).horizontalAdvance(line.text) <= max_w or px <= 12:
                return f
            px *= 0.92

    def _draw_line(self, p: QPainter, line: Line, fills, cy: float, base_px: float, colored: bool) -> None:
        w = self.width()
        f = self._fit_font(line, base_px, w * 0.92)
        p.setFont(f)
        fm = QFontMetricsF(f)
        space = fm.horizontalAdvance(" ")
        widths = [fm.horizontalAdvance(wd.text) for wd in line.words]
        x = (w - (sum(widths) + space * (len(widths) - 1))) / 2
        base = cy + fm.ascent() / 2 - fm.descent() / 2
        for wd, ww, fill in zip(line.words, widths, fills):
            p.setPen(self.base if colored else self.dim)
            p.drawText(int(x), int(base), wd.text)
            if colored and fill > 0:
                p.save()
                p.setClipRect(QRectF(x, cy - fm.height(), ww * fill, fm.height() * 2))
                p.setPen(VOICE_FILL.get(line.voice, self.fill))
                p.drawText(int(x), int(base), wd.text)
                p.restore()
            x += ww + space

    def _paint_overlay(self, p: QPainter, w: int, h: int) -> None:
        st = self._state
        if st.main is None:
            return
        px = h * 0.07
        band = QRectF(w * 0.06, h * 0.385, w * 0.88, h * 0.23)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(band, h * 0.02, h * 0.02)
        self._draw_line(p, st.top, st.top_fills, h * 0.455, px, colored=True)
        if st.bottom is not None:
            self._draw_line(p, st.bottom, st.bottom_fills, h * 0.545, px, colored=True)
        if st.countdown is not None:
            f = QFont("Segoe UI", 10, QFont.Bold)
            f.setPixelSize(int(h * 0.12))
            p.setFont(f)
            p.setPen(self.fill)
            p.drawText(QRectF(0, h * 0.22, w, h * 0.13), Qt.AlignCenter, str(st.countdown))

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        h, w = self.height(), self.width()
        if self.overlay:
            self._paint_overlay(p, w, h)
            p.end()
            return
        paint_background(p, w, h, self.bg_mode, time.monotonic() - self._t0, self.bg1, self.bg2, self.fill,
                         self._bg_image)

        if self._title:
            f = QFont("Segoe UI", 10)
            f.setPixelSize(max(int(h * 0.035), 10))
            p.setFont(f)
            p.setPen(self.dim)
            p.drawText(int(w * 0.03), int(h * 0.06), self._title)

        st = self._state
        if st.main is not None:
            # due righe sempre a schermo; quando finiscono entrambe cambiano insieme
            px = h * 0.095
            self._draw_line(p, st.top, st.top_fills, h * 0.40, px, colored=True)
            if st.bottom is not None:
                self._draw_line(p, st.bottom, st.bottom_fills, h * 0.58, px, colored=True)
            if st.countdown is not None:
                f = QFont("Segoe UI", 10, QFont.Bold)
                f.setPixelSize(int(h * 0.16))
                p.setFont(f)
                p.setPen(self.fill)
                p.drawText(QRectF(0, h * 0.10, w, h * 0.16), Qt.AlignCenter, str(st.countdown))
        elif self._message:
            f = QFont("Segoe UI", 10)
            f.setPixelSize(int(h * 0.06))
            p.setFont(f)
            p.setPen(self.dim)
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self._message)

        bar_h = max(4, int(h * 0.012))
        p.fillRect(QRectF(0, h - bar_h, w, bar_h), QColor("#262d55"))
        p.fillRect(QRectF(0, h - bar_h, w * self._progress, bar_h), self.fill)
        p.end()
