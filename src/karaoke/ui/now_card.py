"""Scheda «In scena»: grande, colorata, con chi canta e il prossimo (come lo schermo dei karaoke commerciali)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from karaoke.ui.theme import Theme, get


def _f(px: int, bold: bool = False) -> QFont:
    f = QFont("Segoe UI", 10, QFont.Bold if bold else QFont.Normal)
    f.setPixelSize(px)
    return f


class NowCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get("Notte")
        self.caption, self.singer, self.title = "IN ATTESA", "Nessun brano", ""
        self.next_text = ""
        self.setMinimumHeight(120)
        self.setMaximumHeight(200)

    def set_theme(self, t: Theme) -> None:
        self.theme = t
        self.update()

    def set_content(self, caption: str, singer: str, title: str, next_text: str) -> None:
        if (caption, singer, title, next_text) != (self.caption, self.singer, self.title, self.next_text):
            self.caption, self.singer, self.title, self.next_text = caption, singer, title, next_text
            self.update()

    def paintEvent(self, _ev) -> None:
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(t.lyric_bg1))
        g.setColorAt(1, QColor(t.lyric_bg2))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 20, 20)
        clip = QPainterPath()
        clip.addRoundedRect(r, 20, 20)
        p.setClipPath(clip)
        fill = QColor(t.lyric_fill)
        for i, (dx, dy, d, a) in enumerate(((0.80, -0.25, 230, 38), (0.95, 0.75, 150, 30), (0.62, 0.95, 90, 26))):
            c = QColor(fill)
            c.setAlpha(a)
            p.setBrush(c)
            p.drawEllipse(QRectF(r.left() + r.width() * dx - d / 2, r.top() + r.height() * dy - d / 2, d, d))
        p.setClipping(False)
        base = QColor(t.lyric_base)
        x, w = r.left() + 24, r.width() - 48
        p.setFont(_f(12, True))
        p.setPen(fill)
        p.setBrush(fill)
        p.drawEllipse(QRectF(x, r.top() + 21, 8, 8))
        p.drawText(QRectF(x + 16, r.top() + 16, w - 16, 18), Qt.AlignLeft | Qt.AlignVCenter, self.caption)
        p.setFont(_f(38, True))
        p.setPen(base)
        fm = p.fontMetrics()
        p.drawText(QRectF(x, r.top() + 38, w, 54), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(self.singer, Qt.ElideRight, int(w)))
        p.setFont(_f(17))
        p.setPen(base)
        p.drawText(QRectF(x, r.top() + 94, w, 26), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.title, Qt.ElideRight, int(w)))
        if self.next_text:
            p.setFont(_f(13))
            c = QColor(t.lyric_dim if t.name != "Liquid Glass" else t.lyric_base)
            p.setPen(c)
            p.drawText(QRectF(x, r.bottom() - 34, w, 22), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText("Poi: " + self.next_text, Qt.ElideRight, int(w)))
