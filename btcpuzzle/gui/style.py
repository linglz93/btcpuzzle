"""Colours, style sheets and the app icon.

Two themes: "day" (light, quiet, in the spirit of macOS) and "night" (dark with bitcoin
orange). ``set_theme`` swaps the module-level colour names below, so code that reads e.g.
``style.MUTED`` at draw time always gets the colour of the current theme.
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsDropShadowEffect

THEMES = {
    "day": dict(
        BG="#f5f5f7", PANEL="#ffffff", PANEL2="#f5f5f7", FILL="#e8e8ed", BORDER="#e3e3e8", INPUT_BORDER="#d2d2d7",
        TEXT="#1d1d1f", MUTED="#6e6e73", FAINT="#a1a1a6",
        ACCENT="#0071e3", ACCENT_HOVER="#0077ed", ACCENT_PRESSED="#006edb", ON_ACCENT="#ffffff",
        ACCENT_DISABLED="#b8d3f2", HOVER="#fafafc",
        DANGER_BG="#fff0ef", DANGER_HOVER="#ffe3e1", DANGER_TEXT="#ff3b30",
        LOG_BG="#fbfbfd", LOG_TEXT="#3a3a3c", SCROLL="#c7c7cc", SHADOW=20,
    ),
    "night": dict(
        BG="#0f1115", PANEL="#171a21", PANEL2="#1f232c", FILL="#262b35", BORDER="#2a2f3a", INPUT_BORDER="#353b48",
        TEXT="#e6e6e6", MUTED="#9aa3b2", FAINT="#5f6673",
        ACCENT="#f7931a", ACCENT_HOVER="#ffa733", ACCENT_PRESSED="#e0840f", ON_ACCENT="#15120c",
        ACCENT_DISABLED="#4a3a22", HOVER="#232833",
        DANGER_BG="#35191b", DANGER_HOVER="#45201f", DANGER_TEXT="#ffb3ad",
        LOG_BG="#0b0d10", LOG_TEXT="#c9d1d9", SCROLL="#3a404c", SHADOW=0,
    ),
}

# Fixed in both themes: the logo and the status colours (readable on light and dark).
ORANGE = "#f7931a"
GREEN = "#30b350"
YELLOW = "#ff9f0a"
RED = "#ff453a"
STATE_COLORS = {"idle": "#8e8e93", "run": "#0a84ff", "ok": GREEN, "warn": YELLOW, "bad": RED}
FONT = '"Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "Microsoft JhengHei UI", sans-serif'

theme = "day"
BG = PANEL = PANEL2 = FILL = BORDER = TEXT = MUTED = FAINT = ACCENT = ""   # set by set_theme()


def set_theme(name):
    global theme
    theme = name if name in THEMES else "day"
    globals().update(THEMES[theme])


set_theme("day")


def qss():
    """The application style sheet for the current theme."""
    c = THEMES[theme]
    return f"""
QWidget {{ background: {c['BG']}; color: {c['TEXT']}; font-family: {FONT}; font-size: 14px; }}
QLabel {{ background: transparent; }}
QWidget#topbar {{ background: transparent; }}
QLabel#heroTitle {{ font-size: 44px; font-weight: 700; }}
QLabel#heroSub {{ font-size: 18px; color: {c['MUTED']}; }}
QLabel#pageTitle {{ font-size: 28px; font-weight: 700; }}
QLabel#cardTitle {{ font-size: 22px; font-weight: 600; }}
QLabel#authorName {{ font-size: 17px; font-weight: 600; }}
QLabel#subtitle {{ color: {c['MUTED']}; font-size: 15px; }}
QLabel#h3 {{ font-size: 13px; font-weight: 600; color: {c['MUTED']}; }}
QLabel#eyebrow {{ font-size: 12px; font-weight: 600; color: {c['FAINT']}; letter-spacing: 1px; }}
QLabel#muted {{ color: {c['MUTED']}; font-size: 13px; }}
QLabel#bigNumber {{ font-size: 40px; font-weight: 700; color: {c['TEXT'] if theme == 'day' else c['ACCENT']}; }}
QLabel#themeIcon {{ color: {c['MUTED']}; font-size: 15px; }}

QFrame#card {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 18px; }}
QFrame#card QLabel, QFrame#card QCheckBox, QStackedWidget, QWidget#plain {{ background: transparent; }}
QFrame#stat {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 14px; }}
QLabel#statTitle {{ color: {c['MUTED']}; font-size: 12px; }}
QLabel#statValue {{ font-size: 21px; font-weight: 600; }}
QLabel#statHint {{ color: {c['FAINT']}; font-size: 11px; }}

QPushButton {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 10px; padding: 8px 16px; }}
QPushButton:hover {{ background: {c['HOVER']}; border-color: {c['INPUT_BORDER']}; }}
QPushButton:pressed {{ background: {c['FILL']}; }}
QPushButton:disabled {{ color: {c['FAINT']}; background: {c['PANEL']}; border-color: {c['BORDER']}; }}
QPushButton#primary {{ background: {c['ACCENT']}; color: {c['ON_ACCENT']}; border: none; border-radius: 20px;
                      font-weight: 600; padding: 0 26px; min-height: 40px; }}
QPushButton#primary:hover {{ background: {c['ACCENT_HOVER']}; }}
QPushButton#primary:pressed {{ background: {c['ACCENT_PRESSED']}; }}
QPushButton#primary:disabled {{ background: {c['ACCENT_DISABLED']}; color: {c['ON_ACCENT']}; }}
QPushButton#secondary {{ background: {c['FILL']}; color: {c['TEXT']}; border: none; border-radius: 20px;
                        font-weight: 600; padding: 0 26px; min-height: 40px; }}
QPushButton#secondary:hover {{ background: {c['INPUT_BORDER']}; }}
QPushButton#danger {{ background: {c['DANGER_BG']}; color: {c['DANGER_TEXT']}; border: none; border-radius: 20px;
                     font-weight: 600; padding: 0 22px; min-height: 40px; }}
QPushButton#danger:hover {{ background: {c['DANGER_HOVER']}; }}
QPushButton#danger:disabled {{ background: {c['PANEL2']}; color: {c['FAINT']}; }}
QPushButton#link {{ background: transparent; border: none; color: {c['ACCENT']}; padding: 4px 2px; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#link:disabled {{ color: {c['FAINT']}; }}
QPushButton#quiet {{ background: transparent; border: none; color: {c['MUTED']}; padding: 6px 10px; }}
QPushButton#quiet:hover {{ color: {c['TEXT']}; }}
QFrame#segmentBar {{ background: {c['FILL']}; border-radius: 10px; }}
QPushButton#segment {{ background: transparent; border: none; border-radius: 8px; padding: 7px 0;
                      font-weight: 600; color: {c['MUTED']}; }}
QPushButton#segment:checked {{ background: {c['PANEL'] if theme == 'day' else c['ACCENT']};
                              color: {c['TEXT'] if theme == 'day' else c['ON_ACCENT']}; }}
QPushButton#segment:disabled {{ color: {c['FAINT']}; }}
QWidget#topbar QPushButton#segment {{ padding: 4px 14px; font-size: 13px; }}

QTextBrowser {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 18px; padding: 22px 34px; }}
QPlainTextEdit {{ background: {c['LOG_BG']}; border: 1px solid {c['BORDER']}; border-radius: 14px; padding: 10px;
                 font-family: "Cascadia Mono", Consolas, "Microsoft YaHei UI", monospace; font-size: 12px;
                 color: {c['LOG_TEXT']}; }}
QPlainTextEdit[view="beginner"] {{ font-family: {FONT}; font-size: 13px; }}
QLineEdit {{ background: {c['PANEL']}; border: 1px solid {c['INPUT_BORDER']}; border-radius: 10px; padding: 8px 10px; }}
QLineEdit:focus {{ border: 1px solid {c['ACCENT']}; }}
QComboBox {{ background: {c['PANEL']}; border: 1px solid {c['INPUT_BORDER']}; border-radius: 10px;
            padding: 6px 10px; min-height: 20px; }}
QComboBox:disabled {{ color: {c['FAINT']}; background: {c['PANEL2']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']};
                              selection-background-color: {c['ACCENT']}; selection-color: {c['ON_ACCENT']}; outline: 0; }}
QComboBox#langBox {{ border-radius: 14px; padding: 3px 12px; font-size: 13px; color: {c['MUTED']}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {c['INPUT_BORDER']};
                       background: {c['PANEL']}; }}
QCheckBox::indicator:checked {{ background: {c['ACCENT']}; border-color: {c['ACCENT']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {c['SCROLL']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['BORDER']}; padding: 6px; }}
QMessageBox {{ background: {c['PANEL']}; }}
QMessageBox QLabel {{ font-size: 14px; }}
QDialog {{ background: {c['BG']}; }}
"""


def shadow(widget, blur=36, dy=6):
    """Soft drop shadow under a card (invisible in the night theme, where cards have borders)."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    effect.setColor(QColor(0, 0, 0, THEMES["day"]["SHADOW"]))
    widget.setGraphicsEffect(effect)
    return widget


def icon_pixmap(size=256):
    """Orange coin with a white bitcoin sign. Needs a QGuiApplication."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(ORANGE))
    m = size * 0.03
    p.drawEllipse(QRectF(m, m, size - 2 * m, size - 2 * m))
    font = QFont("Segoe UI")
    font.setPixelSize(int(size * 0.66))
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor("white"))
    p.translate(size / 2, size / 2)
    p.rotate(14)
    p.drawText(QRectF(-size / 2, -size / 2, size, size), Qt.AlignCenter, "\u20bf")
    p.end()
    return pm


def dot(state, text):
    """Rich-text status line with a coloured dot."""
    return f'<span style="color:{STATE_COLORS[state]}">●</span>&nbsp;{text}'
