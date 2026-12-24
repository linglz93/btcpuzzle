"""Languages shared by the command line and the desktop app.

Codes: ``en`` (default), ``zh_CN``, ``zh_TW``, ``fr``. The command line reads BTCPUZZLE_LANG;
the desktop app sets it for every command it runs, so the console output, the dashboard and the
log all speak the same language.

Traditional Chinese is not written by hand: it is derived from the Simplified Chinese text with
OpenCC (profile s2twp: Traditional characters with Taiwan wording, e.g. 软件 -> 軟體).
Without the opencc package it falls back to Simplified Chinese.
"""

import os
import re
from functools import lru_cache

LANGS = {"en": "English", "zh_CN": "简体中文", "zh_TW": "繁體中文", "fr": "Français"}
DEFAULT = "en"

_lang = os.environ.get("BTCPUZZLE_LANG", DEFAULT)
if _lang not in LANGS:
    _lang = DEFAULT
_converter = None


def language():
    return _lang


def set_language(code):
    global _lang
    _lang = code if code in LANGS else DEFAULT


@lru_cache(maxsize=4096)
def traditional(text):
    """Simplified -> Traditional Chinese (Taiwan wording)."""
    global _converter
    if _converter is None:
        try:
            from opencc import OpenCC
            _converter = OpenCC("s2twp")
        except Exception:                # not installed or broken: keep Simplified
            _converter = False
    if not _converter:
        return text
    text = _converter.convert(text)
    for wrong, right in _TW_FIXES:
        text = text.replace(wrong, right)
    return _PASS.sub("通過", text)


# s2twp swaps whole phrases; these come out wrong in our texts.
_TW_FIXES = (("程序", "行程"),     # 进程 (OS process) -> 程序; Simplified 程序 itself becomes 程式
             ("引數", "參數"))     # 参数 (parameter) -> 引數, which means "argument"
# 通过 is 透過 ("by way of") only when the author replies via e-mail or data goes via HTTPS;
# everywhere else here it means a test "passed".
_PASS = re.compile(r"透過(?!你留|加密)")


def pick(zh, en, fr):
    """The text for the current language, given its Simplified Chinese, English and French versions."""
    if _lang == "zh_CN":
        return zh
    if _lang == "zh_TW":
        return traditional(zh)
    return fr if _lang == "fr" else en


# ---------------- numbers, durations, odds ----------------
_UNITS = {
    "zh_CN": ((1e12, " 万亿"), (1e8, " 亿"), (1e4, " 万")),
    "zh_TW": ((1e12, " 兆"), (1e8, " 億"), (1e4, " 萬")),
    "fr": ((1e9, " Md"), (1e6, " M"), (1e3, " k")),
    "en": ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")),
}
_TOP = {"zh_CN": 1e16, "zh_TW": 1e16, "fr": 1e12, "en": 1e15}   # beyond: scientific notation


def num(n):
    """Compact number: 1.2K / 3.4 亿 / 5,6 Md ..., scientific notation for huge values."""
    n = float(n)
    if n >= _TOP[_lang]:
        text = f"{n:.2e}"
    else:
        text = f"{n:,.0f}"
        for size, unit in _UNITS[_lang]:
            if n >= size:
                text = f"{n / size:.1f}{unit}"
                break
    return text.replace(".", ",") if _lang == "fr" else text


def integer(n):
    """1,234,567 (French: 1 234 567 with narrow no-break spaces)."""
    text = f"{int(n):,}"
    return text.replace(",", "\u202f") if _lang == "fr" else text


def duration(sec):
    """hh:mm:ss, with days in front when needed (1d / 1 天 / 1 j)."""
    sec = int(sec)
    days, sec = divmod(sec, 86400)
    hms = f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"
    if not days:
        return hms
    unit = {"zh_CN": " 天 ", "zh_TW": " 天 ", "fr": " j "}.get(_lang, "d ")
    return f"{days}{unit}{hms}"


# A lottery most people in each language know, to put the odds into perspective.
_LOTTERY = {
    "zh_CN": 17_721_088,     # 双色球一等奖
    "zh_TW": 13_983_816,     # 大樂透頭獎 (6/49)
    "en": 139_838_160,       # EuroMillions jackpot
    "fr": 139_838_160,
}


def odds(checked, space):
    """(headline, comparison) for the chance that a random-start search has hit the key so far."""
    one_in = space / checked
    ratio = num(one_in / _LOTTERY[_lang])
    if _lang == "zh_CN":
        return f"1 / {num(one_in)}", f"比买一注双色球中头奖难 {ratio} 倍"
    if _lang == "zh_TW":
        return f"1 / {num(one_in)}", f"比買一注大樂透中頭獎難 {ratio} 倍"
    if _lang == "fr":
        return f"1 sur {num(one_in)}", f"un ticket EuroMillions : {ratio}× plus probable"
    return f"1 in {num(one_in)}", f"one EuroMillions ticket: {ratio}× likelier"
