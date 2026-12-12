"""Tests for Workflow Automation builder/execution and Knowledge Base PDF/TXT RAG."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from bson import ObjectId

from ai.llm_provider import MockLLMProvider
from backend.auth_service import AuthSession, _SESSION_STATE_KEY, register_organization_admin
from backend.conversation_service import (
    create_conversation,
    get_conversation_detail,
    send_conversation_message,
)
from backend.customer_service import create_customer
from backend.knowledge_service import (
    MAX_UPLOAD_BYTES,
    answer_knowledge_question,
    create_faq_entry,
    delete_document,
    ingest_uploaded_document,
    list_categories,
    list_documents,
    reindex_document,
)
from backend.workflow_service import (
    approve_workflow_run,
    create_negative_sentiment_example_workflow,
    create_workflow,
    evaluate_and_trigger_message_workflows,
    list_workflow_executions,
    list_workflows,
    toggle_workflow_active,
)
from config.settings import Settings
from database import collections as col
from database.indexes import ATLAS_VECTOR_SEARCH_INDEX_DEFINITION
from models.agent import ExecutionStatus
from models.base import utc_now
from models.conversation import MessageSender, PriorityLevel
from models.user import UserRole
from tests.test_database import _InMemoryCollection, _InMemoryDatabase

AGENTFLOW_ROOT = Path(__file__).resolve().parent.parent


def _wf_kb_fake_db() -> _InMemoryDatabase:
    db = _InMemoryDatabase("agentflow_test")
    db._collections[col.USERS] = _InMemoryCollection(col.USERS, unique_fields=(("email",),))
    db._collections[col.ORGANIZATIONS] = _InMemoryCollection(col.ORGANIZATIONS, unique_fields=(("slug",),))
    db._collections[col.CUSTOMERS] = _InMemoryCollection(
        col.CUSTOMERS,
        unique_fields=(("organization_id", "email"),),
    )
    db._collections[col.AI_AGENTS] = _InMemoryCollection(
        col.AI_AGENTS,
        unique_fields=(("organization_id", "name"),),
    )
    db._collections[col.WORKFLOWS] = _InMemoryCollection(
        col.WORKFLOWS,
        unique_fields=(("organization_id", "name"),),
    )
    return db


def _build_minimal_pdf_bytes(text: str) -> bytes:
    """Create a valid minimal single-page PDF containing ASCII `text` for parser tests."""
    safe_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe_text}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def test_workflow_validation_activation_and_negative_message_trigger() -> None:
    """Negative simulated message fires example workflow -> high priority -> notify -> review -> approve."""
    db = _wf_kb_fake_db()
    settings = Settings(app_env="development")
    reg_a = register_organization_admin(
        organization_name="WF Org A",
        full_name="Manager A",
        email="mgr-a@wf.test",
        password="Password123!",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    reg_b = register_organization_admin(
        organization_name="WF Org B",
        full_name="Manager B",
        email="mgr-b@wf.test",
        password="Password123!",
        settings=settings,
        db=db,  # type: ignore[arg-type]
    )
    assert reg_a.ok and reg_a.session is not None
    assert reg_b.ok and reg_b.session is not None
    org_a_id = reg_a.session.organization_id
    org_b_id = reg_b.session.organization_id

    # Invalid condition field rejected
    bad_wf = create_workflow(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        organization_id=org_a_id,
        name="Invalid WF",
        trigger_type="message_received",
        conditions=[{"field": "nonexistent_field", "operator": "equals", "value": "x"}],
        steps=[{"step_id": "s1", "name": "Step", "step_type": "sentiment_analysis"}],
        db=db,  # type: ignore[arg-type]
    )
    assert bad_wf.ok is False

    # Install example negative-sentiment workflow
    ex_res = create_negative_sentiment_example_workflow(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        organization_id=org_a_id,
        notify_user_id=reg_a.session.user_id,
        db=db,  # type: ignore[arg-type]
    )
    assert ex_res.ok and ex_res.workflow is not None and ex_res.workflow.id is not None

    # Create customer + conversation
    cust = create_customer(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        organization_id=org_a_id,
        full_name="Unhappy Customer",
        email="unhappy@client.test",
        db=db,  # type: ignore[arg-type]
    )
    assert cust.customer is not None and cust.customer.id is not None
    conv = create_conversation(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        organization_id=org_a_id,
        customer_id=cust.customer.id,
        subject="Service outage complaint",
        initial_message="Hello",
        priority=PriorityLevel.MEDIUM,
        db=db,  # type: ignore[arg-type]
    )
    assert conv.conversation is not None and conv.conversation.id is not None
    conv_id = conv.conversation.id

    # 1. Simulate POSITIVE message -> condition_check skips escalation, no manager notification
    pos_llm = MockLLMProvider(
        responses=[{"sentiment": "positive", "urgency": "low", "escalation_recommended": False, "key_signals": ["thanks"]}]
    )
    pos_runs = evaluate_and_trigger_message_workflows(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        actor_name=reg_a.session.full_name,
        organization_id=org_a_id,
        conversation_id=conv_id,
        message_content="Everything is working great, thanks!",
        llm_provider=pos_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert len(pos_runs) == 1
    assert pos_runs[0].condition_matched is False
    assert len(db[col.NOTIFICATIONS].docs) == 0

    # 2. Simulate NEGATIVE message -> sentiment -> high priority -> notify manager -> suggest -> human review
    neg_msg = "This outage is unacceptable and nothing works!"
    send_conversation_message(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        actor_name=None,
        organization_id=org_a_id,
        conversation_id=conv_id,
        sender_type=MessageSender.CUSTOMER,
        content=neg_msg,
        db=db,  # type: ignore[arg-type]
    )
    neg_llm = MockLLMProvider(
        responses=[
            {"sentiment": "frustrated", "urgency": "high", "escalation_recommended": True, "key_signals": ["outage", "unacceptable"]},
            {"suggested_reply": "We sincerely apologize for the outage and have escalated this to priority review.", "recommended_action": "escalate", "needs_human_escalation": True},
        ]
    )
    neg_runs = evaluate_and_trigger_message_workflows(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        actor_name=reg_a.session.full_name,
        organization_id=org_a_id,
        conversation_id=conv_id,
        message_content=neg_msg,
        llm_provider=neg_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert len(neg_runs) == 1
    wf_run = neg_runs[0]
    assert wf_run.ok is True and wf_run.condition_matched is True
    assert wf_run.run is not None and wf_run.run.id is not None
    assert wf_run.run.status == ExecutionStatus.AWAITING_APPROVAL
    assert len(db[col.NOTIFICATIONS].docs) == 1

    # Priority escalated to HIGH and suggested reply stored
    detail = get_conversation_detail(
        actor_role=reg_a.session.role,
        organization_id=org_a_id,
        conversation_id=conv_id,
        db=db,  # type: ignore[arg-type]
    )
    assert detail is not None
    assert detail.conversation.priority == PriorityLevel.HIGH
    assert detail.conversation.sentiment == "frustrated"
    assert "apologize" in (detail.conversation.ai_suggestion or "")

    # Approve human review -> delivers reply
    approved = approve_workflow_run(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        actor_name=reg_a.session.full_name,
        organization_id=org_a_id,
        run_id=wf_run.run.id,
        approve=True,
        llm_provider=neg_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert approved.ok is True and approved.run is not None
    assert approved.run.status == ExecutionStatus.SUCCEEDED

    # Deactivate workflow -> no longer fires on messages
    toggle_workflow_active(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        organization_id=org_a_id,
        workflow_id=ex_res.workflow.id,
        is_active=False,
        db=db,  # type: ignore[arg-type]
    )
    after_pause = evaluate_and_trigger_message_workflows(
        actor_role=reg_a.session.role,
        actor_user_id=reg_a.session.user_id,
        actor_name=reg_a.session.full_name,
        organization_id=org_a_id,
        conversation_id=conv_id,
        message_content=neg_msg,
        llm_provider=neg_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert after_pause == []

    # Org B isolation
    assert list_workflows(actor_role=reg_b.session.role, organization_id=org_b_id, db=db) == []  # type: ignore[arg-type]
    assert list_workflow_executions(actor_role=reg_b.session.role, organization_id=org_b_id, db=db) == []  # type: ignore[arg-type]


def test_knowledge_base_upload_pdf_txt_rag_citations_and_not_found() -> None:
    """Validate PDF/TXT checks, chunking, embeddings, cited answers, and honest missing-info reply."""
    db = _wf_kb_fake_db()
    org_a = ObjectId()
    org_b = ObjectId()
    user_a = ObjectId()

    assert ATLAS_VECTOR_SEARCH_INDEX_DEFINITION["type"] == "vectorSearch"
    assert ATLAS_VECTOR_SEARCH_INDEX_DEFINITION["definition"]["fields"][0]["path"] == "chunks.embedding"

    mock_llm = MockLLMProvider(
        responses=[
            "Based on [Refund Policy PDF], customers can request a full refund within 30 calendar days.",
        ]
    )

    # Validation checks: bad extension, bad MIME, oversized, fake PDF header
    assert ingest_uploaded_document(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        filename="malware.exe",
        mime_type="application/octet-stream",
        raw_bytes=b"MZ",
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    ).ok is False

    assert ingest_uploaded_document(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        filename="huge.txt",
        mime_type="text/plain",
        raw_bytes=b"a" * (MAX_UPLOAD_BYTES + 1),
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    ).ok is False

    assert ingest_uploaded_document(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        filename="spoofed.pdf",
        mime_type="application/pdf",
        raw_bytes=b"Not actually a PDF",
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    ).ok is False

    # Valid PDF upload + valid TXT upload + FAQ entry
    pdf_bytes = _build_minimal_pdf_bytes("Customers may request a full refund within 30 calendar days of purchase.")
    pdf_res = ingest_uploaded_document(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        filename="refund_policy.pdf",
        mime_type="application/pdf",
        raw_bytes=pdf_bytes,
        title="Refund Policy PDF",
        category="billing",
        tags=["refund", "policy"],
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert pdf_res.ok and pdf_res.document is not None and pdf_res.document.id is not None
    assert pdf_res.document.source_type == "pdf"
    assert pdf_res.document.chunk_count >= 1
    assert len(pdf_res.document.chunks[0]["embedding"]) > 0

    txt_res = ingest_uploaded_document(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        filename="support_hours.txt",
        mime_type="text/plain",
        raw_bytes=b"Support hours are Monday through Friday from 08:00 to 18:00 UTC.",
        title="Support Hours",
        category="support",
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert txt_res.ok and txt_res.document is not None and txt_res.document.id is not None

    faq_res = create_faq_entry(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        question="How do I invite teammates?",
        answer="Open Team Management and send an invitation with their assigned role.",
        category="onboarding",
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert faq_res.ok is True
    assert set(list_categories(actor_role=UserRole.SUPPORT_AGENT, organization_id=org_a, db=db)) == {  # type: ignore[arg-type]
        "billing",
        "onboarding",
        "support",
    }

    # In-scope question returns grounded answer with explicit citation
    in_scope = answer_knowledge_question(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_a,
        question="What is the refund window in calendar days?",
        min_similarity=0.2,
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert in_scope.ok is True
    assert in_scope.found is True
    assert "30 calendar days" in in_scope.answer
    assert any(c.title == "Refund Policy PDF" for c in in_scope.citations)

    # Out-of-scope question returns honest 'not found' and NEVER invokes LLM synthesis
    calls_before = len(mock_llm.calls)
    out_of_scope = answer_knowledge_question(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_a,
        question="How do I bake a chocolate croissant?",
        min_similarity=0.25,
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert out_of_scope.ok is True
    assert out_of_scope.found is False
    assert out_of_scope.status == "not_found"
    assert out_of_scope.citations == []
    assert "not found" in out_of_scope.answer.lower()
    # Only the embedding call ran, zero generate_text synthesis calls!
    assert len(mock_llm.calls) == calls_before + 1

    # Re-index and delete document
    reidx = reindex_document(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        document_id=txt_res.document.id,
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert reidx.ok is True

    deleted = delete_document(
        actor_role=UserRole.ORG_ADMIN,
        actor_user_id=user_a,
        organization_id=org_a,
        document_id=txt_res.document.id,
        db=db,  # type: ignore[arg-type]
    )
    assert deleted.ok is True
    assert len(list_documents(actor_role=UserRole.SUPPORT_AGENT, organization_id=org_a, db=db)) == 2  # type: ignore[arg-type]

    # Org B cannot access Org A's knowledge base
    assert list_documents(actor_role=UserRole.SUPPORT_AGENT, organization_id=org_b, db=db) == []  # type: ignore[arg-type]
    org_b_ans = answer_knowledge_question(
        actor_role=UserRole.SUPPORT_AGENT,
        organization_id=org_b,
        question="What is the refund window?",
        llm_provider=mock_llm,
        db=db,  # type: ignore[arg-type]
    )
    assert org_b_ans.found is False


def test_workflows_and_knowledge_pages_render_without_exceptions() -> None:
    """Workflows and Knowledge Base UI pages render cleanly via AppTest."""
    from streamlit.testing.v1 import AppTest

    session = AuthSession(
        user_id=str(ObjectId()),
        organization_id=str(ObjectId()),
        organization_name="WF KB UI Org",
        email="ui@wfkb.test",
        full_name="UI Admin",
        role=UserRole.ORG_ADMIN,
        expires_at=utc_now() + timedelta(hours=2),
    )

    wf_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from database.repositories import PaginatedResult\n"
        "from app_pages.workflows import render_workflows_page\n"
        "empty_page = PaginatedResult(items=[], total=0, page=1, page_size=50, total_pages=0, has_next=False, has_prev=False)\n"
        "with patch('app_pages.workflows.list_workflows', return_value=[]), \\\n"
        "     patch('app_pages.workflows.list_team_members', return_value=[]), \\\n"
        "     patch('app_pages.workflows.list_conversations', return_value=empty_page), \\\n"
        "     patch('app_pages.workflows.list_workflow_executions', return_value=[]):\n"
        "    render_workflows_page()\n"
    )
    at_wf = AppTest.from_string(wf_script, default_timeout=10)
    at_wf.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_wf.run()
    assert not at_wf.exception
    assert "Workflow Automation Builder" in "\n".join(b.value for b in at_wf.markdown)

    kb_script = (
        f"import sys; sys.path.insert(0, {str(AGENTFLOW_ROOT)!r})\n"
        "from unittest.mock import patch\n"
        "from app_pages.knowledge_base import render_knowledge_base_page\n"
        "with patch('app_pages.knowledge_base.list_categories', return_value=[]), \\\n"
        "     patch('app_pages.knowledge_base.list_documents', return_value=[]):\n"
        "    render_knowledge_base_page()\n"
    )
    at_kb = AppTest.from_string(kb_script, default_timeout=10)
    at_kb.session_state[_SESSION_STATE_KEY] = session.model_dump(mode="json")
    at_kb.run()
    assert not at_kb.exception
    assert "Knowledge Base &amp; Grounded Q&amp;A" in "\n".join(b.value for b in at_kb.markdown)
