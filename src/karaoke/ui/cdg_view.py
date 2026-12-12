"""Mostra il quadro CD+G ingrandito, con le proporzioni giuste, su fondo nero."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from karaoke.player.cdg import HEIGHT, WIDTH


class CdgView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._image: QImage | None = None
        self._buf: np.ndarray | None = None

    def set_frame(self, rgb: np.ndarray) -> None:
        self._buf = np.ascontiguousarray(rgb, dtype=np.uint8)
        self._image = QImage(self._buf.data, WIDTH, HEIGHT, 3 * WIDTH, QImage.Format_RGB888).copy()
        self.update()

    def clear(self) -> None:
        self._image = None
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("black"))
        if self._image is not None:
            scale = min(self.width() / WIDTH, self.height() / HEIGHT)
            w, h = int(WIDTH * scale), int(HEIGHT * scale)
            target = QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            p.drawImage(target, self._image)
        p.end()
