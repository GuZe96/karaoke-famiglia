"""Chi canta (o il prossimo) e il brano: qui il disco del juke-box, le altre grafiche in looks.py."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QStyle, QWidget

from karaoke.i18n import tr
from karaoke.ui.delegates import draw_art, load_art
from karaoke.ui.looks import paint_now
from karaoke.ui.theme import DEFAULT, INK, Theme, get, text_font, title_font

LABEL = "#f6c21c"  # etichetta al centro del disco, se il brano non ha copertina


class NowCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get(DEFAULT)
        self.caption, self.singer, self.title, self.cover = tr("In attesa"), tr("Nessun brano"), "", ""
        self._angle = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._turn)
        self.setFixedHeight(318)

    def set_theme(self, t: Theme) -> None:
        self.theme = t
        self.update()

    def set_content(self, caption: str, singer: str, title: str, cover: str = "") -> None:
        if (caption, singer, title, cover) != (self.caption, self.singer, self.title, self.cover):
            self.caption, self.singer, self.title, self.cover = caption, singer, title, cover
            self.setAccessibleName(f"{caption}: {singer} {title}")
            self.update()

    def set_active(self, on: bool) -> None:
        # con le animazioni spente in Windows il disco resta fermo
        on = on and self.style().styleHint(QStyle.SH_Widget_Animation_Duration, None, self) > 0
        if on != self._timer.isActive():
            self._timer.start() if on else self._timer.stop()

    def _turn(self) -> None:
        self._angle += 4
        if self.theme.look in ("juke", "tape"):  # disco e bobine: le altre non hanno parti che girano
            self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        if self.theme.look != "juke":
            paint_now(p, w, self.height(), self.theme, self.caption, self.singer, self.title, self._angle)
            return
        c, rad, lab = QPointF(w - 128, 62), 152.0, 66.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.theme.side).darker(128))
        p.drawEllipse(c + QPointF(0, 8), rad, rad)
        p.setBrush(QColor("#161616"))
        p.drawEllipse(c, rad, rad)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#343434"), 1.5))
        for k in (0.94, 0.87, 0.8, 0.73, 0.66, 0.59, 0.52):
            p.drawEllipse(c, rad * k, rad * k)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))  # riflesso: la luce sta ferma, gira solo l'etichetta
        p.drawPie(QRectF(c.x() - rad, c.y() - rad, 2 * rad, 2 * rad), 212 * 16, 20 * 16)
        p.save()
        p.translate(c)
        p.rotate(self._angle)
        disc = QPainterPath()
        disc.addEllipse(QPointF(0, 0), lab, lab)
        art = load_art(self.cover)
        if art:
            p.setClipPath(disc)
            draw_art(p, art, QRectF(-lab, -lab, 2 * lab, 2 * lab))
            p.setClipping(False)
        else:
            p.setBrush(QColor(LABEL))
            p.drawPath(disc)
            p.setBrush(QColor(self.theme.accent))
            p.drawRect(QRectF(-34, 26, 68, 5))
            p.drawRect(QRectF(-24, 36, 48, 5))
        p.restore()
        p.setBrush(QColor(self.theme.side))
        p.drawEllipse(c, 9, 9)

        x, tw = 22, w - 44
        p.setPen(QColor(INK))
        p.setFont(text_font(15, True))
        p.drawText(QRectF(x, 224, tw, 20), Qt.AlignLeft | Qt.AlignVCenter, self.caption)
        for px in (34, 30, 26, 22):  # un nome lungo si rimpicciolisce prima di essere tagliato
            p.setFont(title_font(px))
            if p.fontMetrics().horizontalAdvance(self.singer) <= tw:
                break
        p.drawText(QRectF(x, 242, tw, 46), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.singer, Qt.ElideRight, int(tw)))
        p.setFont(text_font(15))
        p.drawText(QRectF(x, 288, tw, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.title, Qt.ElideRight, int(tw)))
