"""The "Message the author" form."""

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout)

from .. import feedback
from . import style
from .i18n import language, t


class _Sender(QObject):
    done = Signal(str, str)        # ticket id or "", error code or ""

    def start(self, *fields):
        threading.Thread(target=self._run, args=fields, daemon=True).start()

    def _run(self, name, email, phone, message, lang):
        try:
            self.done.emit(feedback.send(name, email, phone, message, lang), "")
        except feedback.SendError as e:
            self.done.emit("", e.code)
        except Exception:                      # never let a thread die silently
            self.done.emit("", "network")


class FeedbackDialog(QDialog):
    def __init__(self, parent=None, message=""):
        super().__init__(parent)
        title_text = t("给作者留言", "Message the author", "Écrire à l'auteur")
        self.setWindowTitle(title_text)
        self.setMinimumWidth(580)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(14)
        title = QLabel(title_text)
        title.setObjectName("pageTitle")
        lay.addWidget(title)
        intro = QLabel(t("意见、建议、发现的问题都欢迎。作者会通过你留的 Email 回复你。",
                         "Ideas, suggestions and bug reports are all welcome. The author will reply "
                         "to the e-mail address you enter.",
                         "Idées, suggestions et rapports de bugs sont les bienvenus. L'auteur vous répondra "
                         "à l'adresse e-mail indiquée."))
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.name = QLineEdit(maxLength=feedback.LIMITS["name"])
        self.email = QLineEdit(maxLength=feedback.LIMITS["email"])
        self.email.setPlaceholderText("name@example.com")
        self.phone = QLineEdit(maxLength=feedback.LIMITS["phone"])
        self.phone.setPlaceholderText(t("可不填", "optional", "facultatif"))
        self.message = QPlainTextEdit()
        self.message.setMinimumHeight(150)
        self.message.setPlaceholderText(t("想对作者说的话……", "Your message…", "Votre message…"))
        self.message.setStyleSheet(
            f"QPlainTextEdit {{ font-family: {style.FONT}; font-size: 14px; background: {style.PANEL};"
            f" color: {style.TEXT}; border: 1px solid {style.THEMES[style.theme]['INPUT_BORDER']};"
            f" border-radius: 10px; }} QPlainTextEdit:focus {{ border-color: {style.ACCENT}; }}")
        self.message.setPlainText(message)
        self.counter = QLabel()
        self.counter.setObjectName("muted")
        self.message.textChanged.connect(self._count)
        form.addRow(t("名字 *", "Name *", "Nom *"), self.name)
        form.addRow("Email *", self.email)
        form.addRow(t("电话", "Phone", "Téléphone"), self.phone)
        form.addRow(t("留言 *", "Message *", "Message *"), self.message)
        form.addRow("", self.counter)
        lay.addLayout(form)

        privacy = QLabel(t(
            "隐私说明：你填写的内容只用于作者回复你。它会通过加密连接（HTTPS），经作者在 Google 上部署的转发服务"
            "发送到作者的邮箱，不会公开。同时会附上软件版本和系统版本，并在本机保存一份副本：",
            "Privacy: what you enter is used only so that the author can reply to you. It is sent over an "
            "encrypted connection (HTTPS), through a relay the author runs on Google, to the author's mailbox, "
            "and is never made public. The app version and OS version are included, and a copy is kept on "
            "this computer in:",
            "Confidentialité : vos informations servent uniquement à ce que l'auteur puisse vous répondre. "
            "Elles sont envoyées par une connexion chiffrée (HTTPS), via un relais que l'auteur héberge chez "
            "Google, jusqu'à sa boîte mail, et ne sont jamais rendues publiques. Les versions de l'application "
            "et du système sont jointes, et une copie est conservée sur cet ordinateur dans :")
            + f"<br><small>{feedback.FEEDBACK_DIR}</small>")
        privacy.setObjectName("muted")
        privacy.setWordWrap(True)
        privacy.setTextFormat(Qt.RichText)
        lay.addWidget(privacy)
        self.consent = QCheckBox(t("我同意按以上说明发送我的信息", "I agree to send my details as described above",
                                   "J'accepte d'envoyer mes informations comme décrit ci-dessus"))
        lay.addWidget(self.consent)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.RichText)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton(t("取消", "Cancel", "Annuler"))
        cancel.clicked.connect(self.reject)
        self.send_btn = QPushButton(t("发送", "Send", "Envoyer"))
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self._send)
        for b in (cancel, self.send_btn):
            b.setCursor(Qt.PointingHandCursor)
            row.addWidget(b)
        lay.addLayout(row)

        self.sender_ = _Sender(self)
        self.sender_.done.connect(self._done)
        self._count()
        if feedback.endpoint()[0] is None:
            self.status.setText(style.dot("warn", t(
                "这个版本没有配置留言服务，暂时无法发送。",
                "This build has no message service configured, so messages can't be sent yet.",
                "Cette version n'a pas de service de messages configuré : l'envoi n'est pas encore possible.")))
            self.send_btn.setEnabled(False)

    def _count(self):
        n = len(self.message.toPlainText())
        self.counter.setText(f"{n} / {feedback.LIMITS['message']}")
        self.counter.setStyleSheet(f"color:{style.RED}" if n > feedback.LIMITS["message"] else "")

    def _send(self):
        fields = (self.name.text(), self.email.text(), self.phone.text(), self.message.toPlainText())
        bad = feedback.check(*fields)
        names = {"name": t("名字", "name", "nom"), "email": "Email", "phone": t("电话", "phone", "téléphone"),
                 "message": t("留言", "message", "message")}
        if bad:
            self.status.setText(style.dot("bad", t("请检查：", "Please check: ", "Veuillez vérifier : ") +
                                          t("、", ", ", ", ").join(names[b] for b in bad)))
            return
        if not self.consent.isChecked():
            self.status.setText(style.dot("bad", t("请先勾选同意隐私说明。", "Please tick the privacy consent first.",
                                                   "Veuillez d'abord cocher l'accord de confidentialité.")))
            return
        if feedback.looks_like_key(fields[3]) and QMessageBox.warning(
                self, t("给作者留言", "Message the author", "Écrire à l'auteur"),
                t("留言里好像有一个私钥（一长串十六进制数字或 WIF）。\n\n私钥不要发给任何人，包括作者：谁拿到私钥，"
                  "谁就能拿走币。\n\n确定仍要发送吗？",
                  "The message seems to contain a private key (a long hex number or a WIF).\n\nNever send a key "
                  "to anyone, the author included: whoever has it can take the coins.\n\nSend it anyway?",
                  "Le message semble contenir une clé privée (un long nombre hexadécimal ou un WIF).\n\nN'envoyez "
                  "jamais une clé à personne, l'auteur compris : qui la possède peut prendre les bitcoins.\n\n"
                  "L'envoyer quand même ?"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.send_btn.setEnabled(False)
        self.status.setText(style.dot("run", t("正在发送……", "Sending…", "Envoi…")))
        self.sender_.start(*fields, language())

    def _done(self, ticket, error):
        if ticket:
            box = QMessageBox(self)
            box.setWindowTitle(t("留言已发送", "Message sent", "Message envoyé"))
            box.setIcon(QMessageBox.Information)
            box.setTextFormat(Qt.RichText)
            box.setText(t("谢谢！留言已发送给作者。<br><br>你的留言编号：",
                          "Thank you! Your message was sent to the author.<br><br>Your ticket number:",
                          "Merci ! Votre message a été envoyé à l'auteur.<br><br>Votre numéro de ticket :") +
                        f"<br><b style='font-size:20px; color:{style.ACCENT}'>{ticket}</b><br><br>" +
                        t("以后和作者沟通时请提供这个编号。", "Please quote it when you contact the author again.",
                          "Merci de l'indiquer lorsque vous recontactez l'auteur."))
            copy = box.addButton(t("复制编号", "Copy number", "Copier le numéro"), QMessageBox.ActionRole)
            box.addButton(t("关闭", "Close", "Fermer"), QMessageBox.AcceptRole)
            box.exec()
            if box.clickedButton() is copy:
                QGuiApplication.clipboard().setText(ticket)
            self.accept()
            return
        reasons = {
            "not_configured": t("这个版本没有配置留言服务。", "This build has no message service configured.",
                                "Cette version n'a pas de service de messages configuré."),
            "network": t("连不上留言服务，请检查网络后重试。",
                         "Could not reach the message service. Check your internet connection and try again.",
                         "Impossible de joindre le service de messages. Vérifiez votre connexion et réessayez."),
            "rejected": t("留言服务拒绝了这条留言（可能是短时间内留言太多），请稍后再试。",
                          "The message service refused the message (perhaps too many messages recently). "
                          "Please try again later.",
                          "Le service de messages a refusé le message (peut-être trop de messages récemment). "
                          "Réessayez plus tard."),
            "bad_response": t("留言服务返回了无法识别的结果，请稍后再试。",
                              "The message service gave an unexpected answer. Please try again later.",
                              "Le service de messages a donné une réponse inattendue. Réessayez plus tard."),
        }
        self.status.setText(style.dot("bad", reasons.get(error, reasons["network"])))
        self.send_btn.setEnabled(True)
