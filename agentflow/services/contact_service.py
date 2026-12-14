"""Contact & Support Center service: validation, sanitization, spam/dup protection, tracking, and admin triage."""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd
from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pymongo.database import Database
from pymongo.errors import PyMongoError

from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from config.settings import Settings, load_settings
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import AuditLogRepository, EnquiryRepository, PaginatedResult, coerce_object_id
from models.base import utc_now
from models.customer import ContactStatus, ContactSubmission
from models.operations import Enquiry, EnquiryPriority, EnquiryStatus, EnquiryType
from models.user import UserRole
from services.email_service import send_enquiry_confirmation_email

logger = get_logger(__name__)

_URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)
_SCRIPT_PATTERN = re.compile(r"<script\b[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
_CTRL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

_EMAIL_RATE_LIMIT_MAX = 3
_SESSION_RATE_LIMIT_MAX = 5
_RATE_LIMIT_WINDOW_MINUTES = 15
_DUPLICATE_WINDOW_MINUTES = 30
_MIN_MESSAGE_WORDS = 2
MIN_SUBMIT_SECONDS = 1.5

COMPANY_SIZES: tuple[str, ...] = ("1-10", "11-50", "51-200", "201-1000", "1000+")
CONTACT_METHODS: tuple[str, ...] = ("Email", "Phone", "Video Call", "Either")
SUPPORT_URGENCY_LEVELS: tuple[str, ...] = ("Low", "Medium", "High", "Critical")
DEMO_TIME_WINDOWS: tuple[str, ...] = (
    "Morning (09:00-12:00)",
    "Afternoon (12:00-17:00)",
    "Evening (17:00-20:00)",
    "Flexible",
)


class SpamProtectionError(ValueError):
    """Raised when an inbound enquiry violates spam, duplicate, or rate-limit protections."""


def sanitize_text(value: str | None) -> str:
    """Strip unsafe HTML/script tags, ASCII control chars, and normalize whitespace."""
    if value is None:
        return ""
    cleaned = _CTRL_CHAR_PATTERN.sub("", str(value))
    cleaned = _SCRIPT_PATTERN.sub("", cleaned)
    cleaned = _HTML_TAG_PATTERN.sub("", cleaned)
    lines = [" ".join(line.split()) for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_content_hash(
    *,
    email: str,
    enquiry_type: str,
    subject: str,
    message: str,
) -> str:
    canonical = f"{email.strip().lower()}|{enquiry_type.strip().lower()}|{subject.strip().lower()}|{message.strip().lower()}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def generate_enquiry_id(db: Database | None = None) -> str:
    """Generate a unique human-readable enquiry ID formatted as `AF-YYYYMMDD-XXXXXX`."""
    date_part = utc_now().strftime("%Y%m%d")
    for _ in range(10):
        suffix = secrets.token_hex(3).upper()
        candidate = f"AF-{date_part}-{suffix}"
        if db is None or db[col.ENQUIRIES].find_one({"enquiry_id": candidate}) is None:
            return candidate
    raise RuntimeError("Failed to generate a unique enquiry ID after multiple attempts.")


class ContactEnquiryInput(BaseModel):
    """Validated and sanitized payload for public Contact & Support Center submissions."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    company: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    company_size: str | None = Field(default=None, max_length=40)
    enquiry_type: EnquiryType = Field(default=EnquiryType.GENERAL)
    subject: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=5, max_length=5000)
    preferred_contact_method: str = Field(default="Email", max_length=32)
    privacy_consent: bool = Field(default=True)
    extra_details: dict[str, Any] = Field(default_factory=dict)

    @field_validator(
        "name",
        "company",
        "job_title",
        "subject",
        "message",
        mode="before",
    )
    @classmethod
    def clean_strings(cls, value: Any) -> Any:
        if value is None:
            return None
        sanitized = sanitize_text(str(value))
        return sanitized or None

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = sanitize_text(value).lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please provide a valid business email address.")
        return cleaned

    @field_validator("preferred_contact_method")
    @classmethod
    def validate_method(cls, value: str) -> str:
        cleaned = sanitize_text(value) or "Email"
        if cleaned not in CONTACT_METHODS:
            raise ValueError(f"Preferred contact method must be one of {CONTACT_METHODS}.")
        return cleaned


@dataclass(frozen=True, slots=True)
class ContactSubmissionResult:
    """Structured response returned by `submit_contact_form` and `submit_enquiry`."""

    ok: bool
    submission_id: str | None
    message: str
    enquiry_id: str | None = None
    email_send_status: str = "not_configured"
    email_status_detail: str = ""
    error: str | None = None


@dataclass(frozen=True, slots=True)
class EnquiryTrackingView:
    """Public-safe tracking status returned only when both ID and email match."""

    enquiry_id: str
    enquiry_type: str
    subject: str
    status: str
    preferred_contact_method: str
    email_send_status: str
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class EnquiryActionResult:
    """Outcome of an admin enquiry mutation or query."""

    ok: bool
    message: str
    enquiry: Enquiry | None = None
    error: str | None = None


def _check_spam_heuristics(
    *,
    subject: str,
    message: str,
    honeypot: str = "",
    elapsed_seconds: float | None = None,
) -> None:
    if honeypot and honeypot.strip():
        raise SpamProtectionError("Automated submission rejected by spam protection.")
    if elapsed_seconds is not None and elapsed_seconds < MIN_SUBMIT_SECONDS:
        raise SpamProtectionError(
            "Submission arrived too quickly. Please review your details before submitting."
        )
    combined = f"{subject} {message}"
    if len(_URL_PATTERN.findall(combined)) > 3:
        raise SpamProtectionError(
            "Too many external links detected. Please include at most 3 URLs."
        )
    words = [w for w in message.strip().split() if w]
    if len(words) < _MIN_MESSAGE_WORDS:
        raise SpamProtectionError(
            "Please provide a brief description of at least a couple of words."
        )


def _increment_rate_limit(
    db: Database,
    *,
    key: str,
    max_allowed: int,
    label: str,
) -> None:
    now = utc_now()
    window_start = now.replace(
        minute=(now.minute // _RATE_LIMIT_WINDOW_MINUTES) * _RATE_LIMIT_WINDOW_MINUTES,
        second=0,
        microsecond=0,
    )
    expires_at = window_start + timedelta(minutes=_RATE_LIMIT_WINDOW_MINUTES)
    rate_col = db[col.RATE_LIMITS]
    existing = rate_col.find_one({"key": key, "window_start": window_start})
    if existing and int(existing.get("count", 0)) >= max_allowed:
        raise SpamProtectionError(
            f"Rate limit reached for {label}: please wait before submitting another enquiry."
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


def _check_duplicate_content(db: Database, *, content_hash: str) -> None:
    cutoff = utc_now() - timedelta(minutes=_DUPLICATE_WINDOW_MINUTES)
    repo = EnquiryRepository(db[col.ENQUIRIES])
    recent = repo.find_many(filters={"content_hash": content_hash}, limit=5)
    for item in recent:
        if _to_utc(item.created_at) >= cutoff:
            raise SpamProtectionError(
                "Duplicate enquiry detected within the last 30 minutes. "
                f"Use existing reference ID '{item.enquiry_id}' to track its status."
            )


def _sanitize_extra_details(
    *,
    enquiry_type: EnquiryType,
    extra_details: dict[str, Any] | None,
    strict: bool,
) -> dict[str, str]:
    raw = extra_details or {}
    cleaned: dict[str, str] = {}
    for k, v in raw.items():
        if v is not None:
            val = sanitize_text(str(v))
            if val:
                cleaned[str(k)] = val[:1500]

    if not strict:
        return cleaned

    if enquiry_type == EnquiryType.SALES:
        if not cleaned.get("business_requirements"):
            raise ValueError("Please describe your business requirements for Sales enquiries.")
    elif enquiry_type == EnquiryType.TECHNICAL_SUPPORT:
        if not cleaned.get("issue_details"):
            raise ValueError("Please provide technical issue details.")
    elif enquiry_type == EnquiryType.PARTNERSHIP:
        if not cleaned.get("collaboration_details"):
            raise ValueError("Please share collaboration details for Partnership enquiries.")
    elif enquiry_type == EnquiryType.BOOK_A_DEMO:
        if not cleaned.get("preferred_date"):
            raise ValueError("Please choose a preferred date for your demo request.")
    return cleaned


def submit_enquiry(
    *,
    name: str,
    email: str,
    company: str | None = None,
    job_title: str | None = None,
    company_size: str | None = None,
    enquiry_type: EnquiryType | str = EnquiryType.GENERAL,
    subject: str,
    message: str,
    preferred_contact_method: str = "Email",
    privacy_consent: bool = True,
    extra_details: dict[str, Any] | None = None,
    require_consent: bool = True,
    strict_type_fields: bool = False,
    honeypot: str = "",
    elapsed_seconds: float | None = None,
    session_id: str | None = None,
    settings: Settings | None = None,
    db: Database | None = None,
) -> ContactSubmissionResult:
    """Validate, sanitize, spam-check, persist an enquiry, and send SMTP email if configured."""
    cfg = settings or load_settings(require_secrets=False)

    if require_consent and not privacy_consent:
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Privacy consent is required before submitting your enquiry.",
            error="consent_required",
        )

    try:
        resolved_type = (
            enquiry_type if isinstance(enquiry_type, EnquiryType) else EnquiryType(str(enquiry_type).strip())
        )
    except ValueError:
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message=f"Unsupported enquiry type: {enquiry_type!r}.",
            error="invalid_enquiry_type",
        )

    try:
        sanitized_extra = _sanitize_extra_details(
            enquiry_type=resolved_type,
            extra_details=extra_details,
            strict=strict_type_fields,
        )
        payload = ContactEnquiryInput(
            name=name,
            email=email,
            company=company,
            job_title=job_title,
            company_size=sanitize_text(company_size) or None if company_size else None,
            enquiry_type=resolved_type,
            subject=subject,
            message=message,
            preferred_contact_method=preferred_contact_method,
            privacy_consent=privacy_consent,
            extra_details=sanitized_extra,
        )
        _check_spam_heuristics(
            subject=payload.subject,
            message=payload.message,
            honeypot=honeypot,
            elapsed_seconds=elapsed_seconds,
        )
        # Validate legacy model compatibility as well
        legacy_submission = ContactSubmission(
            name=payload.name,
            email=payload.email,
            company=payload.company,
            subject=payload.subject,
            message=payload.message,
            status=ContactStatus.NEW,
        )
    except SpamProtectionError as exc:
        logger.warning("Contact submission blocked by spam check: %s", exc)
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Submission blocked by spam protection.",
            error=str(exc),
        )
    except (ValidationError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            first = exc.errors()[0]
            field = ".".join(str(p) for p in first.get("loc", ("field",)))
            detail = f"{field}: {first.get('msg', 'Invalid input.')}"
        else:
            detail = str(exc)
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Please check the highlighted fields.",
            error=detail,
        )

    content_hash = _compute_content_hash(
        email=payload.email,
        enquiry_type=payload.enquiry_type.value,
        subject=payload.subject,
        message=payload.message,
    )

    try:
        target_db = db if db is not None else get_database(settings=cfg)
        _increment_rate_limit(
            target_db,
            key=f"contact_submission:{payload.email}",
            max_allowed=_EMAIL_RATE_LIMIT_MAX,
            label="this email address",
        )
        if session_id and session_id.strip():
            _increment_rate_limit(
                target_db,
                key=f"contact_session:{session_id.strip()}",
                max_allowed=_SESSION_RATE_LIMIT_MAX,
                label="this browser session",
            )
        _check_duplicate_content(target_db, content_hash=content_hash)

        enquiry_id = generate_enquiry_id(target_db)
        initial_priority = EnquiryPriority.MEDIUM.value
        if payload.enquiry_type == EnquiryType.TECHNICAL_SUPPORT and sanitized_extra.get("urgency") in {
            p.value for p in EnquiryPriority
        }:
            initial_priority = sanitized_extra["urgency"]

        # Persist to `enquiries`
        enq_repo = EnquiryRepository(target_db[col.ENQUIRIES])
        created_enq = enq_repo.create(
            Enquiry(
                enquiry_id=enquiry_id,
                name=payload.name,
                email=payload.email,
                company=payload.company,
                job_title=payload.job_title,
                company_size=payload.company_size,
                enquiry_type=payload.enquiry_type.value,
                subject=payload.subject,
                message=payload.message,
                preferred_contact_method=payload.preferred_contact_method,
                privacy_consent=payload.privacy_consent,
                extra_details=payload.extra_details,
                content_hash=content_hash,
                session_key=session_id.strip() if session_id else None,
                email_send_status="pending",
                status=EnquiryStatus.NEW.value,
                priority=initial_priority,
                source="contact_support_center",
            )
        )

        # Keep legacy `contact_submissions` synchronized for backward compatibility
        legacy_doc = legacy_submission.to_mongo(exclude_none=True)
        legacy_doc["enquiry_id"] = enquiry_id
        legacy_res = target_db[col.CONTACT_SUBMISSIONS].insert_one(legacy_doc)
        submission_obj_id = str(legacy_res.inserted_id)

        email_res = send_enquiry_confirmation_email(
            to_email=payload.email,
            full_name=payload.name,
            enquiry_id=enquiry_id,
            enquiry_type=payload.enquiry_type.value,
            subject=payload.subject,
            settings=cfg,
        )
        enq_repo.update_by_enquiry_id(
            enquiry_id,
            {"email_send_status": email_res.status},
        )
        logger.info(
            "Saved enquiry %s (legacy_id=%s, email_status=%s)",
            enquiry_id,
            created_enq.id,
            email_res.status,
        )
        return ContactSubmissionResult(
            ok=True,
            submission_id=submission_obj_id,
            enquiry_id=enquiry_id,
            email_send_status=email_res.status,
            email_status_detail=email_res.detail,
            message=f"Thank you! Your enquiry has been logged under reference {enquiry_id}.",
        )
    except SpamProtectionError as exc:
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Submission blocked.",
            error=str(exc),
        )
    except (DatabaseConnectionError, PyMongoError) as exc:
        logger.error("Failed to save enquiry: %s", exc)
        return ContactSubmissionResult(
            ok=False,
            submission_id=None,
            message="Unable to save your enquiry right now.",
            error=str(exc),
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
    """Backward-compatible wrapper around `submit_enquiry` for existing callers/tests."""
    return submit_enquiry(
        name=name,
        email=email,
        company=company,
        enquiry_type=EnquiryType.GENERAL,
        subject=subject,
        message=message,
        privacy_consent=True,
        require_consent=False,
        strict_type_fields=False,
        honeypot=honeypot,
        db=db,
    )


def track_enquiry(
    *,
    enquiry_id: str,
    email: str,
    db: Database | None = None,
) -> EnquiryTrackingView | None:
    """Return strictly non-sensitive tracking info ONLY when BOTH `enquiry_id` and `email` match."""
    cleaned_id = sanitize_text(enquiry_id).upper()
    cleaned_email = sanitize_text(email).lower()
    if not cleaned_id or not cleaned_email or "@" not in cleaned_email:
        return None
    target_db = db if db is not None else get_database()
    match = EnquiryRepository(target_db[col.ENQUIRIES]).find_for_tracking(cleaned_id, cleaned_email)
    if match is None:
        return None
    return EnquiryTrackingView(
        enquiry_id=match.enquiry_id or cleaned_id,
        enquiry_type=match.enquiry_type,
        subject=match.subject,
        status=match.status,
        preferred_contact_method=match.preferred_contact_method,
        email_send_status=match.email_send_status,
        created_at=match.created_at,
        updated_at=match.updated_at,
        resolved_at=match.resolved_at,
    )


def _build_admin_filters(
    *,
    search: str = "",
    enquiry_type: str = "all",
    status: str = "all",
    priority: str = "all",
) -> dict[str, Any]:
    filters: dict[str, Any] = {}
    if enquiry_type and enquiry_type != "all":
        filters["enquiry_type"] = enquiry_type
    if status and status != "all":
        filters["status"] = status
    if priority and priority != "all":
        filters["priority"] = priority
    cleaned_search = sanitize_text(search)
    if cleaned_search:
        rx = {"$regex": re.escape(cleaned_search), "$options": "i"}
        filters["$or"] = [
            {"enquiry_id": rx},
            {"name": rx},
            {"email": rx},
            {"company": rx},
            {"subject": rx},
        ]
    return filters


def list_enquiries_admin(
    *,
    actor_role: UserRole | str | None,
    search: str = "",
    enquiry_type: str = "all",
    status: str = "all",
    priority: str = "all",
    page: int = 1,
    page_size: int = 15,
    db: Database | None = None,
) -> PaginatedResult[Enquiry]:
    """Search, filter, and paginate customer enquiries (`enquiries.manage` required)."""
    require_permission(actor_role, "enquiries.manage")
    target_db = db if db is not None else get_database()
    filters = _build_admin_filters(
        search=search,
        enquiry_type=enquiry_type,
        status=status,
        priority=priority,
    )
    return EnquiryRepository(target_db[col.ENQUIRIES]).paginate(
        filters=filters,
        page=page,
        page_size=page_size,
    )


def get_enquiry_detail_admin(
    *,
    actor_role: UserRole | str | None,
    enquiry_id: str,
    db: Database | None = None,
) -> Enquiry | None:
    """Fetch complete enquiry record including internal staff notes (`enquiries.manage` required)."""
    require_permission(actor_role, "enquiries.manage")
    target_db = db if db is not None else get_database()
    return EnquiryRepository(target_db[col.ENQUIRIES]).find_by_enquiry_id(enquiry_id)


def update_enquiry_admin(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    actor_name: str | None,
    organization_id: str | ObjectId,
    enquiry_id: str,
    status: str | None = None,
    priority: str | None = None,
    assigned_to: str | ObjectId | None = None,
    assigned_to_name: str | None = None,
    clear_assignee: bool = False,
    new_internal_note: str | None = None,
    db: Database | None = None,
) -> EnquiryActionResult:
    """Update enquiry status, priority, assignee, internal notes, and resolution time with audit log."""
    try:
        require_permission(actor_role, "enquiries.manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None
        target_db = db if db is not None else get_database()
        repo = EnquiryRepository(target_db[col.ENQUIRIES])

        existing = repo.find_by_enquiry_id(enquiry_id)
        if existing is None:
            return EnquiryActionResult(ok=False, message="Enquiry not found.", error="not_found")

        updates: dict[str, Any] = {}
        audit_details: dict[str, Any] = {"enquiry_id": existing.enquiry_id}

        if status is not None:
            valid_statuses = {s.value for s in EnquiryStatus}
            if status not in valid_statuses:
                return EnquiryActionResult(ok=False, message=f"Invalid status: {status}", error="invalid_status")
            updates["status"] = status
            audit_details["status_changed"] = {"from": existing.status, "to": status}
            if status in {EnquiryStatus.RESOLVED.value, EnquiryStatus.CLOSED.value}:
                now = utc_now()
                res_dt = existing.resolved_at or now
                elapsed_min = round(
                    max(0.0, (_to_utc(res_dt) - _to_utc(existing.created_at)).total_seconds() / 60.0),
                    2,
                )
                updates["resolved_at"] = res_dt
                updates["resolution_time_minutes"] = elapsed_min
            else:
                updates["resolved_at"] = None
                updates["resolution_time_minutes"] = None

        if priority is not None:
            valid_priorities = {p.value for p in EnquiryPriority}
            if priority not in valid_priorities:
                return EnquiryActionResult(ok=False, message=f"Invalid priority: {priority}", error="invalid_priority")
            updates["priority"] = priority
            audit_details["priority_changed"] = {"from": existing.priority, "to": priority}

        if clear_assignee:
            updates["assigned_to"] = None
            updates["assigned_to_name"] = None
            audit_details["assignee"] = "unassigned"
        elif assigned_to is not None:
            assignee_oid = coerce_object_id(assigned_to, "assigned_to")
            updates["assigned_to"] = assignee_oid
            updates["assigned_to_name"] = sanitize_text(assigned_to_name) or str(assignee_oid)
            audit_details["assignee"] = updates["assigned_to_name"]

        cleaned_note = sanitize_text(new_internal_note)
        if cleaned_note:
            notes = list(existing.internal_notes)
            notes.append(
                {
                    "author_id": str(actor_oid) if actor_oid else None,
                    "author_name": sanitize_text(actor_name) or "Team Admin",
                    "note": cleaned_note[:2000],
                    "created_at": utc_now().isoformat(),
                }
            )
            updates["internal_notes"] = notes
            audit_details["internal_note_added"] = True

        if not updates:
            return EnquiryActionResult(ok=True, message="No changes submitted.", enquiry=existing)

        updated = repo.update_by_enquiry_id(existing.enquiry_id or enquiry_id, updates)
        if updated is None:
            return EnquiryActionResult(ok=False, message="Failed to update enquiry.", error="update_failed")

        AuditLogRepository(target_db[col.AUDIT_LOGS]).create(
            org_oid,
            {
                "actor_id": actor_oid,
                "action": "enquiry.updated",
                "resource_type": "enquiry",
                "resource_id": updated.enquiry_id or enquiry_id,
                "details": audit_details,
            },
        )
        return EnquiryActionResult(
            ok=True,
            message=f"Updated enquiry {updated.enquiry_id}.",
            enquiry=updated,
        )
    except PermissionDeniedError as exc:
        return EnquiryActionResult(ok=False, message=str(exc), error="permission_denied")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return EnquiryActionResult(ok=False, message=str(exc), error=str(exc))


def export_enquiries_csv(
    *,
    actor_role: UserRole | str | None,
    search: str = "",
    enquiry_type: str = "all",
    status: str = "all",
    priority: str = "all",
    db: Database | None = None,
) -> bytes:
    """Export filtered enquiries to UTF-8 CSV bytes (`enquiries.manage` required)."""
    require_permission(actor_role, "enquiries.manage")
    target_db = db if db is not None else get_database()
    filters = _build_admin_filters(
        search=search,
        enquiry_type=enquiry_type,
        status=status,
        priority=priority,
    )
    items = EnquiryRepository(target_db[col.ENQUIRIES]).find_many(filters=filters, limit=500)
    rows = [
        {
            "Enquiry ID": item.enquiry_id or "",
            "Status": item.status,
            "Priority": item.priority,
            "Type": item.enquiry_type,
            "Name": item.name,
            "Email": item.email,
            "Company": item.company or "",
            "Job Title": item.job_title or "",
            "Company Size": item.company_size or "",
            "Subject": item.subject,
            "Preferred Contact": item.preferred_contact_method,
            "Assigned To": item.assigned_to_name or "Unassigned",
            "Email Status": item.email_send_status,
            "Resolution Minutes": item.resolution_time_minutes if item.resolution_time_minutes is not None else "",
            "Created At (UTC)": item.created_at.strftime("%Y-%m-%d %H:%M"),
            "Resolved At (UTC)": item.resolved_at.strftime("%Y-%m-%d %H:%M") if item.resolved_at else "",
        }
        for item in items
    ]
    df = pd.DataFrame(rows)
    return df.to_csv(index=False).encode("utf-8")
