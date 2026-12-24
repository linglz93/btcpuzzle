"""Language and theme choices of the desktop app, remembered between runs.

Every visible text is written in place as ``t("简体中文", "English", "Français")``; Traditional
Chinese is derived from the Simplified text (see btcpuzzle/i18n.py). The commands the app runs
run in English: their raw console output is what expert mode shows.
"""

from PySide6.QtCore import QSettings

from .. import i18n as core
from ..i18n import LANGS, duration, integer, language, num, odds  # noqa: F401  (re-exported)


def _settings():
    return QSettings("linglz93", "BTCPuzzle")


def load():
    """Apply the saved language (default English) and return the saved theme (default day)."""
    s = _settings()
    lang = s.value("language")
    core.set_language(lang if lang in LANGS else core.DEFAULT)
    theme = s.value("theme")
    return theme if theme in ("day", "night") else "day"


def set_language(code):
    core.set_language(code)
    _settings().setValue("language", core.language())


def save_theme(name):
    _settings().setValue("theme", name)


MODES = ("beginner", "expert")


def load_mode():
    """Beginner mode (default) explains each step in plain words; expert mode shows the raw output."""
    mode = _settings().value("mode")
    return mode if mode in MODES else "beginner"


def save_mode(mode):
    _settings().setValue("mode", mode)


def t(zh, en, fr):
    return core.pick(zh, en, fr)


def is_chinese():
    return language().startswith("zh")
