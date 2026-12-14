"""Searchable Help Center articles and FAQs for AgentFlow's Contact & Support Center."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pymongo.database import Database

from database import collections as col


@dataclass(frozen=True, slots=True)
class HelpFAQItem:
    """Structured Help Center article or FAQ item."""

    faq_id: str
    category: str
    question: str
    answer: str
    tags: tuple[str, ...] = ()
    source: str = "built_in"


HELP_CENTER_ARTICLES: tuple[HelpFAQItem, ...] = (
    HelpFAQItem(
        faq_id="faq-onboarding-1",
        category="Getting Started",
        question="How does organization registration and multi-tenancy work?",
        answer=(
            "When you create an account on AgentFlow, a dedicated workspace organization and an "
            "Owner membership record are provisioned automatically. Every customer, conversation, "
            "agent execution, workflow, and knowledge document is strictly scoped by `organization_id`."
        ),
        tags=("organization", "registration", "multi-tenant", "onboarding"),
    ),
    HelpFAQItem(
        faq_id="faq-roles-2",
        category="Teams & Permissions",
        question="What team roles and permissions are supported?",
        answer=(
            "AgentFlow supports Owner, Admin, Manager, Agent, and Viewer roles. Owners and Admins manage "
            "workspace settings, billing, role assignments, and enquiry triage; Managers oversee teams, "
            "workflows, analytics, and enquiries; Agents handle inbox replies and the AI Assistant; "
            "Viewers have read-only access to dashboards and reports."
        ),
        tags=("roles", "rbac", "owner", "admin", "manager", "agent", "viewer", "permissions"),
    ),
    HelpFAQItem(
        faq_id="faq-ai-3",
        category="AI Agents & Orchestration",
        question="What happens if an OpenAI API key is not configured yet?",
        answer=(
            "AgentFlow never fabricates AI answers. Without an `OPENAI_API_KEY`, AI features honestly "
            "display a 'Not configured' status while all CRM, Inbox Simulator, Workflows (non-LLM steps), "
            "and analytics dashboards continue working normally."
        ),
        tags=("openai", "api key", "not configured", "agents", "orchestration"),
    ),
    HelpFAQItem(
        faq_id="faq-kb-4",
        category="Knowledge Base & RAG",
        question="How does AgentFlow prevent hallucinated knowledge answers?",
        answer=(
            "Knowledge Base Q&A checks similarity against uploaded PDF/TXT documents and FAQs. When "
            "similarity is below the threshold, the assistant honestly states that matching information "
            "was not found in your knowledge base instead of guessing."
        ),
        tags=("knowledge base", "rag", "citations", "pdf", "hallucination"),
    ),
    HelpFAQItem(
        faq_id="faq-contact-5",
        category="Support & Enquiries",
        question="How can I track an enquiry or Book a Demo request I submitted?",
        answer=(
            "After submitting the Contact & Support form, save your unique Enquiry ID (format "
            "`AF-YYYYMMDD-XXXXXX`). Use the Enquiry Tracking lookup on this page with both your "
            "Enquiry ID and the business email address you submitted to check live status."
        ),
        tags=("track", "enquiry id", "demo", "status", "email"),
    ),
    HelpFAQItem(
        faq_id="faq-security-6",
        category="Security & Privacy",
        question="How are passwords, reset tokens, and file uploads protected?",
        answer=(
            "Passwords are salted and hashed with bcrypt. Password reset and invitation tokens are stored "
            "as SHA-256 hashes with automatic TTL expiration. Login attempts and contact forms enforce "
            "MongoDB rate limits, and uploads verify extensions, MIME/headers, and a 5 MB limit."
        ),
        tags=("bcrypt", "security", "rate limit", "upload", "privacy"),
    ),
)


def list_help_categories(items: list[HelpFAQItem] | tuple[HelpFAQItem, ...] = HELP_CENTER_ARTICLES) -> list[str]:
    """Return sorted unique Help Center categories prefixed by 'All'."""
    cats = sorted({item.category for item in items})
    return ["All", *cats]


def search_help_center(
    *,
    query: str = "",
    category: str = "All",
    db: Database | None = None,
) -> list[HelpFAQItem]:
    """Search Help Center FAQs from curated config articles and optional MongoDB FAQ records."""
    combined: list[HelpFAQItem] = list(HELP_CENTER_ARTICLES)

    if db is not None:
        try:
            cursor = db[col.KNOWLEDGE_DOCUMENTS].find({"is_faq": True, "is_public": True}).limit(50)
            for doc in cursor:
                combined.append(
                    HelpFAQItem(
                        faq_id=str(doc.get("_id")),
                        category=str(doc.get("category") or "General"),
                        question=str(doc.get("question") or doc.get("title") or "FAQ"),
                        answer=str(doc.get("content") or ""),
                        tags=tuple(str(t) for t in (doc.get("tags") or [])),
                        source="database",
                    )
                )
        except Exception:
            pass

    q_lower = query.strip().lower()
    cat_filter = category.strip() if category else "All"

    results: list[HelpFAQItem] = []
    for item in combined:
        if cat_filter != "All" and item.category.lower() != cat_filter.lower():
            continue
        if q_lower:
            haystack = " ".join(
                [item.category, item.question, item.answer, *item.tags]
            ).lower()
            if q_lower not in haystack:
                continue
        results.append(item)
    return results
