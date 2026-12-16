"""Volumi e muto a portata di mano (barra in basso e modo serata): stessi valori di Impostazioni > Audio."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QGridLayout, QLabel, QPushButton, QSizePolicy, QSlider, QWidget

from karaoke.i18n import tr
from karaoke.ui.icons import icon

MUTED_RED, MUTED_RED_DARK = "#b3121a", "#ff7a70"  # il secondo sui fondi scuri


class VolumeControls(QWidget):
    def __init__(self, base: QSlider, mic: QSlider, mute: QCheckBox, parent=None):
        """base, mic, mute: i comandi delle Impostazioni, da tenere allineati in entrambi i sensi."""
        super().__init__(parent)
        self.setObjectName("plain")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)  # mai schiacciato: muto e cursori si sovrappongono
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(2)
        self.base, self.mic = QSlider(Qt.Horizontal), QSlider(Qt.Horizontal)
        for row, (text, name, mine, main) in enumerate(((tr("Musica"), tr("Volume musica"), self.base, base),
                                                        (tr("Microfono"), tr("Volume microfono"), self.mic, mic))):
            label = QLabel(text)
            label.setObjectName("muted")
            mine.setRange(main.minimum(), main.maximum())
            mine.setValue(main.value())
            mine.setFixedWidth(100)
            mine.setAccessibleName(name)
            mine.valueChanged.connect(main.setValue)
            main.valueChanged.connect(mine.setValue)
            grid.addWidget(label, row, 0)
            grid.addWidget(mine, row, 1)
        self.mute = QPushButton()  # solo l'icona: microfono; rosso e barrato = muto
        self.mute.setCheckable(True)
        self.mute.setToolTip(tr("Muto microfono"))
        self.mute.setAccessibleName(tr("Muto microfono"))
        self.mute.setIconSize(QSize(28, 28))
        self.mute.setStyleSheet("QPushButton, QPushButton:checked { border: none; background: transparent; padding: 4px; }"
                                "QPushButton:focus { background: rgba(127, 127, 127, 60); border-radius: 8px; }")
        self._color = "#141414"
        self.mute.toggled.connect(self._draw_mute)
        self.mute.setChecked(mute.isChecked())
        self.mute.toggled.connect(mute.setChecked)
        mute.toggled.connect(self.mute.setChecked)
        grid.addWidget(self.mute, 0, 2, 2, 1)
        self._draw_mute()

    def set_icon_color(self, color: str) -> None:
        self._color = color
        self._draw_mute()

    def _draw_mute(self, *_) -> None:
        off = self.mute.isChecked()
        red = MUTED_RED if QColor(self._color).lightness() < 128 else MUTED_RED_DARK
        self.mute.setIcon(icon("mic_off" if off else "mic", red if off else self._color))

    def set_mic_enabled(self, on: bool) -> None:
        self.mic.setEnabled(on)
        self.mute.setEnabled(on)
