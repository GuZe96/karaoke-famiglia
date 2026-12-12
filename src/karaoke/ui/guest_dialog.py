"""Finestra «Coda da cellulare»: accende/spegne il server e mostra il QR da inquadrare."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from karaoke.ui.qr_widget import QrWidget
from karaoke.web.guest_server import GuestServer


class GuestDialog(QDialog):
    def __init__(self, server: GuestServer, parent=None):
        super().__init__(parent)
        self.server = server
        self.setWindowTitle("Coda da cellulare")
        self.resize(420, 560)
        v = QVBoxLayout(self)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.qr = QrWidget("")
        self.url = QLabel("")
        self.url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.url.setWordWrap(True)
        self.url.setObjectName("muted")
        self.toggle = QPushButton("")
        self.toggle.setObjectName("primary")
        close = QPushButton("Chiudi")
        row = QHBoxLayout()
        row.addWidget(self.toggle)
        row.addWidget(close)
        v.addWidget(self.info)
        v.addWidget(self.qr, 1)
        v.addWidget(self.url)
        v.addLayout(row)
        self.toggle.clicked.connect(self.flip)
        close.clicked.connect(self.accept)
        self.refresh()

    def flip(self) -> None:
        if self.server.running:
            self.server.stop()
        else:
            try:
                self.server.start()
            except OSError as e:
                self.info.setText(f"Non riesco ad accendere il servizio: {e}")
                return
        self.refresh()

    def refresh(self) -> None:
        if self.server.running:
            u = self.server.url()
            self.info.setText("Gli ospiti inquadrano il QR (stesso Wi-Fi di questo PC), scrivono il nome e scelgono "
                              "il brano. Possono solo cercare e mettere in coda.")
            self.qr.set_text(u)
            self.url.setText(u)
            self.toggle.setText("Spegni")
        else:
            self.info.setText("Spento. Quando lo accendi, gli ospiti sul tuo Wi-Fi potranno mettere brani in coda "
                              "dal telefono. Windows può chiedere di consentire la rete: scegli «reti private».")
            self.qr.set_text("")
            self.url.setText("")
            self.toggle.setText("Accendi")
