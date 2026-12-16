"""Marchio di Soprano, disegnato in codice: una S fatta con il filo di un microfono; il microfono è all'estremità in basso
e punta verso l'interno della lettera. Su fondo rosso è l'icona del programma, nel logo è l'iniziale del nome."""
from __future__ import annotations

import math
import struct

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QStyle, QWidget

from karaoke.ui.theme import DEFAULT, Theme, get, title_font

NAME = "Soprano"
RED, BLUE, WHITE = "#a9161c", "#8fd8ea", "#ffffff"


def draw_s(p: QPainter, ink: str, head: str, grow: float = 0.0) -> None:
    """La S in un quadrato 100x100. ink: filo e impugnatura; head: testa del microfono; grow: 0-1, la testa che pulsa."""
    cable = QPainterPath(QPointF(82, 25))
    cable.cubicTo(77, 11, 65, 7, 51, 7)
    cable.cubicTo(32, 7, 19, 14, 19, 26)
    cable.cubicTo(19, 38, 33, 41, 50, 43)
    cable.cubicTo(72, 45.5, 88, 51, 88, 69)
    cable.cubicTo(88, 86, 72, 93, 50, 93)
    cable.lineTo(24, 93)
    cable.cubicTo(3, 93, 1, 73, 18, 71)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(ink), 12.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(cable)
    p.save()  # microfono: dall'estremità del filo verso il centro della curva
    p.translate(18, 71)
    p.rotate(-5)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(ink))
    p.drawPolygon([QPointF(0, -6.2), QPointF(27, -8.5), QPointF(27, 8.5), QPointF(0, 6.2)])
    p.setBrush(QColor(head))
    r = 11.5 + 1.2 * grow
    p.drawRect(QRectF(29.5, -9.5, 4, 19))  # ghiera
    p.drawEllipse(QPointF(42, 0), r, r)
    p.restore()


def draw_mark(p: QPainter, rect: QRectF) -> None:
    """Icona: la S bianca su fondo rosso."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.topLeft())
    p.scale(rect.width() / 100, rect.height() / 100)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(RED))
    p.drawRoundedRect(QRectF(0, 0, 100, 100), 16, 16)
    p.translate(8, 7)
    p.scale(0.86, 0.86)
    draw_s(p, WHITE, BLUE)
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


def draw_logo(p: QPainter, x: float, baseline: float, px: float, ink: str, head: str, grow: float = 0.0) -> float:
    """La S del marchio seguita da «oprano». Ritorna la larghezza."""
    f = title_font(px)
    size = px * 1.12  # la S è un po' più alta delle maiuscole, come un capolettera
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setFont(f)
    p.setPen(QColor(ink))
    p.drawText(QPointF(x + size * 0.98, baseline), NAME[1:])
    p.translate(x, baseline - size * 0.99)
    p.scale(size / 100, size / 100)
    draw_s(p, ink, head, grow)
    p.restore()
    return size * 0.98 + QFontMetricsF(f).horizontalAdvance(NAME[1:])


class LogoWidget(QWidget):
    """Logo in alto a sinistra: il nome, con la testa del microfono che pulsa mentre suona la musica."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get(DEFAULT)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(184, 50)
        self.setAccessibleName(NAME)

    def set_theme(self, t: Theme) -> None:
        self.theme = t
        self.update()

    def set_active(self, on: bool) -> None:
        on = on and self.style().styleHint(QStyle.SH_Widget_Animation_Duration, None, self) > 0
        if on != self._timer.isActive():
            self._timer.start() if on else self._timer.stop()
            self._phase = 0.0
            self.update()

    def _tick(self) -> None:
        self._phase += 0.2
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        draw_logo(p, 4, 39, 33, self.theme.on_cab, self.theme.on_cab_mark, (1 - math.cos(self._phase)) / 2)
