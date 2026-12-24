"""'Tip the author': the author's Solana address (SOL or USDC) with its QR code. Entirely voluntary."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import style
from .i18n import t

# The author's Solana wallet. assets/solana_qr.png encodes exactly this text (checked when it was added).
SOLANA_ADDRESS = "6Uh6YXj1VqJuDPhCnDoQzwVaJqnAvgSED9iCSX3Geii6"
QR_IMAGE = Path(__file__).resolve().parent / "assets" / "solana_qr.png"


class DonateDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        title_text = t("打赏作者", "Tip the author", "Soutenir l'auteur")
        self.setWindowTitle(title_text)
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 22)
        lay.setSpacing(14)

        title = QLabel(title_text)
        title.setObjectName("pageTitle")
        lay.addWidget(title)
        text = QLabel(t("本软件免费、开源。如果它对你有帮助，欢迎在 Solana 链上打赏 SOL 或 USDC。<br>"
                        "完全自愿：打不打赏，都不影响任何功能。",
                        "This program is free and open source. If it helped you, you're welcome to tip SOL or "
                        "USDC on Solana.<br>Entirely voluntary: tipping changes nothing in the program.",
                        "Ce programme est gratuit et open source. S'il vous a été utile, vous pouvez envoyer "
                        "des SOL ou des USDC sur Solana.<br>Entièrement facultatif : cela ne change rien au "
                        "programme."))
        text.setObjectName("muted")
        text.setTextFormat(Qt.RichText)
        text.setWordWrap(True)
        lay.addWidget(text)

        qr = QLabel()
        pix = QPixmap(str(QR_IMAGE))
        if not pix.isNull():               # white background keeps the code scannable in the night theme
            qr.setPixmap(pix.scaled(200, 200, Qt.KeepAspectRatio, Qt.FastTransformation))
            qr.setStyleSheet("background: white; border-radius: 12px; padding: 10px;")
        lay.addWidget(qr, 0, Qt.AlignHCenter)

        net = QLabel(t("Solana 地址（SOL / USDC）", "Solana address (SOL / USDC)", "Adresse Solana (SOL / USDC)"))
        net.setObjectName("eyebrow")
        lay.addWidget(net, 0, Qt.AlignHCenter)
        address = QLabel(SOLANA_ADDRESS)
        address.setTextInteractionFlags(Qt.TextSelectableByMouse)
        address.setStyleSheet('font-family: "Cascadia Mono", Consolas, monospace; font-size: 14px;')
        lay.addWidget(address, 0, Qt.AlignHCenter)
        self.copy_btn = QPushButton(t("复制地址", "Copy address", "Copier l'adresse"))
        self.copy_btn.setObjectName("secondary")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy)
        lay.addWidget(self.copy_btn, 0, Qt.AlignHCenter)

        start, end = SOLANA_ADDRESS[:4], SOLANA_ADDRESS[-5:]
        note = QLabel(t(f"<b>只支持 Solana 网络。</b><br>"
                        f"· 可以转 SOL，或 Solana 上的 USDC。<br>"
                        f"· 从交易所提现时，网络请选 <b>Solana</b>，不要选 Ethereum（ERC-20）、Tron（TRC-20）"
                        f"等其他网络，否则资金会丢失。<br>"
                        f"· 转账前请核对地址的开头和结尾：<b>{start}…{end}</b>",
                        f"<b>Solana network only.</b><br>"
                        f"· Send SOL, or USDC on Solana.<br>"
                        f"· When withdrawing from an exchange, choose the <b>Solana</b> network, not Ethereum "
                        f"(ERC-20), Tron (TRC-20) or any other: the funds would be lost.<br>"
                        f"· Before sending, check the start and end of the address: <b>{start}…{end}</b>",
                        f"<b>Réseau Solana uniquement.</b><br>"
                        f"· Envoyez des SOL, ou des USDC sur Solana.<br>"
                        f"· Depuis une plateforme d'échange, choisissez le réseau <b>Solana</b>, pas Ethereum "
                        f"(ERC-20), Tron (TRC-20) ni un autre : les fonds seraient perdus.<br>"
                        f"· Avant d'envoyer, vérifiez le début et la fin de l'adresse : <b>{start}…{end}</b>"))
        note.setTextFormat(Qt.RichText)
        note.setWordWrap(True)
        note.setObjectName("muted")
        lay.addWidget(note)

        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton(t("关闭", "Close", "Fermer"))
        close.setObjectName("primary")
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)

    def _copy(self):
        QGuiApplication.clipboard().setText(SOLANA_ADDRESS)
        self.copy_btn.setText(t("已复制 ✓", "Copied ✓", "Copiée ✓"))
        QTimer.singleShot(2000, self, lambda: self.copy_btn.setText(t("复制地址", "Copy address", "Copier l'adresse")))
