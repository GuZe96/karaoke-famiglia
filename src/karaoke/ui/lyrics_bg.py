"""Sfondi della finestra karaoke dietro il testo: sfumato fisso, aurora, particelle, onde o un'immagine."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPixmap, QRadialGradient, qGray

MODES = {"classico": "Sfumato fisso", "aurora": "Aurora", "particelle": "Note che salgono",
         "onde": "Onde", "immagine": "Immagine"}
ANIMATED = {"aurora", "particelle", "onde"}

_rnd = random.Random(7)
_PARTS = [(_rnd.random(), _rnd.random(), 0.04 + _rnd.random() * 0.05, 10 + _rnd.random() * 18, _rnd.random() * 6.28,
           _rnd.random() < 0.4) for _ in range(34)]  # x, fase, velocità, dimensione, ondeggio, è una nota


def _alpha(c: QColor, a: int) -> QColor:
    c = QColor(c)
    c.setAlpha(a)
    return c


def paint_background(p: QPainter, w: int, h: int, mode: str, t: float, base: QBrush, glow: QColor, accent: QColor,
                     image: QPixmap | None = None) -> None:
    """base: fondo della grafica; glow: colore da cui nascono gli aloni dell'aurora."""
    p.fillRect(0, 0, w, h, base)
    if mode == "immagine" and image is not None and not image.isNull():
        s = image.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap((w - s.width()) // 2, (h - s.height()) // 2, s)
        p.fillRect(0, 0, w, h, QColor(0, 0, 0, 120))  # scurisce: il testo deve restare leggibile
    elif mode == "aurora":
        r = max(w, h) * 0.6
        light = qGray(glow.rgb()) > 128  # sui fondi scuri mai aloni chiari (sopra c'è testo bianco), sui chiari mai scuri
        for i, col in enumerate((glow.lighter(135), glow.darker(125 if light else 230), glow.darker(112 if light else 160))):
            ph = t * (0.18 + 0.07 * i) + i * 2.1
            c = QPointF(w * (0.5 + 0.38 * math.sin(ph)), h * (0.5 + 0.35 * math.cos(ph * 1.3 + i)))
            rg = QRadialGradient(c, r)
            rg.setColorAt(0, _alpha(col, 95))
            rg.setColorAt(1, _alpha(col, 0))
            p.fillRect(0, 0, w, h, rg)
    elif mode == "particelle":
        p.setPen(Qt.NoPen)
        for x0, ph, speed, size, wob, note in _PARTS:
            y = h * (1.0 - (t * speed + ph) % 1.0)
            x = w * x0 + math.sin(t * 0.8 + wob) * size * 1.5
            col = _alpha(accent, int(40 + 70 * (size - 10) / 28))
            if note:
                f = QFont("Segoe UI Symbol", 10)
                f.setPixelSize(int(size * 1.8))
                p.setFont(f)
                p.setPen(col)
                p.drawText(QPointF(x, y), "♪")
                p.setPen(Qt.NoPen)
            else:
                p.setBrush(col)
                p.drawEllipse(QPointF(x, y), size * 0.35, size * 0.35)
    elif mode == "onde":
        for i in range(3):
            path = QPainterPath()
            base = h * (0.72 + 0.08 * i)
            amp = h * (0.035 - 0.007 * i)
            path.moveTo(0, h)
            for x in range(0, w + 8, 8):
                path.lineTo(x, base + amp * math.sin(x / (w * 0.11) + t * (0.7 + 0.3 * i) + i * 1.7))
            path.lineTo(w, h)
            path.closeSubpath()
            p.fillPath(path, _alpha(accent, 38 - 8 * i))
