"""Knowledge Base page: PDF/TXT upload, FAQs, categories, vector/cosine search, and honest RAG Q&A."""

from __future__ import annotations

import html

import streamlit as st

from ai.llm_provider import get_llm_provider
from backend.auth_service import get_active_session
from backend.knowledge_service import (
    answer_knowledge_question,
    create_faq_entry,
    delete_document,
    ingest_uploaded_document,
    list_categories,
    list_documents,
    reindex_document,
)
from config.permissions import ROLE_DISPLAY_NAMES, has_permission
from database.indexes import ATLAS_VECTOR_SEARCH_INDEX_DEFINITION
from utils.helpers import render_footer, section_header, status_badge


def render_knowledge_base_page() -> None:
    """Render the organization-scoped Knowledge Base and grounded Q&A console."""
    session = get_active_session()
    if session is None:
        st.warning("Please sign in to access Knowledge Base.")
        return

    provider = get_llm_provider()
    provider_ready = provider.is_configured()
    role_label = ROLE_DISPLAY_NAMES.get(session.role, session.role.value)
    can_manage = has_permission(session.role, "knowledge:manage")

    section_header(
        title="Knowledge Base & Grounded Q&A",
        subtitle="Upload PDF/TXT docs, create FAQs, manage categories, and ask questions with explicit source citations.",
        eyebrow="RAG & Documentation",
        badge_html=status_badge(
            "Embeddings & RAG Ready" if provider_ready else "OpenAI Not Configured (Lexical Fallback)",
            variant="active" if provider_ready else "pending",
        ),
    )

    # Question Answering Console
    st.subheader("Ask the Knowledge Base")
    categories = list_categories(actor_role=session.role, organization_id=session.organization_id)
    q_col1, q_col2 = st.columns([2.5, 1])
    with q_col1:
        question = st.text_input(
            "Question",
            placeholder="Ask a question grounded in your uploaded documents and FAQs...",
            key="kb_qa_question",
        )
    with q_col2:
        qa_cat = st.selectbox(
            "Category Scope",
            options=["all", *categories],
            format_func=lambda c: "All Categories" if c == "all" else c.title(),
            key="kb_qa_category",
        )

    if st.button("Ask Knowledge Base", type="primary", key="kb_ask_btn"):
        with st.spinner("Searching knowledge chunks and checking similarity..."):
            ans = answer_knowledge_question(
                actor_role=session.role,
                organization_id=session.organization_id,
                question=question,
                category=qa_cat,
                llm_provider=provider,
            )
        if not ans.found:
            st.warning(ans.answer)
        elif ans.status == "not_configured":
            st.info(ans.error or "OpenAI API key is not configured.")
        elif ans.ok:
            st.success(ans.answer)
        else:
            st.error(ans.error or "Failed to answer question.")

        if ans.citations:
            st.caption(f"Source Citations (top similarity: {ans.top_similarity:.3f})")
            for cit in ans.citations:
                st.markdown(
                    f"""
                    <div class="af-card" style="padding:0.75rem 1rem;margin-bottom:0.4rem;">
                      <strong>{html.escape(cit.title)}</strong>
                      <span class="af-muted af-mono">({html.escape(cit.category)} &bull; Chunk {cit.chunk_index} &bull; Score {cit.similarity:.3f})</span>
                      <div class="af-muted" style="font-size:0.84rem;margin-top:0.3rem;">{html.escape(cit.snippet)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    st.divider()

    if can_manage:
        col_up, col_faq = st.columns(2, gap="large")
        with col_up:
            st.subheader("Upload Document (PDF or TXT)")
            with st.form("af_kb_upload_form", clear_on_submit=True):
                uploaded = st.file_uploader("Choose PDF or TXT (max 5 MB)", type=["pdf", "txt"])
                up_title = st.text_input("Document Title (optional)", placeholder="Defaults to filename")
                up_cat = st.text_input("Category", value="general")
                up_tags = st.text_input("Tags (comma-separated)", placeholder="billing, policy")
                up_btn = st.form_submit_button("Upload & Index Document", type="primary", use_container_width=True)

            if up_btn:
                if uploaded is None:
                    st.error("Please select a .pdf or .txt file.")
                else:
                    res = ingest_uploaded_document(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        filename=uploaded.name,
                        mime_type=uploaded.type,
                        raw_bytes=uploaded.getvalue(),
                        title=up_title or None,
                        category=up_cat,
                        tags=up_tags,
                        llm_provider=provider,
                    )
                    if res.ok:
                        st.success(res.message)
                        st.rerun()
                    else:
                        st.error(res.message)

        with col_faq:
            st.subheader("Create FAQ Entry")
            with st.form("af_kb_faq_form", clear_on_submit=True):
                faq_q = st.text_input("FAQ Question *", placeholder="What is our SLA response window?")
                faq_a = st.text_area("FAQ Answer *", placeholder="Provide the verified answer...", height=100)
                faq_cat = st.text_input("Category", value="faq")
                faq_tags = st.text_input("Tags (comma-separated)", placeholder="faq, support")
                faq_btn = st.form_submit_button("Save FAQ Entry", use_container_width=True)

            if faq_btn:
                res = create_faq_entry(
                    actor_role=session.role,
                    actor_user_id=session.user_id,
                    organization_id=session.organization_id,
                    question=faq_q,
                    answer=faq_a,
                    category=faq_cat,
                    tags=faq_tags,
                    llm_provider=provider,
                )
                if res.ok:
                    st.success(res.message)
                    st.rerun()
                else:
                    st.error(res.message)

    st.divider()
    st.subheader("Document & FAQ Library")
    f1, f2 = st.columns([2, 1])
    with f1:
        doc_search = st.text_input("Search library", placeholder="Filter by title or content...", key="kb_lib_search")
    with f2:
        doc_cat = st.selectbox(
            "Category",
            options=["all", *categories],
            format_func=lambda c: "All Categories" if c == "all" else c.title(),
            key="kb_lib_cat",
        )

    docs = list_documents(
        actor_role=session.role,
        organization_id=session.organization_id,
        category=doc_cat,
        search=doc_search,
    )
    if not docs:
        st.info("No knowledge documents or FAQs match your filter yet.")
    else:
        for doc in docs:
            did = str(doc.id)
            kind_badge = status_badge("FAQ" if doc.is_faq else doc.source_type.upper(), variant="active" if doc.is_faq else "configured", show_dot=False)
            vec_badge = status_badge(
                f"Indexed ({doc.chunk_count} chunks)" if doc.embedding_model else f"Text Only ({doc.chunk_count} chunks)",
                variant="active" if doc.embedding_model else "pending",
                show_dot=False,
            )
            c_left, c_reidx, c_del = st.columns([2.5, 0.8, 0.8])
            with c_left:
                st.markdown(
                    f"""
                    <div class="af-card" style="padding:0.8rem 1rem;">
                      <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;">
                        <strong>{html.escape(doc.title)}</strong>
                        <div style="display:flex;gap:0.35rem;">{kind_badge}{vec_badge}</div>
                      </div>
                      <div class="af-muted" style="font-size:0.8rem;margin-top:0.2rem;">
                        Category: {html.escape(doc.category)} &bull; Size: {doc.file_size_bytes} bytes
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with c_reidx:
                if can_manage and st.button("Re-index", key=f"kb_reidx_{did}", use_container_width=True):
                    res = reindex_document(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        document_id=did,
                        llm_provider=provider,
                    )
                    st.success(res.message) if res.ok else st.error(res.message)
                    st.rerun()
            with c_del:
                if can_manage and st.button("Delete", key=f"kb_del_{did}", use_container_width=True):
                    res = delete_document(
                        actor_role=session.role,
                        actor_user_id=session.user_id,
                        organization_id=session.organization_id,
                        document_id=did,
                    )
                    st.success(res.message) if res.ok else st.error(res.message)
                    st.rerun()

    with st.expander("Atlas Vector Search Index Definition (with NumPy Cosine Fallback)"):
        st.caption(f"Signed-in role: {role_label}. Small corpora use NumPy cosine similarity automatically.")
        st.json(ATLAS_VECTOR_SEARCH_INDEX_DEFINITION)

    render_footer()
