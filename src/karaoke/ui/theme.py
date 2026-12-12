"""Temi grafici: una tavolozza per tema -> foglio di stile Qt per la console e colori per il testo karaoke."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str  # sfondo finestra
    panel: str  # sfondo di liste e campi
    panel2: str  # elementi secondari / bordi
    text: str
    muted: str
    accent: str  # colore principale (pulsanti, selezione)
    accent_text: str  # testo sopra l'accento
    # testo karaoke
    lyric_bg1: str
    lyric_bg2: str
    lyric_base: str
    lyric_fill: str
    lyric_dim: str
    glass: bool = False  # superfici di vetro trasparenti sopra uno sfondo


THEMES: dict[str, Theme] = {t.name: t for t in (
    Theme("Notte", "#12142b", "#1b1e3d", "#2a2f5c", "#eceefc", "#9aa3d1", "#ffd23f", "#1a1530",
          "#0b1030", "#1d0b3a", "#f2f2f2", "#ffd23f", "#8a93b8"),
    Theme("Chiaro", "#f4f5fa", "#ffffff", "#dfe2ee", "#1c2033", "#6a7090", "#4f46e5", "#ffffff",
          "#fdfdff", "#e6e9fb", "#1c2033", "#4f46e5", "#8b92b5"),
    Theme("Natale", "#12261c", "#1a3528", "#2b5440", "#f6efe4", "#a9c7b5", "#e63946", "#ffffff",
          "#0d2a1a", "#3a0d14", "#fbf5ea", "#ffcf56", "#9bb8a6"),
    Theme("Neon", "#0a0a12", "#14141f", "#26263a", "#f1f1ff", "#8a8ab0", "#ff2bd6", "#0a0a12",
          "#05050c", "#14002a", "#f1f1ff", "#27f5ff", "#7a7aa8"),
    Theme("Oceano", "#0c2230", "#12303f", "#1f4a5e", "#e8f6fa", "#8fb8c6", "#2ec4b6", "#06222c",
          "#062033", "#0b4a5a", "#f1fbff", "#ffe066", "#86aebb"),
    Theme("Liquid Glass", "#101a3c", "#ffffff", "#ffffff", "#ffffff", "#d6defa", "#ffffff", "#14204a",
          "#14204a", "#3b1d6e", "#ffffff", "#7fe7ff", "#b9c6ef", glass=True),
    Theme("Tramonto", "#241326", "#321a33", "#523055", "#fff1e6", "#c9a5b8", "#ff8c42", "#2a1020",
          "#2b0f2e", "#5a1f2c", "#fff4ea", "#ffb347", "#c49aaa"),
)}
DEFAULT = "Notte"


def get(name: str) -> Theme:
    return THEMES.get(name) or THEMES[DEFAULT]


def _rgba(hexcol: str, alpha: float) -> str:
    h = hexcol.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {alpha})"


def stylesheet(t: Theme, translucent: bool = False) -> str:
    """translucent: c'è un'immagine di sfondo (o il tema è di vetro): pannelli semitrasparenti."""
    glass = t.glass
    if glass:  # vetro: superfici bianche trasparenti, bordo chiaro
        panel, panel2, inner = _rgba("#ffffff", 0.13), _rgba("#ffffff", 0.22), _rgba("#ffffff", 0.08)
        border, radius = _rgba("#ffffff", 0.30), 18
        menu_bg = "#27336b"
    elif translucent:
        panel, panel2, inner = _rgba(t.panel, 0.78), _rgba(t.panel2, 0.85), _rgba(t.bg, 0.55)
        border, radius = _rgba(t.panel2, 0.9), 16
        menu_bg = t.panel
    else:
        panel, panel2, inner = t.panel, t.panel2, t.bg
        border, radius = t.panel2, 16
        menu_bg = t.panel
    ss = f"""
* {{ font-family: "Segoe UI", sans-serif; font-size: 10.5pt; }}
QMainWindow, QDialog {{ background: {t.bg}; }}
QWidget#page {{ background: transparent; }}
QWidget {{ color: {t.text}; }}
QMainWindow > QWidget, QDialog {{ background: {t.bg}; }}
QLabel {{ background: transparent; }}
QLabel#muted {{ color: {t.muted}; }}
QLabel#partyCaption {{ color: {t.muted}; font-size: 13pt; font-weight: 600; letter-spacing: 2px; }}
QLabel#partyBig {{ font-size: 46pt; font-weight: 800; color: {t.accent}; }}
QLabel#partyNext {{ font-size: 32pt; font-weight: 700; }}
QLabel#partyTitle {{ font-size: 20pt; }}
QLabel#partyLater {{ font-size: 16pt; color: {t.muted}; }}
QWidget#plain {{ background: transparent; }}
QLineEdit#bigsearch {{ background: {panel}; border: 1px solid {border}; border-radius: 24px; padding: 8px 20px; font-size: 13pt; }}
QLineEdit#bigsearch:focus {{ border: 2px solid {t.accent}; }}
QToolButton#viewbtn {{ background: {panel}; border: 1px solid {border}; border-radius: 24px; font-weight: 600; padding: 0 18px; }}
QToolButton#viewbtn:checked {{ background: {panel}; color: {t.text}; border: 1px solid {border}; }}
QListWidget#tiles {{ background: transparent; border: none; }}
QLabel#heading {{ font-size: 13pt; font-weight: 600; }}
QLabel#now {{ font-size: 13pt; font-weight: 600; }}
QFrame#bar {{ background: {panel}; border-top: 1px solid {panel2}; }}
QTabBar {{ background: transparent; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 22px; background: {panel2}; border: none; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 7px; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 7px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
    background: {t.accent}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ width: 0; height: 0; border-left: 4px solid transparent;
    border-right: 4px solid transparent; border-bottom: 5px solid {t.text}; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ width: 0; height: 0; border-left: 4px solid transparent;
    border-right: 4px solid transparent; border-top: 5px solid {t.text}; }}
QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; padding: 8px 22px; margin: 8px 4px 8px 0; border: none;
    border-radius: 17px; font-weight: 600; }}
QTabBar::tab:selected {{ background: {t.accent}; color: {t.accent_text}; }}
QTabBar::tab:hover:!selected {{ background: {panel}; color: {t.text}; }}
QLabel#brand {{ font-size: 13pt; font-weight: 700; color: {t.accent}; }}
QWidget#card {{ background: {panel}; border: 1px solid {border}; border-radius: {radius}px; }}
QWidget#card QListWidget, QWidget#card QLineEdit, QWidget#card QComboBox, QWidget#card QSpinBox {{ background: {inner}; border: 1px solid {border}; }}
QWidget#card QListWidget {{ border-radius: 12px; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit {{ background: {panel}; border: 1px solid {panel2};
    border-radius: 8px; padding: 6px 10px; selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {t.accent}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {menu_bg}; border: 1px solid {panel2}; selection-background-color: {t.accent};
    selection-color: {t.accent_text}; }}
QListWidget, QTableWidget {{ background: {panel}; border: 1px solid {panel2}; border-radius: 10px;
    padding: 4px; outline: none; alternate-background-color: {panel}; }}
QListWidget::item {{ padding: 10px 12px; border-radius: 8px; margin: 1px 2px; }}
QTableWidget::item {{ padding: 7px 8px; border-radius: 6px; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {t.accent};
    color: {t.accent_text}; }}
QListWidget::item:hover:!selected {{ background: {panel2}; }}
QHeaderView::section {{ background: {panel}; color: {t.muted}; border: none; border-bottom: 1px solid {panel2};
    padding: 8px 10px; font-weight: 600; }}
QPushButton, QToolButton {{ background: transparent; color: {t.text}; border: 1px solid {panel2}; border-radius: 8px;
    padding: 7px 14px; }}
QPushButton:hover, QToolButton:hover {{ background: {panel2}; border: 1px solid {t.muted}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {panel}; }}
QPushButton:checked, QToolButton:checked {{ background: {t.accent}; color: {t.accent_text}; border: 1px solid {t.accent};
    font-weight: 600; }}
QPushButton:checked:hover {{ background: {t.accent}; border: 1px solid {t.text}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {t.muted}; background: transparent; border: 1px solid {panel}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.accent_text}; font-weight: 600; border: 1px solid {t.accent}; }}
QPushButton#primary:hover {{ background: {t.accent}; border: 1px solid {t.text}; }}
QPushButton#roundplay {{ background: {t.accent}; color: {t.accent_text}; border: none; border-radius: 26px; font-size: 18pt;
    padding: 0 0 2px 3px; }}
QPushButton#roundplay:hover {{ background: {t.text}; color: {t.bg}; border: none; }}
QListWidget {{ border: none; }}
QPushButton#primary:disabled {{ background: {panel2}; color: {t.muted}; border: 1px solid {panel2}; }}
QHeaderView::section:hover {{ color: {t.text}; }}
QToolButton::menu-indicator {{ image: none; }}
QMenu {{ background: {menu_bg}; border: 1px solid {panel2}; padding: 6px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 5px; }}
QMenu::item:selected {{ background: {t.accent}; color: {t.accent_text}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {panel2}; background: {panel}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border: 1px solid {t.accent}; }}
QSlider::groove:horizontal {{ height: 6px; background: {panel2}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {t.accent}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {t.text}; width: 16px; margin: -6px 0; border-radius: 8px; }}
QProgressBar {{ background: {panel2}; border: none; border-radius: 6px; text-align: center; height: 14px; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 12px; }}
QScrollBar::handle:vertical {{ background: {panel2}; border-radius: 6px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; }}
QScrollBar::handle:horizontal {{ background: {panel2}; border-radius: 6px; min-width: 30px; }}
QSplitter::handle {{ background: transparent; }}
QStatusBar {{ background: {t.bg}; color: {t.muted}; }}
QToolTip {{ background: {menu_bg}; color: {t.text}; border: 1px solid {panel2}; }}
"""
    return ss
