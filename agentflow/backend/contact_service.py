"""Backend service for validating, spam-checking, and saving contact submissions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from pydantic import ValidationError
from pymongo.database import Database
from pymongo.errors import PyMongoError

from config.logging_config import get_logger
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from models.base import utc_now
from models.customer import ContactStatus, ContactSubmission

logger = get_logger(__name__)

_URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)
_RATE_LIMIT_MAX_SUBMISSIONS = 3
_RATE_LIMIT_WINDOW_MINUTES = 15
_MIN_MESSAGE_WORDS = 2


class SpamProtectionError(ValueError):
    """Raised when an inbound submission triggers anti-spam protection."""


@dataclass(frozen=True, slots=True)
class ContactSubmissionResult:
    """Structured response returned by `submit_contact_form`."""

    ok: bool
    submission_id: str | None
    message: str
    error: str | None = None


def _check_spam_heuristics(
    *,
    subject: str,
    message: str,
    honeypot: str = "",
) -> None:
    """Validate lightweight anti-spam rules without fake CAPTCHA gates."""
    if honeypot.strip():
        raise SpamProtectionError("Automated submission rejected.")

    combined = f"{subject} {message}"
    urls = _URL_PATTERN.findall(combined)
    if len(urls) > 3:
        raise SpamProtectionError(
            "Too many external links detected in your message. Please include at most 3 URLs."
        )

    words = [w for w in message.strip().split() if len(w) > 0]
    if len(words) < _MIN_MESSAGE_WORDS:
        raise SpamProtectionError(
            "Please provide a brief description of at least a couple of words so our team can help."
        )


def _enforce_rate_limit(db: Database, email: str) -> None:
    """Enforce a TTL-backed MongoDB rate limit per email in `rate_limits`."""
    now = utc_now()
    window_start = now.replace(
        minute=(now.minute // _RATE_LIMIT_WINDOW_MINUTES) * _RATE_LIMIT_WINDOW_MINUTES,
        second=0,
        microsecond=0,
    )
    expires_at = window_start + timedelta(minutes=_RATE_LIMIT_WINDOW_MINUTES)
    key = f"contact_submission:{email.strip().lower()}"

    rate_col = db[col.RATE_LIMITS]
    existing = rate_col.find_one({"key": key, "window_start": window_start})
    if existing and int(existing.get("count", 0)) >= _RATE_LIMIT_MAX_SUBMISSIONS:
        raise SpamProtectionError(
            "Rate limit reached: please wait a few minutes before sending another inquiry."
        )

    rate_col.update_one(
        {"key": key, "window_start": window_start},
        {
            "$inc": {"count": 1},
            "$setOnInsert": {
                "key": key,
                "window_start": window_start,
                "expires_at": expires_at,
                "created_at": now,
            },
            "$set": {"updated_at": now},
        },
        upsert=True,
    )


def submit_contact_form(
    *,
    name: str,
    email: str,
    company: str | None,
    subject: str,
    message: str,
    honeypot: str = "",
    db: Database | None = None,
) -> ContactSubmissionResult:
    """Validate, spam-check, and persist a contact inquiry to `contact_submissions`.

    Args:
        name: Submitter's full name.
        email: Submitter's email address.
        company: Optional organization or company name.
        subject: Inquiry topic.
        message: Detailed inquiry message.
        honeypot: Hidden/automated trap string (must remain empty).
        db: Optional PyMongo Database handle (primarily for testing).

    Returns:
        `ContactSubmissionResult` indicating persistence success or actionable error.
    """
    try:
        _check_spam_heuristics(subject=subject, message=message, honeypot=honeypot)
        submission = ContactSubmission(
            name=name,
            email=email,
            company=company.strip() if company and company.strip() else None,
            subject=subject,
            message=message,
            status=ContactStatus.NEW,
        )
    except SpamProtectionError as exc:
        logger.warning("Contact form blocked by spam protection: %s", exc)
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Submission blocked by spam protection.",
            error=str(exc),
        )
    except ValidationError as exc:
        first_err = exc.errors()[0]
        field = ".".join(str(part) for part in first_err.get("loc", ("field",)))
        detail = first_err.get("msg", "Invalid input.")
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Please check the highlighted form fields.",
            error=f"{field}: {detail}",
        )

    try:
        target_db = db if db is not None else get_database()
        _enforce_rate_limit(target_db, submission.email)
        doc: dict[str, Any] = submission.to_mongo(exclude_none=True)
        result = target_db[col.CONTACT_SUBMISSIONS].insert_one(doc)
        inserted_id = str(result.inserted_id)
        logger.info("Saved contact submission id=%s", inserted_id)
        return ContactSubmissionResult(
            ok=True,
            submission_id=inserted_id,
            message="Thank you! Your inquiry has been saved and routed to our team.",
        )
    except SpamProtectionError as exc:
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Too many recent submissions.",
            error=str(exc),
        )
    except (DatabaseConnectionError, PyMongoError) as exc:
        logger.error("Failed to save contact submission: %s", exc)
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Unable to save your message right now.",
            error=str(exc),
        )
