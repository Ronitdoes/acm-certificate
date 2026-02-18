"""Certificate email delivery service.

Provider selection via EMAIL_PROVIDER env var:
  - "resend"  (default, recommended for production on Render)
  - "smtp"    (local development)
"""

import base64
import logging
import smtplib
import time
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from sqlalchemy.orm import Session

from config import settings
from models import Certificate, Workshop

logger = logging.getLogger(__name__)

# Paths
MEDIA_DIR = Path(__file__).resolve().parent.parent / "media"

# Safety limits
MAX_BATCH_SIZE = 1000
SEND_DELAY_SECONDS = 0.3


# ---------------------------------------------------------------------------
# Provider checks
# ---------------------------------------------------------------------------

def _is_resend_configured() -> bool:
    return bool(settings.RESEND_API_KEY and settings.EMAIL_FROM)


def _is_smtp_configured() -> bool:
    return bool(settings.EMAIL_HOST and settings.EMAIL_USERNAME and settings.EMAIL_PASSWORD)


def _is_email_configured() -> bool:
    if settings.EMAIL_PROVIDER == "resend":
        return _is_resend_configured()
    return _is_smtp_configured()


# ---------------------------------------------------------------------------
# Resend provider
# ---------------------------------------------------------------------------

def _resend_send(cert: Certificate, workshop_name: str, png_path: Path) -> None:
    """Send via Resend API (HTTPS — works on Render free tier)."""
    import resend  # lazy import — only needed when using this provider

    resend.api_key = settings.RESEND_API_KEY

    verify_url = f"{settings.FRONTEND_VERIFY_URL}/{cert.verification_code}"

    body_text = (
        f"Dear {cert.recipient_name},\n\n"
        f"Congratulations on participating in {workshop_name}.\n"
        f"Please find your certificate attached.\n\n"
        f"Verify your certificate:\n{verify_url}\n\n"
        f"Regards,\nACM Team"
    )

    body_html = f"""
    <p>Dear <strong>{cert.recipient_name}</strong>,</p>
    <p>Congratulations on participating in <strong>{workshop_name}</strong>.</p>
    <p>Please find your certificate attached.</p>
    <p><a href="{verify_url}">Verify your certificate</a></p>
    <p>Regards,<br>ACM Team</p>
    """

    with open(png_path, "rb") as f:
        png_b64 = base64.b64encode(f.read()).decode()

    params: resend.Emails.SendParams = {
        "from": settings.EMAIL_FROM,
        "to": [cert.email],
        "subject": f"Your ACM Certificate - {workshop_name}",
        "text": body_text,
        "html": body_html,
        "attachments": [
            {
                "filename": f"certificate-{cert.code}.png",
                "content": png_b64,
                "content_type": "image/png",
            }
        ],
    }

    resend.Emails.send(params)


# ---------------------------------------------------------------------------
# SMTP provider (local dev)
# ---------------------------------------------------------------------------

def _build_smtp_message(
    cert: Certificate,
    workshop_name: str,
    png_path: Path,
) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"Your ACM Certificate - {workshop_name}"
    msg["From"] = settings.EMAIL_FROM or settings.EMAIL_USERNAME
    msg["To"] = cert.email

    verify_url = f"{settings.FRONTEND_VERIFY_URL}/{cert.verification_code}"

    msg.set_content(
        f"Dear {cert.recipient_name},\n\n"
        f"Congratulations on participating in {workshop_name}.\n"
        f"Please find your certificate attached.\n\n"
        f"Verify your certificate:\n{verify_url}\n\n"
        f"Regards,\nACM Team"
    )

    with open(png_path, "rb") as f:
        img_data = f.read()
    msg.add_attachment(
        img_data,
        maintype="image",
        subtype="png",
        filename=f"certificate-{cert.code}.png",
    )
    return msg


def _smtp_send(msg: EmailMessage) -> None:
    if settings.EMAIL_USE_TLS:
        with smtplib.SMTP(settings.EMAIL_HOST, settings.EMAIL_PORT) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.EMAIL_USERNAME, settings.EMAIL_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.EMAIL_HOST, settings.EMAIL_PORT) as server:
            server.ehlo()
            server.login(settings.EMAIL_USERNAME, settings.EMAIL_PASSWORD)
            server.send_message(msg)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def send_certificate_email(db: Session, certificate_id: str, force: bool = False) -> bool:
    """Send the certificate email for a single certificate.

    Returns True on success, False on failure. All errors are caught and logged.
    """
    cert = db.query(Certificate).filter(Certificate.id == certificate_id).first()
    if not cert:
        logger.error("Certificate %s not found", certificate_id)
        return False

    # Guard: must be generated
    if cert.status != "GENERATED":
        logger.warning("Certificate %s not generated yet (status=%s)", cert.code, cert.status)
        return False

    # Guard: file must exist
    if not cert.file_path:
        logger.warning("Certificate %s has no file_path", cert.code)
        return False

    png_path = MEDIA_DIR / cert.file_path
    if not png_path.exists():
        _mark_failed(db, cert, f"File not found: {cert.file_path}")
        return False

    # Guard: idempotency — skip if already sent (unless forced)
    if cert.email_status == "SENT" and not force:
        logger.info("Certificate %s already sent, skipping", cert.code)
        return True  # not an error, already done

    # Guard: email config
    if not _is_email_configured():
        provider = settings.EMAIL_PROVIDER
        _mark_failed(db, cert, f"Email not configured (provider={provider}). Set RESEND_API_KEY or SMTP credentials.")
        return False

    try:
        if settings.EMAIL_PROVIDER == "resend":
            _resend_send(cert, cert.workshop_name, png_path)
        else:
            msg = _build_smtp_message(cert, cert.workshop_name, png_path)
            _smtp_send(msg)

        # Success
        cert.email_status = "SENT"
        cert.email_sent_at = datetime.utcnow()
        cert.email_error = None
        db.commit()
        logger.info("Email sent for certificate %s → %s", cert.code, cert.email)
        return True

    except smtplib.SMTPAuthenticationError as e:
        _mark_failed(db, cert, f"SMTP authentication failed: {e}")
        return False
    except smtplib.SMTPException as e:
        _mark_failed(db, cert, f"SMTP error: {e}")
        return False
    except FileNotFoundError as e:
        _mark_failed(db, cert, f"File not found: {e}")
        return False
    except Exception as e:
        _mark_failed(db, cert, f"Unexpected error: {e}")
        return False


def send_bulk_certificate_emails(
    db: Session,
    workshop_id: str,
    force: bool = False,
) -> dict:
    """Send emails for all generated certificates in a workshop.

    Returns {total, sent, skipped, failed}.
    """
    workshop = db.query(Workshop).filter(Workshop.id == workshop_id).first()
    if not workshop:
        logger.error("Workshop %s not found", workshop_id)
        return {"total": 0, "sent": 0, "skipped": 0, "failed": 0}

    # Build query for eligible certificates
    query = (
        db.query(Certificate)
        .filter(
            Certificate.workshop_name == workshop.title,
            Certificate.status == "GENERATED",
        )
    )
    if not force:
        query = query.filter(Certificate.email_status != "SENT")

    certs = query.limit(MAX_BATCH_SIZE).all()

    total = len(certs)
    sent = 0
    skipped = 0
    failed = 0

    for cert in certs:
        # Double-check idempotency inside the loop
        if cert.email_status == "SENT" and not force:
            skipped += 1
            continue

        result = send_certificate_email(db, cert.id, force=force)
        if result:
            sent += 1
        else:
            # Check if it was skipped (already sent) vs actually failed
            db.refresh(cert)
            if cert.email_status == "SENT":
                skipped += 1
            else:
                failed += 1

        # Rate limit
        time.sleep(SEND_DELAY_SECONDS)

    logger.info(
        "Bulk email for workshop %s: total=%d sent=%d skipped=%d failed=%d",
        workshop_id, total, sent, skipped, failed,
    )
    return {"total": total, "sent": sent, "skipped": skipped, "failed": failed}


def _mark_failed(db: Session, cert: Certificate, error_msg: str) -> None:
    """Mark a certificate email as FAILED with the given error message."""
    logger.error("Email failed for %s: %s", cert.code, error_msg)
    cert.email_status = "FAILED"
    cert.email_error = error_msg[:2000]  # Truncate to avoid huge DB entries
    db.commit()
