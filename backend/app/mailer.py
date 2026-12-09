"""Sending email (password reset).

With DHAN_SMTP_HOST set, mail goes out through SMTP. Without it the message is written to
data/outbox/<time>-<to>.txt and printed to the server console, so during the demo you can open the link.
"""
import os
import re
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path


class OutboxMailer:
    def __init__(self, folder="data/outbox"):
        self.folder = Path(folder)

    def send(self, to, subject, body):
        self.folder.mkdir(parents=True, exist_ok=True)
        name = datetime.now().strftime("%Y%m%d-%H%M%S-") + re.sub(r"[^A-Za-z0-9_.-]", "_", to) + ".txt"
        (self.folder / name).write_text(f"To: {to}\nSubject: {subject}\n\n{body}\n", encoding="utf-8")
        print(f"\n--- email to {to} (saved in {self.folder}) ---\n{subject}\n{body}\n--- end ---\n", flush=True)


class SmtpMailer:
    def __init__(self, host, port, user, password, sender):
        self.host, self.port, self.user, self.password, self.sender = host, port, user, password, sender

    def send(self, to, subject, body):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=15) as s:
            s.starttls()
            if self.user:
                s.login(self.user, self.password)
            s.send_message(msg)


def mailer_from_env():
    host = os.environ.get("DHAN_SMTP_HOST")
    if not host:
        return OutboxMailer()
    user = os.environ.get("DHAN_SMTP_USER", "")
    return SmtpMailer(host, int(os.environ.get("DHAN_SMTP_PORT", "587")), user,
                      os.environ.get("DHAN_SMTP_PASS", ""), os.environ.get("DHAN_SMTP_FROM", user or "no-reply@dhancheck.example"))
