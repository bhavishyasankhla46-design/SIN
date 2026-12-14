"""Backward-compatible facade delegating to `services.contact_service`."""

from services.contact_service import (
    ContactSubmissionResult,
    SpamProtectionError,
    submit_contact_form,
    submit_enquiry,
)

__all__ = [
    "ContactSubmissionResult",
    "SpamProtectionError",
    "submit_contact_form",
    "submit_enquiry",
]
