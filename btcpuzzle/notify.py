"""Optional e-mail progress reports over SMTP.

Credentials are read from environment variables, never from the source code:

    PUZZLE_SMTP_USER   sender account, e.g. you@gmail.com            (required)
    PUZZLE_SMTP_PASS   app password for that account                 (required)
    PUZZLE_EMAIL_TO    recipient (defaults to PUZZLE_SMTP_USER)
    PUZZLE_SMTP_HOST   default smtp.gmail.com
    PUZZLE_SMTP_PORT   default 465 (SMTP over SSL)

E-mails never contain a private key.
"""

import os
import smtplib
import threading
from email.message import EmailMessage


class Mailer:
    def __init__(self):
        self.user = os.environ.get("PUZZLE_SMTP_USER", "").strip()
        self.password = os.environ.get("PUZZLE_SMTP_PASS", "").replace(" ", "").strip()
        self.to = os.environ.get("PUZZLE_EMAIL_TO", "").strip() or self.user
        self.host = os.environ.get("PUZZLE_SMTP_HOST", "smtp.gmail.com")
        self.port = int(os.environ.get("PUZZLE_SMTP_PORT", "465"))
        if not (self.user and self.password):
            raise SystemExit("E-mail is not configured. Set PUZZLE_SMTP_USER and PUZZLE_SMTP_PASS "
                             "(see the 'E-mail notifications' section of README.md).")

    def _send(self, subject, body):
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.user
        msg["To"] = self.to
        msg.set_content(body)
        try:
            with smtplib.SMTP_SSL(self.host, self.port, timeout=30) as srv:
                srv.login(self.user, self.password)
                srv.send_message(msg)
            return True
        except Exception as e:
            print(f"(e-mail not sent: {e.__class__.__name__}; the search continues)", flush=True)
            return False

    def send(self, subject, body, wait=False):
        """Send in a background thread so the GPU is never stalled.

        Use ``wait=True`` for the last messages (key found / stopped) so they go out before exit.
        """
        if wait:
            return self._send(subject, body)
        threading.Thread(target=self._send, args=(subject, body), daemon=True).start()
        return None
