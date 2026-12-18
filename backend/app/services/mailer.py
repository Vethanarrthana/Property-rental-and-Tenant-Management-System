"""Tiny mail helper. Uses SMTP when SMTP_HOST is set (Brevo/Resend SMTP/Gmail app password);
otherwise logs the message so development works with no email provider."""
import logging
import os
import smtplib
from email.message import EmailMessage

log = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str) -> bool:
    host = os.getenv("SMTP_HOST")
    if not host:
        log.warning("SMTP not configured. Email to %s | %s\n%s", to, subject, body)
        return False
    msg = EmailMessage()
    msg["From"] = os.getenv("MAIL_FROM", "no-reply@example.com")
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as s:
            s.starttls()
            s.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
            s.send_message(msg)
        return True
    except Exception:
        log.exception("Failed to send email to %s", to)
        return False
