from email.message import EmailMessage
import smtplib
import ssl

import httpx

from app.core.config import settings


def _sender_email() -> str:
    return (settings.EMAIL_FROM or settings.SMTP_FROM_EMAIL or settings.SMTP_USER).strip()


def _has_smtp() -> bool:
    return bool(settings.SMTP_HOST.strip() and settings.SMTP_USER.strip() and settings.SMTP_PASSWORD)


def _has_http_api() -> bool:
    return bool(settings.EMAIL_API_KEY.strip() and _sender_email())


def is_smtp_configured() -> bool:
    """Return True when either HTTPS email API (Brevo/Resend) or SMTP credentials are configured."""
    prov = (settings.EMAIL_PROVIDER or "auto").strip().lower()
    if prov in {"brevo", "resend"}:
        return _has_http_api()
    if prov == "smtp":
        return _has_smtp()
    return _has_http_api() or _has_smtp()


def _send_via_brevo(to_email: str, full_name: str, subject: str, body: str) -> None:
    sender = _sender_email()
    payload = {
        "sender": {"name": settings.APP_NAME, "email": sender},
        "to": [{"email": to_email, "name": full_name or to_email}],
        "subject": subject,
        "textContent": body,
    }
    resp = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "accept": "application/json",
            "api-key": settings.EMAIL_API_KEY.strip(),
            "content-type": "application/json",
        },
        json=payload,
        timeout=15.0,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Brevo API error ({resp.status_code}): {resp.text[:240]}")


def _send_via_resend(to_email: str, subject: str, body: str) -> None:
    sender = _sender_email()
    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {settings.EMAIL_API_KEY.strip()}",
            "Content-Type": "application/json",
        },
        json={"from": sender, "to": [to_email], "subject": subject, "text": body},
        timeout=15.0,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Resend API error ({resp.status_code}): {resp.text[:240]}")


def _send_via_smtp(to_email: str, subject: str, body: str) -> None:
    sender = _sender_email()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body)

    host = settings.SMTP_HOST.strip()
    port = int(settings.SMTP_PORT or 587)
    context = ssl.create_default_context()

    try:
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
    except OSError as exc:
        if getattr(exc, "errno", None) == 101:
            raise RuntimeError(
                "SMTP port blocked on free cloud hosts (Errno 101). "
                "Set EMAIL_PROVIDER=brevo, EMAIL_API_KEY, and EMAIL_FROM in Render Environment."
            ) from exc
        raise


def send_password_reset_email(to_email: str, full_name: str, code: str) -> None:
    """Send a 6-digit password reset code via Brevo/Resend HTTPS API or SMTP."""
    if not is_smtp_configured():
        raise RuntimeError(
            "Email service is not configured. Add EMAIL_API_KEY + EMAIL_FROM (Brevo/Resend) or SMTP credentials."
        )

    greeting = f"Hi {full_name}," if full_name.strip() else "Hi,"
    subject = f"{settings.APP_NAME} — Password Reset Code"
    body = (
        f"{greeting}\n\n"
        f"Your password reset verification code is:\n\n"
        f"    {code}\n\n"
        f"This code expires in 15 minutes. If you did not request a password reset, you can ignore this email.\n"
    )

    prov = (settings.EMAIL_PROVIDER or "auto").strip().lower()
    api_key = settings.EMAIL_API_KEY.strip()
    if prov == "resend" or (prov == "auto" and api_key.startswith("re_") and _has_http_api()):
        _send_via_resend(to_email, subject, body)
        return
    if prov == "brevo" or (prov == "auto" and _has_http_api()):
        _send_via_brevo(to_email, full_name, subject, body)
        return
    try:
        _send_via_smtp(to_email, subject, body)
    except RuntimeError:
        if _has_http_api():
            if api_key.startswith("re_"):
                _send_via_resend(to_email, subject, body)
            else:
                _send_via_brevo(to_email, full_name, subject, body)
            return
        raise
