"""Streamlit UI for DocVerify: upload, evidence highlighting, review queue, and Ask mode."""

from __future__ import annotations

import html
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx
import streamlit as st

# Ensure repo root is importable when launched via `streamlit run docverify/ui/app.py`.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

API_URL = os.getenv("DOCVERIFY_API_URL", "http://localhost:8000")


def _get_secret(key: str) -> str | None:
    """Safely read an environment variable or Streamlit secret without crashing if unconfigured."""
    env_val = os.getenv(key)
    if env_val:
        return env_val
    try:
        val = st.secrets.get(key)
        return str(val) if val else None
    except Exception:
        return None


def render_highlighted_source(text: str, spans: list[tuple[int, int, str]]) -> str:
    """Render HTML-safe document text with `<mark>` highlights for verified evidence spans."""
    if not spans:
        return f"<pre style='white-space: pre-wrap; font-size: 0.9rem;'>{html.escape(text)}</pre>"

    ordered = sorted(
        [(max(0, s), min(len(text), e), label) for s, e, label in spans if 0 <= s < e],
        key=lambda x: (x[0], x[1]),
    )
    parts: list[str] = []
    cursor = 0
    for start, end, label in ordered:
        if start < cursor:
            continue
        parts.append(html.escape(text[cursor:start]))
        snippet = html.escape(text[start:end])
        parts.append(
            f"<mark title='{html.escape(label)}' "
            "style='background-color: #ffe58f; padding: 1px 3px; border-radius: 3px;'>"
            f"{snippet}</mark>"
        )
        cursor = end
    parts.append(html.escape(text[cursor:]))
    body = "".join(parts)
    return (
        "<div style='max-height: 460px; overflow-y: auto; border: 1px solid #ddd; "
        "padding: 12px; border-radius: 6px; background: #fafafa; white-space: pre-wrap; "
        f"font-family: monospace; font-size: 0.88rem;'>{body}</div>"
    )


@st.cache_resource
def _get_local_runtime() -> dict[str, Any]:
    """Initialize in-process DocVerify runtime for standalone Streamlit Cloud hosting."""
    from docverify.core.chunking import chunk_document
    from docverify.core.config import Settings
    from docverify.core.domain import domain_registry
    from docverify.core.llm import LLMClient
    from docverify.core.mock_extractor import mock_pipeline_extractor
    from docverify.core.retrieval import HashingEmbedder, HybridRetriever
    from docverify.core.storage import StorageRepository
    from docverify.domains.rental.validators import register_rental_domain

    register_rental_domain()

    groq_key = _get_secret("GROQ_API_KEY")
    openai_key = _get_secret("OPENAI_API_KEY")
    gemini_key = _get_secret("GEMINI_API_KEY")

    if groq_key:
        provider = "groq"
        model = "llama-3.3-70b-versatile"
    elif gemini_key:
        provider = "gemini"
        model = "gemini-2.5-flash"
    elif openai_key:
        provider = "openai"
        model = "gpt-4o-mini"
    else:
        provider = "mock"
        model = "mock-strict-v1"

    settings = Settings(
        _env_file=None,
        DOCVERIFY_LLM_PROVIDER=provider,
        DOCVERIFY_LLM_MODEL=model,
        GROQ_API_KEY=groq_key,
        OPENAI_API_KEY=openai_key,
        GEMINI_API_KEY=gemini_key,
    )
    db_path = Path(tempfile.gettempdir()) / "docverify_streamlit.db"
    return {
        "settings": settings,
        "storage": StorageRepository(f"sqlite:///{db_path}"),
        "retriever": HybridRetriever(embedder=HashingEmbedder()),
        "llm": LLMClient(settings=settings),
        "mock_fn": (lambda d, ctx, fns: mock_pipeline_extractor(d, ctx, fns, strict_model=True))
        if provider == "mock"
        else None,
        "chunk_fn": chunk_document,
        "registry": domain_registry,
    }


def _check_remote_api() -> dict[str, Any] | None:
    if os.getenv("DOCVERIFY_STANDALONE", "").lower() in {"1", "true", "yes"}:
        return None
    try:
        resp = httpx.get(f"{API_URL}/health", timeout=1.5)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def _ingest(
    *,
    remote_ok: bool,
    domain: str,
    file_name: str | None = None,
    file_bytes: bytes | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    if remote_ok:
        if file_bytes is not None and file_name is not None:
            resp = httpx.post(
                f"{API_URL}/documents/ingest",
                files={"file": (file_name, file_bytes, "application/octet-stream")},
                data={"domain": domain},
                timeout=60.0,
            )
            resp.raise_for_status()
            return resp.json()
        resp = httpx.post(
            f"{API_URL}/documents/ingest-text",
            json={"text": text or "", "domain": domain},
            timeout=60.0,
        )
        resp.raise_for_status()
        return resp.json()

    rt = _get_local_runtime()
    from docverify.core.parsing import parse_pdf_bytes, parse_text

    if file_bytes is not None and file_name is not None:
        doc = (
            parse_pdf_bytes(file_bytes, domain=domain, filename=file_name)
            if file_name.lower().endswith(".pdf")
            else parse_text(file_bytes.decode("utf-8", errors="replace"), domain=domain, filename=file_name)
        )
    else:
        doc = parse_text(text or "", domain=domain, filename="pasted_text.txt")

    stored, created = rt["storage"].save_document(doc)
    chunks = rt["chunk_fn"](stored)
    indexed = rt["retriever"].index_chunks(stored.doc_id, chunks)
    return {
        "doc_id": stored.doc_id,
        "domain": stored.domain,
        "pages": len(stored.page_offsets),
        "chunks_indexed": indexed,
        "already_existed": not created,
    }


def _extract(remote_ok: bool, doc_id: str, domain: str) -> dict[str, Any]:
    if remote_ok:
        resp = httpx.post(
            f"{API_URL}/extract",
            json={"doc_id": doc_id, "domain": domain},
            timeout=60.0,
        )
        resp.raise_for_status()
        return resp.json()

    rt = _get_local_runtime()
    from docverify.core.graph import DocVerifyPipeline

    doc = rt["storage"].get_document(doc_id)
    spec = rt["registry"].get(domain)
    pipeline = DocVerifyPipeline(
        domain=spec,
        llm_client=rt["llm"],
        retriever=rt["retriever"],
        mock_extractor_fn=rt["mock_fn"],
    )
    out = pipeline.run(doc)
    rt["storage"].save_extraction(out.result)
    rt["storage"].enqueue_review_items(out.review_items)
    return out.model_dump(mode="json")


def _get_doc_text(remote_ok: bool, doc_id: str) -> str:
    if remote_ok:
        resp = httpx.get(f"{API_URL}/documents/{doc_id}", timeout=30.0)
        resp.raise_for_status()
        return resp.json()["document"]["text"]
    rt = _get_local_runtime()
    doc = rt["storage"].get_document(doc_id)
    return doc.text if doc else ""


def _ask(remote_ok: bool, doc_id: str, question: str) -> dict[str, Any]:
    if remote_ok:
        resp = httpx.post(
            f"{API_URL}/ask",
            json={"doc_id": doc_id, "question": question},
            timeout=60.0,
        )
        resp.raise_for_status()
        return resp.json()

    rt = _get_local_runtime()
    from docverify.core.ask import GroundedQA

    doc = rt["storage"].get_document(doc_id)
    if doc.doc_id not in rt["retriever"]._chunks_by_doc:
        rt["retriever"].index_chunks(doc.doc_id, rt["chunk_fn"](doc))
    qa = GroundedQA(retriever=rt["retriever"], llm_client=rt["llm"])
    return qa.ask(doc, question).model_dump(mode="json")


def _list_review(remote_ok: bool) -> list[dict[str, Any]]:
    if remote_ok:
        resp = httpx.get(f"{API_URL}/review-queue", params={"status": "pending"}, timeout=30.0)
        resp.raise_for_status()
        return resp.json()
    rt = _get_local_runtime()
    return [item.model_dump(mode="json") for item in rt["storage"].list_review_queue(status="pending")]


def _resolve_review(
    remote_ok: bool,
    item_id: int,
    status: str,
    resolved_value: Any | None = None,
) -> None:
    if remote_ok:
        httpx.patch(
            f"{API_URL}/review-queue/{item_id}",
            json={"status": status, "resolved_value": resolved_value},
            timeout=15.0,
        ).raise_for_status()
        return
    rt = _get_local_runtime()
    rt["storage"].resolve_review_item(item_id, status=status, resolved_value=resolved_value)


_SAMPLE_CONTRACT = """LEAVE AND LICENSE AGREEMENT

This residential rental agreement is made between Rajeshwari Kulkarni (Landlord/Licensor) and Karthik Subramanian (Tenant/Licensee) for Flat No. 402, Lotus Residency, Indiranagar, Bengaluru - 560038.

1. Term and Duration: The lease tenure shall be 11 months, commencing on 2025-05-01 and expiring on 2026-04-01.
2. Monthly Rent: Preliminary draft discussions referenced a monthly sum of Rs. 24,000/-, which stands superseded. The agreed monthly rent payable on or before the 5th of each month is Rs. 28,000/-.
3. Security Deposit: Refundable interest-free security deposit of Rs. 84,000/-.
4. Notice Period: Either party may terminate by giving 60 days prior written notice.
5. Maintenance: Regular monthly society maintenance charges shall be borne solely by the Tenant.
"""


def main() -> None:
    st.set_page_config(page_title="DocVerify", layout="wide")
    st.title("DocVerify — Grounded Document Verification")
    st.info("Informational tool only. DocVerify does not provide legal advice.")

    health = _check_remote_api()
    remote_ok = health is not None

    with st.sidebar:
        st.subheader("Runtime")
        domain = st.selectbox("Domain", options=["rental"], index=0)
        if remote_ok and health is not None:
            st.success(f"FastAPI Backend ({health['provider']} / {health['model']})")
        else:
            rt = _get_local_runtime()
            st.info(f"Standalone Mode ({rt['llm'].provider} / {rt['llm'].model})")

    tab_extract, tab_ask, tab_review = st.tabs(["Extract & Evidence", "Ask Mode", "Review Queue"])

    with tab_extract:
        uploaded = st.file_uploader("Upload rental agreement (PDF or TXT)", type=["pdf", "txt"])
        if st.button("Load Sample Agreement"):
            st.session_state["sample_text"] = _SAMPLE_CONTRACT
        pasted = st.text_area(
            "Or paste agreement text",
            value=st.session_state.get("sample_text", ""),
            height=170,
        )

        if st.button("Ingest & Extract", type="primary"):
            try:
                if uploaded is not None:
                    ingest_data = _ingest(
                        remote_ok=remote_ok,
                        domain=domain,
                        file_name=uploaded.name,
                        file_bytes=uploaded.getvalue(),
                    )
                elif pasted.strip():
                    ingest_data = _ingest(remote_ok=remote_ok, domain=domain, text=pasted)
                else:
                    st.warning("Upload a file, paste text, or load the sample agreement first.")
                    st.stop()

                doc_id = ingest_data["doc_id"]
                st.session_state["active_doc_id"] = doc_id
                st.session_state["latest_output"] = _extract(remote_ok, doc_id, domain)
                st.success(f"Extracted document `{doc_id}` ({ingest_data['chunks_indexed']} chunks)")
            except Exception as exc:
                st.error(f"Extraction failed: {exc}")

        active_doc_id = st.session_state.get("active_doc_id")
        output = st.session_state.get("latest_output")
        if active_doc_id and output:
            result = output["result"]
            fields = result["fields"]
            found_cnt = sum(1 for v in fields.values() if v["status"] == "found")
            abstained_cnt = sum(1 for v in fields.values() if v["status"] == "not_found")
            review_cnt = sum(1 for v in fields.values() if v["status"] == "needs_review")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Grounded Fields", found_cnt)
            c2.metric("Abstained (not_found)", abstained_cnt)
            c3.metric("Needs Review", review_cnt)
            c4.metric("Latency (ms)", result["metrics"]["latency_ms"])

            rows = [
                {
                    "Field": fname,
                    "Status": entry["status"],
                    "Value": entry["value"],
                    "Page": entry["page"],
                    "Confidence": entry["confidence"],
                    "Evidence Quote": entry["evidence_quote"],
                }
                for fname, entry in fields.items()
            ]
            st.dataframe(rows, width="stretch")

            doc_text = _get_doc_text(remote_ok, active_doc_id)
            focus_field = st.selectbox(
                "Highlight evidence for field",
                options=["All grounded fields", *list(fields.keys())],
            )
            spans: list[tuple[int, int, str]] = []
            for fname, entry in fields.items():
                if focus_field not in ("All grounded fields", fname):
                    continue
                if entry.get("char_span"):
                    s, e = entry["char_span"]
                    spans.append((s, e, fname))

            st.subheader("Source Document with Grounded Evidence")
            st.markdown(render_highlighted_source(doc_text, spans), unsafe_allow_html=True)

    with tab_ask:
        active_doc_id = st.session_state.get("active_doc_id")
        if not active_doc_id:
            st.info("Ingest a document in the first tab to ask questions about it.")
        else:
            question = st.text_input("Ask a question about the active document")
            if st.button("Ask") and question.strip():
                try:
                    ans = _ask(remote_ok, active_doc_id, question)
                    if ans["status"] == "answered":
                        st.success(ans["answer"])
                        for cit in ans["citations"]:
                            st.caption(
                                f"Page {cit['page']} (match {cit['fuzzy_score']}%): \"{cit['quote']}\""
                            )
                    else:
                        st.warning(f"Refused ({ans.get('refusal_reason')}): {ans['answer']}")
                except Exception as exc:
                    st.error(f"Ask request failed: {exc}")

    with tab_review:
        try:
            items = _list_review(remote_ok)
            if not items:
                st.success("No pending items in the review queue.")
            for item in items:
                with st.expander(f"#{item['id']} — {item['doc_id']} / {item['field_name']}"):
                    st.write("Candidate value:", item["candidate_value"])
                    st.write("Evidence quote:", item["evidence_quote"])
                    st.write("Failure reasons:", item["failure_reasons"])
                    new_val = st.text_input("Edited value (optional)", key=f"edit_{item['id']}")
                    col_a, col_e, col_r = st.columns(3)
                    if col_a.button("Approve", key=f"app_{item['id']}"):
                        _resolve_review(remote_ok, item["id"], "approved", item["candidate_value"])
                        st.rerun()
                    if col_e.button("Save Edit", key=f"sav_{item['id']}") and new_val:
                        _resolve_review(remote_ok, item["id"], "edited", new_val)
                        st.rerun()
                    if col_r.button("Reject", key=f"rej_{item['id']}"):
                        _resolve_review(remote_ok, item["id"], "rejected")
                        st.rerun()
        except Exception as exc:
            st.warning(f"Could not load review queue: {exc}")


if __name__ == "__main__":
    main()
