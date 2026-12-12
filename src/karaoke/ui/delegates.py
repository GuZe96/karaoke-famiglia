"""Righe disegnate a mano per libreria e coda (stile dei karaoke commerciali: titolo grande, artista sotto, badge)."""
from __future__ import annotations

import os

import re

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from karaoke.ui.icons import draw_star
from karaoke.ui.theme import Theme, get

_SONG = re.compile(r"^(★ )?(.*?)\s+\[([^\]]*)\]$")
_QUEUE = re.compile(r"^(\d+)\. (.*?): (.*?)\s+\(tonalità ([+-]?\d+)\)$")


def _font(px: float, bold=False) -> QFont:
    f = QFont("Segoe UI", 10, QFont.DemiBold if bold else QFont.Normal)
    f.setPixelSize(int(px))
    return f


class _Base(QStyledItemDelegate):
    H = 60

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get("Notte")

    def sizeHint(self, option, index) -> QSize:
        return QSize(100, self.H)

    def _frame(self, p: QPainter, opt, index) -> tuple[QRectF, QColor, QColor]:
        t = self.theme
        r = QRectF(opt.rect).adjusted(2, 2, -2, -2)
        sel = bool(opt.state & QStyle.State_Selected)
        hover = bool(opt.state & QStyle.State_MouseOver)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if sel:
            p.setBrush(QColor(t.accent))
            p.drawRoundedRect(r, 10, 10)
        elif hover:
            p.setBrush(QColor(255, 255, 255, 36) if t.glass else QColor(t.panel2))
            p.drawRoundedRect(r, 10, 10)
        fg = QColor(t.accent_text if sel else t.text)
        sub = QColor(t.accent_text if sel else t.muted)
        if sel:
            sub.setAlpha(190)
        return r, fg, sub

    def _pill(self, p, text, right: float, cy: float, fg: QColor, bg: QColor) -> float:
        p.setFont(_font(11, True))
        w = p.fontMetrics().horizontalAdvance(text) + 16
        rect = QRectF(right - w, cy - 11, w, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, 11, 11)
        p.setPen(fg)
        p.drawText(rect, Qt.AlignCenter, text)
        return rect.left()


class SongDelegate(_Base):
    def paint(self, p: QPainter, opt, index) -> None:
        p.save()
        r, fg, sub = self._frame(p, opt, index)
        text = index.data(Qt.DisplayRole) or ""
        m = _SONG.match(text)
        fav, label, kind = (bool(m.group(1)), m.group(2), m.group(3)) if m else (False, text, "")
        artist, _, title = label.partition(" - ")
        if not title:
            artist, title = "", label
        sel = bool(opt.state & QStyle.State_Selected)
        left = r.left() + 16
        right = r.right() - 14
        if kind:
            bg = QColor(fg)
            bg.setAlpha(38)
            right = self._pill(p, kind, right, r.center().y(), fg, bg) - 10
        if fav:
            draw_star(p, right - 12, r.center().y(), 9, fg if sel else QColor(self.theme.accent))
            right -= 30
        p.setFont(_font(15, True))
        p.setPen(fg)
        fm = p.fontMetrics()
        ty = r.center().y() - (6 if artist else -5)
        p.drawText(QRectF(left, ty - 14, right - left, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(title, Qt.ElideRight, int(right - left)))
        if artist:
            p.setFont(_font(12.5))
            p.setPen(sub)
            p.drawText(QRectF(left, ty + 8, right - left, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(artist, Qt.ElideRight, int(right - left)))
        p.restore()


class QueueDelegate(_Base):
    H = 64

    def paint(self, p: QPainter, opt, index) -> None:
        p.save()
        r, fg, sub = self._frame(p, opt, index)
        text = index.data(Qt.DisplayRole) or ""
        m = _QUEUE.match(text)
        n, who, label, tone = (m.group(1), m.group(2), m.group(3), int(m.group(4))) if m else ("", "", text, 0)
        t = self.theme
        sel = bool(opt.state & QStyle.State_Selected)
        # numero in un cerchio: il primo (prossimo a cantare) col colore del tema
        c = QRectF(r.left() + 12, r.center().y() - 15, 30, 30)
        first = n == "1"
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.accent) if first and not sel else QColor(fg.red(), fg.green(), fg.blue(), 40))
        p.drawEllipse(c)
        p.setPen(QColor(t.accent_text) if first and not sel else fg)
        p.setFont(_font(13, True))
        p.drawText(c, Qt.AlignCenter, n)
        left = c.right() + 14
        right = r.right() - 12
        if tone:
            bg = QColor(fg)
            bg.setAlpha(38)
            right = self._pill(p, f"{tone:+d}", right, r.center().y(), fg, bg) - 8
        p.setFont(_font(15, True))
        p.setPen(fg)
        title = label.partition(" - ")[2] or label
        artist = label.partition(" - ")[0] if " - " in label else ""
        p.drawText(QRectF(left, r.top() + 9, right - left, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(title, Qt.ElideRight, int(right - left)))
        p.setFont(_font(12.5))
        p.setPen(sub)
        line = "  ·  ".join(x for x in (who if who != "—" else "", artist) if x)
        p.drawText(QRectF(left, r.top() + 33, right - left, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(line, Qt.ElideRight, int(right - left)))
        p.restore()


COVER_ROLE = Qt.UserRole + 1  # percorso di cover.jpg
_arts: dict[tuple[str, int], QPixmap] = {}


def _art(path: str | None) -> QPixmap | None:
    try:
        key = (path, os.stat(path).st_mtime_ns) if path else None
    except OSError:
        return None
    if key is None:
        return None
    if key not in _arts:
        _arts[key] = QPixmap(path)
    return None if _arts[key].isNull() else _arts[key]


class TileDelegate(_Base):
    """Libreria a «copertine» (come KaraFun/Singa): ogni brano è una tessera con un colore suo e l'iniziale grande."""
    W, H = 188, 238
    COVER = 166  # quadrata, come le copertine dei dischi

    def sizeHint(self, option, index) -> QSize:
        return QSize(self.W, self.H)

    @staticmethod
    def hues(text: str) -> tuple[int, int]:
        h = 0
        for ch in text:
            h = (h * 131 + ord(ch)) % 360
        return h, (h + 48) % 360

    def paint(self, p: QPainter, opt, index) -> None:
        from PySide6.QtGui import QLinearGradient, QPen
        p.save()
        t = self.theme
        text = index.data(Qt.DisplayRole) or ""
        m = _SONG.match(text)
        fav, label, kind = (bool(m.group(1)), m.group(2), m.group(3)) if m else (False, text, "")
        artist, _, title = label.partition(" - ")
        if not title:
            artist, title = "", label
        sel = bool(opt.state & QStyle.State_Selected)
        hover = bool(opt.state & QStyle.State_MouseOver)
        card = QRectF(opt.rect).adjusted(5, 5, -5, -5)
        p.setRenderHint(QPainter.Antialiasing)
        # fondo e bordo della tessera
        p.setPen(QPen(QColor(t.accent), 2.5) if sel else (QPen(QColor(t.muted), 1) if hover else Qt.NoPen))
        p.setBrush(QColor(255, 255, 255, 30) if t.glass else QColor(t.panel2 if hover or sel else t.panel))
        p.drawRoundedRect(card, 14, 14)
        # copertina con sfumatura
        cover = QRectF(card.left() + 6, card.top() + 6, card.width() - 12, self.COVER)
        h1, h2 = self.hues(label)
        g = QLinearGradient(cover.topLeft(), cover.bottomRight())
        g.setColorAt(0, QColor.fromHsl(h1, 170, 96 if t.name == "Chiaro" else 78))
        g.setColorAt(1, QColor.fromHsl(h2, 190, 120 if t.name == "Chiaro" else 62))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(cover, 10, 10)
        from PySide6.QtGui import QPainterPath
        clip = QPainterPath()
        clip.addRoundedRect(cover, 10, 10)
        p.setClipPath(clip)
        p.setBrush(QColor(255, 255, 255, 34))  # cerchi decorativi
        p.drawEllipse(QRectF(cover.right() - 56, cover.top() - 22, 90, 90))
        p.drawEllipse(QRectF(cover.left() - 18, cover.bottom() - 34, 64, 64))
        initial = next((c for c in title if c.isalnum()), "?").upper()
        p.setClipping(False)
        p.setPen(QColor(255, 255, 255, 235))
        p.setFont(_font(50, True))
        p.drawText(cover, Qt.AlignCenter, initial)
        art = _art(index.data(COVER_ROLE))
        if art is not None:  # sopra la tessera colorata, ritagliata al centro
            side = min(art.width(), art.height())
            p.setClipPath(clip)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(cover, art, QRectF((art.width() - side) / 2, (art.height() - side) / 2, side, side))
            p.setClipping(False)
        if kind:  # tipo (LRC/CDG/Video) in alto a destra
            p.setFont(_font(10.5, True))
            w = p.fontMetrics().horizontalAdvance(kind) + 12
            pill = QRectF(cover.right() - w - 6, cover.top() + 6, w, 19)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawRoundedRect(pill, 9.5, 9.5)
            p.setPen(QColor("white"))
            p.drawText(pill, Qt.AlignCenter, kind)
        if fav:
            draw_star(p, cover.left() + 17, cover.top() + 17, 9.5, QColor("#ffd23f"))
        tx = card.left() + 10
        tw = int(card.width() - 20)
        p.setFont(_font(14, True))
        p.setPen(QColor(t.text))
        p.drawText(QRectF(tx, cover.bottom() + 6, tw, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(title, Qt.ElideRight, tw))
        if artist:
            p.setFont(_font(12))
            p.setPen(QColor(t.muted))
            p.drawText(QRectF(tx, cover.bottom() + 27, tw, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(artist, Qt.ElideRight, tw))
        p.restore()
