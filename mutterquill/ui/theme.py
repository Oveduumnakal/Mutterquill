"""Colors and the style sheet. A theme is a palette plus a badge color pair per card type."""

import pathlib
import re

from PySide6.QtGui import QFontDatabase

BADGE_KINDS = ("spell", "condition", "monster", "custom", "other")


def _palette(ground, panel, card, border, line, text, body, muted, accent, accent_text, strip, strip_line, level,
             badges):
    made = dict(
        ground=ground, panel=panel, card=card, border=border, line=line, text=text, body=body, muted=muted,
        accent=accent, accent_text=accent_text, strip=strip, strip_line=strip_line, level=level,
    )
    for kind, (background, color) in zip(BADGE_KINDS, badges):
        made[f"{kind}_back"] = background
        made[f"{kind}_text"] = color
    return made


THEMES = {
    "dark": _palette(
        "#0F1115", "#171A20", "#1C2027", "#2A303A", "#3A4250", "#ECEFF4", "#D5DAE1", "#A9B1BD", "#F5B94B",
        "#1A1405", "#2B2418", "#6B5427", "#6FD3C4",
        (("#2A2347", "#CDBEFF"), ("#14332F", "#8EE3D5"), ("#3A2118", "#FFB59A"), ("#2B3318", "#C9E38A"),
         ("#2A303A", "#ECEFF4")),
    ),
    "light": _palette(
        "#F6F5F1", "#ECEAE3", "#FFFFFF", "#D6D2C6", "#A8A395", "#1B1D22", "#2C3038", "#555B66", "#8A5A00",
        "#FFFFFF", "#FBF1DA", "#C9A55A", "#0F766E",
        (("#E8E2FB", "#43308F"), ("#D5F0EB", "#0B5249"), ("#FBE3D9", "#8A2E0E"), ("#E7F0CF", "#3F5207"),
         ("#E3E1DA", "#1B1D22")),
    ),
    "high_contrast": _palette(
        "#000000", "#000000", "#000000", "#FFFFFF", "#FFFFFF", "#FFFFFF", "#FFFFFF", "#FFFFFF", "#FFE600",
        "#000000", "#000000", "#FFE600", "#00FFD0",
        (("#FFFFFF", "#000000"),) * 5,
    ),
    "colorblind": _palette(
        "#0F1115", "#171A20", "#1C2027", "#2A303A", "#3A4250", "#ECEFF4", "#D5DAE1", "#A9B1BD", "#E69F00",
        "#000000", "#2B2418", "#E69F00", "#56B4E9",
        (("#CC79A7", "#000000"), ("#56B4E9", "#000000"), ("#D55E00", "#000000"), ("#F0E442", "#000000"),
         ("#2A303A", "#ECEFF4")),
    ),
}
_SHEET = """
QWidget {{ background: {ground}; color: {text}; font-family: Inter; font-size: 14px; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {card}; color: {text}; border: 1px solid {line}; }}
QPushButton {{ background: transparent; border: 1px solid {line}; border-radius: 8px; padding: 0 14px;
               min-height: 36px; }}
QPushButton:hover {{ border-color: {muted}; }}
QPushButton:focus {{ border-color: {accent}; }}
QPushButton:checked {{ background: {panel}; border: 2px solid {muted}; }}
QPushButton#link {{ border: none; color: {accent}; font-weight: 600; text-align: left; padding: 0; }}
QPushButton#chip {{ border-radius: 17px; min-height: 32px; }}
QPushButton#mode {{ background: {accent}; color: {accent_text}; border: none; font-weight: 700; }}
QPushButton#tab {{ color: {muted}; border-color: {border}; min-height: 40px; font-size: 15px; }}
QPushButton#tab:checked {{ background: {card}; color: {text}; border: 2px solid {line}; font-weight: 600; }}
QPushButton#tab[flashing="true"] {{ border-color: {accent}; color: {accent}; }}
QFrame#header {{ border-bottom: 1px solid {border}; }}
QFrame#card {{ background: {card}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#card QWidget {{ background: transparent; }}
QFrame#card[focused="true"] {{ border: 2px solid {accent}; }}
QFrame#tray {{ background: {panel}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#tray QWidget {{ background: transparent; }}
QFrame#suggestion {{ background: {card}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#highlights {{ background: {strip}; border: 1px solid {strip_line}; border-radius: 10px; }}
QFrame#highlights QLabel {{ border: none; }}
QLabel[badge] {{ border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700; }}
QLabel#title {{ font-family: Spectral; font-size: 34px; font-weight: 600; }}
QLabel#brand {{ font-family: Spectral; font-size: 20px; font-weight: 600; }}
QLabel#muted {{ color: {muted}; font-size: 13px; }}
QLabel#factName {{ color: {muted}; font-size: 11px; font-weight: 600; }}
QLabel#factValue {{ font-size: 16px; font-weight: 600; }}
QLabel#big {{ font-size: 20px; font-weight: 600; }}
QLabel#heading {{ font-size: 15px; font-weight: 600; }}
QLabel#body {{ color: {body}; font-size: 15px; }}
QCheckBox::indicator, QListWidget::indicator {{ width: 16px; height: 16px; border: 2px solid {muted};
    border-radius: 4px; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QTextEdit, QPlainTextEdit {{ background: {panel}; border: 1px solid {line}; border-radius: 8px; padding: 6px; }}
QTabBar::tab {{ background: {panel}; border: 1px solid {border}; padding: 8px 14px; }}
QTabBar::tab:selected {{ background: {card}; border-color: {line}; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QLineEdit, QComboBox, QListWidget {{ background: {panel}; border: 1px solid {line}; border-radius: 8px;
    padding: 0 10px; min-height: 36px; }}
QScrollArea {{ border: none; }}
QListWidget::item {{ padding: 3px 0; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {line}; border-radius: 4px; min-height: 40px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QSlider::groove:horizontal {{ background: {line}; height: 4px; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {accent}; width: 16px; margin: -6px 0; border-radius: 8px; }}
QProgressBar {{ background: {line}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {level}; }}
"""
_BADGE_RULE = "QFrame#card QLabel[badge=\"{kind}\"] {{{{ background: {{{kind}_back}}; color: {{{kind}_text}}; }}}}\n"


def style_sheet(theme="dark", text_scale=100):
    """text_scale is a percentage applied to every font size."""
    sheet = _SHEET + "".join(_BADGE_RULE.format(kind=kind) for kind in BADGE_KINDS)
    made = sheet.format(**THEMES[theme])
    return re.sub(r"font-size: (\d+)px", lambda found: f"font-size: {int(found[1]) * text_scale // 100}px", made)


def load_fonts(assets):
    for path in sorted(pathlib.Path(assets, "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))
