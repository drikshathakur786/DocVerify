"""Streamlit UI for DocVerify: glassmorphic, mobile-responsive evidence & QA workspace."""

from __future__ import annotations

import html
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx
import streamlit as st

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

API_URL = os.getenv("DOCVERIFY_API_URL", "http://localhost:8000")

_FIELD_LABELS: dict[str, str] = {
    "landlord_name": "Landlord / Licensor",
    "tenant_name": "Tenant / Licensee",
    "property_address": "Property Address",
    "monthly_rent_inr": "Monthly Rent (INR)",
    "security_deposit_inr": "Security Deposit (INR)",
    "tenure_months": "Lease Tenure (Months)",
    "lock_in_months": "Lock-in Period (Months)",
    "notice_period_days": "Notice Period (Days)",
    "rent_escalation_pct": "Annual Escalation (%)",
    "maintenance_responsibility": "Maintenance Owner",
    "termination_penalty": "Termination Penalty",
    "lease_start_date": "Start Date",
    "lease_end_date": "End Date",
}

_SAMPLE_BENGALURU = """LEAVE AND LICENSE AGREEMENT

This residential rental agreement is made between Rajeshwari Kulkarni (Landlord/Licensor) and Karthik Subramanian (Tenant/Licensee) for Flat No. 402, Lotus Residency, Indiranagar, Bengaluru - 560038.

1. Term and Duration: The lease tenure shall be 11 months, commencing on 2025-05-01 and expiring on 2026-04-01.
2. Monthly Rent: Preliminary draft discussions referenced a monthly sum of Rs. 24,000/-, which stands superseded. The agreed monthly rent payable on or before the 5th of each month is Rs. 28,000/-.
3. Security Deposit: Refundable interest-free security deposit of Rs. 84,000/-. (One-time brokerage of Rs. 15,000/- is non-refundable.)
4. Notice Period: Either party may terminate by giving 60 days prior written notice.
5. Maintenance: Regular monthly society maintenance charges shall be borne solely by the Tenant.
"""

_SAMPLE_DELHI = """RESIDENTIAL LEASE DEED (NEW DELHI)

Lessor: Sanjay Kumar Bansal
Lessee: Kritika Arora
Premises: Second Floor, C-19, Vasant Kunj, New Delhi - 110070.

Article 1 - Term and Duration: The lease tenure shall be 24 months commencing on 2025-01-01 and expiring on 2027-01-01.
Article 2 - Monthly Rent & Deposit: The agreed monthly rent is Rs. 55,000/- per month and refundable Security Deposit is Rs. 1,10,000/-.
Article 3 - Lock-in Period: Both parties agree to a minimum lock-in period of 12 months.
Article 4 - Rent Escalation: Annual escalation of 10% over the prevailing rent after 12 months.
Article 5 - Maintenance: Building maintenance charges shall be shared equally (50% each) between Lessor and Lessee.
Article 6 - Notice & Penalty: 60 days prior written notice post lock-in. Early Termination Penalty: 2 months rent liquidated damages.
"""

# Backward-compatible alias used in tests
_SAMPLE_CONTRACT = _SAMPLE_BENGALURU

_CUSTOM_CSS = """
<style>
  /* Deep obsidian canvas with subtle ambient cyan/indigo glow */
  .stApp {
    background:
      radial-gradient(900px 480px at 8% -6%, rgba(56, 189, 248, 0.14), transparent 60%),
      radial-gradient(760px 440px at 95% 4%, rgba(99, 102, 241, 0.14), transparent 55%),
      #090e1a;
    color: #f1f5f9;
  }

  .block-container {
    max-width: 1120px;
    padding-top: 1.5rem;
    padding-bottom: 3rem;
  }

  /* Hide noisy default Streamlit header bar chrome while keeping menu accessible */
  header[data-testid="stHeader"] {
    background: transparent;
  }

  /* Glass hero banner */
  .dv-hero {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.62), rgba(15, 23, 42, 0.72));
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 18px;
    padding: 1.35rem 1.5rem;
    margin-bottom: 1.15rem;
    box-shadow: 0 18px 42px rgba(2, 6, 23, 0.45);
  }
  .dv-hero-top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
  }
  .dv-brand {
    display: flex;
    align-items: center;
    gap: 0.65rem;
    flex-wrap: wrap;
  }
  .dv-title {
    font-size: 1.75rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    background: linear-gradient(90deg, #f8fafc 0%, #38bdf8 60%, #818cf8 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin: 0;
  }
  .dv-badge {
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #38bdf8;
    background: rgba(56, 189, 248, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.35);
    padding: 0.22rem 0.6rem;
    border-radius: 999px;
  }
  .dv-runtime-pill {
    font-size: 0.78rem;
    font-weight: 600;
    color: #cbd5e1;
    background: rgba(15, 23, 42, 0.7);
    border: 1px solid rgba(148, 163, 184, 0.22);
    padding: 0.34rem 0.75rem;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    gap: 0.42rem;
  }
  .dv-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #22c55e;
    box-shadow: 0 0 8px #22c55e;
    display: inline-block;
  }
  .dv-dot-mock {
    background: #f59e0b;
    box-shadow: 0 0 8px #f59e0b;
  }
  .dv-subtitle {
    margin: 0.55rem 0 0 0;
    color: #cbd5e1;
    font-size: 0.95rem;
    line-height: 1.45;
  }
  .dv-disclaimer {
    margin-top: 0.45rem;
    color: #64748b;
    font-size: 0.78rem;
  }

  /* Responsive KPI grid */
  .dv-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
    gap: 0.75rem;
    margin: 0.75rem 0 1.15rem 0;
  }
  .dv-kpi {
    background: rgba(17, 24, 39, 0.65);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 14px;
    padding: 0.85rem 1rem;
  }
  .dv-kpi-label {
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94a3b8;
    font-weight: 600;
  }
  .dv-kpi-val {
    font-size: 1.45rem;
    font-weight: 800;
    margin-top: 0.22rem;
    color: #f8fafc;
  }
  .dv-kpi-green { border-top: 2px solid #22c55e; }
  .dv-kpi-amber { border-top: 2px solid #f59e0b; }
  .dv-kpi-purple { border-top: 2px solid #a855f7; }
  .dv-kpi-cyan { border-top: 2px solid #38bdf8; }

  /* Responsive Field Cards Grid */
  .dv-card-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: 0.85rem;
    margin-top: 0.65rem;
  }
  .dv-card {
    background: rgba(17, 24, 39, 0.62);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 14px;
    padding: 0.95rem 1.05rem;
    transition: border-color 0.2s ease, transform 0.15s ease;
  }
  .dv-card:hover {
    border-color: rgba(56, 189, 248, 0.45);
  }
  .dv-card-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 0.45rem;
  }
  .dv-card-title {
    font-size: 0.84rem;
    font-weight: 700;
    color: #cbd5e1;
  }
  .dv-pill {
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    padding: 0.16rem 0.52rem;
    border-radius: 999px;
    white-space: nowrap;
  }
  .dv-pill-found {
    color: #4ade80;
    background: rgba(34, 197, 94, 0.14);
    border: 1px solid rgba(34, 197, 94, 0.38);
  }
  .dv-pill-not_found {
    color: #fbbf24;
    background: rgba(245, 158, 11, 0.14);
    border: 1px solid rgba(245, 158, 11, 0.35);
  }
  .dv-pill-needs_review {
    color: #c084fc;
    background: rgba(168, 85, 247, 0.15);
    border: 1px solid rgba(168, 85, 247, 0.4);
  }
  .dv-card-value {
    font-size: 1.12rem;
    font-weight: 700;
    color: #f8fafc;
    word-break: break-word;
    margin-bottom: 0.45rem;
  }
  .dv-card-muted {
    font-size: 0.92rem;
    font-style: italic;
    color: #64748b;
    margin-bottom: 0.35rem;
  }
  .dv-card-quote {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.77rem;
    line-height: 1.45;
    color: #94a3b8;
    background: rgba(9, 14, 26, 0.65);
    border-left: 2px solid #38bdf8;
    padding: 0.45rem 0.6rem;
    border-radius: 6px;
    word-break: break-word;
  }
  .dv-card-meta {
    margin-top: 0.42rem;
    font-size: 0.74rem;
    color: #64748b;
  }

  /* Citation card for Ask Mode */
  .dv-citation {
    background: rgba(17, 24, 39, 0.7);
    border: 1px solid rgba(56, 189, 248, 0.25);
    border-left: 3px solid #38bdf8;
    border-radius: 10px;
    padding: 0.7rem 0.9rem;
    margin-top: 0.5rem;
    font-size: 0.86rem;
    color: #e2e8f0;
  }

  /* Polish Streamlit tabs & buttons */
  button[data-baseweb="tab"] {
    font-weight: 600 !important;
    border-radius: 10px 10px 0 0 !important;
  }
  .stButton > button[kind="primary"] {
    background: linear-gradient(90deg, #0284c7, #4f46e5) !important;
    border: none !important;
    color: #ffffff !important;
    font-weight: 700 !important;
    border-radius: 10px !important;
    min-height: 44px !important;
  }
  .stButton > button {
    border-radius: 10px !important;
    min-height: 42px !important;
  }

  /* Mobile responsiveness (phones <= 768px) */
  @media (max-width: 768px) {
    .block-container {
      padding-left: 0.85rem !important;
      padding-right: 0.85rem !important;
      padding-top: 0.85rem !important;
    }
    .dv-hero {
      padding: 1rem 1.05rem;
      border-radius: 14px;
    }
    .dv-title {
      font-size: 1.42rem;
    }
    .dv-card-grid {
      grid-template-columns: 1fr;
    }
    .dv-kpi-grid {
      grid-template-columns: repeat(2, 1fr);
    }
    div[data-testid="stHorizontalBlock"] {
      flex-wrap: wrap !important;
      gap: 0.5rem !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {
      min-width: 100% !important;
      flex: 1 1 100% !important;
    }
    div[data-baseweb="tab-list"] {
      overflow-x: auto !important;
      flex-wrap: nowrap !important;
    }
  }
</style>
"""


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


def render_hero_html(provider: str, model: str, mode_label: str) -> str:
    """Render the glassmorphic top header card with runtime badge and disclaimer."""
    dot_cls = "dv-dot dv-dot-mock" if provider == "mock" else "dv-dot"
    runtime_text = html.escape(f"{mode_label} • {provider} / {model}")
    return f"""
    <div class="dv-hero">
      <div class="dv-hero-top">
        <div class="dv-brand">
          <h1 class="dv-title">DocVerify</h1>
          <span class="dv-badge">Grounded Extraction</span>
        </div>
        <div class="dv-runtime-pill">
          <span class="{dot_cls}"></span>
          <span>{runtime_text}</span>
        </div>
      </div>
      <p class="dv-subtitle">
        Extracts structured contract terms, verifies every value against verbatim source quotes, and abstains when evidence is missing.
      </p>
      <div class="dv-disclaimer">Informational use only — DocVerify does not provide legal advice.</div>
    </div>
    """


def render_kpi_grid_html(
    found_cnt: int,
    abstained_cnt: int,
    review_cnt: int,
    latency_ms: float,
) -> str:
    """Render a 4-card CSS Grid KPI strip that adapts cleanly to mobile (2x2) and desktop (4x1)."""
    return f"""
    <div class="dv-kpi-grid">
      <div class="dv-kpi dv-kpi-green">
        <div class="dv-kpi-label">Grounded</div>
        <div class="dv-kpi-val">{found_cnt}</div>
      </div>
      <div class="dv-kpi dv-kpi-amber">
        <div class="dv-kpi-label">Abstained</div>
        <div class="dv-kpi-val">{abstained_cnt}</div>
      </div>
      <div class="dv-kpi dv-kpi-purple">
        <div class="dv-kpi-label">Needs Review</div>
        <div class="dv-kpi-val">{review_cnt}</div>
      </div>
      <div class="dv-kpi dv-kpi-cyan">
        <div class="dv-kpi-label">Latency</div>
        <div class="dv-kpi-val">{latency_ms:.0f} ms</div>
      </div>
    </div>
    """


def render_field_cards_html(fields: dict[str, dict[str, Any]], status_filter: str = "all") -> str:
    """Render responsive glassmorphic cards for extracted contract fields."""
    cards: list[str] = []
    status_labels = {
        "found": "Grounded",
        "not_found": "Not Found",
        "needs_review": "Needs Review",
    }
    for fname, entry in fields.items():
        status = str(entry.get("status", "not_found"))
        if status_filter != "all" and status != status_filter:
            continue
        label = html.escape(_FIELD_LABELS.get(fname, fname.replace("_", " ").title()))
        pill = html.escape(status_labels.get(status, status))
        pill_cls = f"dv-pill dv-pill-{html.escape(status)}"

        if status == "found" and entry.get("value") is not None:
            val_html = f'<div class="dv-card-value">{html.escape(str(entry["value"]))}</div>'
        elif status == "needs_review":
            val_html = '<div class="dv-card-muted">Flagged for human verification</div>'
        else:
            val_html = '<div class="dv-card-muted">Not present in source document</div>'

        quote = entry.get("evidence_quote")
        quote_html = (
            f'<div class="dv-card-quote">"{html.escape(str(quote))}"</div>'
            if quote
            else ""
        )

        page = entry.get("page")
        conf = float(entry.get("confidence", 0.0) or 0.0)
        meta_parts = [f"<code>{html.escape(fname)}</code>"]
        if page:
            meta_parts.append(f"Page {int(page)}")
        if status == "found":
            meta_parts.append(f"Conf {conf:.0%}")
        meta_html = f'<div class="dv-card-meta">{" · ".join(meta_parts)}</div>'

        cards.append(
            f'<div class="dv-card">'
            f'<div class="dv-card-head"><span class="dv-card-title">{label}</span>'
            f'<span class="{pill_cls}">{pill}</span></div>'
            f"{val_html}{quote_html}{meta_html}</div>"
        )

    if not cards:
        return '<div class="dv-card-muted">No fields match the selected filter.</div>'
    return f'<div class="dv-card-grid">{"".join(cards)}</div>'


def render_highlighted_source(text: str, spans: list[tuple[int, int, str]]) -> str:
    """Render HTML-safe document text with `<mark>` highlights for verified evidence spans."""
    container_style = (
        "max-height: 460px; overflow-y: auto; border: 1px solid rgba(148,163,184,0.22); "
        "padding: 14px; border-radius: 12px; background: rgba(9, 14, 26, 0.85); "
        "color: #e2e8f0; white-space: pre-wrap; word-break: break-word; "
        "font-family: ui-monospace, SFMono-Regular, Menlo, monospace; "
        "font-size: 0.84rem; line-height: 1.55;"
    )
    if not spans:
        return f"<div style='{container_style}'>{html.escape(text)}</div>"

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
            "style='background: rgba(56, 189, 248, 0.24); color: #f8fafc; "
            "border-bottom: 2px solid #38bdf8; padding: 1px 4px; border-radius: 4px;'>"
            f"{snippet}</mark>"
        )
        cursor = end
    parts.append(html.escape(text[cursor:]))
    return f"<div style='{container_style}'>{''.join(parts)}</div>"


@st.cache_resource
def _get_local_runtime() -> dict[str, Any]:
    """Initialize in-process DocVerify runtime for standalone Streamlit hosting."""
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
        provider, model = "groq", "llama-3.3-70b-versatile"
    elif gemini_key:
        provider, model = "gemini", "gemini-2.5-flash"
    elif openai_key:
        provider, model = "openai", "gpt-4o-mini"
    else:
        provider, model = "mock", "mock-strict-v1"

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


def _render_extract_tab(remote_ok: bool, domain: str) -> None:
    col_s1, col_s2 = st.columns(2)
    if col_s1.button("Sample 1: Bengaluru Agreement (Missing Lock-in + Superseded Rent)", use_container_width=True):
        st.session_state["sample_text"] = _SAMPLE_BENGALURU
    if col_s2.button("Sample 2: Delhi Lease Deed (Full Clauses + Escalation)", use_container_width=True):
        st.session_state["sample_text"] = _SAMPLE_DELHI

    uploaded = st.file_uploader("Upload contract (PDF or TXT)", type=["pdf", "txt"])
    pasted = st.text_area(
        "Or paste contract text",
        value=st.session_state.get("sample_text", ""),
        height=165,
        placeholder="Paste an Indian residential rental agreement or click a sample above...",
    )

    if st.button("Verify & Extract Terms", type="primary", use_container_width=True):
        try:
            with st.spinner("Chunking, retrieving, extracting, and verifying quotes..."):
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
                    st.warning("Upload a file, paste text, or pick a sample agreement above.")
                    return

                doc_id = ingest_data["doc_id"]
                st.session_state["active_doc_id"] = doc_id
                st.session_state["latest_output"] = _extract(remote_ok, doc_id, domain)
        except Exception as exc:
            st.error(f"Extraction failed: {exc}")

    active_doc_id = st.session_state.get("active_doc_id")
    output = st.session_state.get("latest_output")
    if not (active_doc_id and output):
        return

    result = output["result"]
    fields = result["fields"]
    found_cnt = sum(1 for v in fields.values() if v["status"] == "found")
    abstained_cnt = sum(1 for v in fields.values() if v["status"] == "not_found")
    review_cnt = sum(1 for v in fields.values() if v["status"] == "needs_review")
    latency_ms = float(result["metrics"]["latency_ms"])

    st.markdown(
        render_kpi_grid_html(found_cnt, abstained_cnt, review_cnt, latency_ms),
        unsafe_allow_html=True,
    )

    if output.get("repaired_fields"):
        st.caption(
            f"Self-repair retried: {', '.join(output['repaired_fields'])} · Chunks inspected: {output.get('chunks_used', 0)}"
        )

    col_f, col_dl = st.columns([3, 1])
    status_filter = col_f.selectbox(
        "Filter fields",
        options=["all", "found", "not_found", "needs_review"],
        format_func=lambda s: {
            "all": "All Fields",
            "found": "Grounded Only",
            "not_found": "Abstained (Not Found)",
            "needs_review": "Needs Review",
        }[s],
    )
    col_dl.download_button(
        "Export JSON",
        data=json.dumps(output, indent=2),
        file_name=f"{active_doc_id}_verified.json",
        mime="application/json",
        use_container_width=True,
    )

    st.markdown(render_field_cards_html(fields, status_filter=status_filter), unsafe_allow_html=True)

    st.markdown("#### Source Document Evidence")
    doc_text = _get_doc_text(remote_ok, active_doc_id)
    focus_field = st.selectbox(
        "Highlight field in source",
        options=["All grounded fields", *list(fields.keys())],
    )
    spans: list[tuple[int, int, str]] = []
    for fname, entry in fields.items():
        if focus_field not in ("All grounded fields", fname):
            continue
        if entry.get("char_span"):
            s, e = entry["char_span"]
            spans.append((s, e, fname))
    st.markdown(render_highlighted_source(doc_text, spans), unsafe_allow_html=True)


def _render_ask_tab(remote_ok: bool) -> None:
    active_doc_id = st.session_state.get("active_doc_id")
    if not active_doc_id:
        st.info("Extract a document in the first tab first to unlock Grounded Ask Mode.")
        return

    st.caption("Ask Mode answers only from retrieved clauses and refuses unsupported questions.")
    q1, q2, q3 = st.columns(3)
    if q1.button("What is the monthly rent?", use_container_width=True):
        st.session_state["ask_q"] = "What is the monthly rent?"
    if q2.button("What is the notice period?", use_container_width=True):
        st.session_state["ask_q"] = "What is the notice period?"
    if q3.button("Is there a pet fee? (Test Refusal)", use_container_width=True):
        st.session_state["ask_q"] = "What is the pet vaccination fee?"

    question = st.text_input(
        "Your question",
        value=st.session_state.get("ask_q", ""),
        placeholder="e.g., Who pays society maintenance charges?",
    )
    if st.button("Ask Document", type="primary", use_container_width=True) and question.strip():
        try:
            ans = _ask(remote_ok, active_doc_id, question)
            if ans["status"] == "answered":
                st.success(ans["answer"])
                for cit in ans["citations"]:
                    st.markdown(
                        f'<div class="dv-citation"><b>Page {cit["page"]} · Match {cit["fuzzy_score"]}%</b><br>'
                        f'"{html.escape(cit["quote"])}"</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.warning(f"Refused ({ans.get('refusal_reason')}): {ans['answer']}")
        except Exception as exc:
            st.error(f"Ask request failed: {exc}")


def _render_review_tab(remote_ok: bool) -> None:
    try:
        items = _list_review(remote_ok)
        if not items:
            st.success("Queue clear — no flagged fields await human review.")
            return
        for item in items:
            with st.expander(f"#{item['id']} · {item['field_name']} ({item['doc_id']})"):
                st.write("**Candidate value:**", item["candidate_value"])
                st.write("**Evidence quote:**", item["evidence_quote"] or "—")
                st.write("**Failure reasons:**", ", ".join(item["failure_reasons"]))
                new_val = st.text_input("Override value (optional)", key=f"edit_{item['id']}")
                c_a, c_e, c_r = st.columns(3)
                if c_a.button("Approve", key=f"app_{item['id']}", use_container_width=True):
                    _resolve_review(remote_ok, item["id"], "approved", item["candidate_value"])
                    st.rerun()
                if c_e.button("Save Edit", key=f"sav_{item['id']}", use_container_width=True) and new_val:
                    _resolve_review(remote_ok, item["id"], "edited", new_val)
                    st.rerun()
                if c_r.button("Reject", key=f"rej_{item['id']}", use_container_width=True):
                    _resolve_review(remote_ok, item["id"], "rejected")
                    st.rerun()
    except Exception as exc:
        st.warning(f"Could not load review queue: {exc}")


def main() -> None:
    st.set_page_config(
        page_title="DocVerify — Grounded Contract Verification",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)

    health = _check_remote_api()
    remote_ok = health is not None
    if remote_ok and health is not None:
        provider, model, mode_label = health["provider"], health["model"], "API"
    else:
        rt = _get_local_runtime()
        provider, model, mode_label = rt["llm"].provider, rt["llm"].model, "Standalone"

    st.markdown(render_hero_html(provider, model, mode_label), unsafe_allow_html=True)

    domain = "rental"
    tab_extract, tab_ask, tab_review = st.tabs(
        ["Extract & Verify", "Ask Mode", "Review Queue"]
    )
    with tab_extract:
        _render_extract_tab(remote_ok, domain)
    with tab_ask:
        _render_ask_tab(remote_ok)
    with tab_review:
        _render_review_tab(remote_ok)


if __name__ == "__main__":
    main()
