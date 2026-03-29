"""Certificate email delivery service using the Brevo transactional API."""

import base64
import logging
import time
from datetime import datetime
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from config import settings
from models import Certificate, Workshop

logger = logging.getLogger(__name__)

MEDIA_DIR = Path(__file__).resolve().parent.parent / "media"
MAX_BATCH_SIZE = 1000
SEND_DELAY_SECONDS = 0.2
BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


def _is_brevo_configured() -> bool:
    """Return True when the minimum Brevo settings are present."""
    return bool(settings.BREVO_API_KEY and settings.BREVO_SENDER_EMAIL)


def _verification_url(cert: Certificate) -> str:
    """Build the public verification URL for a certificate."""
    return f"https://acm-certificate.vercel.app/verify/{cert.code}"


def _read_attachment_base64(png_path: Path) -> str:
    """Read the generated certificate image and return base64 content."""
    with open(png_path, "rb") as file_obj:
        return base64.b64encode(file_obj.read()).decode("ascii")


def _build_brevo_payload(cert: Certificate, png_path: Path) -> dict:
    """Build a Brevo transactional email payload for one certificate."""
    verify_url = _verification_url(cert)
    attachment = _read_attachment_base64(png_path)

    return {
        "sender": {
            "name": settings.BREVO_SENDER_NAME,
            "email": settings.BREVO_SENDER_EMAIL,
        },
        "to": [{"email": cert.email, "name": cert.recipient_name}],
        "subject": f"Your ACM Certificate - {cert.workshop_name}",
        "htmlContent": (
            f"<p>Hi {cert.recipient_name},</p>"
            f"<p>Your certificate for <strong>{cert.workshop_name}</strong> is ready.</p>"
            f"<p>The certificate is attached to this email as a PNG file.</p>"
            f"<p>You can also verify it here: "
            f"<a href=\"{verify_url}\">{verify_url}</a></p>"
            f"<p>Regards,<br>{settings.BREVO_SENDER_NAME}</p>"
        ),
        "attachment": [
            {
                "name": f"certificate-{cert.code}.png",
                "content": attachment,
            }
        ],
    }


def _brevo_send(payload: dict) -> None:
    """Send a transactional email using Brevo."""
    headers = {
        "api-key": settings.BREVO_API_KEY,
        "accept": "application/json",
        "content-type": "application/json",
    }

    with httpx.Client(timeout=30) as client:
        response = client.post(BREVO_API_URL, json=payload, headers=headers)
        response.raise_for_status()


def send_certificate_email(db: Session, certificate_id: str, force: bool = False) -> bool:
    """Send the certificate email for a single certificate."""
    cert = db.query(Certificate).filter(Certificate.id == certificate_id).first()
    if not cert:
        logger.error("Certificate %s not found", certificate_id)
        return False

    if cert.status != "GENERATED":
        logger.warning("Certificate %s not generated yet (status=%s)", cert.code, cert.status)
        return False

    if not cert.file_path:
        logger.warning("Certificate %s has no file_path", cert.code)
        return False

    png_path = MEDIA_DIR / cert.file_path
    if not png_path.exists():
        _mark_failed(db, cert, f"File not found: {cert.file_path}")
        return False

    if cert.email_status == "SENT" and not force:
        logger.info("Certificate %s already sent, skipping", cert.code)
        return True

    if not _is_brevo_configured():
        _mark_failed(
            db,
            cert,
            "Brevo not configured (BREVO_API_KEY / BREVO_SENDER_EMAIL missing)",
        )
        return False

    try:
        payload = _build_brevo_payload(cert, png_path)
        headers = {
            "api-key": settings.BREVO_API_KEY,
            "accept": "application/json",
            "content-type": "application/json",
        }

        with httpx.Client(timeout=30) as client:
            response = client.post(BREVO_API_URL, json=payload, headers=headers)
            response.raise_for_status()
            res_json = response.json()
            message_id = res_json.get("messageId", "unknown")
            logger.info("Email sent via Brevo. messageId: %s", message_id)

        cert.email_status = "SENT"
        cert.email_sent_at = datetime.utcnow()
        cert.email_error = None
        db.commit()
        logger.info("Email sent for certificate %s -> %s", cert.code, cert.email)
        return True
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:1000] if exc.response is not None else str(exc)
        _mark_failed(db, cert, f"Brevo API error: {detail}")
        return False
    except FileNotFoundError as exc:
        _mark_failed(db, cert, f"File not found: {exc}")
        return False
    except Exception as exc:
        _mark_failed(db, cert, f"Unexpected error: {exc}")
        return False


def send_bulk_certificate_emails(
    db: Session,
    workshop_id: str,
    force: bool = False,
    limit: int | None = None,
) -> dict:
    """Send emails for generated certificates in a workshop."""
    workshop = db.query(Workshop).filter(Workshop.id == workshop_id).first()
    if not workshop:
        logger.error("Workshop %s not found", workshop_id)
        return {"total": 0, "sent": 0, "skipped": 0, "failed": 0}

    batch_size = MAX_BATCH_SIZE if limit is None else min(limit, MAX_BATCH_SIZE)

    query = (
        db.query(Certificate)
        .filter(
            Certificate.workshop_name == workshop.title,
            Certificate.status == "GENERATED",
        )
        .order_by(Certificate.created_at.asc())
    )
    if not force:
        query = query.filter(Certificate.email_status != "SENT")

    certs = query.limit(batch_size).all()

    total = len(certs)
    sent = 0
    skipped = 0
    failed = 0

    for cert in certs:
        # Check skipping at the loop level to ensure accurate counts
        if cert.email_status == "SENT" and not force:
            skipped += 1
            continue

        result = send_certificate_email(db, cert.id, force=force)
        if result:
            # Re-check status because send_certificate_email returns True even for skips internally
            # but we already handled the skip check above for the current batch.
            sent += 1
        else:
            failed += 1

        time.sleep(SEND_DELAY_SECONDS)

    logger.info(
        "Bulk email for workshop %s: total=%d sent=%d skipped=%d failed=%d",
        workshop_id,
        total,
        sent,
        skipped,
        failed,
    )
    return {"total": total, "sent": sent, "skipped": skipped, "failed": failed}


def _mark_failed(db: Session, cert: Certificate, error_msg: str) -> None:
    """Mark a certificate email as failed with the given error message."""
    logger.error("Email failed for %s: %s", cert.code, error_msg)
    cert.email_status = "FAILED"
    cert.email_error = error_msg[:2000]
    db.commit()
