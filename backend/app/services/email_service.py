from email.message import EmailMessage
import smtplib
import ssl

from app.core.config import settings


def is_smtp_configured() -> bool:
    """Return True when minimum SMTP credentials are configured."""
    return bool(settings.SMTP_HOST.strip() and settings.SMTP_USER.strip() and settings.SMTP_PASSWORD)


def send_password_reset_email(to_email: str, full_name: str, code: str) -> None:
    """Send a 6-digit password reset verification code via configured SMTP server."""
    if not is_smtp_configured():
        raise RuntimeError("SMTP credentials are not configured on the server.")

    sender = (settings.SMTP_FROM_EMAIL or settings.SMTP_USER).strip()
    greeting = f"Hi {full_name}," if full_name.strip() else "Hi,"

    msg = EmailMessage()
    msg["Subject"] = f"{settings.APP_NAME} — Password Reset Code"
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(
        f"{greeting}\n\n"
        f"Your password reset verification code is:\n\n"
        f"    {code}\n\n"
        f"This code expires in 15 minutes. If you did not request a password reset, you can ignore this email.\n"
    )

    host = settings.SMTP_HOST.strip()
    port = int(settings.SMTP_PORT or 587)
    context = ssl.create_default_context()

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as server:
            server.login(settings.SMTP_USER.strip(), settings.SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            if settings.SMTP_USE_TLS:
                server.starttls(context=context)
            server.login(settings.SMTP_USER.strip(), settings.SMTP_PASSWORD)
            server.send_message(msg)
