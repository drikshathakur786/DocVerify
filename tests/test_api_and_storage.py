"""Tests for SQLite storage repository, FastAPI endpoints, and UI highlighter."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from docverify.api.app import create_app
from docverify.core.config import Settings
from docverify.core.llm import LLMClient
from docverify.core.retrieval import HybridRetriever
from docverify.core.storage import StorageRepository
from docverify.ui.app import render_highlighted_source


def test_api_end_to_end_ingest_extract_ask_and_review(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'test.db'}"

    def mock_extract(_doc, _ctx, field_names: list[str]) -> str:
        payload = {}
        if "monthly_rent_inr" in field_names:
            payload["monthly_rent_inr"] = {
                "status": "found",
                "value": 30000,
                "evidence_quote": "Monthly rent is Rs. 30,000/-.",
            }
        if "lock_in_months" in field_names:
            # Grounded quote, but impossible value (99 > tenure) or unsupported -> routed to review/abstain.
            payload["lock_in_months"] = {
                "status": "found",
                "value": 99,
                "evidence_quote": "Monthly rent is Rs. 30,000/-.",
            }
        return json.dumps({"fields": payload})

    app = create_app(
        Settings(_env_file=None, DOCVERIFY_LLM_PROVIDER="mock"),
        storage=StorageRepository(db_url),
        retriever=HybridRetriever(),
        llm_client=LLMClient(provider="mock"),
        mock_extractor_fn=mock_extract,
    )
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert "rental" in health.json()["domains"]

    text = "1. Rent: Monthly rent is Rs. 30,000/-.\n2. Deposit: Security deposit Rs. 90,000/-."
    r1 = client.post("/documents/ingest-text", json={"text": text, "domain": "rental"})
    assert r1.status_code == 200
    assert r1.json()["already_existed"] is False
    doc_id = r1.json()["doc_id"]

    # Idempotent re-ingestion
    r2 = client.post("/documents/ingest-text", json={"text": text, "domain": "rental"})
    assert r2.status_code == 200
    assert r2.json()["already_existed"] is True
    assert r2.json()["doc_id"] == doc_id

    ext = client.post("/extract", json={"doc_id": doc_id, "domain": "rental"})
    assert ext.status_code == 200
    assert "X-Request-ID" in ext.headers
    ext_data = ext.json()
    assert ext_data["result"]["fields"]["monthly_rent_inr"]["status"] == "found"
    assert ext_data["result"]["fields"]["lock_in_months"]["status"] == "needs_review"

    queue = client.get("/review-queue", params={"status": "pending"}).json()
    assert len(queue) == 1
    item_id = queue[0]["id"]

    resolved = client.patch(
        f"/review-queue/{item_id}",
        json={"status": "rejected", "reviewer_note": "False positive from rent quote"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "rejected"

    ask_ok = client.post("/ask", json={"doc_id": doc_id, "question": "What is the monthly rent?"})
    assert ask_ok.status_code == 200
    assert ask_ok.json()["status"] == "answered"

    ask_refused = client.post(
        "/ask", json={"doc_id": doc_id, "question": "What is the swimming pool membership fee?"}
    )
    assert ask_refused.status_code == 200
    assert ask_refused.json()["status"] == "refused"


def test_render_highlighted_source_escapes_html_and_marks_spans() -> None:
    text = "<script>alert(1)</script> Rent is Rs. 25,000/-"
    start = text.index("Rent is Rs. 25,000/-")
    html_out = render_highlighted_source(
        text,
        [(start, start + len("Rent is Rs. 25,000/-"), "monthly_rent_inr")],
    )
    assert "<script>" not in html_out
    assert "<mark" in html_out
    assert "Rent is Rs. 25,000/-" in html_out


def test_streamlit_standalone_runtime_without_secrets(tmp_path: Path, monkeypatch) -> None:
    from docverify.ui import app as ui_app

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert ui_app._get_secret("GROQ_API_KEY") is None

    ui_app._get_local_runtime.clear()
    rt = ui_app._get_local_runtime()
    rt["storage"] = StorageRepository(f"sqlite:///{tmp_path / 'st_test.db'}")
    monkeypatch.setattr(ui_app, "_get_local_runtime", lambda: rt)

    ing = ui_app._ingest(remote_ok=False, domain="rental", text=ui_app._SAMPLE_CONTRACT)
    doc_id = ing["doc_id"]
    out = ui_app._extract(False, doc_id, "rental")
    assert out["result"]["fields"]["monthly_rent_inr"]["value"] == 28000

    ask_res = ui_app._ask(False, doc_id, "What is the monthly rent?")
    assert ask_res["status"] == "answered"
    assert isinstance(ui_app._list_review(False), list)

    hero_html = ui_app.render_hero_html("groq", "llama-3.3-70b-versatile", "Standalone")
    assert "DocVerify" in hero_html
    assert not any(line.startswith("    ") for line in hero_html.splitlines())
    kpi_html = ui_app.render_kpi_grid_html(5, 3, 1, 12.4)
    assert "Grounded" in kpi_html and "12 ms" in kpi_html
    assert not any(line.startswith("    ") for line in kpi_html.splitlines())
    cards_html = ui_app.render_field_cards_html(
        {
            "monthly_rent_inr": {
                "status": "found",
                "value": "<script>xss</script>",
                "evidence_quote": "Rent quote",
                "page": 1,
                "confidence": 0.95,
            },
            "lock_in_months": {"status": "not_found", "value": None},
        }
    )
    assert "<script>xss</script>" not in cards_html
    assert "&lt;script&gt;xss&lt;/script&gt;" in cards_html
    assert "Grounded" in cards_html and "Not Found" in cards_html
