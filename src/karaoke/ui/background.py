"""Sfondo della console: colore del mobile o un'immagine scelta dall'utente (con trasparenza)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from karaoke.ui.theme import DEFAULT, Theme, get


class BackgroundRoot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get(DEFAULT)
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

    def base_brush(self) -> QBrush:
        return QBrush(QColor(self.theme.cab))

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), self.base_brush())
        if self._pix is not None:
            if self._scaled is None or self._scaled.size() != self.size():
                self._scaled = self._pix.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.setOpacity(self._opacity)
            s = self._scaled
            p.drawPixmap((w - s.width()) // 2, (h - s.height()) // 2, s)
        p.end()
