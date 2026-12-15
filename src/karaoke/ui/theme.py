"""Aspetto da juke-box: mobile colorato, etichette di carta, tasti cromati. Un tema = i colori del mobile."""
from __future__ import annotations

import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QFont

from karaoke.ui.icons import icon

PAPER, INK, MUTED = "#fbfaf3", "#141414", "#5c584c"  # etichette e testo
CHROME, CHROME_DARK = "#e6e9eb", "#7d878c"
TITLE_FONT, TEXT_FONT = "Arial Black", "Arial"  # ci sono già in Windows


@dataclass(frozen=True)
class Theme:
    name: str
    cab: str  # mobile (fondo)
    well: str  # vetrina dietro le etichette
    side: str  # pannello del disco
    accent: str  # righe delle etichette, tasto principale, parole cantate


THEMES: dict[str, Theme] = {t.name: t for t in (
    Theme("Rosso", "#a9161c", "#3c0709", "#8fd8ea", "#d4262c"),
    Theme("Verde", "#0f5a3c", "#052418", "#ffc9a3", "#d4262c"),
    Theme("Blu", "#1b3f94", "#0a1a42", "#ffd35c", "#d4262c"),
    Theme("Nero", "#262626", "#0c0c0c", "#f2a3b8", "#d4262c"),
)}
DEFAULT = "Rosso"


def get(name: str) -> Theme:
    return THEMES.get(name) or THEMES[DEFAULT]


def title_font(px: float) -> QFont:
    f = QFont(TITLE_FONT, 10)
    f.setPixelSize(max(int(px), 1))
    return f


def text_font(px: float, bold: bool = False) -> QFont:
    f = QFont(TEXT_FONT, 10, QFont.Bold if bold else QFont.Normal)
    f.setPixelSize(max(int(px), 1))
    return f


def _rgba(hexcol: str, alpha: float) -> str:
    h = hexcol.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {alpha})"


@lru_cache
def _arrow(name: str) -> str:
    """I fogli di stile Qt accettano le frecce solo come file: si disegna una volta per avvio nella cartella temporanea."""
    path = Path(tempfile.gettempdir()) / f"soprano-{name}.png"
    icon(name, INK).pixmap(28, 28).save(str(path))
    return path.as_posix()


def stylesheet(t: Theme, translucent: bool = False) -> str:
    """translucent: c'è un'immagine di sfondo, la vetrina la lascia intravedere."""
    well = _rgba(t.well, 0.72) if translucent else t.well
    key = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:1 #dfe4e6)"
    return f"""
* {{ font-family: "{TEXT_FONT}"; font-size: 14px; }}
QWidget {{ color: {INK}; }}
QDialog, QMessageBox, QMainWindow {{ background: {CHROME}; }}
QLabel {{ background: transparent; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#heading {{ font-family: "{TITLE_FONT}"; font-size: 16px; }}
QLabel#now {{ font-family: "{TITLE_FONT}"; font-size: 15px; }}
QWidget#plain, QWidget#page {{ background: transparent; }}

BackgroundRoot QLabel, BackgroundRoot QCheckBox {{ color: #ffffff; }}
BackgroundRoot QLabel#muted {{ color: rgba(255, 255, 255, 220); }}
QLabel#partyCaption {{ font-size: 22px; font-weight: bold; }}
BackgroundRoot QLabel#partyCaption {{ color: {t.side}; }}
QLabel#partyBig {{ font-family: "{TITLE_FONT}"; font-size: 72px; }}
QLabel#partyNext {{ font-family: "{TITLE_FONT}"; font-size: 44px; }}
QLabel#partyTitle {{ font-size: 28px; }}
QLabel#partyLater {{ font-size: 22px; }}

QWidget#side {{ background: {t.side}; }}
QWidget#side QLabel {{ color: {INK}; }}
QFrame#bar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f2f4f5, stop:1 #b9c1c5); }}
QFrame#bar QLabel {{ color: {INK}; }}
QFrame#bar QLabel#muted {{ color: #33393c; }}

QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; border: none; border-bottom: 4px solid transparent; padding: 8px 2px 3px 2px;
    margin: 8px 24px 8px 0; font-family: "{TITLE_FONT}"; font-size: 15px; }}
BackgroundRoot QTabBar::tab {{ color: #ffffff; }}
QTabBar::tab:selected {{ border-bottom: 4px solid {t.accent}; }}
BackgroundRoot QTabBar::tab:selected {{ border-bottom: 4px solid {t.side}; }}
QTabBar::tab:hover:!selected {{ border-bottom: 4px solid {CHROME_DARK}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{ background: {PAPER}; color: {INK};
    border: 2px solid {CHROME_DARK}; border-radius: 2px; padding: 6px 8px; min-height: 20px;
    selection-background-color: {t.accent}; selection-color: #ffffff; }}
QLineEdit#bigsearch {{ font-size: 18px; font-weight: bold; padding: 8px 14px; border-color: {t.well}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus,
QLineEdit#bigsearch:focus {{ border: 2px solid {t.side}; }}
QDialog QLineEdit:focus, QDialog QSpinBox:focus, QDialog QDoubleSpinBox:focus, QDialog QComboBox:focus,
QWidget#side QSpinBox:focus {{ border: 2px solid {t.accent}; }}
QSpinBox:disabled, QLineEdit:disabled, QComboBox:disabled {{ color: #5d6468; background: {CHROME}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_arrow("down")});
    width: 14px; height: 14px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_arrow("up")}); width: 14px; height: 14px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 24px; background: #cfd6d9; border: none; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; }}
QComboBox QAbstractItemView {{ background: {PAPER}; color: {INK}; border: 1px solid {CHROME_DARK};
    selection-background-color: {t.accent}; selection-color: #ffffff; }}

QListWidget, QTableWidget, QTreeWidget {{ background: {PAPER}; color: {INK}; border: none; outline: none; padding: 0; }}
QListWidget QLabel, BackgroundRoot QListWidget QLabel {{ color: {INK}; }}
BackgroundRoot QListWidget QLabel#muted {{ color: {MUTED}; }}
QListWidget::item {{ padding: 9px 12px; border-bottom: 2px solid {t.accent}; }}
QListWidget::item:selected, QTableWidget::item:selected, QTreeWidget::item:selected {{ background: {t.accent}; color: #ffffff; }}
QTreeWidget::item {{ padding: 6px 4px; }}
QListWidget#tiles {{ background: {well}; padding: 8px; }}
QListWidget#tiles::item, QWidget#side QListWidget::item {{ padding: 0; border: none; }}
QWidget#side QListWidget {{ background: transparent; }}
QWidget#side QPushButton {{ padding-left: 9px; padding-right: 9px; }}
QHeaderView::section {{ background: {CHROME}; color: {INK}; border: none; border-bottom: 2px solid {t.accent};
    padding: 8px 10px; font-weight: bold; }}

QPushButton, QToolButton {{ background: {key}; color: {INK}; border: 1px solid {CHROME_DARK}; border-bottom-width: 4px;
    border-radius: 3px; padding: 8px 14px; font-weight: bold; min-height: 20px; }}
QPushButton:hover, QToolButton:hover {{ background: #ffffff; }}
QPushButton:focus, QToolButton:focus {{ border: 2px solid {INK}; border-bottom-width: 4px; }}
QPushButton:pressed, QToolButton:pressed {{ background: #cfd6d9; border-bottom-width: 1px; padding-top: 11px; }}
QPushButton:checked, QToolButton:checked, QPushButton#primary, QPushButton#play {{ background: {t.accent};
    color: #ffffff; border-color: #7a0d11; }}
QPushButton#primary:hover, QPushButton#play:hover, QPushButton:checked:hover {{ background: #b51b21; }}
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled {{ color: #5d6468; background: #cfd6d9;
    border-color: #a5aeb2; }}
QToolButton::menu-indicator {{ image: none; }}
QMenu {{ background: {PAPER}; border: 1px solid {CHROME_DARK}; padding: 4px; }}
QMenu::item {{ padding: 8px 24px; }}
QMenu::item:selected {{ background: {t.accent}; color: #ffffff; }}
QMenu::separator {{ height: 2px; background: {t.accent}; margin: 4px 8px; }}

QCheckBox {{ spacing: 8px; min-height: 24px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 2px solid {CHROME_DARK}; background: {PAPER}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border: 2px solid {PAPER}; }}
QDialog QCheckBox::indicator:checked {{ border: 2px solid {INK}; }}
QCheckBox::indicator:focus {{ border: 2px solid {t.side}; }}
QSlider {{ min-height: 24px; background: transparent; }}
QSlider::groove:horizontal {{ height: 8px; background: {INK}; }}
QSlider::sub-page:horizontal {{ background: {t.accent}; }}
QSlider::handle:horizontal {{ background: #ffffff; border: 1px solid #4c5458; width: 12px; margin: -7px 0;
    border-radius: 2px; }}
QSlider::handle:horizontal:focus {{ border: 2px solid {INK}; }}
QSlider::sub-page:horizontal:disabled {{ background: {CHROME_DARK}; }}
QProgressBar {{ background: {INK}; color: #ffffff; border: none; text-align: center; height: 18px; font-weight: bold; }}
QProgressBar::chunk {{ background: {t.accent}; }}
QScrollBar:vertical {{ background: transparent; width: 14px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {CHROME_DARK}; min-height: 36px; margin: 0 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 14px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {CHROME_DARK}; min-width: 36px; margin: 2px 0; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QStatusBar {{ background: {INK}; color: #ffffff; }}
QToolTip {{ background: {PAPER}; color: {INK}; border: 1px solid {INK}; padding: 4px; }}
"""
