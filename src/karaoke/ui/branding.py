"""Marchio e logo di «Karaoke in famiglia», disegnati in codice (nessuna immagine): microfono con onde sonore su un
badge sfumato. Lo stesso disegno fa il logo in alto a sinistra, l'icona della finestra e l'icona dell'exe."""
from __future__ import annotations

import math
import struct

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QIcon, QLinearGradient, QPainter, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

from karaoke.ui.theme import Theme, get

BRAND_A, BRAND_B, BRAND_C = "#5b3df5", "#c13bf0", "#ff4f8b"  # viola -> magenta -> rosa
SPARK = "#ffd23f"


def draw_mark(p: QPainter, rect: QRectF, phase: float | None = None) -> None:
    """Disegna il marchio dentro `rect` (quadrato). phase: None = onde ferme, altrimenti numero che avanza (animazione)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.topLeft())
    k = rect.width() / 100.0
    p.scale(k, k)
    # badge
    g = QLinearGradient(0, 0, 100, 100)
    g.setColorAt(0, QColor(BRAND_A))
    g.setColorAt(0.55, QColor(BRAND_B))
    g.setColorAt(1, QColor(BRAND_C))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(QRectF(0, 0, 100, 100), 24, 24)
    # riflesso morbido in alto
    shine = QRadialGradient(QPointF(30, 12), 70)
    shine.setColorAt(0, QColor(255, 255, 255, 70))
    shine.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(shine)
    p.drawRoundedRect(QRectF(0, 0, 100, 100), 24, 24)
    # onde sonore (due archi per lato)
    for i, (radius, base) in enumerate(((27, 235), (37, 150))):
        a = base if phase is None else int(70 + 185 * (0.5 + 0.5 * math.sin(phase - i * 1.2)))
        c = QColor(SPARK)
        c.setAlpha(min(255, a))
        p.setPen(QPen(c, 4.4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        box = QRectF(50 - radius, 38 - radius, 2 * radius, 2 * radius)
        p.drawArc(box, -42 * 16, 84 * 16)
        p.drawArc(box, 138 * 16, 84 * 16)
    # microfono: testa, griglia, staffa, asta e base
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    p.drawRoundedRect(QRectF(38, 18, 24, 40), 12, 12)
    p.setPen(QPen(QColor(BRAND_B), 2.2, Qt.SolidLine, Qt.RoundCap))
    for y in (30, 37, 44):
        p.drawLine(QPointF(41.5, y), QPointF(58.5, y))
    p.setPen(QPen(QColor("white"), 4.6, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(30, 36, 40, 34), 180 * 16, 180 * 16)
    p.drawLine(QPointF(50, 70), QPointF(50, 80))
    p.drawLine(QPointF(39, 80), QPointF(61, 80))
    p.restore()


def make_pixmap(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw_mark(p, QRectF(0, 0, size, size))
    p.end()
    return pm


def make_icon() -> QIcon:
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(make_pixmap(s))
    return ic


def write_ico(path: str, sizes=(16, 24, 32, 48, 64, 128, 256)) -> None:
    """File .ico con immagini PNG (per l'exe)."""
    pngs = []
    for s in sizes:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        make_pixmap(s).toImage().save(buf, "PNG")
        pngs.append((s, bytes(buf.data())))
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, blobs = b"", b""
    for s, data in pngs:
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    with open(path, "wb") as f:
        f.write(head + entries + blobs)


class LogoWidget(QWidget):
    """Logo in alto a sinistra: marchio + «Karaoke» + «IN FAMIGLIA». Le onde pulsano mentre suona la musica."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get("Notte")
        self._phase = 0.0
        self._active = False
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(236, 50)

    def set_theme(self, t: Theme) -> None:
        self.theme = t
        self.update()

    def set_active(self, on: bool) -> None:
        if on != self._active:
            self._active = on
            if on:
                self._timer.start()
            else:
                self._timer.stop()
                self.update()

    def _tick(self) -> None:
        self._phase += 0.35
        self.update(0, 0, 50, 50)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_mark(p, QRectF(2, 3, 44, 44), self._phase if self._active else None)
        t = self.theme
        f = QFont("Segoe UI", 10, QFont.Black)
        f.setPixelSize(25)
        p.setFont(f)
        p.setPen(QColor(t.text))
        p.drawText(QRectF(56, 1, 180, 30), Qt.AlignLeft | Qt.AlignVCenter, "Karaoke")
        f2 = QFont("Segoe UI", 10, QFont.DemiBold)
        f2.setPixelSize(10)
        f2.setLetterSpacing(QFont.AbsoluteSpacing, 3.2)
        p.setFont(f2)
        p.setPen(QColor(t.accent if not t.glass else t.text))
        p.drawText(QRectF(57, 30, 180, 14), Qt.AlignLeft | Qt.AlignVCenter, "IN FAMIGLIA")
