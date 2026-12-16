"""Modo serata: schermo intero con chi canta, il prossimo, la coda in grande e il QR per aggiungere brani dal cellulare."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from karaoke.i18n import tr
from karaoke.ui.background import BackgroundRoot
from karaoke.ui.looks import stage_brush
from karaoke.ui.qr_widget import QrWidget


class PartyWindow(BackgroundRoot):
    play_clicked = Signal()
    skip_clicked = Signal()
    pause_toggled = Signal(bool)
    karaoke_clicked = Signal()  # apre/chiude la finestra karaoke (testi)
    phone_clicked = Signal()  # «Attiva coda da cellulare»

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Serata"))
        root = QVBoxLayout(self)
        root.setContentsMargins(48, 36, 48, 28)
        root.setSpacing(18)
        body = QHBoxLayout()
        body.setSpacing(48)

        left = QVBoxLayout()
        left.setSpacing(6)
        self.now_cap = self._label(tr("Sta cantando"), "partyCaption")
        self.now_singer = self._label("—", "partyBig")
        self.now_title = self._label("", "partyTitle")
        self.next_cap = self._label(tr("Il prossimo"), "partyCaption")
        self.next_singer = self._label("—", "partyNext")
        self.next_title = self._label("", "partyTitle")
        self.later_cap = self._label(tr("Poi"), "partyCaption")
        self.later = self._label("", "partyLater")
        for w in (self.now_cap, self.now_singer, self.now_title):
            left.addWidget(w)
        left.addSpacing(22)
        for w in (self.next_cap, self.next_singer, self.next_title):
            left.addWidget(w)
        left.addSpacing(22)
        left.addWidget(self.later_cap)
        left.addWidget(self.later)
        left.addStretch(1)
        body.addLayout(left, 3)

        right = QVBoxLayout()
        right.addStretch(1)
        self.qr = QrWidget("")
        self.qr.setMinimumSize(260, 260)
        self.qr_cap = self._label(tr("Scansiona e scegli la tua canzone dal telefono"), "partyCaption")
        self.qr_cap.setAlignment(Qt.AlignCenter)
        self.qr_cap.setWordWrap(True)
        self.phone_btn = QPushButton(tr("Attiva la coda da cellulare"))
        self.phone_btn.clicked.connect(self.phone_clicked)
        right.addWidget(self.qr, 3)
        right.addWidget(self.qr_cap)
        right.addWidget(self.phone_btn)
        right.addStretch(1)
        body.addLayout(right, 2)
        root.addLayout(body, 1)

        row = QHBoxLayout()
        self.play_btn = QPushButton(tr("Play / Pausa"))
        self.skip_btn = QPushButton(tr("Avanti"))
        self.karaoke_btn = QPushButton(tr("Finestra karaoke"))
        self.karaoke_btn.setCheckable(True)
        self.pause_btn = QPushButton(tr("Pausa serata"))
        self.pause_btn.setCheckable(True)
        self.exit_btn = QPushButton(tr("Esci dal modo serata"))
        for b in (self.play_btn, self.skip_btn, self.karaoke_btn, self.pause_btn):
            b.setMinimumHeight(48)
            row.addWidget(b)
        row.addStretch(1)
        self._row = row
        self.volumes = None
        self.exit_btn.setMinimumHeight(48)
        row.addWidget(self.exit_btn)
        root.addLayout(row)
        self.play_btn.clicked.connect(self.play_clicked)
        self.skip_btn.clicked.connect(self.skip_clicked)
        self.karaoke_btn.clicked.connect(self.karaoke_clicked)
        self.pause_btn.toggled.connect(self._pause_toggled)
        self.exit_btn.clicked.connect(self.close)
        self.set_phone_url("")

    def base_brush(self):
        return stage_brush(self.theme, self.width())

    def add_volume_controls(self, controls: QWidget) -> None:
        self.volumes = controls
        self._row.insertWidget(self._row.indexOf(self.exit_btn), controls)
        self._row.insertSpacing(self._row.indexOf(self.exit_btn), 24)

    @staticmethod
    def _label(text: str, name: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName(name)
        lb.setWordWrap(True)
        return lb

    def _pause_toggled(self, on: bool) -> None:
        self.pause_btn.setText(tr("Riprendi la serata") if on else tr("Pausa serata"))
        self.pause_toggled.emit(on)

    def set_phone_url(self, url: str) -> None:
        on = bool(url)
        self.qr.setVisible(on)
        self.qr_cap.setVisible(on)
        self.phone_btn.setVisible(not on)
        if on and url != self.qr.text:
            self.qr.set_text(url)

    def update_view(self, now: str, queue: list[tuple[str, str]]) -> None:
        """now: «Cantante: Brano» del brano in corso; queue: [(cantante, brano), ...]."""
        who, _, title = now.partition(": ")
        self.now_singer.setText(who if title else (now or tr("Nessun brano")))
        self.now_title.setText(title)
        if queue:
            singer, label = queue[0]
            self.next_singer.setText(singer or label)
            self.next_title.setText(label if singer else "")
        else:
            self.next_singer.setText(tr("Nessuno in coda"))
            self.next_title.setText(tr("Aggiungi un brano!"))
        later = queue[1:6]
        self.later.setText("\n".join(f"{i}. {s + ': ' if s else ''}{t}" for i, (s, t) in enumerate(later, 2)) or "—")

    def keyPressEvent(self, ev: QKeyEvent) -> None:
        if ev.key() == Qt.Key_Escape:
            self.close()
        elif ev.key() == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        else:
            super().keyPressEvent(ev)
