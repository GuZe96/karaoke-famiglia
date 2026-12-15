"""Primo avvio: scarica i programmi che servono a Soprano, una volta sola."""
from __future__ import annotations

import threading

from PySide6.QtCore import Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from karaoke import deps
from karaoke.i18n import tr
from karaoke.ui import theme
from karaoke.ui.branding import NAME, WHITE, draw_logo


class _Banner(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(96)

    def paintEvent(self, _ev) -> None:
        t = theme.get(theme.DEFAULT)
        p = QPainter(self)
        p.fillRect(self.rect(), t.cab)
        draw_logo(p, 24, 68, 52, WHITE, t.side)


class SetupDialog(QDialog):
    _progress = Signal(int)
    _done = Signal(str)  # errore, vuoto = tutto pronto

    def __init__(self, items: list[dict], parent=None):
        super().__init__(parent)
        self.items = items
        self.total = sum(i["size"] for i in items)
        self._stop = False
        self.setWindowTitle(NAME)
        self.setStyleSheet(theme.stylesheet(theme.get(theme.DEFAULT)))
        self.setFixedWidth(520)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 20)
        v.addWidget(_Banner())
        body = QVBoxLayout()
        body.setContentsMargins(24, 12, 24, 0)
        body.setSpacing(12)
        v.addLayout(body)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        body.addWidget(self.text)
        body.addWidget(self.bar)
        row = QHBoxLayout()
        row.addStretch(1)
        self.retry = QPushButton(tr("Riprova"))
        self.retry.setObjectName("primary")
        self.quit = QPushButton(tr("Esci"))
        row.addWidget(self.retry)
        row.addWidget(self.quit)
        body.addLayout(row)
        self.retry.clicked.connect(self.begin)
        self.quit.clicked.connect(self.reject)
        self._progress.connect(lambda n: self.bar.setValue(int(100 * n / max(self.total, 1))))
        self._done.connect(self._finished)
        self.begin()

    def begin(self) -> None:
        self.retry.hide()
        self.text.setText(tr("Preparo Soprano: scarico i programmi per video e musica ({} MB). Succede solo la prima volta.",
                             round(self.total / 1e6)))
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    def _work(self) -> None:
        before = 0
        try:
            for item in self.items:
                deps.install(item, lambda n, b=before: self._progress.emit(b + n), lambda: self._stop)
                before += item["size"]
            err = ""
        except deps.Stopped:
            return
        except Exception as e:
            err = str(e) or e.__class__.__name__
        self._done.emit(err)

    def _finished(self, err: str) -> None:
        if err:
            self.text.setText(err)
            self.retry.show()
            self.items = deps.missing()  # quelli già scaricati non si rifanno
            self.total = sum(i["size"] for i in self.items)
            self.bar.setValue(0)
        else:
            self.accept()

    def reject(self) -> None:
        self._stop = True
        super().reject()
