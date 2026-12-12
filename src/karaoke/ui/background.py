"""Sfondo della console: colore del tema, immagine scelta dall'utente (con trasparenza) o sfondo «vetro» del tema Liquid Glass."""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from karaoke.ui.theme import Theme, get


class BackgroundRoot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get("Notte")
        self._pix: QPixmap | None = None
        self._opacity = 0.7
        self._scaled: QPixmap | None = None

    def set_theme(self, t: Theme) -> None:
        self.theme = t
        self.update()

    def set_image(self, path: str, opacity_pct: int) -> bool:
        """Ritorna False se il file non si legge (si resta senza immagine)."""
        self._opacity = min(max(opacity_pct, 0), 100) / 100.0
        self._scaled = None
        pix = QPixmap(path) if path else QPixmap()
        self._pix = pix if not pix.isNull() else None
        self.update()
        return self._pix is not None or not path

    @property
    def has_image(self) -> bool:
        return self._pix is not None

    def set_opacity(self, pct: int) -> None:
        self._opacity = min(max(pct, 0), 100) / 100.0
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        t, w, h = self.theme, self.width(), self.height()
        p.fillRect(self.rect(), QColor(t.bg))
        if t.glass and self._pix is None:
            self._glass_backdrop(p, w, h)
        if self._pix is not None:
            if self._scaled is None or self._scaled.size() != self.size():
                self._scaled = self._pix.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.setOpacity(self._opacity)
            s = self._scaled
            p.drawPixmap((w - s.width()) // 2, (h - s.height()) // 2, s)
        p.end()

    @staticmethod
    def _glass_backdrop(p: QPainter, w: int, h: int) -> None:
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor("#1b2a6b"))
        g.setColorAt(0.5, QColor("#5b2f9e"))
        g.setColorAt(1, QColor("#0f6f9c"))
        p.fillRect(0, 0, w, h, g)
        for cx, cy, r, col in ((0.15, 0.2, 0.45, "#4da3ff"), (0.85, 0.3, 0.4, "#ff6bd6"), (0.55, 0.95, 0.5, "#38e0c0")):
            rg = QRadialGradient(QPointF(w * cx, h * cy), max(w, h) * r)
            c = QColor(col)
            c.setAlpha(120)
            rg.setColorAt(0, c)
            c.setAlpha(0)
            rg.setColorAt(1, c)
            p.fillRect(0, 0, w, h, rg)
