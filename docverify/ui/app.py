"""Streamlit UI for DocVerify: warm editorial glassmorphism, mobile-first evidence & QA."""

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

_LOGO_PNG_PATH = _REPO_ROOT / "docs" / "assets" / "docverify_logo.png"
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

_LOGO_SVG_INLINE = """
<svg width="42" height="42" viewBox="0 0 128 128" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <rect x="6" y="6" width="116" height="116" rx="28" fill="#14532D"/>
  <path d="M35 28C35 25.7909 36.7909 24 39 24H71L89 42V92C89 94.2091 87.2091 96 85 96H39C36.7909 96 35 94.2091 35 92V28Z" fill="#F7F5F0"/>
  <path d="M71 24V38C71 40.2091 72.7909 42 75 42H89L71 24Z" fill="#D6D3CD"/>
  <rect x="45" y="50" width="34" height="4.5" rx="2.25" fill="#18181B" fill-opacity="0.78"/>
  <rect x="45" y="61" width="26" height="4.5" rx="2.25" fill="#18181B" fill-opacity="0.38"/>
  <rect x="45" y="72" width="20" height="4.5" rx="2.25" fill="#18181B" fill-opacity="0.38"/>
  <circle cx="88" cy="86" r="22" fill="#0B2E1A"/>
  <circle cx="88" cy="86" r="18.5" fill="#D97706"/>
  <path d="M80.5 86.2L85.6 91.2L96.2 80.5" stroke="#FFFBEB" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""

_ICONS: dict[str, str] = {
    "check": '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>',
    "minus": '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="8" y1="12" x2="16" y2="12"/></svg>',
    "alert": '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
    "file": '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
    "clock": '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
}

_CUSTOM_CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@400;500&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

  .stApp {
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    background:
      radial-gradient(880px 460px at 6% -4%, rgba(20, 83, 45, 0.08), transparent 60%),
      radial-gradient(740px 420px at 96% 2%, rgba(217, 119, 6, 0.08), transparent 55%),
      #F6F4EE;
    color: #18181B;
  }

  .block-container {
    max-width: 1120px;
    padding-top: 1.4rem;
    padding-bottom: 3rem;
  }

  header[data-testid="stHeader"] {
    background: transparent;
  }

  /* Frosted editorial glass header */
  .dv-hero {
    background: rgba(255, 255, 255, 0.72);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    border: 1px solid rgba(24, 24, 27, 0.09);
    border-radius: 20px;
    padding: 1.35rem 1.55rem;
    margin-bottom: 1.15rem;
    box-shadow: 0 12px 34px rgba(24, 24, 27, 0.06);
  }
  .dv-hero-top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.85rem;
  }
  .dv-brand {
    display: flex;
    align-items: center;
    gap: 0.85rem;
  }
  .dv-title {
    font-family: 'Instrument Serif', Georgia, serif;
    font-size: 2.05rem;
    font-weight: 400;
    letter-spacing: -0.02em;
    color: #14532D;
    line-height: 1;
    margin: 0;
  }
  .dv-tagline-chip {
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: #14532D;
    background: rgba(20, 83, 45, 0.08);
    border: 1px solid rgba(20, 83, 45, 0.22);
    padding: 0.22rem 0.6rem;
    border-radius: 999px;
  }
  .dv-runtime-pill {
    font-size: 0.76rem;
    font-weight: 600;
    color: #3F3F46;
    background: rgba(246, 244, 238, 0.85);
    border: 1px solid rgba(24, 24, 27, 0.10);
    padding: 0.36rem 0.78rem;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
  }
  .dv-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #15803D;
    display: inline-block;
  }
  .dv-dot-mock {
    background: #D97706;
  }
  .dv-subtitle {
    margin: 0.7rem 0 0 0;
    color: #3F3F46;
    font-size: 0.95rem;
    line-height: 1.5;
  }
  .dv-disclaimer {
    margin-top: 0.45rem;
    color: #71717A;
    font-size: 0.77rem;
  }

  /* Responsive KPI strip */
  .dv-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
    gap: 0.75rem;
    margin: 0.8rem 0 1.2rem 0;
  }
  .dv-kpi {
    background: rgba(255, 255, 255, 0.72);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid rgba(24, 24, 27, 0.08);
    border-radius: 16px;
    padding: 0.9rem 1.05rem;
    box-shadow: 0 6px 20px rgba(24, 24, 27, 0.04);
  }
  .dv-kpi-head {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #71717A;
    font-weight: 700;
  }
  .dv-kpi-val {
    font-size: 1.55rem;
    font-weight: 800;
    margin-top: 0.28rem;
    color: #18181B;
  }
  .dv-kpi-green { border-left: 3px solid #14532D; }
  .dv-kpi-amber { border-left: 3px solid #D97706; }
  .dv-kpi-crimson { border-left: 3px solid #991B1B; }
  .dv-kpi-ink { border-left: 3px solid #3F3F46; }

  /* Responsive Field Cards */
  .dv-card-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(285px, 1fr));
    gap: 0.85rem;
    margin-top: 0.65rem;
  }
  .dv-card {
    background: rgba(255, 255, 255, 0.76);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid rgba(24, 24, 27, 0.08);
    border-radius: 16px;
    padding: 1rem 1.1rem;
    box-shadow: 0 6px 18px rgba(24, 24, 27, 0.04);
    transition: transform 0.15s ease, border-color 0.2s ease;
  }
  .dv-card:hover {
    border-color: rgba(20, 83, 45, 0.35);
    transform: translateY(-1px);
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
    color: #3F3F46;
  }
  .dv-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.28rem;
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    padding: 0.18rem 0.55rem;
    border-radius: 999px;
    white-space: nowrap;
  }
  .dv-pill-found {
    color: #14532D;
    background: rgba(20, 83, 45, 0.10);
    border: 1px solid rgba(20, 83, 45, 0.25);
  }
  .dv-pill-not_found {
    color: #B45309;
    background: rgba(217, 119, 6, 0.11);
    border: 1px solid rgba(217, 119, 6, 0.28);
  }
  .dv-pill-needs_review {
    color: #991B1B;
    background: rgba(153, 27, 27, 0.10);
    border: 1px solid rgba(153, 27, 27, 0.28);
  }
  .dv-card-value {
    font-size: 1.12rem;
    font-weight: 700;
    color: #18181B;
    word-break: break-word;
    margin-bottom: 0.45rem;
  }
  .dv-card-muted {
    font-size: 0.9rem;
    font-style: italic;
    color: #71717A;
    margin-bottom: 0.35rem;
  }
  .dv-card-quote {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.76rem;
    line-height: 1.5;
    color: #3F3F46;
    background: rgba(246, 244, 238, 0.9);
    border-left: 2.5px solid #D97706;
    padding: 0.48rem 0.65rem;
    border-radius: 6px;
    word-break: break-word;
  }
  .dv-card-meta {
    margin-top: 0.48rem;
    font-size: 0.74rem;
    color: #71717A;
  }

  .dv-citation {
    background: rgba(255, 255, 255, 0.78);
    border: 1px solid rgba(24, 24, 27, 0.09);
    border-left: 3px solid #14532D;
    border-radius: 12px;
    padding: 0.75rem 0.95rem;
    margin-top: 0.55rem;
    font-size: 0.86rem;
    color: #18181B;
  }

  /* Refine native Streamlit buttons & inputs */
  button[data-baseweb="tab"] {
    font-weight: 600 !important;
    color: #3F3F46 !important;
  }
  button[data-baseweb="tab"][aria-selected="true"] {
    color: #14532D !important;
  }
  .stButton > button[kind="primary"] {
    background: #14532D !important;
    border: 1px solid #0B2E1A !important;
    color: #F7F5F0 !important;
    font-weight: 700 !important;
    border-radius: 11px !important;
    min-height: 44px !important;
    box-shadow: 0 6px 16px rgba(20, 83, 45, 0.18);
  }
  .stButton > button[kind="primary"]:hover {
    background: #166534 !important;
  }
  .stButton > button {
    border-radius: 11px !important;
    min-height: 42px !important;
    border: 1px solid rgba(24, 24, 27, 0.12) !important;
    background: rgba(255, 255, 255, 0.78) !important;
    color: #18181B !important;
  }

  /* Mobile viewport adaptation */
  @media (max-width: 768px) {
    .block-container {
      padding-left: 0.85rem !important;
      padding-right: 0.85rem !important;
      padding-top: 0.8rem !important;
    }
    .dv-hero {
      padding: 1rem 1.05rem;
      border-radius: 16px;
    }
    .dv-title {
      font-size: 1.65rem;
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
    """Render the frosted editorial glass header with bespoke SVG logo and runtime badge."""
    dot_cls = "dv-dot dv-dot-mock" if provider == "mock" else "dv-dot"
    runtime_text = html.escape(f"{mode_label} · {provider} / {model}")
    return f"""
    <div class="dv-hero">
      <div class="dv-hero-top">
        <div class="dv-brand">
          {_LOGO_SVG_INLINE}
          <div>
            <div style="display:flex; align-items:center; gap:0.55rem; flex-wrap:wrap;">
              <h1 class="dv-title">DocVerify</h1>
              <span class="dv-tagline-chip">Verified Clauses</span>
            </div>
          </div>
        </div>
        <div class="dv-runtime-pill">
          <span class="{dot_cls}"></span>
          <span>{runtime_text}</span>
        </div>
      </div>
      <p class="dv-subtitle">
        Extracts contract terms, proves every value against verbatim source text, and abstains when evidence is missing.
      </p>
      <div class="dv-disclaimer">Informational analysis only — does not constitute legal advice.</div>
    </div>
    """


def render_kpi_grid_html(
    found_cnt: int,
    abstained_cnt: int,
    review_cnt: int,
    latency_ms: float,
) -> str:
    """Render a 4-card CSS Grid KPI strip adapting between 4x1 desktop and 2x2 mobile."""
    return f"""
    <div class="dv-kpi-grid">
      <div class="dv-kpi dv-kpi-green">
        <div class="dv-kpi-head">{_ICONS['check']} <span>Grounded</span></div>
        <div class="dv-kpi-val">{found_cnt}</div>
      </div>
      <div class="dv-kpi dv-kpi-amber">
        <div class="dv-kpi-head">{_ICONS['minus']} <span>Abstained</span></div>
        <div class="dv-kpi-val">{abstained_cnt}</div>
      </div>
      <div class="dv-kpi dv-kpi-crimson">
        <div class="dv-kpi-head">{_ICONS['alert']} <span>Review Queue</span></div>
        <div class="dv-kpi-val">{review_cnt}</div>
      </div>
      <div class="dv-kpi dv-kpi-ink">
        <div class="dv-kpi-head">{_ICONS['clock']} <span>Latency</span></div>
        <div class="dv-kpi-val">{latency_ms:.0f} ms</div>
      </div>
    </div>
    """


def render_field_cards_html(fields: dict[str, dict[str, Any]], status_filter: str = "all") -> str:
    """Render responsive frosted glass cards for extracted contract fields."""
    cards: list[str] = []
    status_meta = {
        "found": ("Grounded", _ICONS["check"]),
        "not_found": ("Not Found", _ICONS["minus"]),
        "needs_review": ("Needs Review", _ICONS["alert"]),
    }
    for fname, entry in fields.items():
        status = str(entry.get("status", "not_found"))
        if status_filter != "all" and status != status_filter:
            continue
        label = html.escape(_FIELD_LABELS.get(fname, fname.replace("_", " ").title()))
        pill_text, icon_svg = status_meta.get(status, (status, _ICONS["file"]))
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
            meta_parts.append(f"Confidence {conf:.0%}")
        meta_html = f'<div class="dv-card-meta">{" · ".join(meta_parts)}</div>'

        cards.append(
            f'<div class="dv-card">'
            f'<div class="dv-card-head"><span class="dv-card-title">{label}</span>'
            f'<span class="{pill_cls}">{icon_svg}<span>{html.escape(pill_text)}</span></span></div>'
            f"{val_html}{quote_html}{meta_html}</div>"
        )

    if not cards:
        return '<div class="dv-card-muted">No fields match the selected filter.</div>'
    return f'<div class="dv-card-grid">{"".join(cards)}</div>'


def render_highlighted_source(text: str, spans: list[tuple[int, int, str]]) -> str:
    """Render HTML-safe document text with `<mark>` highlights for verified evidence spans."""
    container_style = (
        "max-height: 460px; overflow-y: auto; border: 1px solid rgba(24,24,27,0.12); "
        "padding: 15px; border-radius: 14px; background: #FCFBF8; "
        "color: #18181B; white-space: pre-wrap; word-break: break-word; "
        "font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace; "
        "font-size: 0.83rem; line-height: 1.6;"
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
            "style='background: rgba(251, 191, 36, 0.34); color: #18181B; "
            "border-bottom: 2px solid #D97706; padding: 1px 4px; border-radius: 4px;'>"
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
    if col_s1.button("Sample 1: Bengaluru Agreement (Superseded Rent + Missing Lock-in)", use_container_width=True):
        st.session_state["sample_text"] = _SAMPLE_BENGALURU
    if col_s2.button("Sample 2: Delhi Lease Deed (Complete Clauses)", use_container_width=True):
        st.session_state["sample_text"] = _SAMPLE_DELHI

    uploaded = st.file_uploader("Upload contract (PDF or TXT)", type=["pdf", "txt"])
    pasted = st.text_area(
        "Or paste contract text",
        value=st.session_state.get("sample_text", ""),
        height=165,
        placeholder="Paste an Indian residential rental agreement or select a sample above...",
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
        st.info("Extract a document in the first tab first to use Grounded Ask Mode.")
        return

    st.caption("Ask Mode answers only from retrieved clauses and refuses unsupported questions.")
    q1, q2, q3 = st.columns(3)
    if q1.button("What is the monthly rent?", use_container_width=True):
        st.session_state["ask_q"] = "What is the monthly rent?"
    if q2.button("What is the notice period?", use_container_width=True):
        st.session_state["ask_q"] = "What is the notice period?"
    if q3.button("Is there a pet fee? (Refusal test)", use_container_width=True):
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
    page_icon = str(_LOGO_PNG_PATH) if _LOGO_PNG_PATH.exists() else None
    st.set_page_config(
        page_title="DocVerify — Grounded Contract Verification",
        page_icon=page_icon,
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
