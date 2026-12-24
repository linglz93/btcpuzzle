"""Messages from users to the author (the desktop app's feedback form).

The author's e-mail address is NOT in this program or in this repository. The app posts the
message over HTTPS to a small Google Apps Script web app (packaging/feedback/apps_script.gs)
that the author deploys under their own Google account; the script keeps the address in its
Script Properties and forwards the message by e-mail.

The endpoint comes from BTCPUZZLE_FEEDBACK_URL / BTCPUZZLE_FEEDBACK_TOKEN, or from
btcpuzzle/feedback.json ({"url": ..., "token": ...}), which is git-ignored and bundled into
the installer at build time. Without either, the form says that it is not configured.
"""

import json
import os
import platform
import re
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .config import OUTPUT_DIR

CONFIG_FILE = Path(__file__).resolve().parent / "feedback.json"
FEEDBACK_DIR = OUTPUT_DIR / "feedback"          # a local copy of every message sent
LIMITS = {"name": 80, "email": 120, "phone": 40, "message": 3000}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9 ()./-]{5,40}$")
_ID_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I: easy to read out on the phone


class SendError(Exception):
    """``code`` is one of: not_configured, network, rejected, bad_response."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def endpoint():
    """(url, token) of the feedback service, or (None, None) if this build has none."""
    url = os.environ.get("BTCPUZZLE_FEEDBACK_URL", "").strip()
    token = os.environ.get("BTCPUZZLE_FEEDBACK_TOKEN", "").strip()
    if not url and CONFIG_FILE.exists():
        try:
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            url, token = str(cfg.get("url", "")).strip(), token or str(cfg.get("token", "")).strip()
        except (OSError, ValueError, AttributeError):
            url = ""
    secure = url.startswith("https://") or url.startswith("http://127.0.0.1:")   # the latter only for tests
    return (url, token) if secure else (None, None)


def new_ticket_id(now=None):
    """BP-<local date>-<local time>-<4 random characters>, e.g. BP-20261224-153012-K7QF.

    The date and time make it easy to find; the suffix keeps two messages sent in the same
    second apart.
    """
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    return f"BP-{stamp}-{''.join(secrets.choice(_ID_CHARS) for _ in range(4))}"


# Private keys as people would paste them: 16+ hex digits (a #71 key has 18; a full key 64), or WIF.
KEY_RE = re.compile(r"\b(?:0x)?[0-9a-fA-F]{16,64}\b|\b[5KL][1-9A-HJ-NP-Za-km-z]{50,51}\b")


def looks_like_key(text):
    """True if the text seems to contain a private key: the form warns before sending it."""
    return bool(KEY_RE.search(text))


def check(name, email, phone, message):
    """Return the names of the fields that are missing or invalid (empty list = OK)."""
    bad = []
    if not name.strip() or len(name) > LIMITS["name"]:
        bad.append("name")
    if not EMAIL_RE.match(email.strip()) or len(email) > LIMITS["email"]:
        bad.append("email")
    if phone.strip() and not PHONE_RE.match(phone.strip()):
        bad.append("phone")
    if not message.strip() or len(message) > LIMITS["message"]:
        bad.append("message")
    return bad


def send(name, email, phone, message, lang="zh", timeout=20):
    """Send one message. Returns its ticket id; raises SendError. Blocks: call it from a thread."""
    url, token = endpoint()
    if not url:
        raise SendError("not_configured")
    if check(name, email, phone, message):
        raise SendError("rejected", "invalid fields")
    ticket = new_ticket_id()
    payload = {
        "id": ticket, "token": token, "name": name.strip(), "email": email.strip(),
        "phone": phone.strip(), "message": message.strip(), "lang": lang,
        "app": __version__, "os": f"{platform.system()} {platform.release()}",
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": f"BTCPuzzle/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(65536).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise SendError("network", f"HTTP {e.code}") from e
    except (urllib.error.URLError, OSError) as e:
        raise SendError("network", str(getattr(e, "reason", e))) from e
    try:
        answer = json.loads(body)
    except ValueError as e:
        raise SendError("bad_response", body[:200]) from e
    if not answer.get("ok"):
        raise SendError("rejected", str(answer.get("error", "")))
    _save_copy(ticket, payload)
    return ticket


def _save_copy(ticket, payload):
    try:
        FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
        lines = [f"{k}: {payload[k]}" for k in ("id", "name", "email", "phone", "app", "os")]
        lines += [f"sent: {time.strftime('%Y-%m-%d %H:%M:%S')}", "", payload["message"], ""]
        (FEEDBACK_DIR / f"{ticket}.txt").write_text("\n".join(lines), encoding="utf-8")
    except OSError:
        pass                     # the copy is a convenience; the message was sent anyway
