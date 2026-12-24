"""Desktop app: ``python -m btcpuzzle gui``, or BTCPuzzle.exe from the installer.

Pages: home (author's note) -> story / choose a puzzle -> #71 brute force (CPU / GPU) or
#140 kangaroo (GPU). Every action runs the matching CLI command in a child process (see
runner.py) and shows a live dashboard plus a log.

The bar at the top right holds:
  * beginner / expert mode: the log explains each step in plain words (beginner), or shows the
    program's raw output, in English (expert). Both are recorded, so switching loses nothing;
  * the language menu (English, 简体中文, 繁體中文, Français). It rebuilds the pages, but each search
    page hands its state over to its new copy first (results, log, settings, even a running task).
    Texts that depend on results are kept as functions and are re-rendered in the new language;
  * the day / night theme switch, which only swaps the style sheet.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections import deque
from pathlib import Path

try:
    import PySide6
    from PySide6.QtCore import (QEasingCurve, QObject, QRectF, QSize, Qt, QTimer, QTranslator, QUrl, QVariantAnimation,
                                Signal)
    from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter
    from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QComboBox, QFrame, QGridLayout,
                                   QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                                   QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)
except ImportError:
    sys.exit("The desktop app needs PySide6: pip install PySide6")

from .. import __version__, chain
from ..config import OUTPUT_DIR, PUZZLES
from . import i18n, style
from .feedback_dialog import FeedbackDialog
from .i18n import LANGS, duration, integer, language, num, odds, t
from .runner import Task
from .donate import DonateDialog
from .sound import play_fanfare
from .story import found_html, intro, story_html

PROJECT_URL = "https://github.com/linglz93/btcpuzzle"
HOT_GPU_C = 90
DP_STORE_140 = OUTPUT_DIR / "dp_140.dat"
DP_HEADER, DP_RECORD = 44, 56   # see kangaroo.py
QT_TRANSLATIONS = {"zh_CN": "qtbase_zh_CN", "zh_TW": "qtbase_zh_TW", "fr": "qtbase_fr"}
# Events that carry the result of a command (the others only report steps along the way).
RESULT_EVENTS = {"devices", "test", "bench", "start", "found"}
VIEW = {"mode": "beginner"}     # beginner / expert, set by MainWindow
# Last prize check, kept here so it survives a language change: {"busy": bool, "result": {71: Balance or error}}
PRIZE = {"busy": False, "result": None}


def app_name():
    return t("比特币谜题 Bitcoin Puzzle", "Bitcoin Puzzle", "Énigme Bitcoin")


def lazy(text):
    """Texts that depend on the language may be given as functions, rendered when shown."""
    return text() if callable(text) else text


def gpu_text(stats):
    if not stats:
        return "—", t("nvidia-smi 不可用", "nvidia-smi not available", "nvidia-smi indisponible"), None
    temp, clock, power = stats
    return f"{temp:.0f} °C", f"{clock:.0f} MHz · {power:.0f} W", style.RED if temp >= HOT_GPU_C else None


def per_second():
    return t(" 个/秒", " keys/s", " clés/s")


def failed(stopped, what):
    return lambda: t("已停止", "stopped", "arrêté") if stopped else what()


def see_expert():
    return t("切换到右上角的“专业模式”可以看到详细输出。", "Switch to Expert mode (top right) to see the details.",
             "Passez en mode Expert (en haut à droite) pour voir les détails.")


# ---------------- small widgets ----------------
def label(text="", name=None, wrap=False, rich=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    if rich:
        w.setTextFormat(Qt.RichText)
    return w


def button(text, name=None, slot=None, tip=None):
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def card():
    f = QFrame()
    f.setObjectName("card")
    return f


def box_state(box):
    return [(box.itemText(i), box.itemData(i)) for i in range(box.count())], box.currentIndex()


def set_box(box, state):
    items, index = state
    box.clear()
    for text, data in items:
        box.addItem(text, data)
    box.setCurrentIndex(index)


class StatCard(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setObjectName("stat")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        lay.addWidget(label(title, "statTitle"))
        self.value = label("—", "statValue")
        self.hint = label("", "statHint", wrap=True)
        lay.addWidget(self.value)
        lay.addWidget(self.hint)
        self.data = ("—", "", None)

    def set(self, value, hint="", color=None):
        self.data = (value, hint, color)
        self.value.setText(lazy(value))
        self.value.setStyleSheet(f"color:{color}" if color else "")
        self.hint.setText(lazy(hint))


class LogView(QPlainTextEdit):
    """Keeps two logs and shows one: plain-language notes (beginner) or the raw output (expert)."""

    def __init__(self, mode):
        super().__init__()
        self.setReadOnly(True)
        self.mode = None
        self.entries = deque(maxlen=5000)     # (time, mode, text or function)
        self.set_mode(mode)
        self.setPlaceholderText(t("运行信息会显示在这里", "Progress appears here", "La progression s'affiche ici"))

    def say(self, text):
        """A note for beginners; ``text`` may be a function, so it follows language changes."""
        self._add("beginner", text)

    def raw(self, text):
        self._add("expert", text)

    def _add(self, mode, text):
        entry = (time.strftime("%H:%M:%S"), mode, text)
        self.entries.append(entry)
        if mode == self.mode:
            self._show(entry)

    def _show(self, entry):
        text = lazy(entry[2]).replace("\n", "\n" + " " * 12)      # continuation lines under the text
        self.appendPlainText(f"{entry[0]}  {text}" if text else "")

    def render(self):
        self.clear()
        for entry in self.entries:
            if entry[1] == self.mode:
                self._show(entry)
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def set_mode(self, mode):
        self.mode = mode
        self.setProperty("view", mode)        # beginner: the normal UI font; expert: monospace
        self.style().unpolish(self)
        self.style().polish(self)
        self.render()

    def adopt(self, entries):
        self.entries = entries
        self.render()


def open_output_folder():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(OUTPUT_DIR)))


class ThemeSwitch(QAbstractButton):
    """A sliding day / night switch: off = day (sun), on = night (moon)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(50, 28)
        self._pos = 0.0
        self._anim = QVariantAnimation(self, duration=180, easingCurve=QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._move)
        self.toggled.connect(self._slide)

    def set_night(self, on):
        """Set the state without animation or signals (used at start-up)."""
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._pos = 1.0 if on else 0.0
        self.update()

    def _move(self, value):
        self._pos = float(value)
        self.update()

    def _slide(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def sizeHint(self):
        return QSize(50, 28)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        day, night = QColor("#d1d1d6"), QColor(style.ORANGE)
        track = QColor(int(day.red() + (night.red() - day.red()) * self._pos),
                       int(day.green() + (night.green() - day.green()) * self._pos),
                       int(day.blue() + (night.blue() - day.blue()) * self._pos))
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        d = h - 4
        x = 2 + self._pos * (w - h)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(x, 2, d, d))
        font = QFont("Segoe UI Symbol")
        font.setPixelSize(int(d * 0.62))
        p.setFont(font)
        p.setPen(QColor("#f5a623") if self._pos < 0.5 else QColor("#3a3f4b"))
        p.drawText(QRectF(x, 2, d, d), Qt.AlignCenter, "☀" if self._pos < 0.5 else "☾")
        p.end()


# ---------------- home ----------------
class HomePage(QWidget):
    story = Signal()
    choose = Signal()
    quit = Signal()
    message = Signal()
    donate = Signal()

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 0, 40, 22)
        root.addStretch(3)

        logo = QLabel()
        logo.setPixmap(style.icon_pixmap(96))
        root.addWidget(logo, 0, Qt.AlignHCenter)
        root.addSpacing(18)
        root.addWidget(label(t("比特币谜题", "Bitcoin Puzzle", "Énigme Bitcoin"), "heroTitle"), 0, Qt.AlignHCenter)
        root.addSpacing(4)
        root.addWidget(label(t("始于 2015 年的公开密码学挑战", "An open cryptographic challenge, since 2015",
                               "Un défi cryptographique ouvert, depuis 2015"), "heroSub"), 0, Qt.AlignHCenter)
        root.addSpacing(34)

        for text, name, slot in (
                (t("比特币谜题是什么", "What is the Bitcoin Puzzle?", "Qu'est-ce que l'énigme Bitcoin ?"),
                 "secondary", self.story.emit),
                (t("选择挑战的谜题", "Choose a puzzle", "Choisir une énigme"), "primary", self.choose.emit),
                (t("退出", "Quit", "Quitter"), "quiet", self.quit.emit)):
            b = button(text, name, slot)
            b.setFixedWidth(320)
            root.addWidget(b, 0, Qt.AlignHCenter)
            root.addSpacing(6)
        root.addSpacing(34)

        about = card()
        about.setFixedWidth(600)
        lay = QVBoxLayout(about)
        lay.setContentsMargins(28, 20, 28, 20)
        lay.setSpacing(6)
        lay.addWidget(label(t("关于作者", "ABOUT THE AUTHOR", "À PROPOS DE L'AUTEUR"), "eyebrow"))
        who = QHBoxLayout()
        who.setSpacing(10)
        who.addWidget(label("linglz93", "authorName"))
        who.addWidget(label("·  " + intro("role"), "muted"))
        who.addStretch(1)
        lay.addLayout(who)
        lay.addWidget(label(intro("text"), "muted", rich=True))   # lines broken by hand: no wrap, no clipping
        links = QHBoxLayout()
        links.setSpacing(18)
        links.addWidget(button(t("给作者留言 ›", "Message the author ›", "Écrire à l'auteur ›"), "link",
                               self.message.emit))
        links.addWidget(button(t("打赏作者 ›", "Tip the author ›", "Soutenir l'auteur ›"), "link", self.donate.emit,
                               t("自愿打赏：Solana 链上的 SOL 或 USDC", "Voluntary tip: SOL or USDC on Solana",
                                 "Don facultatif : SOL ou USDC sur Solana")))
        links.addStretch(1)
        lay.addLayout(links)
        root.addWidget(style.shadow(about), 0, Qt.AlignHCenter)
        root.addStretch(4)

        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(label(f"v{__version__}  ·  " + t("免费开源（MIT）", "Free and open source (MIT)",
                                                        "Gratuit et open source (MIT)") + "  ·", "muted"))
        foot.addWidget(button("GitHub", "link", lambda: QDesktopServices.openUrl(QUrl(PROJECT_URL))))
        foot.addStretch(1)
        root.addLayout(foot)


# ---------------- what is the Bitcoin Puzzle ----------------
class StoryPage(QWidget):
    back = Signal()
    choose = Signal()

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 0, 40, 26)
        root.setSpacing(14)
        root.addWidget(button(t("‹ 首页", "‹ Home", "‹ Accueil"), "link", self.back.emit), 0, Qt.AlignLeft)
        root.addWidget(label(t("比特币谜题是什么", "What is the Bitcoin Puzzle?", "Qu'est-ce que l'énigme Bitcoin ?"),
                             "pageTitle"))
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.document().setDefaultStyleSheet("p { line-height: 165%; } td { padding: 6px 10px 6px 0; }")
        root.addWidget(self.text, 1)
        foot = QHBoxLayout()
        foot.addWidget(label(intro("note"), "muted"))
        foot.addStretch(1)
        foot.addWidget(button(t("选择挑战的谜题 ›", "Choose a puzzle ›", "Choisir une énigme ›"), "primary",
                              self.choose.emit))
        root.addLayout(foot)
        self.refresh()

    def refresh(self):
        """Re-render the story with the colours of the current theme."""
        bar = self.text.verticalScrollBar()
        pos = bar.value()
        self.text.setHtml(story_html())
        bar.setValue(pos)


# ---------------- choose a puzzle ----------------
class ChoosePage(QWidget):
    back = Signal()
    open71 = Signal()
    open140 = Signal()
    check = Signal()

    def __init__(self):
        super().__init__()
        self.prize_labels = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 0, 40, 26)
        root.setSpacing(16)
        root.addWidget(button(t("‹ 首页", "‹ Home", "‹ Accueil"), "link", self.back.emit), 0, Qt.AlignLeft)
        root.addWidget(label(t("选择要挑战的谜题", "Choose a puzzle", "Choisir une énigme"), "pageTitle"))
        sub = QHBoxLayout()
        sub.addWidget(label(t("链上公开的信息不同，决定了可用的算法。奖金还在不在，可以随时在线查一下。",
                              "What is public on chain decides which algorithm can be used. You can check online "
                              "at any time whether the prizes are still there.",
                              "Ce qui est public sur la chaîne détermine l'algorithme utilisable. Vous pouvez "
                              "vérifier en ligne si les récompenses sont toujours là."), "subtitle"), 1)
        self.prize_btn = button(t("检查奖金是否还在", "Check the prizes", "Vérifier les récompenses"), "secondary",
                                self.check.emit,
                                t("向 mempool.space（备用 blockstream.info）查询这两个公开地址的余额。"
                                  "只发送公开的谜题地址，不会发送你的任何信息。",
                                  "Asks mempool.space (or blockstream.info) for the balance of the two public "
                                  "addresses. Only the public puzzle addresses are sent, nothing about you.",
                                  "Demande à mempool.space (ou blockstream.info) le solde des deux adresses "
                                  "publiques. Seules les adresses publiques sont envoyées, rien sur vous."))
        sub.addWidget(self.prize_btn)
        root.addLayout(sub)

        cards = QHBoxLayout()
        cards.setSpacing(22)
        cards.addWidget(self._card(
            "#71", t("暴力破解", "Brute force", "Force brute"), t("约 7.1 BTC", "about 7.1 BTC", "environ 7,1 BTC"),
            [(t("链上已知", "Public", "Public"),
              t("只有地址，公钥从未公开", "address only, public key never revealed",
                "adresse seule, clé publique jamais révélée")),
             (t("方法", "Method", "Méthode"),
              t("逐个尝试私钥，算出地址与目标比对", "try keys one by one, compare each address with the target",
                "essayer les clés une par une et comparer chaque adresse à la cible")),
             (t("搜索空间", "Search space", "Espace"),
              t("2<sup>70</sup> ≈ 1.18 × 10<sup>21</sup> 个私钥", "2<sup>70</sup> ≈ 1.18 × 10<sup>21</sup> keys",
                "2<sup>70</sup> ≈ 1,18 × 10<sup>21</sup> clés")),
             (t("硬件", "Hardware", "Matériel"),
              t("CPU 或 GPU（显卡快上千倍）", "CPU or GPU (the GPU is 1000× faster)",
                "CPU ou GPU (le GPU est 1000× plus rapide)")),
             (t("性质", "Nature", "Nature"),
              t("像彩票：每一秒都有一点点命中机会", "a lottery: every second has a tiny chance",
                "une loterie : chaque seconde offre une infime chance"))],
            71, t("进入 #71", "Open #71", "Ouvrir le n° 71"), self.open71.emit), 1)
        cards.addWidget(self._card(
            "#140", t("袋鼠算法", "Kangaroo", "Kangourou"), t("约 14 BTC", "about 14 BTC", "environ 14 BTC"),
            [(t("链上已知", "Public", "Public"),
              t("地址 + 公钥（2019 年被公开）", "address + public key (revealed in 2019)",
                "adresse + clé publique (révélée en 2019)")),
             (t("方法", "Method", "Méthode"),
              t("Pollard 袋鼠：“驯服”与“野生”两群袋鼠相遇即得私钥",
                "Pollard's kangaroo: when a tame and a wild kangaroo meet, the key follows",
                "kangourou de Pollard : quand un kangourou apprivoisé et un sauvage se rencontrent, "
                "on obtient la clé")),
             (t("期望工作量", "Expected work", "Travail attendu"),
              t("约 2<sup>70.5</sup> ≈ 1.67 × 10<sup>21</sup> 次跳跃",
                "about 2<sup>70.5</sup> ≈ 1.67 × 10<sup>21</sup> jumps",
                "environ 2<sup>70,5</sup> ≈ 1,67 × 10<sup>21</sup> sauts")),
             (t("硬件", "Hardware", "Matériel"), t("仅 GPU（OpenCL）", "GPU only (OpenCL)", "GPU uniquement (OpenCL)")),
             (t("性质", "Nature", "Nature"),
              t("不是彩票：几乎不可能提前撞中，进度会保存",
                "not a lottery: an early hit is practically impossible; progress is saved",
                "pas une loterie : un succès précoce est quasi impossible ; la progression est enregistrée"))],
            140, t("进入 #140", "Open #140", "Ouvrir le n° 140"), self.open140.emit), 1)
        root.addLayout(cards)
        root.addSpacing(4)
        root.addWidget(label(intro("note"), "muted"))
        root.addStretch(1)

        foot = QHBoxLayout()
        foot.addWidget(label(t("输出文件夹（找到的私钥、袋鼠进度）：", "Output folder (found keys, kangaroo progress): ",
                               "Dossier de sortie (clés trouvées, progression du kangourou) : ") + str(OUTPUT_DIR),
                             "muted"))
        foot.addStretch(1)
        foot.addWidget(button(t("打开输出文件夹", "Open output folder", "Ouvrir le dossier"), "link", open_output_folder))
        root.addLayout(foot)
        self.show_prize()

    def show_prize(self):
        busy, result = PRIZE["busy"], PRIZE["result"]
        self.prize_btn.setEnabled(not busy)
        self.prize_btn.setText(t("正在查询……", "Checking…", "Vérification…") if busy else
                               t("检查奖金是否还在", "Check the prizes", "Vérifier les récompenses"))
        for n, lab in self.prize_labels.items():
            if busy:
                lab.setText(style.dot("run", t("正在在线查询……", "Checking online…", "Vérification en ligne…")))
            elif result is None:
                lab.setText(style.dot("idle", t("奖金状态：还没有查询", "Prize status: not checked yet",
                                                "État de la récompense : pas encore vérifié")))
            else:
                lab.setText(prize_text(result[n]))

    def _card(self, number, name, prize, rows, puzzle, cta, slot):
        address = PUZZLES[puzzle].address
        f = card()
        lay = QVBoxLayout(f)
        lay.setContentsMargins(30, 26, 30, 26)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label(number, "bigNumber"))
        top.addSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(name, "cardTitle"))
        col.addWidget(label(t("奖金 ", "Prize ", "Récompense ") + prize, "subtitle"))
        top.addLayout(col, 1)
        lay.addLayout(top)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for i, (key, value) in enumerate(rows):
            grid.addWidget(label(key, "muted"), i, 0, Qt.AlignTop)
            grid.addWidget(label(value, wrap=True, rich=True), i, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        addr = label(t("地址：", "Address: ", "Adresse : ") + address, "muted")
        addr.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(addr)
        self.prize_labels[puzzle] = label("", wrap=True, rich=True)
        lay.addWidget(self.prize_labels[puzzle])
        lay.addSpacing(6)
        lay.addWidget(button(cta, "primary", slot))
        return style.shadow(f)


def btc_text(sats):
    text = chain.btc(sats)
    return text.replace(".", ",") if language() == "fr" else text


def prize_text(b):
    """Status line under a puzzle card for a chain.Balance (or the error of a failed check)."""
    if not isinstance(b, chain.Balance):
        return style.dot("warn", t("无法查询：请检查网络连接后重试", "Couldn't check: verify the internet connection "
                                   "and try again", "Vérification impossible : contrôlez la connexion internet et "
                                   "réessayez"))
    when = time.strftime("%H:%M", time.localtime(b.checked_at))
    source = "<br><small>" + t(f"查询于 {when} · 来源 {b.source}", f"checked at {when} · source {b.source}",
                               f"vérifié à {when} · source {b.source}") + "</small>"
    amount = btc_text(b.confirmed)
    if b.state == "there":
        return style.dot("ok", t(f"<b>奖金还在</b>：{amount} BTC 仍未被领取", f"<b>Prize still there</b>: {amount} BTC "
                                 "unclaimed", f"<b>Récompense toujours là</b> : {amount} BTC non réclamés")) + source
    if b.state == "moving":
        out = btc_text(b.pending_out)
        return style.dot("warn", t(f"<b>有人正在转走奖金</b>：{out} BTC 的转出交易还在等待确认，这道题可能刚刚被解开",
                                   f"<b>The prize is being moved</b>: a transaction spending {out} BTC is waiting "
                                   "for confirmation. The puzzle has probably just been solved",
                                   f"<b>La récompense est en cours de transfert</b> : une transaction de {out} BTC "
                                   "attend sa confirmation. L'énigme vient sans doute d'être résolue")) + source
    return style.dot("bad", t("<b>奖金已被领走</b>：这道题已经被解开，继续搜索没有意义了",
                              "<b>Prize claimed</b>: this puzzle has been solved; searching it is pointless now",
                              "<b>Récompense réclamée</b> : cette énigme a été résolue ; la chercher n'a plus "
                              "de sens")) + source


# ---------------- shared pieces of the two search pages ----------------
class Step(QWidget):
    """One numbered step: a button and a status line under it."""

    def __init__(self, number, text, slot, tip=None):
        super().__init__(objectName="plain")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.btn = button(f"{number}  {text}", slot=slot, tip=tip)
        self.status = label("", "muted", wrap=True, rich=True)
        lay.addWidget(self.btn)
        lay.addWidget(self.status)
        self.set("idle", lambda: t("尚未运行", "not run yet", "pas encore lancé"))

    def set(self, state, text):
        self.result = (state, text)
        self.status.setText(style.dot(state, lazy(text)))


class SearchPage(QWidget):
    """Header, a control column on the left, live stats and the log on the right."""

    back = Signal()

    def stat_titles(self):
        return ()

    def steps(self):
        return ()

    def __init__(self, title, subtitle):
        super().__init__()
        self.task = Task(self)
        self._connect(self.task)
        self.kind = None             # what is running: "detect", "test", "bench", "search"
        self.got_event = False       # did the running command report its result?
        self.search_t0 = None
        self.devices = []
        self.devices_ev = None
        self.bench_tries = []
        self.last_progress = None    # last progress event of the current / last search
        self.found = False           # the current search found the key
        self.quiet = False           # the window is closing: no dialogs

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 0, 32, 24)
        root.setSpacing(12)
        self.back_btn = button(t("‹ 选择谜题", "‹ Choose a puzzle", "‹ Choisir une énigme"), "link", self.back.emit)
        root.addWidget(self.back_btn, 0, Qt.AlignLeft)
        head = QHBoxLayout()
        head.addWidget(label(title, "pageTitle"))
        head.addSpacing(14)
        head.addWidget(label(subtitle, "subtitle"), 1, Qt.AlignBottom)
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(20)
        side = card()
        side.setFixedWidth(390)
        self.controls = QVBoxLayout(side)
        self.controls.setContentsMargins(20, 18, 20, 18)
        self.controls.setSpacing(12)
        body.addWidget(side)

        right = QVBoxLayout()
        right.setSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.stats = {}
        for i, (key, title_) in enumerate(self.stat_titles()):
            self.stats[key] = StatCard(title_)
            grid.addWidget(self.stats[key], i // 3, i % 3)
        right.addLayout(grid)
        self.log = LogView(VIEW["mode"])
        right.addWidget(self.log, 1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self.start_btn = button(t("开始搜索", "Start search", "Lancer la recherche"), "primary", self.start_search)
        self.stop_btn = button(t("停止", "Stop", "Arrêter"), "danger", self.stop)
        self.stop_btn.setEnabled(False)
        self.clock = QTimer(self, interval=1000, timeout=self._tick)

    def _connect(self, task):
        task.line.connect(self.on_line)
        task.event.connect(self.on_event)
        task.finished.connect(self.on_finished)

    def add_run_buttons(self):
        row = QHBoxLayout()
        row.addWidget(self.start_btn, 1)
        row.addWidget(self.stop_btn)
        self.controls.addLayout(row)
        self.controls.addWidget(button(t("打开输出文件夹", "Open output folder", "Ouvrir le dossier de sortie"), "link",
                                       open_output_folder), 0, Qt.AlignLeft)

    def set_view(self, mode):
        self.log.set_mode(mode)

    # ----- handing the state over to the rebuilt page (language change) -----
    def snapshot(self):
        return {"log": self.log.entries, "steps": [s.result for s in self.steps()],
                "stats": {k: s.data for k, s in self.stats.items()}, "devices": self.devices_ev,
                "device": self.device_box.currentIndex(), "test_ok": self.test_ok, "tries": self.bench_tries,
                "task": self.task, "kind": self.kind, "got": self.got_event, "t0": self.search_t0,
                "last": self.last_progress, "found": self.found}

    def restore(self, snap):
        if snap["devices"]:
            self.show_devices(snap["devices"])
            self.device_box.setCurrentIndex(snap["device"])
        for step, result in zip(self.steps(), snap["steps"]):
            step.set(*result)
        for key, data in snap["stats"].items():
            self.stats[key].set(*data)
        self.log.adopt(snap["log"])
        self.test_ok, self.bench_tries = snap["test_ok"], snap["tries"]
        # The running task (if any) moves over too: its output now goes to this page.
        task = snap["task"]
        self.task.deleteLater()
        self.task = task
        task.setParent(self)
        for signal in (task.line, task.event, task.finished):
            try:
                signal.disconnect()
            except (RuntimeError, TypeError):
                pass
        self._connect(task)
        self.kind, self.got_event, self.search_t0 = snap["kind"], snap["got"], snap["t0"]
        self.last_progress, self.found = snap["last"], snap["found"]
        if task.running:
            self.set_busy(True)
            if self.search_t0 is not None:
                self.clock.start()
                self._tick()

    # ----- running commands -----
    def run(self, kind, args, say=None):
        if self.task.running:
            return
        self.kind, self.got_event = kind, False
        if kind == "search":
            self.last_progress, self.found = None, False
        self.log.raw("")
        self.log.raw("▶ btcpuzzle " + " ".join(str(a) for a in args))
        if say:
            self.log.say("")
            self.log.say(say)
        try:
            self.task.start(args)
        except OSError as e:
            self.log.raw(f"Could not start the search program: {e}")
            self.log.say(lambda: t("无法启动后台程序：", "Could not start the search program: ",
                                   "Impossible de lancer le programme de recherche : ") + str(e))
            self.kind = None
            return
        self.set_busy(True)

    def stop(self):
        if self.task.running:
            self.log.raw("Stopping (waiting for the current batch)…")
            self.log.say(lambda: t("正在停止，等当前这一批算完……", "Stopping after the current batch…",
                                   "Arrêt après le lot en cours…"))
            self.stop_btn.setEnabled(False)
            self.task.stop()

    def set_busy(self, busy):
        self.back_btn.setEnabled(not busy)
        self.stop_btn.setEnabled(busy)
        self.start_btn.setEnabled(not busy)
        if not busy:
            self.clock.stop()

    def on_line(self, text):
        self.log.raw(text)

    def on_event(self, ev):
        if ev.get("type") in RESULT_EVENTS:
            self.got_event = True
        handler = getattr(self, "ev_" + ev.get("type", ""), None)
        if handler:
            handler(ev)

    def on_finished(self, code, stopped):
        kind, got = self.kind, self.got_event
        elapsed = time.monotonic() - self.search_t0 if self.search_t0 is not None else None
        self.kind = None
        self.search_t0 = None
        self.set_busy(False)
        self.log.raw("■ " + ("stopped by you" if stopped else f"finished, exit code {code}"))
        if stopped:
            self.log.say(lambda: t("■ 已停止。", "■ Stopped.", "■ Arrêté."))
        elif code and kind != "detect" and (kind == "search" or not got):
            self.log.say(lambda: t(f"✗ 程序出错停止了（退出码 {code}）。", f"✗ The program stopped with an error "
                                   f"(exit code {code}).", f"✗ Le programme s'est arrêté sur une erreur (code {code}).")
                         + " " + see_expert())
        elif kind == "search":
            self.log.say(lambda: t("■ 搜索结束。", "■ The search has ended.", "■ La recherche est terminée."))
        self.finished(kind, code, stopped, got)
        if kind == "search" and elapsed is not None and not self.found and (stopped or not code):
            self.show_summary(elapsed)

    # ----- after a search without a hit: what was done, and a word of encouragement -----
    def summary(self, elapsed, last):
        """(plain-text line, HTML for the dialog), both in the current language."""
        return "", ""

    def show_summary(self, elapsed):
        last = self.last_progress
        self.log.raw(self.raw_summary(elapsed, last))
        self.log.say(lambda: self.summary(elapsed, last)[0])
        if self.quiet:
            return
        box = QMessageBox(self)
        box.setWindowTitle(app_name())
        box.setIcon(QMessageBox.Information)
        box.setTextFormat(Qt.RichText)
        box.setText(self.summary(elapsed, last)[1])
        box.setStyleSheet("QLabel#qt_msgbox_label { min-width: 500px; }")
        box.addButton(t("好的，继续加油", "OK, see you next time", "D'accord, à la prochaine"), QMessageBox.AcceptRole)
        box.exec()

    def raw_summary(self, elapsed, last):
        return ""

    def finished(self, kind, code, stopped, got_event):
        """Page-specific clean-up; ``got_event`` tells whether the command reported its result."""

    def search_crashed(self):
        QMessageBox.warning(self, app_name(), t("搜索意外退出了。", "The search exited unexpectedly.",
                                                "La recherche s'est arrêtée de façon inattendue.") + " " + see_expert())

    def _tick(self):
        if self.search_t0 is not None and "time" in self.stats:
            elapsed = time.monotonic() - self.search_t0
            self.stats["time"].set(lambda: duration(elapsed), lambda: t("本次运行", "this run", "ce lancement"))

    def begin_search_clock(self):
        self.search_t0 = time.monotonic()
        self._tick()
        self.clock.start()
        self.stats["speed"].set(lambda: t("预热中……", "warming up…", "démarrage…"),
                                lambda: t("第一条进度在 10 秒后", "first update after 10 s", "première mise à jour dans 10 s"))

    def reset_stats(self):
        for s in self.stats.values():
            s.set("—")

    def set_gpu_stat(self, stats):
        self.stats["gpu"].set(lambda: gpu_text(stats)[0], lambda: gpu_text(stats)[1], gpu_text(stats)[2])

    # ----- GPU detection, shared by #71-GPU and #140 -----
    def make_device_step(self, number, command):
        self.device_cmd = command
        self.detect_step = Step(number, t("检测 GPU 是否可用", "Check whether a GPU is available",
                                          "Vérifier si un GPU est disponible"), self.detect,
                                t("列出电脑上的 OpenCL 设备（显卡驱动自带 OpenCL，不需要装 CUDA）",
                                  "Lists the OpenCL devices (GPU drivers include OpenCL; CUDA is not needed)",
                                  "Liste les appareils OpenCL (les pilotes GPU incluent OpenCL ; CUDA n'est pas "
                                  "nécessaire)"))
        self.device_box = QComboBox()
        self.device_box.setEnabled(False)
        self.device_box.addItem(t("（先点击检测）", "(click to check first)", "(cliquez d'abord pour vérifier)"))
        self.detect_step.layout().insertWidget(1, self.device_box)
        return self.detect_step

    def detect(self):
        self.detect_step.set("run", lambda: t("正在检测……", "Checking…", "Vérification…"))
        self.run("detect", [self.device_cmd, "--list"],
                 lambda: t("正在检查这台电脑上有没有可以用的显卡……", "Looking for a usable graphics card (GPU)…",
                           "Recherche d'une carte graphique (GPU) utilisable…"))

    def show_devices(self, ev):
        self.devices_ev = ev
        self.devices = ev.get("devices") or []
        self.device_box.clear()
        for d in self.devices:
            kind = "GPU" if d["gpu"] else t("CPU/其他", "CPU/other", "CPU/autre")
            self.device_box.addItem(f"[{d['index']}] {d['name']}  ·  {kind} · {d['units']} "
                                    f"{t('计算单元', 'CUs', 'UC')} · {d['memory_mb'] / 1024:.0f} GB", d["index"])
        if ev.get("default") is not None:
            self.device_box.setCurrentIndex(ev["default"])
        self.device_box.setEnabled(bool(self.devices))
        n = len([d for d in self.devices if d["gpu"]])
        if n:
            self.detect_step.set("ok", lambda: t(f"可用：找到 {n} 块显卡，已自动选中最强的一块",
                                                 f"Available: found {n} GPU(s), the strongest one is selected",
                                                 f"Disponible : {n} GPU trouvé(s), le plus puissant est sélectionné"))
        elif self.devices:
            self.detect_step.set("warn", lambda: t("没有找到显卡，只有 OpenCL CPU 设备：能跑，但非常慢，仅适合测试",
                                                   "No GPU found, only an OpenCL CPU device: it works, but very slowly",
                                                   "Aucun GPU, seulement un appareil OpenCL CPU : cela fonctionne, "
                                                   "mais très lentement"))
        else:
            self.detect_step.set("bad", lambda: t("没有找到任何 OpenCL 设备，请安装或更新显卡驱动",
                                                  "No OpenCL device found. Install or update the graphics driver",
                                                  "Aucun appareil OpenCL trouvé. Installez ou mettez à jour le pilote "
                                                  "graphique"))

    def ev_devices(self, ev):
        self.show_devices(ev)
        devices = ev.get("devices") or []
        gpus = [d for d in devices if d["gpu"]]
        default = devices[ev["default"]]["name"] if ev.get("default") is not None else ""

        def note():
            if gpus:
                lines = [t(f"✓ 找到 {len(gpus)} 块可以用的显卡：", f"✓ Found {len(gpus)} usable graphics card(s):",
                           f"✓ {len(gpus)} carte(s) graphique(s) utilisable(s) :")]
                lines += [f"     · {d['name']}  (" + t("显存", "memory", "mémoire") + f" {d['memory_mb'] / 1024:.0f} GB)"
                          for d in gpus]
                lines.append(t(f"已自动选中最强的一块：{default}。下一步：自我测试。",
                               f"The strongest one is selected: {default}. Next step: the self-test.",
                               f"La plus puissante est sélectionnée : {default}. Étape suivante : l'autotest."))
                return "\n".join(lines)
            if devices:
                return t("⚠ 没有找到显卡，只找到用 CPU 计算的设备。能运行，但非常慢，只适合试一试。",
                         "⚠ No graphics card found, only a CPU-based device. It works, but very slowly: "
                         "fine for trying it out only.",
                         "⚠ Aucune carte graphique, seulement un appareil basé sur le CPU. Cela fonctionne, "
                         "mais très lentement : juste pour essayer.")
            return t("✗ 没有找到可以用的显卡。请安装或更新显卡驱动后再试。",
                     "✗ No usable graphics card found. Install or update the graphics driver and try again.",
                     "✗ Aucune carte graphique utilisable. Installez ou mettez à jour le pilote graphique, "
                     "puis réessayez.")
        self.log.say(note)

    def device_args(self):
        idx = self.device_box.currentData()
        return ["--device", idx] if idx is not None else []

    def has_device(self):
        if self.devices:
            return True
        QMessageBox.information(self, app_name(), t("请先完成第 1 步：检测 GPU 是否可用。",
                                                    "Please do step 1 first: check whether a GPU is available.",
                                                    "Faites d'abord l'étape 1 : vérifier si un GPU est disponible."))
        return False

    def detect_finished(self, got_event):
        if not got_event:
            self.detect_step.set("bad", lambda: t("检测失败：显卡驱动 / OpenCL 不可用",
                                                  "Check failed: graphics driver / OpenCL not available",
                                                  "Échec : pilote graphique / OpenCL indisponible"))
            self.device_box.clear()
            self.device_box.addItem(t("（没有可用设备）", "(no usable device)", "(aucun appareil utilisable)"))
            self.device_box.setEnabled(False)
            self.log.say(lambda: t("✗ 检测失败：这台电脑的显卡驱动不支持 OpenCL，或者没有装显卡驱动。请安装或更新显卡驱动后再试。",
                                   "✗ The check failed: the graphics driver doesn't provide OpenCL, or no driver is "
                                   "installed. Install or update the graphics driver and try again.",
                                   "✗ Échec : le pilote graphique ne fournit pas OpenCL, ou aucun pilote n'est "
                                   "installé. Installez ou mettez à jour le pilote, puis réessayez.") + " " + see_expert())

    def confirm_untested(self):
        return QMessageBox.question(
            self, app_name(),
            t("本次还没有通过自检。自检能确认显卡算出的结果是正确的。\n\n确定跳过自检，直接开始吗？",
              "The self-test has not passed in this session. It confirms that the GPU computes correct "
              "results.\n\nSkip the self-test and start anyway?",
              "L'autotest n'a pas encore réussi dans cette session. Il confirme que le GPU calcule des "
              "résultats corrects.\n\nIgnorer l'autotest et lancer quand même ?"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    # ----- self-test steps, shared -----
    def test_step_name(self, ev):
        return ""

    def ev_test_step(self, ev):
        n, total, ok = ev["n"], ev["total"], ev["ok"]
        self.log.say(lambda: "     " + t(f"第 {n}/{total} 项", f"Check {n}/{total}", f"Vérification {n}/{total}")
                     + " · " + self.test_step_name(ev) + "  " +
                     (t("通过 ✓", "passed ✓", "réussie ✓") if ok else t("没通过 ✗", "failed ✗", "échouée ✗")))

    def say_test_failed(self):
        self.log.say(lambda: t("✗ 自我测试没有通过：计算结果不对。请不要开始正式搜索。",
                               "✗ The self-test failed: the results are wrong. Don't start the real search.",
                               "✗ L'autotest a échoué : les résultats sont faux. Ne lancez pas la vraie "
                               "recherche.") + " " + see_expert())

    def ev_found(self, ev):
        self.found = True
        path = ev.get("path", "")
        if not self.quiet:
            play_fanfare()
        self.log.say(lambda: t(f"★ 找到私钥了！它已保存到文件：{path}\n   请仔细阅读弹出的说明，不要把私钥告诉任何人。",
                               f"★ The key was found! It is saved in: {path}\n   Read the message that opens, and "
                               "never share the key with anyone.",
                               f"★ La clé a été trouvée ! Elle est enregistrée dans : {path}\n   Lisez le message "
                               "qui s'ouvre et ne communiquez jamais la clé à personne."))
        box = QMessageBox(self)
        box.setWindowTitle(app_name())
        box.setIcon(QMessageBox.Information)
        box.setTextFormat(Qt.RichText)
        box.setText(found_html(path))
        box.setStyleSheet("QLabel#qt_msgbox_label { min-width: 560px; }")
        done = box.addButton(t("我已读完", "I have read this", "J'ai lu"), QMessageBox.AcceptRole)
        open_btn = box.addButton(t("打开所在文件夹", "Open the folder", "Ouvrir le dossier"), QMessageBox.ActionRole)
        contact = box.addButton(t("联系作者", "Contact the author", "Contacter l'auteur"), QMessageBox.ActionRole)
        while True:                       # the two action buttons come back to this message
            box.exec()
            if box.clickedButton() is open_btn:
                open_output_folder()
            elif box.clickedButton() is contact:
                FeedbackDialog(self, t(f"你好，我用 BTC Puzzle 找到了 #{self.puzzle} 的私钥，希望你协助我把交易私下提交给矿工。"
                                       "（我没有、也不会在这里写私钥。）",
                                       f"Hello, I found the #{self.puzzle} key with BTC Puzzle and would like your "
                                       "help to submit the transaction privately to a miner. (I have not written, "
                                       "and will not write, the key here.)",
                                       f"Bonjour, j'ai trouvé la clé du n° {self.puzzle} avec BTC Puzzle et "
                                       "j'aimerais votre aide pour soumettre la transaction en privé à un mineur. "
                                       "(Je n'ai pas écrit, et n'écrirai pas, la clé ici.)")).exec()
            if box.clickedButton() is done or box.clickedButton() is None:
                break


# ---------------- #71 brute force ----------------
THREAD_CHOICES = (16384, 32768, 65536, 131072, 262144)
GRP_CHOICES = (128, 256, 512)


class Puzzle71Page(SearchPage):
    puzzle = 71

    def stat_titles(self):
        return (("time", t("运行时间", "Running time", "Durée")),
                ("speed", t("当前速度", "Current speed", "Vitesse actuelle")),
                ("checked", t("累计检查", "Keys checked", "Clés vérifiées")),
                ("odds", t("命中概率（截至目前）", "Odds so far", "Probabilité jusqu'ici")),
                ("gpu", t("GPU 温度", "GPU temperature", "Température GPU")),
                ("check", t("结果抽查", "Spot check", "Contrôle ponctuel")))

    def steps(self):
        return (self.cpu_test, self.detect_step, self.gpu_test, self.bench_step)

    def __init__(self):
        super().__init__(t("#71 暴力破解", "#71 Brute force", "n° 71 · Force brute"),
                         t("地址 1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU · 私钥在 2⁷⁰ 到 2⁷¹ 之间",
                           "address 1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU · key between 2⁷⁰ and 2⁷¹",
                           "adresse 1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU · clé entre 2⁷⁰ et 2⁷¹"))
        self.test_ok = {"cpu": False, "gpu": False}
        c = self.controls

        c.addWidget(label(t("选择计算设备", "Choose the hardware", "Choisir le matériel"), "h3"))
        bar = QFrame(objectName="segmentBar")
        seg = QHBoxLayout(bar)
        seg.setContentsMargins(3, 3, 3, 3)
        seg.setSpacing(3)
        self.cpu_btn = button(t("CPU 处理器", "CPU", "CPU"), "segment")
        self.gpu_btn = button(t("GPU 显卡", "GPU", "GPU"), "segment")
        self.mode_group = QButtonGroup(self)
        for i, b in enumerate((self.cpu_btn, self.gpu_btn)):
            b.setCheckable(True)
            self.mode_group.addButton(b, i)
            seg.addWidget(b)
        c.addWidget(bar)

        self.modes = QStackedWidget()
        self.modes.addWidget(self._cpu_panel())
        self.modes.addWidget(self._gpu_panel())
        c.addWidget(self.modes, 1)
        self.add_run_buttons()
        self.mode_group.idClicked.connect(self.set_mode)
        self.gpu_btn.setChecked(True)
        self.set_mode(1)
        self.set_view(VIEW["mode"])

    def _cpu_panel(self):
        w = QWidget(objectName="plain")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(label(t("纯 Python 实现，多进程并行。比 GPU 慢上千倍，适合没有独立显卡的电脑，"
                              "或者用来理解算法。点“开始搜索”就会直接运行，每 10 秒刷新一次进度。",
                              "Pure Python, one process per core. About 1000× slower than a GPU: for "
                              "computers without a graphics card, or to understand the algorithm. Press "
                              "Start and it runs; progress refreshes every 10 seconds.",
                              "Python pur, un processus par cœur. Environ 1000× plus lent qu'un GPU : pour les "
                              "ordinateurs sans carte graphique, ou pour comprendre l'algorithme. Appuyez sur "
                              "Lancer ; la progression s'actualise toutes les 10 secondes."), "muted", wrap=True))
        row = QHBoxLayout()
        row.addWidget(label(t("使用的 CPU 核心数", "CPU cores to use", "Cœurs CPU utilisés")))
        self.workers = QComboBox()
        for n in range(os.cpu_count() or 1, 0, -1):
            self.workers.addItem(str(n), n)
        self.workers.setToolTip(t("默认使用全部核心；电脑会变卡，可以调小",
                                  "All cores by default; lower it if the computer gets sluggish",
                                  "Tous les cœurs par défaut ; réduisez si l'ordinateur ralentit"))
        row.addStretch(1)
        row.addWidget(self.workers)
        lay.addLayout(row)
        self.cpu_test = Step(t("可选", "Optional", "Facultatif"),
                             t("自检：解开已公开的 #20（几秒钟）", "Self-test: solve the public #20 (seconds)",
                               "Autotest : n° 20 (quelques s)"), self.test_cpu)
        lay.addWidget(self.cpu_test)
        lay.addStretch(1)
        return w

    def _gpu_panel(self):
        w = QWidget(objectName="plain")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(self.make_device_step("①", "brute-gpu"))
        self.gpu_test = Step("②", t("自检（3 项测试，首次需编译约十几秒）", "Self-test (3 checks, first build ~15 s)",
                                    "Autotest (3 vérifications, ~15 s la 1re fois)"),
                             self.test_gpu,
                             t("解开 #20、找到埋在 #71 范围里的测试私钥、跨批次校验；三项都通过才说明显卡算得对",
                               "Solves #20, finds a planted key in the #71 range and checks across batches; "
                               "all three must pass",
                               "Résout le n° 20, retrouve une clé placée dans la plage du n° 71 et vérifie entre "
                               "les lots ; les trois doivent réussir"))
        lay.addWidget(self.gpu_test)
        self.bench_step = Step("③", t("测速：找出最快的设置（约 30 秒）", "Speed test: fastest settings (~30 s)",
                                      "Test de vitesse : meilleurs réglages (~30 s)"),
                               self.bench, t("依次试几组设置（GRP / 线程数），最快的会自动选好",
                                             "Tries several settings (GRP / threads) and selects the fastest",
                                             "Essaie plusieurs réglages (GRP / threads) et sélectionne le plus "
                                             "rapide"))
        lay.addWidget(self.bench_step)
        self.params = QWidget(objectName="plain")      # expert mode only
        params = QGridLayout(self.params)
        params.setContentsMargins(0, 0, 0, 0)
        params.addWidget(label(t("并行线程数", "Threads", "Threads")), 0, 0)
        self.threads_box = QComboBox()
        for n in THREAD_CHOICES:
            self.threads_box.addItem(integer(n), n)
        self.threads_box.setCurrentIndex(THREAD_CHOICES.index(65536))
        params.addWidget(self.threads_box, 0, 1)
        params.addWidget(label(t("GRP（每组私钥数）", "GRP (keys per group)", "GRP (clés par groupe)")), 1, 0)
        self.grp_box = QComboBox()
        for g in GRP_CHOICES:
            self.grp_box.addItem(str(g), g)
        self.grp_box.setCurrentIndex(GRP_CHOICES.index(256))
        params.addWidget(self.grp_box, 1, 1)
        lay.addWidget(self.params)
        lay.addStretch(1)
        return w

    def set_view(self, mode):
        super().set_view(mode)
        self.params.setVisible(mode == "expert")

    @property
    def mode(self):
        return "gpu" if self.modes.currentIndex() == 1 else "cpu"

    def set_mode(self, index):
        self.modes.setCurrentIndex(index)
        self.reset_stats()
        if index == 0:
            self._cpu_na()

    def _cpu_na(self):
        for key in ("gpu", "check"):
            self.stats[key].set("—", lambda: t("CPU 模式不适用", "not used in CPU mode", "sans objet en mode CPU"))

    def set_busy(self, busy):
        super().set_busy(busy)
        for w in (self.cpu_btn, self.gpu_btn, self.workers, self.cpu_test.btn, self.detect_step.btn,
                  self.gpu_test.btn, self.bench_step.btn, self.threads_box, self.grp_box):
            w.setEnabled(not busy)
        self.device_box.setEnabled(not busy and bool(self.devices))

    def snapshot(self):
        snap = super().snapshot()
        snap.update(mode=self.modes.currentIndex(), workers=self.workers.currentIndex(),
                    threads=box_state(self.threads_box), grp=box_state(self.grp_box))
        return snap

    def restore(self, snap):
        (self.cpu_btn, self.gpu_btn)[snap["mode"]].setChecked(True)
        self.set_mode(snap["mode"])
        self.workers.setCurrentIndex(snap["workers"])
        set_box(self.threads_box, snap["threads"])
        set_box(self.grp_box, snap["grp"])
        super().restore(snap)

    # ----- actions -----
    def test_cpu(self):
        self.cpu_test.set("run", lambda: t("正在自检……", "Testing…", "Test en cours…"))
        self.run("test", ["brute-cpu", "--test"],
                 lambda: t("开始自我测试：用 CPU 解开一道已知答案的小题（#20），只要几秒钟……",
                           "Self-test: the CPU solves a small puzzle whose answer is known (#20). It takes a few "
                           "seconds…",
                           "Autotest : le CPU résout une petite énigme dont la réponse est connue (n° 20). Cela "
                           "prend quelques secondes…"))

    def test_gpu(self):
        if self.has_device():
            self.gpu_test.set("run", lambda: t("正在编译内核并自检……", "Building the kernel and testing…",
                                               "Compilation du noyau et test…"))
            self.run("test", ["brute-gpu", "--test", *self.device_args(),
                              "--threads", self.threads_box.currentData(), "--grp", self.grp_box.currentData()],
                     lambda: t("开始自我测试：用 3 道已知答案的题检查显卡算得对不对。第一次要先准备显卡程序，约十几秒……",
                               "Self-test: 3 problems with known answers check that the graphics card computes "
                               "correctly. The first time, preparing the GPU program takes about 15 s…",
                               "Autotest : 3 problèmes à réponse connue vérifient que la carte graphique calcule "
                               "juste. La première fois, la préparation du programme GPU prend environ 15 s…"))

    def bench(self):
        if self.has_device():
            self.bench_step.set("run", lambda: t("正在测速……", "Measuring…", "Mesure…"))
            self.run("bench", ["brute-gpu", "--bench", *self.device_args()],
                     lambda: t("开始测速：依次试几种设置，找出这块显卡上最快的一种……",
                               "Speed test: trying several settings to find the fastest on this graphics card…",
                               "Test de vitesse : essai de plusieurs réglages pour trouver le plus rapide sur "
                               "cette carte graphique…"))

    def start_search(self):
        self.reset_stats()
        if self.mode == "cpu":
            self._cpu_na()
            n = self.workers.currentData()
            self.run("search", ["brute-cpu", "--workers", n],
                     lambda: t(f"正在启动 CPU 搜索（{n} 个核心）……", f"Starting the CPU search ({n} cores)…",
                               f"Démarrage de la recherche CPU ({n} cœurs)…"))
            return
        if not self.has_device() or (not self.test_ok["gpu"] and not self.confirm_untested()):
            return
        self.run("search", ["brute-gpu", *self.device_args(), "--threads", self.threads_box.currentData(),
                            "--grp", self.grp_box.currentData()],
                 lambda: t("正在启动显卡搜索，先准备显卡程序（约十几秒）……",
                           "Starting the GPU search; preparing the GPU program first (about 15 s)…",
                           "Démarrage de la recherche GPU ; préparation du programme GPU (environ 15 s)…"))

    # ----- events -----
    def test_step_name(self, ev):
        return {1: t("解开已公开答案的 #20", "solve #20, whose answer is public", "résoudre le n° 20 (réponse publique)"),
                2: t("找回藏在 #71 范围里的测试私钥", "find a test key hidden in the #71 range",
                     "retrouver une clé de test cachée dans la plage du n° 71"),
                3: t("接着上一批继续算，并抽查结果", "continue from the previous batch and spot-check",
                     "continuer depuis le lot précédent et contrôler")}.get(ev["n"], "")

    def ev_start(self, ev):
        if self.kind != "search":         # brute-cpu --test reports a start too
            return
        self.begin_search_clock()
        self.log.say(lambda: t("▶ 已开始正式搜索 #71。每 10 秒报告一次进度。",
                               "▶ The real search for #71 has started. Progress every 10 seconds.",
                               "▶ La vraie recherche du n° 71 a commencé. Progression toutes les 10 secondes."))

    def ev_progress(self, ev):
        self.last_progress = ev
        sp, avg, checked, space = ev["speed"], ev.get("avg"), ev["checked"], ev["space"]
        elapsed, stats, check = ev.get("elapsed", 0), ev.get("gpu"), ev.get("check")
        self.stats["speed"].set(lambda: num(sp) + per_second(),
                                (lambda: t("平均 ", "average ", "moyenne ") + num(avg) + per_second()) if avg else
                                (lambda: t("私钥 / 秒", "keys per second", "clés par seconde")))
        self.stats["checked"].set(lambda: num(checked), lambda: integer(checked) + t(" 个私钥", " keys", " clés"))
        if checked:
            self.stats["odds"].set(lambda: odds(checked, space)[0], lambda: odds(checked, space)[1])
        gpu = self.mode == "gpu"
        if gpu:
            self.set_gpu_stat(stats)
            if check is not None:
                self.stats["check"].set(
                    lambda: t("正常", "OK", "OK") if check else t("异常！", "FAILED!", "ÉCHEC !"),
                    lambda: t("随机抽一个线程在 CPU 上复算", "one random thread recomputed on the CPU",
                              "un thread au hasard recalculé sur le CPU") if check else
                    t("GPU 算错了：可能过热或超频不稳定", "the GPU computed wrong results: overheating or unstable clocks?",
                      "le GPU a calculé faux : surchauffe ou fréquences instables ?"),
                    style.GREEN if check else style.RED)

        def note():
            parts = [t("已运行 ", "running for ", "en cours depuis ") + duration(elapsed),
                     t("速度 ", "speed ", "vitesse ") + num(sp) + per_second(),
                     t("已检查 ", "checked ", "vérifié ") + num(checked) + t(" 个私钥", " keys", " clés")]
            if gpu and stats:
                parts.append(t("显卡 ", "GPU ", "GPU ") + f"{stats[0]:.0f} °C")
            if gpu and check:
                parts.append(t("抽查正常", "spot check OK", "contrôle OK"))
            text = " · ".join(parts)
            if gpu and check is False:
                text += "\n   " + t("⚠ 抽查发现显卡算错了：可能过热或超频不稳定。建议停止，检查散热后重新自检。",
                                    "⚠ The spot check found a wrong result: overheating or unstable clocks? Stop, "
                                    "check the cooling and run the self-test again.",
                                    "⚠ Le contrôle a trouvé un résultat faux : surchauffe ou fréquences "
                                    "instables ? Arrêtez, vérifiez le refroidissement et refaites l'autotest.")
            return text
        self.log.say(note)

    def summary(self, elapsed, last):
        took = duration(elapsed)
        if not last or not last.get("checked"):
            line = t(f"■ 本次搜索了 {took}，还没来得及报告第一次进度（每 10 秒一次）。",
                     f"■ This search ran for {took}, too short for the first progress report (every 10 s).",
                     f"■ Cette recherche a duré {took}, trop peu pour le premier rapport (toutes les 10 s).")
            numbers = line[2:]
        else:
            checked, space = last["checked"], last["space"]
            share = f"{checked / space * 100:.2e} %"
            numbers = t(f"本次搜索了 <b>{took}</b>，检查了 <b>{num(checked)}</b> 个私钥（{integer(checked)} 个）。"
                        f"#71 一共有约 1.18 × 10²¹ 个可能的私钥，这次覆盖了其中的 {share}。",
                        f"This search ran for <b>{took}</b> and checked <b>{num(checked)}</b> keys "
                        f"({integer(checked)}). #71 has about 1.18 × 10²¹ possible keys; this run covered {share} "
                        "of them.",
                        f"Cette recherche a duré <b>{took}</b> et vérifié <b>{num(checked)}</b> clés "
                        f"({integer(checked)}). Le n° 71 compte environ 1,18 × 10²¹ clés possibles ; ce lancement "
                        f"en a couvert {share}.")
            line = "■ " + t(f"本次搜索：{took}，检查了 {num(checked)} 个私钥。没有找到，这很正常，欢迎随时再来！",
                            f"This search: {took}, {num(checked)} keys checked. No hit, which is perfectly normal. "
                            "Come back any time!",
                            f"Cette recherche : {took}, {num(checked)} clés vérifiées. Pas de résultat, c'est tout à "
                            "fait normal. Revenez quand vous voulez !")
        html = t(f"<h3>这次没有找到私钥，但你完成了一次真正的搜索</h3><p>{numbers}</p>"
                 "<p>命中的机会本来就比买一注彩票中头奖还低得多，没有找到是完全正常的。</p>"
                 "<p>这个软件真正的意义在于学习：你刚刚亲手跑了一遍椭圆曲线、SHA-256 / RIPEMD-160 哈希和并行计算。"
                 "想继续的话，随时可以再来！</p>",
                 f"<h3>No key this time, but you ran a real search</h3><p>{numbers}</p>"
                 "<p>The chance of a hit is far smaller than winning a lottery jackpot with one ticket, so not "
                 "finding it is perfectly normal.</p>"
                 "<p>What this program is really about is learning: you just ran elliptic curves, SHA-256 / "
                 "RIPEMD-160 hashing and parallel computing yourself. Come back any time!</p>",
                 f"<h3>Pas de clé cette fois, mais vous avez mené une vraie recherche</h3><p>{numbers}</p>"
                 "<p>La probabilité de succès est bien plus faible que de gagner le gros lot avec un seul ticket : "
                 "ne pas trouver est tout à fait normal.</p>"
                 "<p>Ce programme sert avant tout à apprendre : vous venez de faire tourner vous-même des courbes "
                 "elliptiques, les hachages SHA-256 / RIPEMD-160 et du calcul parallèle. Revenez quand vous "
                 "voulez !</p>")
        return line.replace("<b>", "").replace("</b>", ""), html

    def raw_summary(self, elapsed, last):
        checked = last["checked"] if last else 0
        return f"■ Summary: ran {duration(elapsed)}, checked {checked:,} keys, no hit."

    def ev_test(self, ev):
        mode = self.mode
        step = self.cpu_test if mode == "cpu" else self.gpu_test
        self.test_ok[mode] = bool(ev["ok"])
        if ev["ok"]:
            step.set("ok", lambda: t("自检通过，可以开始搜索", "Self-test passed, ready to search",
                                     "Autotest réussi, prêt pour la recherche"))
            self.log.say(lambda: t("✓ 自我测试通过：CPU 解开了 #20，计算正确。可以开始搜索了。",
                                   "✓ Self-test passed: the CPU solved #20 correctly. You can start the search.",
                                   "✓ Autotest réussi : le CPU a bien résolu le n° 20. Vous pouvez lancer la "
                                   "recherche.") if mode == "cpu" else
                         t("✓ 自我测试通过：3 项检查全部正确，显卡算得对。下一步：测速（可选），然后开始搜索。",
                           "✓ Self-test passed: all 3 checks are correct, the graphics card computes right. "
                           "Next: the speed test (optional), then start the search.",
                           "✓ Autotest réussi : les 3 vérifications sont justes, la carte graphique calcule "
                           "correctement. Ensuite : le test de vitesse (facultatif), puis la recherche."))
        else:
            step.set("bad", lambda: t("自检失败！不要开始真实搜索", "Self-test FAILED! Don't start the search",
                                      "Autotest ÉCHOUÉ ! Ne lancez pas la recherche"))
            self.say_test_failed()

    def ev_bench_plan(self, ev):
        self.bench_tries = []
        n, s = ev["trials"], ev["seconds"]
        self.log.say(lambda: t(f"一共要试 {n} 种设置，每种约 {s:.0f} 秒：",
                               f"{n} settings to try, about {s:.0f} s each:",
                               f"{n} réglages à essayer, environ {s:.0f} s chacun :"))

    def ev_bench_try(self, ev):
        self.bench_tries.append(ev)
        i = len(self.bench_tries)
        grp, th, sp = ev["grp"], ev["threads"], ev["speed"]
        self.log.say(lambda: "     " + t(f"设置 {i}", f"Setting {i}", f"Réglage {i}") +
                     t(f"（分组 {grp} · 线程 {integer(th)}）", f" (group {grp} · {integer(th)} threads)",
                       f" (groupe {grp} · {integer(th)} threads)") + "  →  " +
                     (num(sp) + per_second() if sp else t("这种设置不能用，跳过", "doesn't work here, skipped",
                                                          "ne fonctionne pas ici, ignoré")))

    def ev_bench(self, ev):
        for box, value, text in ((self.threads_box, ev["threads"], integer(ev["threads"])),
                                 (self.grp_box, ev["grp"], str(ev["grp"]))):
            i = box.findData(value)
            if i < 0:
                box.addItem(text, value)
                i = box.count() - 1
            box.setCurrentIndex(i)
        g, th, sp = ev["grp"], ev["threads"], ev["speed"]
        best = next((i for i, tr in enumerate(self.bench_tries, 1)
                     if tr["grp"] == g and tr["threads"] == th), None)
        n = len(self.bench_tries)
        self.bench_step.set("ok", lambda: t(f"最快：分组 {g} · 线程 {integer(th)}，约 {num(sp)} 个/秒（已自动选好）",
                                            f"Fastest: group {g} · {integer(th)} threads, about {num(sp)} keys/s "
                                            "(selected)",
                                            f"Le plus rapide : groupe {g} · {integer(th)} threads, environ "
                                            f"{num(sp)} clés/s (sélectionné)"))
        self.log.say(lambda: t(f"✓ 测速完成：试了 {n} 种设置，最快的是设置 {best}，每秒约 {num(sp)} 个私钥。"
                               "已经自动帮你选好了，可以开始搜索。",
                               f"✓ Speed test done: {n} settings tried, the fastest is setting {best}, about "
                               f"{num(sp)} keys per second. It is selected for you: you can start the search.",
                               f"✓ Test de vitesse terminé : {n} réglages essayés, le plus rapide est le réglage "
                               f"{best}, environ {num(sp)} clés par seconde. Il est sélectionné : vous pouvez "
                               "lancer la recherche."))

    def finished(self, kind, code, stopped, got_event):
        if kind == "detect":
            self.detect_finished(got_event)
        elif kind == "test" and not got_event:
            step = self.cpu_test if self.mode == "cpu" else self.gpu_test
            step.set("bad", failed(stopped, lambda: t("自检没有完成", "the self-test did not finish",
                                                      "l'autotest n'a pas abouti")))
        elif kind == "bench" and not got_event:
            self.bench_step.set("bad", failed(stopped, lambda: t("测速失败", "the speed test failed",
                                                                 "le test de vitesse a échoué")))
        elif kind == "search" and code and not stopped:
            self.search_crashed()


# ---------------- #140 kangaroo ----------------
class Puzzle140Page(SearchPage):
    puzzle = 140

    def stat_titles(self):
        return (("time", t("运行时间", "Running time", "Durée")),
                ("speed", t("跳跃速度", "Jump speed", "Vitesse des sauts")),
                ("jumps", t("本次累计跳跃", "Jumps this run", "Sauts (ce lancement)")),
                ("pct", t("占期望工作量", "Share of expected work", "Part du travail attendu")),
                ("dps", t("已保存的区分点（DP）", "Distinguished points saved", "Points distingués enregistrés")),
                ("gpu", t("GPU 温度", "GPU temperature", "Température GPU")))

    def steps(self):
        return (self.detect_step, self.test_step, self.bench_step)

    def __init__(self):
        super().__init__(t("#140 袋鼠算法", "#140 Kangaroo", "n° 140 · Kangourou"),
                         t("地址 1QKBaU6WAeycb3DbKbLBkX7vJiaS8r42Xo · 公钥已公开",
                           "address 1QKBaU6WAeycb3DbKbLBkX7vJiaS8r42Xo · public key known",
                           "adresse 1QKBaU6WAeycb3DbKbLBkX7vJiaS8r42Xo · clé publique connue"))
        self.test_ok = False
        c = self.controls
        c.addWidget(label(t("一半袋鼠从已知位置出发（驯服），一半从目标公钥出发（野生）。两群袋鼠落到同一个"
                            "“区分点”时就能算出私钥。区分点会存到硬盘，关掉程序再打开会自动接着跑。",
                            "Half of the kangaroos start from known points (tame), half from the target "
                            "public key (wild). When a tame and a wild one land on the same distinguished "
                            "point, the key follows. Those points are saved to disk, so the search resumes "
                            "after a restart.",
                            "La moitié des kangourous part de points connus (apprivoisés), l'autre de la clé "
                            "publique cible (sauvages). Quand un apprivoisé et un sauvage tombent sur le même "
                            "point distingué, on obtient la clé. Ces points sont enregistrés sur le disque : la "
                            "recherche reprend après un redémarrage."), "muted", wrap=True))
        c.addWidget(self.make_device_step("①", "kangaroo"))
        self.test_step = Step("②", t("自检：解开 28 / 36 位范围里的测试私钥", "Self-test: solve planted 28- / 36-bit keys",
                                     "Autotest : retrouver des clés de 28 / 36 bits"),
                              self.test, t("在小范围里埋一个已知私钥，用同样的代码把它找出来",
                                           "Plants a known key in a small range and finds it with the same code",
                                           "Place une clé connue dans une petite plage et la retrouve avec le "
                                           "même code"))
        c.addWidget(self.test_step)
        self.bench_step = Step("③", t("测速（约 5 秒）", "Speed test (~5 s)", "Test de vitesse (~5 s)"), self.bench)
        c.addWidget(self.bench_step)
        self.store_label = label("", "muted", wrap=True, rich=True)
        c.addWidget(self.store_label)
        c.addStretch(1)
        self.add_run_buttons()
        self.refresh_store()

    def refresh_store(self):
        if DP_STORE_140.exists() and DP_STORE_140.stat().st_size >= DP_HEADER:
            n = integer((DP_STORE_140.stat().st_size - DP_HEADER) // DP_RECORD)
            self.store_label.setText(style.dot("ok", t(f"已有进度：{n} 个区分点，开始后自动续跑",
                                                       f"Saved progress: {n} distinguished points, resumed on start",
                                                       f"Progression enregistrée : {n} points distingués, reprise "
                                                       "au lancement"))
                                     + f"<br><small>{DP_STORE_140}</small>")
            self.start_btn.setText(t("继续搜索", "Resume search", "Reprendre la recherche"))
        else:
            self.store_label.setText(style.dot("idle", t("还没有进度文件，第一次运行时创建",
                                                         "No progress file yet; created on the first run",
                                                         "Pas encore de fichier de progression ; créé au premier "
                                                         "lancement"))
                                     + f"<br><small>{DP_STORE_140}</small>")
            self.start_btn.setText(t("开始搜索", "Start search", "Lancer la recherche"))

    def set_busy(self, busy):
        super().set_busy(busy)
        for w in (self.detect_step.btn, self.test_step.btn, self.bench_step.btn):
            w.setEnabled(not busy)
        self.device_box.setEnabled(not busy and bool(self.devices))

    def test(self):
        if self.has_device():
            self.test_step.set("run", lambda: t("正在编译内核并自检……", "Building the kernel and testing…",
                                                "Compilation du noyau et test…"))
            self.run("test", ["kangaroo", "--test", *self.device_args()],
                     lambda: t("开始自我测试：把已知答案藏进 2 道小题，看袋鼠算法能不能找回来。第一次要先准备显卡程序，约十几秒……",
                               "Self-test: 2 small problems hide a known answer; the kangaroos must find it. The "
                               "first time, preparing the GPU program takes about 15 s…",
                               "Autotest : 2 petits problèmes cachent une réponse connue ; les kangourous doivent "
                               "la retrouver. La première fois, la préparation prend environ 15 s…"))

    def bench(self):
        if self.has_device():
            self.bench_step.set("run", lambda: t("正在测速……", "Measuring…", "Mesure…"))
            self.run("bench", ["kangaroo", "--bench", *self.device_args()],
                     lambda: t("开始测速，大约 5 秒……", "Speed test, about 5 seconds…",
                               "Test de vitesse, environ 5 secondes…"))

    def start_search(self):
        if not self.has_device() or (not self.test_ok and not self.confirm_untested()):
            return
        self.reset_stats()
        self.run("search", ["kangaroo", *self.device_args()],
                 lambda: t("正在启动袋鼠搜索，先准备显卡程序（约十几秒）……",
                           "Starting the kangaroo search; preparing the GPU program first (about 15 s)…",
                           "Démarrage de la recherche kangourou ; préparation du programme GPU (environ 15 s)…"))

    def test_step_name(self, ev):
        bits = ev.get("bits", "?")
        return t(f"解开一道 {bits} 位的测试题", f"solve a {bits}-bit test problem", f"résoudre un problème de {bits} bits")

    def ev_start(self, ev):
        self.begin_search_clock()
        loaded, resumed = ev["loaded"], ev["resumed"]
        self.stats["dps"].set(lambda: integer(loaded),
                              lambda: t("从上次进度续跑", "resumed from saved progress", "reprise de la progression")
                              if resumed else t("新建的进度文件", "new progress file", "nouveau fichier"))
        self.log.say(lambda: (t(f"▶ 已开始搜索 #140，接着上次的进度（已有 {integer(loaded)} 个区分点）。",
                                f"▶ The search for #140 has started, resuming saved progress ({integer(loaded)} "
                                "distinguished points).",
                                f"▶ La recherche du n° 140 a commencé, reprise de la progression ({integer(loaded)} "
                                "points distingués).") if resumed else
                              t("▶ 已开始搜索 #140。这是第一次运行，已新建进度文件。",
                                "▶ The search for #140 has started. First run: a new progress file was created.",
                                "▶ La recherche du n° 140 a commencé. Premier lancement : un nouveau fichier de "
                                "progression a été créé."))
                     + " " + t("每 10 秒报告一次进度。", "Progress every 10 seconds.",
                               "Progression toutes les 10 secondes."))

    def ev_progress(self, ev):
        self.last_progress = ev
        sp, jumps, expected, dps = ev["speed"], ev["jumps"], ev["expected"], ev["dps"]
        elapsed, stats = ev.get("elapsed", 0), ev.get("gpu")
        pct = f"{jumps / expected * 100:.2e} %"
        self.stats["speed"].set(lambda: num(sp) + t(" 次/秒", " /s", " /s"),
                                lambda: t("跳跃 / 秒", "jumps per second", "sauts par seconde"))
        self.stats["jumps"].set(lambda: num(jumps), lambda: t("期望总量约 ", "expected total about ",
                                                              "total attendu environ ") + num(expected))
        self.stats["pct"].set(pct, lambda: t("期望工作量 2·√(2¹³⁹)", "expected work 2·√(2¹³⁹)", "travail attendu 2·√(2¹³⁹)"))
        self.stats["dps"].set(lambda: integer(dps), lambda: t("已写入进度文件", "written to the progress file",
                                                              "écrits dans le fichier de progression"))
        self.set_gpu_stat(stats)

        def note():
            parts = [t("已运行 ", "running for ", "en cours depuis ") + duration(elapsed),
                     t("每秒 ", "", "") + num(sp) + t(" 次跳跃", " jumps/s", " sauts/s"),
                     t("完成了期望工作量的 ", "done ", "fait ") + pct + t("", " of the expected work", " du travail attendu"),
                     t("已保存 ", "", "") + integer(dps) + t(" 个区分点", " points saved", " points enregistrés")]
            if stats:
                parts.append(t("显卡 ", "GPU ", "GPU ") + f"{stats[0]:.0f} °C")
            return " · ".join(parts)
        self.log.say(note)

    def summary(self, elapsed, last):
        took = duration(elapsed)
        if not last:
            numbers = t(f"本次运行了 <b>{took}</b>，还没来得及报告第一次进度（每 10 秒一次）。",
                        f"This run lasted <b>{took}</b>, too short for the first progress report (every 10 s).",
                        f"Ce lancement a duré <b>{took}</b>, trop peu pour le premier rapport (toutes les 10 s).")
            line = "■ " + numbers
        else:
            jumps, dps, expected = last["jumps"], last["dps"], last["expected"]
            share = f"{jumps / expected * 100:.2e} %"
            numbers = t(f"本次运行了 <b>{took}</b>，袋鼠跳了 <b>{num(jumps)}</b> 次，进度文件里已有 "
                        f"<b>{integer(dps)}</b> 个区分点。这次完成了期望工作量（约 {num(expected)} 次跳跃）的 {share}。",
                        f"This run lasted <b>{took}</b>: <b>{num(jumps)}</b> kangaroo jumps, and the progress file "
                        f"now holds <b>{integer(dps)}</b> distinguished points. This run did {share} of the "
                        f"expected work (about {num(expected)} jumps).",
                        f"Ce lancement a duré <b>{took}</b> : <b>{num(jumps)}</b> sauts de kangourou, et le fichier "
                        f"de progression contient <b>{integer(dps)}</b> points distingués. Il a accompli {share} du "
                        f"travail attendu (environ {num(expected)} sauts).")
            line = "■ " + t(f"本次运行：{took}，跳跃 {num(jumps)} 次，已保存 {integer(dps)} 个区分点。进度已保存，下次接着跑！",
                            f"This run: {took}, {num(jumps)} jumps, {integer(dps)} points saved. Progress is kept "
                            "for next time!",
                            f"Ce lancement : {took}, {num(jumps)} sauts, {integer(dps)} points enregistrés. La "
                            "progression est conservée pour la prochaine fois !")
        html = t(f"<h3>这次没有解开 #140，但每一次运行都算数</h3><p>{numbers}</p>"
                 "<p>袋鼠算法和 #71 不同：区分点会保存在硬盘上，下次打开会接着跑，每一次运行都在为最终结果积累。"
                 "当然，期望工作量极其巨大，解开它的概率依然非常低。</p>"
                 "<p>这个软件真正的意义在于学习：你刚刚亲手运行了 Pollard 袋鼠算法和 GPU 上的椭圆曲线运算。"
                 "想继续的话，随时可以再来！</p>",
                 f"<h3>#140 isn't solved yet, but every run counts</h3><p>{numbers}</p>"
                 "<p>Unlike #71, the kangaroo search keeps its distinguished points on disk and resumes next time, "
                 "so every run adds to the final result. Still, the expected work is enormous and the chance of "
                 "solving it remains very low.</p>"
                 "<p>What this program is really about is learning: you just ran Pollard's kangaroo algorithm and "
                 "elliptic-curve arithmetic on a GPU yourself. Come back any time!</p>",
                 f"<h3>Le n° 140 n'est pas encore résolu, mais chaque lancement compte</h3><p>{numbers}</p>"
                 "<p>Contrairement au n° 71, la recherche kangourou garde ses points distingués sur le disque et "
                 "reprend la prochaine fois : chaque lancement s'ajoute au résultat final. Le travail attendu reste "
                 "toutefois énorme et la probabilité de réussir très faible.</p>"
                 "<p>Ce programme sert avant tout à apprendre : vous venez de faire tourner vous-même l'algorithme "
                 "du kangourou de Pollard et de l'arithmétique sur courbe elliptique sur GPU. Revenez quand vous "
                 "voulez !</p>")
        return line.replace("<b>", "").replace("</b>", ""), html

    def raw_summary(self, elapsed, last):
        jumps, dps = (last["jumps"], last["dps"]) if last else (0, 0)
        return f"■ Summary: ran {duration(elapsed)}, {jumps:,} jumps, {dps:,} distinguished points saved."

    def ev_test(self, ev):
        self.test_ok = bool(ev["ok"])
        if ev["ok"]:
            self.test_step.set("ok", lambda: t("自检通过，袋鼠算法工作正常", "Self-test passed, the kangaroo code works",
                                               "Autotest réussi, le code kangourou fonctionne"))
            self.log.say(lambda: t("✓ 自我测试通过：袋鼠算法解开了 2 道测试题，工作正常。可以开始搜索了。",
                                   "✓ Self-test passed: the kangaroos solved both test problems. You can start the "
                                   "search.",
                                   "✓ Autotest réussi : les kangourous ont résolu les 2 problèmes de test. Vous "
                                   "pouvez lancer la recherche."))
        else:
            self.test_step.set("bad", lambda: t("自检失败！", "Self-test FAILED!", "Autotest ÉCHOUÉ !"))
            self.say_test_failed()

    def ev_bench(self, ev):
        sp = ev["speed"]
        years = 2 ** 70.5 / sp / 86400 / 365
        self.bench_step.set("ok", lambda: t(f"约 {num(sp)} 次跳跃/秒 → 期望约 {num(years)} 年",
                                            f"about {num(sp)} jumps/s → about {num(years)} years expected",
                                            f"environ {num(sp)} sauts/s → environ {num(years)} ans attendus"))
        self.log.say(lambda: t(f"✓ 测速完成：每秒约 {num(sp)} 次跳跃。按这个速度，平均要约 {num(years)} 年才能解开，"
                               "所以 #140 靠的是坚持，不是运气。",
                               f"✓ Speed test done: about {num(sp)} jumps per second. At this speed it takes about "
                               f"{num(years)} years on average, so #140 is about persistence, not luck.",
                               f"✓ Test de vitesse terminé : environ {num(sp)} sauts par seconde. À cette vitesse, "
                               f"il faut environ {num(years)} ans en moyenne : le n° 140 demande de la persévérance, "
                               "pas de la chance."))

    def finished(self, kind, code, stopped, got_event):
        if kind == "detect":
            self.detect_finished(got_event)
        elif kind == "test" and not got_event:
            self.test_step.set("bad", failed(stopped, lambda: t("自检没有完成", "the self-test did not finish",
                                                                "l'autotest n'a pas abouti")))
        elif kind == "bench" and not got_event:
            self.bench_step.set("bad", failed(stopped, lambda: t("测速失败", "the speed test failed",
                                                                 "le test de vitesse a échoué")))
        elif kind == "search":
            self.refresh_store()
            if code and not stopped:
                self.search_crashed()


# ---------------- main window ----------------
class PrizeChecker(QObject):
    done = Signal(object)        # emitted from the worker thread, delivered in the GUI thread


class MainWindow(QMainWindow):
    def __init__(self, theme="day", mode="beginner"):
        super().__init__()
        self.setWindowIcon(QIcon(style.icon_pixmap()))
        self.resize(1200, 840)
        self.setMinimumSize(1060, 760)
        self.translator = None
        VIEW["mode"] = mode
        self.prize_checker = PrizeChecker(self)
        self.prize_checker.done.connect(self.prizes_checked)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._top_bar(theme, mode))
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.apply_language()
        self.build(0)

    # ----- top bar: beginner / expert, language menu, day / night switch -----
    def _top_bar(self, theme, mode):
        bar = QWidget(objectName="topbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(32, 14, 32, 6)
        lay.setSpacing(8)
        lay.addStretch(1)

        seg = QFrame(objectName="segmentBar")
        seg_lay = QHBoxLayout(seg)
        seg_lay.setContentsMargins(2, 2, 2, 2)
        seg_lay.setSpacing(2)
        self.view_group = QButtonGroup(self)
        self.view_buttons = []
        for i, name in enumerate(i18n.MODES):
            b = button("", "segment")
            b.setCheckable(True)
            b.setChecked(name == mode)
            self.view_group.addButton(b, i)
            self.view_buttons.append(b)
            seg_lay.addWidget(b)
        self.view_group.idClicked.connect(lambda i: self.set_view(i18n.MODES[i]))
        lay.addWidget(seg)
        lay.addSpacing(10)

        self.lang_box = QComboBox(objectName="langBox")
        for code, name in LANGS.items():
            self.lang_box.addItem(name, code)
        self.lang_box.setCurrentIndex(list(LANGS).index(language()))
        self.lang_box.currentIndexChanged.connect(lambda i: self.switch_language(self.lang_box.itemData(i)))
        lay.addWidget(self.lang_box)
        lay.addSpacing(10)
        self.theme_switch = ThemeSwitch()
        self.theme_switch.set_night(theme == "night")
        self.theme_switch.toggled.connect(lambda on: self.set_theme("night" if on else "day"))
        lay.addWidget(self.theme_switch)
        return bar

    def build(self, index):
        """(Re)create every page in the current language and show page ``index``."""
        while self.stack.count():
            old = self.stack.widget(0)
            self.stack.removeWidget(old)
            old.deleteLater()
        self.home, self.story, self.choose = HomePage(), StoryPage(), ChoosePage()
        self.p71, self.p140 = Puzzle71Page(), Puzzle140Page()
        for page in (self.home, self.story, self.choose, self.p71, self.p140):
            self.stack.addWidget(page)
        show = self.stack.setCurrentWidget
        self.home.story.connect(lambda: show(self.story))
        self.home.choose.connect(lambda: show(self.choose))
        self.home.quit.connect(self.close)
        self.home.message.connect(lambda: FeedbackDialog(self).exec())
        self.home.donate.connect(lambda: DonateDialog(self).exec())
        self.story.back.connect(lambda: show(self.home))
        self.story.choose.connect(lambda: show(self.choose))
        self.choose.back.connect(lambda: show(self.home))
        self.choose.open71.connect(lambda: show(self.p71))
        self.choose.open140.connect(lambda: show(self.p140))
        self.choose.check.connect(self.check_prizes)
        for page in (self.p71, self.p140):
            page.back.connect(lambda: show(self.choose))
        self.stack.setCurrentIndex(index)

    def apply_language(self):
        app = QApplication.instance()
        if self.translator:
            app.removeTranslator(self.translator)
            self.translator = None
        name = QT_TRANSLATIONS.get(language())       # standard buttons: Yes/No -> 是/否, Oui/Non ...
        if name:
            tr = QTranslator(app)
            if tr.load(name, str(Path(PySide6.__file__).resolve().parent / "translations")):
                app.installTranslator(tr)
                self.translator = tr
        self.setWindowTitle(app_name())
        self.theme_switch.setToolTip(t("白天 / 夜间", "Day / night", "Jour / nuit"))
        texts = ((t("新手模式", "Beginner", "Débutant"),
                  t("用简单的话说明每一步", "Explains each step in plain words", "Explique chaque étape simplement")),
                 (t("专业模式", "Expert", "Expert"),
                  t("显示程序的原始输出（英文）和全部参数", "Shows the program's raw output (English) and all settings",
                    "Affiche la sortie brute du programme (en anglais) et tous les réglages")))
        for b, (text, tip) in zip(self.view_buttons, texts):
            b.setText(text)
            b.setToolTip(tip)

    def switch_language(self, code):
        """Rebuild the pages in the new language; the search pages hand their state to their new copies."""
        if code == language():
            return
        snaps = (self.p71.snapshot(), self.p140.snapshot())
        i18n.set_language(code)
        self.apply_language()
        self.build(self.stack.currentIndex())
        self.p71.restore(snaps[0])
        self.p140.restore(snaps[1])

    def check_prizes(self):
        """Look the two addresses up in a background thread; the window stays responsive."""
        if PRIZE["busy"]:
            return
        PRIZE["busy"] = True
        self.choose.show_prize()

        def work():
            result = {}
            for n in (71, 140):
                try:
                    result[n] = chain.balance(PUZZLES[n].address)
                except chain.ChainError as e:
                    result[n] = e
            self.prize_checker.done.emit(result)
        threading.Thread(target=work, daemon=True).start()

    def prizes_checked(self, result):
        PRIZE.update(busy=False, result=result)
        self.choose.show_prize()

    def set_view(self, mode):
        VIEW["mode"] = mode
        i18n.save_mode(mode)
        for page in (self.p71, self.p140):
            page.set_view(mode)

    def set_theme(self, name):
        """Swap the style sheet only: pages keep their state, a running search keeps running."""
        style.set_theme(name)
        i18n.save_theme(name)
        QApplication.instance().setStyleSheet(style.qss())
        self.story.refresh()

    def closeEvent(self, event):
        running = [p.task for p in (self.p71, self.p140) if p.task.running]
        if running:
            answer = QMessageBox.question(self, app_name(), t("还有任务在运行。停止它并退出吗？",
                                                              "A task is still running. Stop it and quit?",
                                                              "Une tâche est en cours. L'arrêter et quitter ?"),
                                          QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            for page in (self.p71, self.p140):
                page.quiet = True             # no summary dialog while the window closes
            for task in running:
                task.stop()
            deadline = time.monotonic() + 8
            while any(task.running for task in running) and time.monotonic() < deadline:
                QApplication.processEvents()
                time.sleep(0.05)
            for task in running:
                task.kill()
        event.accept()


_APP_MUTEX = None


def main(argv=None, prog=None):
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("btcpuzzle.desktop")   # own taskbar icon
            # Held until the process exits: the installer / uninstaller see it (AppMutex in installer.iss)
            # and ask the user to close the app first.
            global _APP_MUTEX
            _APP_MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "BTCPuzzle.AppMutex")
        except (AttributeError, OSError):
            pass
    app = QApplication.instance() or QApplication(sys.argv[:1])
    theme = i18n.load()
    style.set_theme(theme)
    app.setStyleSheet(style.qss())
    win = MainWindow(theme, i18n.load_mode())
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
