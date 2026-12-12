"""Organization-scoped Knowledge Base ingestion (PDF/TXT), chunking, embeddings, and RAG."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import Any

import numpy as np
from bson import ObjectId
from pypdf import PdfReader
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from ai.llm_provider import LLMProvider, get_llm_provider
from config.logging_config import get_logger
from config.permissions import PermissionDeniedError, require_permission
from database import collections as col
from database.connection import DatabaseConnectionError, get_database
from database.repositories import AuditLogRepository, KnowledgeDocumentRepository, coerce_object_id
from models.operations import KnowledgeDocument
from models.user import UserRole

logger = get_logger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".txt"})
ALLOWED_MIME_TYPES: frozenset[str] = frozenset({"application/pdf", "text/plain", "application/octet-stream"})
DEFAULT_MIN_SIMILARITY = 0.25


@dataclass(frozen=True, slots=True)
class KnowledgeCitation:
    """Source attribution for a retrieved knowledge chunk."""

    document_id: str
    title: str
    category: str
    chunk_index: int
    similarity: float
    snippet: str


@dataclass(frozen=True, slots=True)
class KnowledgeActionResult:
    """Outcome of document upload, FAQ creation, re-index, or deletion."""

    ok: bool
    message: str
    document: KnowledgeDocument | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class KnowledgeAnswerResult:
    """Result of RAG question answering with honest 'not found' handling."""

    ok: bool
    found: bool
    status: str  # "ok" | "not_found" | "not_configured" | "error"
    answer: str
    citations: list[KnowledgeCitation]
    top_similarity: float = 0.0
    error: str | None = None


def _write_kb_audit(
    db: Database,
    *,
    organization_id: ObjectId,
    actor_id: ObjectId | None,
    action: str,
    doc_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    try:
        AuditLogRepository(db[col.AUDIT_LOGS]).create(
            organization_id,
            {
                "actor_id": actor_id,
                "action": action,
                "resource_type": "knowledge_document",
                "resource_id": doc_id,
                "details": details or {},
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to record knowledge audit (%s): %s", action, exc)


def validate_and_extract_upload(
    *,
    filename: str,
    mime_type: str | None,
    raw_bytes: bytes,
) -> tuple[str, str, str]:
    """Validate extension, MIME type, size, and extract clean text from PDF or TXT.

    Returns:
        `(source_type, normalized_mime, extracted_text)`
    """
    cleaned_name = filename.strip()
    lowered = cleaned_name.lower()
    ext = ".pdf" if lowered.endswith(".pdf") else ".txt" if lowered.endswith(".txt") else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file type. Only .pdf and .txt files are allowed.")

    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError(f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

    norm_mime = (mime_type or ("application/pdf" if ext == ".pdf" else "text/plain")).strip().lower()
    if norm_mime not in ALLOWED_MIME_TYPES:
        raise ValueError(f"Unsupported MIME type '{norm_mime}'. Expected application/pdf or text/plain.")

    if ext == ".pdf":
        if not raw_bytes.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF signature: file header does not start with %PDF-.")
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Could not parse PDF file: {exc}") from exc
        extracted = "\n\n".join(p.strip() for p in pages if p.strip()).strip()
        if not extracted:
            raise ValueError("PDF contains no extractable text.")
        return "pdf", "application/pdf", extracted

    # TXT validation
    if b"\x00" in raw_bytes:
        raise ValueError("Binary content detected inside .txt file.")
    try:
        extracted = raw_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        extracted = raw_bytes.decode("latin-1").strip()
    if not extracted:
        raise ValueError("Text file contains no readable content.")
    return "txt", "text/plain", extracted


def chunk_text(text: str, *, chunk_size: int = 700, overlap: int = 100) -> list[str]:
    """Split text into word-boundary-aware overlapping chunks."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    step_back = min(overlap, chunk_size // 3)
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            space_idx = cleaned.rfind(" ", start, end)
            if space_idx > start + (chunk_size // 2):
                end = space_idx
        segment = cleaned[start:end].strip()
        if segment:
            chunks.append(segment)
        if end >= len(cleaned):
            break
        start = max(end - step_back, start + 1)
    return chunks


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


def _keyword_overlap_score(query: str, text: str) -> float:
    q_tokens = {t for t in re.findall(r"[a-z0-9]{2,}", query.lower())}
    t_tokens = {t for t in re.findall(r"[a-z0-9]{2,}", text.lower())}
    if not q_tokens or not t_tokens:
        return 0.0
    return len(q_tokens & t_tokens) / max(1, len(q_tokens))


def _build_chunks_with_embeddings(
    text: str,
    *,
    llm_provider: LLMProvider,
) -> tuple[list[dict[str, Any]], str | None, str | None]:
    """Chunk text and compute embeddings when provider is configured."""
    raw_chunks = chunk_text(text)
    if not raw_chunks:
        return [], None, None

    if not llm_provider.is_configured():
        return (
            [{"chunk_index": i, "text": c, "embedding": []} for i, c in enumerate(raw_chunks)],
            None,
            "OpenAI API key not configured; stored text chunks without vector embeddings.",
        )

    emb_res = llm_provider.create_embeddings(texts=raw_chunks)
    if not emb_res.ok or len(emb_res.embeddings) != len(raw_chunks):
        return (
            [{"chunk_index": i, "text": c, "embedding": []} for i, c in enumerate(raw_chunks)],
            None,
            emb_res.error or "Embedding generation failed; stored text chunks without vectors.",
        )

    chunk_dicts = [
        {"chunk_index": i, "text": c, "embedding": emb_res.embeddings[i]}
        for i, c in enumerate(raw_chunks)
    ]
    return chunk_dicts, emb_res.model, None


def ingest_uploaded_document(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    filename: str,
    mime_type: str | None,
    raw_bytes: bytes,
    title: str | None = None,
    category: str = "general",
    tags: list[str] | str = (),
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> KnowledgeActionResult:
    """Validate, parse, chunk, embed, and store a PDF or TXT document."""
    try:
        require_permission(actor_role, "knowledge:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        source_type, norm_mime, extracted_text = validate_and_extract_upload(
            filename=filename,
            mime_type=mime_type,
            raw_bytes=raw_bytes,
        )
        provider = llm_provider or get_llm_provider()
        chunks, emb_model, emb_note = _build_chunks_with_embeddings(
            extracted_text, llm_provider=provider
        )

        tag_list = (
            [t.strip().lower() for t in tags.split(",") if t.strip()]
            if isinstance(tags, str)
            else [t.strip().lower() for t in tags if t.strip()]
        )
        doc_title = (title or filename).strip()[:240]

        target_db = db if db is not None else get_database()
        repo = KnowledgeDocumentRepository(target_db[col.KNOWLEDGE_DOCUMENTS])
        saved = repo.create(
            org_oid,
            KnowledgeDocument(
                organization_id=org_oid,
                title=doc_title,
                content=extracted_text[:200000],
                category=category.strip().lower() or "general",
                source_type=source_type,
                mime_type=norm_mime,
                file_size_bytes=len(raw_bytes),
                tags=tag_list,
                status="active",
                is_faq=False,
                embedding_model=emb_model,
                chunk_count=len(chunks),
                chunks=chunks,
            ),
        )
        _write_kb_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="knowledge.uploaded",
            doc_id=str(saved.id),
            details={"title": saved.title, "source_type": source_type, "chunks": len(chunks)},
        )
        msg = f"Uploaded '{saved.title}' ({len(chunks)} chunk(s))."
        if emb_note:
            msg = f"{msg} Note: {emb_note}"
        return KnowledgeActionResult(ok=True, message=msg, document=saved)
    except PermissionDeniedError as exc:
        return KnowledgeActionResult(ok=False, message=str(exc), error="permission_denied")
    except ValueError as exc:
        return KnowledgeActionResult(ok=False, message=str(exc), error="validation_error")
    except (DatabaseConnectionError, PyMongoError) as exc:
        return KnowledgeActionResult(ok=False, message=f"Database error: {exc}", error=str(exc))


def create_faq_entry(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    question: str,
    answer: str,
    category: str = "faq",
    tags: list[str] | str = (),
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> KnowledgeActionResult:
    """Create and index an organization-scoped FAQ entry."""
    try:
        require_permission(actor_role, "knowledge:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        q = question.strip()
        a = answer.strip()
        if len(q) < 3 or len(a) < 3:
            raise ValueError("Both FAQ question and answer must be at least 3 characters.")

        combined = f"Question: {q}\nAnswer: {a}"
        provider = llm_provider or get_llm_provider()
        chunks, emb_model, emb_note = _build_chunks_with_embeddings(combined, llm_provider=provider)
        tag_list = (
            [t.strip().lower() for t in tags.split(",") if t.strip()]
            if isinstance(tags, str)
            else [t.strip().lower() for t in tags if t.strip()]
        )

        target_db = db if db is not None else get_database()
        saved = KnowledgeDocumentRepository(target_db[col.KNOWLEDGE_DOCUMENTS]).create(
            org_oid,
            KnowledgeDocument(
                organization_id=org_oid,
                title=q[:240],
                content=combined,
                category=category.strip().lower() or "faq",
                source_type="faq",
                mime_type="text/plain",
                file_size_bytes=len(combined.encode("utf-8")),
                tags=tag_list,
                status="active",
                is_faq=True,
                question=q,
                embedding_model=emb_model,
                chunk_count=len(chunks),
                chunks=chunks,
            ),
        )
        _write_kb_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="knowledge.faq_created",
            doc_id=str(saved.id),
            details={"title": saved.title, "category": saved.category},
        )
        msg = f"FAQ '{saved.title}' saved."
        if emb_note:
            msg = f"{msg} Note: {emb_note}"
        return KnowledgeActionResult(ok=True, message=msg, document=saved)
    except PermissionDeniedError as exc:
        return KnowledgeActionResult(ok=False, message=str(exc), error="permission_denied")
    except ValueError as exc:
        return KnowledgeActionResult(ok=False, message=str(exc), error="validation_error")
    except (DatabaseConnectionError, PyMongoError) as exc:
        return KnowledgeActionResult(ok=False, message=f"Database error: {exc}", error=str(exc))


def reindex_document(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    document_id: str | ObjectId,
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> KnowledgeActionResult:
    """Re-chunk and regenerate vector embeddings for a knowledge document."""
    try:
        require_permission(actor_role, "knowledge:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        doc_oid = coerce_object_id(document_id, "document_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        target_db = db if db is not None else get_database()
        repo = KnowledgeDocumentRepository(target_db[col.KNOWLEDGE_DOCUMENTS])
        doc = repo.find_by_id(org_oid, doc_oid)
        if doc is None:
            return KnowledgeActionResult(ok=False, message="Document not found in your organization.", error="not_found")

        provider = llm_provider or get_llm_provider()
        chunks, emb_model, emb_note = _build_chunks_with_embeddings(doc.content, llm_provider=provider)
        updated = repo.update_by_id(
            org_oid,
            doc_oid,
            {
                "chunks": chunks,
                "chunk_count": len(chunks),
                "embedding_model": emb_model,
            },
        )
        _write_kb_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="knowledge.reindexed",
            doc_id=str(doc_oid),
            details={"chunk_count": len(chunks), "embedding_model": emb_model},
        )
        msg = f"Re-indexed '{doc.title}' ({len(chunks)} chunk(s))."
        if emb_note:
            msg = f"{msg} Note: {emb_note}"
        return KnowledgeActionResult(ok=True, message=msg, document=updated)
    except PermissionDeniedError as exc:
        return KnowledgeActionResult(ok=False, message=str(exc), error="permission_denied")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return KnowledgeActionResult(ok=False, message=f"Re-index failed: {exc}", error=str(exc))


def delete_document(
    *,
    actor_role: UserRole | str | None,
    actor_user_id: str | ObjectId | None,
    organization_id: str | ObjectId,
    document_id: str | ObjectId,
    db: Database | None = None,
) -> KnowledgeActionResult:
    """Delete a knowledge document strictly within `organization_id`."""
    try:
        require_permission(actor_role, "knowledge:manage")
        org_oid = coerce_object_id(organization_id, "organization_id")
        doc_oid = coerce_object_id(document_id, "document_id")
        actor_oid = coerce_object_id(actor_user_id, "actor_user_id") if actor_user_id else None

        target_db = db if db is not None else get_database()
        repo = KnowledgeDocumentRepository(target_db[col.KNOWLEDGE_DOCUMENTS])
        existing = repo.find_by_id(org_oid, doc_oid)
        if existing is None:
            return KnowledgeActionResult(ok=False, message="Document not found.", error="not_found")
        repo.delete_by_id(org_oid, doc_oid)
        _write_kb_audit(
            target_db,
            organization_id=org_oid,
            actor_id=actor_oid,
            action="knowledge.deleted",
            doc_id=str(doc_oid),
            details={"title": existing.title},
        )
        return KnowledgeActionResult(ok=True, message=f"Deleted '{existing.title}'.")
    except PermissionDeniedError as exc:
        return KnowledgeActionResult(ok=False, message=str(exc), error="permission_denied")
    except (DatabaseConnectionError, PyMongoError, ValueError) as exc:
        return KnowledgeActionResult(ok=False, message=f"Delete failed: {exc}", error=str(exc))


def list_documents(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    category: str | None = None,
    search: str = "",
    db: Database | None = None,
) -> list[KnowledgeDocument]:
    """List knowledge documents and FAQs strictly scoped to `organization_id`."""
    require_permission(actor_role, "knowledge:read")
    target_db = db if db is not None else get_database()
    filt: dict[str, Any] = {"status": "active"}
    if category and category != "all":
        filt["category"] = category.strip().lower()
    if search.strip():
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        filt["$or"] = [{"title": rx}, {"content": rx}]
    return KnowledgeDocumentRepository(target_db[col.KNOWLEDGE_DOCUMENTS]).find_many(
        organization_id,
        filters=filt,
        sort=[("updated_at", DESCENDING)],
        limit=200,
    )


def list_categories(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    db: Database | None = None,
) -> list[str]:
    """Return sorted unique knowledge categories for `organization_id`."""
    docs = list_documents(actor_role=actor_role, organization_id=organization_id, db=db)
    return sorted({d.category for d in docs if d.category})


def search_knowledge_chunks(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    query: str,
    category: str | None = None,
    top_k: int = 4,
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> list[KnowledgeCitation]:
    """Retrieve ranked knowledge chunks using NumPy cosine similarity (or lexical fallback)."""
    require_permission(actor_role, "knowledge:read")
    cleaned_q = query.strip()
    if not cleaned_q:
        return []

    docs = list_documents(
        actor_role=actor_role,
        organization_id=organization_id,
        category=category,
        db=db,
    )
    if not docs:
        return []

    provider = llm_provider or get_llm_provider()
    query_vec: list[float] | None = None
    if provider.is_configured():
        emb = provider.create_embeddings(texts=[cleaned_q])
        if emb.ok and emb.embeddings:
            query_vec = emb.embeddings[0]

    scored: list[KnowledgeCitation] = []
    for doc in docs:
        doc_chunks = doc.chunks or [
            {"chunk_index": idx, "text": txt, "embedding": []}
            for idx, txt in enumerate(chunk_text(doc.content))
        ]
        for ch in doc_chunks:
            ch_text = str(ch.get("text", "")).strip()
            if not ch_text:
                continue
            ch_vec = ch.get("embedding") or []
            if query_vec is not None and ch_vec:
                sim = _cosine_similarity(query_vec, ch_vec)
            else:
                sim = _keyword_overlap_score(cleaned_q, f"{doc.title} {ch_text}")
            scored.append(
                KnowledgeCitation(
                    document_id=str(doc.id),
                    title=doc.title,
                    category=doc.category,
                    chunk_index=int(ch.get("chunk_index", 0)),
                    similarity=round(sim, 4),
                    snippet=ch_text[:320],
                )
            )

    scored.sort(key=lambda c: c.similarity, reverse=True)
    return scored[: max(1, top_k)]


def answer_knowledge_question(
    *,
    actor_role: UserRole | str | None,
    organization_id: str | ObjectId,
    question: str,
    category: str | None = None,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
    top_k: int = 4,
    llm_provider: LLMProvider | None = None,
    db: Database | None = None,
) -> KnowledgeAnswerResult:
    """Answer a question strictly from retrieved org knowledge, or honestly state missing info."""
    try:
        require_permission(actor_role, "knowledge:read")
    except PermissionDeniedError as exc:
        return KnowledgeAnswerResult(
            ok=False,
            found=False,
            status="error",
            answer="",
            citations=[],
            error=str(exc),
        )

    cleaned_q = question.strip()
    if not cleaned_q:
        return KnowledgeAnswerResult(
            ok=False,
            found=False,
            status="error",
            answer="",
            citations=[],
            error="Question cannot be empty.",
        )

    provider = llm_provider or get_llm_provider()
    hits = search_knowledge_chunks(
        actor_role=actor_role,
        organization_id=organization_id,
        query=cleaned_q,
        category=category,
        top_k=top_k,
        llm_provider=provider,
        db=db,
    )

    top_sim = hits[0].similarity if hits else 0.0
    relevant = [h for h in hits if h.similarity >= min_similarity]

    if not relevant:
        return KnowledgeAnswerResult(
            ok=True,
            found=False,
            status="not_found",
            answer=(
                "The requested information was not found in your organization's knowledge base. "
                "Please upload relevant documentation or add an FAQ entry."
            ),
            citations=[],
            top_similarity=top_sim,
        )

    if not provider.is_configured():
        return KnowledgeAnswerResult(
            ok=False,
            found=True,
            status="not_configured",
            answer="",
            citations=relevant,
            top_similarity=top_sim,
            error=(
                "OpenAI API key is not configured for RAG answer synthesis. "
                "Matching source excerpts are shown below."
            ),
        )

    context_block = "\n\n".join(
        f"[Source: {c.title} | Category: {c.category} | Chunk {c.chunk_index}]\n{c.snippet}"
        for c in relevant
    )
    llm_res = provider.generate_text(
        system_prompt=(
            "You are AgentFlow's grounded Knowledge Base assistant. Answer using ONLY the provided "
            "source excerpts. Always cite source titles in brackets. If the excerpts do not contain "
            "the answer, state clearly that the information is missing."
        ),
        user_prompt=f"Question: {cleaned_q}\n\nRetrieved Knowledge Excerpts:\n{context_block}",
    )
    if not llm_res.ok:
        return KnowledgeAnswerResult(
            ok=False,
            found=True,
            status=llm_res.status,
            answer="",
            citations=relevant,
            top_similarity=top_sim,
            error=llm_res.error,
        )

    return KnowledgeAnswerResult(
        ok=True,
        found=True,
        status="ok",
        answer=llm_res.content,
        citations=relevant,
        top_similarity=top_sim,
    )
