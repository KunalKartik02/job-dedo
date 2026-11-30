"""Plain SMTP (stdlib) – works with Gmail app passwords, Outlook, Zoho, self-hosted Postfix, etc."""
from __future__ import annotations

import mimetypes
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path


class Mailer:
    def __init__(self, host: str, port: int, user: str, password: str, from_name: str = ""):
        if not (host and user and password):
            raise RuntimeError("SMTP_HOST / SMTP_USER / SMTP_PASSWORD missing in .env")
        self.host, self.port, self.user, self.password, self.from_name = host, port, user, password, from_name
        self._smtp = None

    def __enter__(self):
        ctx = ssl.create_default_context()
        if self.port == 465:
            self._smtp = smtplib.SMTP_SSL(self.host, self.port, context=ctx, timeout=30)
        else:
            self._smtp = smtplib.SMTP(self.host, self.port, timeout=30)
            self._smtp.starttls(context=ctx)
        self._smtp.login(self.user, self.password)
        return self

    def __exit__(self, *exc):
        if self._smtp:
            try:
                self._smtp.quit()
            except Exception:
                pass

    @staticmethod
    def build(sender: str, from_name: str, to: str, subject: str, body: str,
              attachment: Path | None) -> EmailMessage:
        msg = EmailMessage()
        msg["From"] = f"{from_name} <{sender}>" if from_name else sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        if attachment:
            ctype = mimetypes.guess_type(attachment.name)[0] or "application/octet-stream"
            maintype, subtype = ctype.split("/", 1)
            msg.add_attachment(attachment.read_bytes(), maintype=maintype, subtype=subtype,
                               filename=attachment.name)
        return msg

    def send(self, to: str, subject: str, body: str, attachment: Path | None = None):
        self._smtp.send_message(self.build(self.user, self.from_name, to, subject, body, attachment))
