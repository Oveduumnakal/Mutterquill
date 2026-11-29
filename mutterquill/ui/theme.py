"""Colors and the style sheet. Other themes only need another palette."""

import pathlib

from PySide6.QtGui import QFontDatabase

DARK = {
    "ground": "#0F1115", "panel": "#171A20", "card": "#1C2027", "border": "#2A303A", "line": "#3A4250",
    "text": "#ECEFF4", "body": "#D5DAE1", "muted": "#A9B1BD", "amber": "#F5B94B", "amber_text": "#1A1405",
    "level": "#6FD3C4",
}
BADGES = {
    "spell": ("#2A2347", "#CDBEFF"), "condition": ("#14332F", "#8EE3D5"), "monster": ("#3A2118", "#FFB59A"),
    "custom": ("#2B3318", "#C9E38A"), "other": ("#2A303A", "#ECEFF4"),
}
_SHEET = """
QWidget {{ background: {ground}; color: {text}; font-family: Inter; font-size: 14px; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {card}; color: {text}; border: 1px solid {line}; }}
QPushButton {{ background: transparent; border: 1px solid {line}; border-radius: 8px; padding: 0 14px;
               min-height: 36px; }}
QPushButton:hover {{ border-color: {muted}; }}
QPushButton:focus {{ border-color: {amber}; }}
QPushButton:checked {{ background: {panel}; border-color: {muted}; }}
QPushButton#link {{ border: none; color: {amber}; font-weight: 600; text-align: left; padding: 0; }}
QPushButton#chip {{ border-radius: 17px; min-height: 32px; }}
QPushButton#mode {{ background: {amber}; color: {amber_text}; border: none; font-weight: 700; }}
QPushButton#tab {{ color: {muted}; border-color: {border}; min-height: 40px; font-size: 15px; }}
QPushButton#tab:checked {{ background: {card}; color: {text}; border-color: #4A5362; font-weight: 600; }}
QPushButton#tab[flashing="true"] {{ border-color: {amber}; color: {amber}; }}
QFrame#header {{ border-bottom: 1px solid {border}; }}
QFrame#card {{ background: {card}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#card QWidget {{ background: transparent; }}
QFrame#tray {{ background: {panel}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#tray QWidget {{ background: transparent; }}
QFrame#suggestion {{ background: {card}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#highlights {{ background: #2B2418; border: 1px solid #6B5427; border-radius: 10px; }}
QFrame#highlights QLabel {{ border: none; }}
QLabel#title {{ font-family: Spectral; font-size: 34px; font-weight: 600; }}
QLabel#brand {{ font-family: Spectral; font-size: 20px; font-weight: 600; }}
QLabel#muted {{ color: {muted}; font-size: 13px; }}
QLabel#factName {{ color: {muted}; font-size: 11px; font-weight: 600; }}
QLabel#factValue {{ font-size: 16px; font-weight: 600; }}
QLabel#big {{ font-size: 20px; font-weight: 600; }}
QLabel#heading {{ font-size: 15px; font-weight: 600; }}
QLabel#body {{ color: {body}; font-size: 15px; }}
QLineEdit {{ background: {panel}; border: 1px solid {line}; border-radius: 8px; padding: 0 10px; min-height: 36px; }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {line}; border-radius: 4px; min-height: 40px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QSlider::groove:horizontal {{ background: {line}; height: 4px; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {amber}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {amber}; width: 16px; margin: -6px 0; border-radius: 8px; }}
QProgressBar {{ background: {line}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {level}; }}
"""


def style_sheet(palette=None):
    return _SHEET.format(**(palette or DARK))


def load_fonts(assets):
    for path in sorted(pathlib.Path(assets, "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))
