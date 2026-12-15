"""Editor dei tempi: ascolti il brano e correggi quando parte ogni riga del testo."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QDoubleSpinBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from karaoke.i18n import tr
from karaoke.lyrics.lrclib import WRITING
from karaoke.lyrics import editor_model as em
from karaoke.lyrics.media import read_text_guess


class TimingEditor(QDialog):
    """`player` è il lettore dell'app; `lrc_path` il file da correggere (se ne tiene una copia .lrc.bak)."""

    def __init__(self, player, media_path: Path, lrc_path: Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Editor dei tempi — {}", lrc_path.stem))
        self.resize(720, 560)
        self.player, self.media, self.lrc_path = player, media_path, lrc_path
        self.lines = em.load_lines(read_text_guess(lrc_path))
        self._loading = False
        self.dirty = False

        v = QVBoxLayout(self)
        v.addWidget(QLabel(tr("Riproduci, poi premi «Segna adesso» quando la riga selezionata inizia: passa alla successiva. Doppio clic sul testo per correggerlo.")))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([tr("Inizio (s)"), tr("Testo")])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        v.addWidget(self.table, 1)

        r1 = QHBoxLayout()
        self.play_btn, self.hear_btn = QPushButton(tr("Play / Pausa")), QPushButton(tr("Ascolta la riga"))
        self.mark_btn = QPushButton(tr("Segna adesso"))
        self.pos_label = QLabel("0.00")
        for x in (self.play_btn, self.hear_btn, self.mark_btn, self.pos_label):
            r1.addWidget(x)
        r1.addStretch(1)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        self.delta = QDoubleSpinBox()
        self.delta.setRange(-60.0, 60.0)
        self.delta.setSingleStep(0.1)
        self.delta.setSuffix(" s")
        self.shift_all_btn = QPushButton(tr("Sposta tutto"))
        self.shift_from_btn = QPushButton(tr("Sposta da questa riga in poi"))
        self.del_btn = QPushButton(tr("Elimina riga"))
        for x in (QLabel(tr("Sposta di")), self.delta, self.shift_all_btn, self.shift_from_btn, self.del_btn):
            r2.addWidget(x)
        r2.addStretch(1)
        v.addLayout(r2)

        r3 = QHBoxLayout()
        self.save_btn, self.close_btn = QPushButton(tr("Salva")), QPushButton(tr("Chiudi"))
        r3.addStretch(1)
        r3.addWidget(self.save_btn)
        r3.addWidget(self.close_btn)
        v.addLayout(r3)

        self.play_btn.clicked.connect(self.player.toggle)
        self.hear_btn.clicked.connect(self.hear)
        self.mark_btn.clicked.connect(self.mark_now)
        self.shift_all_btn.clicked.connect(lambda: self._apply(em.shift_all(self.lines, self.delta.value())))
        self.shift_from_btn.clicked.connect(self.shift_from_selected)
        self.del_btn.clicked.connect(self.delete_selected)
        self.save_btn.clicked.connect(self.save)
        self.close_btn.clicked.connect(self.close)
        self.table.itemChanged.connect(self._edited)
        self._fill()
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(lambda: self.pos_label.setText(f"{self.player.position():.2f}"))
        self._timer.start()

    # --- tabella ---
    def _fill(self, select: int = 0) -> None:
        self._loading = True
        self.table.setRowCount(len(self.lines))
        for i, ln in enumerate(self.lines):
            t = QTableWidgetItem(f"{ln.start:.2f}")
            t.setFlags(t.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 0, t)
            self.table.setItem(i, 1, QTableWidgetItem(ln.text))
        self._loading = False
        if self.lines:
            self.table.selectRow(min(max(select, 0), len(self.lines) - 1))

    def _row(self) -> int:
        r = self.table.currentRow()
        return r if 0 <= r < len(self.lines) else -1

    def _apply(self, lines, select: int | None = None) -> None:
        self.lines = lines
        self.dirty = True
        self._fill(self._row() if select is None else select)

    def _edited(self, item) -> None:
        if self._loading or item.column() != 1:
            return
        self.lines = em.set_text(self.lines, item.row(), item.text())
        self.dirty = True

    # --- azioni ---
    def hear(self) -> None:
        r = self._row()
        if r >= 0:
            self.player.seek(max(self.lines[r].start - 1.0, 0.0))
            self.player.play()

    def mark_now(self) -> None:
        r = self._row()
        if r < 0:
            return
        self._apply(em.set_start(self.lines, r, self.player.position()), select=min(r + 1, len(self.lines) - 1))

    def shift_from_selected(self) -> None:
        r = self._row()
        if r >= 0:
            self._apply(em.shift_from(self.lines, r, self.delta.value()), select=r)

    def delete_selected(self) -> None:
        r = self._row()
        if r >= 0:
            self._apply(em.delete_line(self.lines, r), select=r)

    def save(self) -> None:
        bak = self.lrc_path.with_suffix(".lrc.bak")
        if self.lrc_path.exists() and not bak.exists():
            shutil.copy2(self.lrc_path, bak)  # una sola copia: quella com'era prima di toccarla
        with WRITING:
            self.lrc_path.write_text(em.to_lrc(self.lines), encoding="utf-8")
        self.dirty = False
        self.setWindowTitle(tr("Editor dei tempi — {} (salvato)", self.lrc_path.stem))

    def reject(self) -> None:  # «Chiudi», Esc e la X passano di qui
        if self.dirty:
            answer = QMessageBox.question(self, tr("Editor dei tempi"), tr("Salvare le modifiche?"),
                                          QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
            if answer == QMessageBox.Cancel:
                return
            if answer == QMessageBox.Save:
                self.save()
        super().reject()

    def done(self, result: int) -> None:
        self._timer.stop()
        super().done(result)
