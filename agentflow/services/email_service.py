"""Truthful SMTP email delivery service for transactional notifications and enquiries."""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from config.logging_config import get_logger
from config.settings import Settings, load_settings

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class EmailSendResult:
    """Truthful outcome of attempting to send a transactional email."""

    sent: bool
    status: str  # "sent" | "not_configured" | "failed"
    detail: str


def send_transactional_email(
    *,
    to_email: str,
    subject: str,
    body: str,
    settings: Settings | None = None,
) -> EmailSendResult:
    """Send an email via SMTP when configured; otherwise report `not_configured` honestly."""
    cfg = settings or load_settings(require_secrets=False)
    if not cfg.is_smtp_configured():
        return EmailSendResult(
            sent=False,
            status="not_configured",
            detail="SMTP email is not configured on the server; no confirmation email was sent.",
        )

    assert cfg.smtp_host is not None
    assert cfg.smtp_from_email is not None

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.smtp_from_email
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10) as client:
            if cfg.smtp_use_tls:
                client.starttls()
            if cfg.smtp_username and cfg.smtp_password is not None:
                client.login(cfg.smtp_username, cfg.smtp_password.get_secret_value())
            client.send_message(msg)
        logger.info("Sent confirmation email to %s", to_email)
        return EmailSendResult(
            sent=True,
            status="sent",
            detail=f"Confirmation email sent to {to_email}.",
        )
    except Exception as exc:  # noqa: BLE001 - report SMTP failures cleanly
        logger.warning("Failed to send transactional email to %s: %s", to_email, exc)
        return EmailSendResult(
            sent=False,
            status="failed",
            detail=f"SMTP delivery failed: {exc}",
        )


def send_enquiry_confirmation_email(
    *,
    to_email: str,
    full_name: str,
    enquiry_id: str,
    enquiry_type: str,
    subject: str,
    settings: Settings | None = None,
) -> EmailSendResult:
    """Send an enquiry acknowledgement email only when SMTP is configured."""
    email_subject = f"[AgentFlow Support] Enquiry Received — {enquiry_id}"
    body = (
        f"Hello {full_name},\n\n"
        f"Thank you for contacting AgentFlow regarding '{subject}' ({enquiry_type}).\n"
        f"Your reference ID is: {enquiry_id}\n\n"
        "You can check your enquiry status anytime on our Contact & Support Center page "
        "using your Enquiry ID and this email address.\n\n"
        "— AgentFlow Support Team"
    )
    return send_transactional_email(
        to_email=to_email,
        subject=email_subject,
        body=body,
        settings=settings,
    )
