"""Codice QR disegnato con QPainter (la matrice viene dalla libreria qrcode)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


def qr_matrix(text: str) -> list[list[bool]]:
    import qrcode
    q = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(text)
    q.make(fit=True)
    return q.get_matrix()


class QrWidget(QWidget):
    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._m: list[list[bool]] = []
        self.setMinimumSize(160, 160)
        self.set_text(text)

    def set_text(self, text: str) -> None:
        self.text = text
        self._m = qr_matrix(text) if text else []
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        side = min(self.width(), self.height())
        x0, y0 = (self.width() - side) / 2, (self.height() - side) / 2
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))  # fondo bianco e margine: i lettori QR lo vogliono
        p.drawRoundedRect(QRectF(x0, y0, side, side), 10, 10)
        if not self._m:
            return
        n = len(self._m)
        pad = side * 0.07
        cell = (side - 2 * pad) / n
        p.setBrush(QColor("#111111"))
        for r, row in enumerate(self._m):
            for c, on in enumerate(row):
                if on:
                    p.drawRect(QRectF(x0 + pad + c * cell, y0 + pad + r * cell, cell + 0.6, cell + 0.6))
