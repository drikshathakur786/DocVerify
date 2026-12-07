"""Tests for verification, LangGraph repair/abstention pipeline, and Ask mode."""

from __future__ import annotations

import json

from docverify.core.ask import GroundedQA
from docverify.core.chunking import chunk_document
from docverify.core.graph import DocVerifyPipeline
from docverify.core.llm import LLMClient
from docverify.core.parsing import parse_text
from docverify.core.retrieval import HybridRetriever
from docverify.core.schemas import FieldResult
from docverify.core.verify import DocumentVerifier, match_quote_in_source
from docverify.domains.rental.validators import RENTAL_DOMAIN


def test_match_quote_exact_and_fuzzy() -> None:
    doc = parse_text("1. Monthly Rent: Rs. 28,000/- payable by the 5th of each month.")
    exact = match_quote_in_source("Monthly Rent: Rs. 28,000/-", doc)
    assert exact.matched and exact.score == 100.0 and exact.char_span is not None

    # Minor typo in quote still matches >= 90 fuzzy threshold.
    fuzzy = match_quote_in_source("Montly Rent: Rs. 28,000/- payable by the 5th", doc)
    assert fuzzy.matched and fuzzy.score >= 90.0

    absent = match_quote_in_source("Security deposit of Rs. 5,00,000/-", doc)
    assert not absent.matched


def test_verifier_flags_ungrounded_and_rule_errors() -> None:
    doc = parse_text(
        "1. Term: 11 months from 2025-05-01 to 2026-04-01.\n"
        "2. Lock-in: Lock-in period is 6 months.\n"
    )
    fields = {
        "tenure_months": FieldResult(
            status="found",
            value=11,
            evidence_quote="Term: 11 months from 2025-05-01 to 2026-04-01.",
        ),
        "lock_in_months": FieldResult(
            status="found",
            value=18,  # Violates lock_in <= tenure!
            evidence_quote="Lock-in period is 6 months.",
        ),
        "monthly_rent_inr": FieldResult(
            status="found",
            value=25000,
            evidence_quote="Invented quote that does not exist.",
        ),
    }
    verifier = DocumentVerifier(domain=RENTAL_DOMAIN, llm_client=LLMClient(provider="mock"))
    report = verifier.verify(doc, fields)
    assert not report.passed
    assert "lock_in_months" in report.failing_fields
    assert "monthly_rent_inr" in report.failing_fields
    assert "tenure_months" not in report.failing_fields


def test_langgraph_pipeline_repairs_and_never_returns_ungrounded_found() -> None:
    doc = parse_text(
        "LEAVE AND LICENSE\n"
        "1. Parties: Between Rajesh Kulkarni (Landlord) and Priya Malhotra (Tenant) at Flat 10, Pune.\n"
        "2. Rent: Monthly rent is Rs. 30,000/-.\n"
        "3. Deposit: Refundable security deposit is Rs. 90,000/-.\n"
    )
    calls = {"n": 0}

    def scripted_extractor(_doc, context_text: str, _fields: list[str]) -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            # First pass: rent has an ungrounded quote, lock_in is hallucinated!
            return json.dumps(
                {
                    "fields": {
                        "monthly_rent_inr": {
                            "status": "found",
                            "value": 30000,
                            "evidence_quote": "Fabricated rent quote not in text",
                        },
                        "security_deposit_inr": {
                            "status": "found",
                            "value": 90000,
                            "evidence_quote": "Refundable security deposit is Rs. 90,000/-.",
                        },
                        "lock_in_months": {
                            "status": "found",
                            "value": 6,
                            "evidence_quote": "Fabricated lock-in quote",
                        },
                    }
                }
            )
        # Repair pass sees failure reason and fixes rent quote while abstaining on lock_in.
        assert "REPAIR INSTRUCTIONS" in context_text
        return json.dumps(
            {
                "fields": {
                    "monthly_rent_inr": {
                        "status": "found",
                        "value": 30000,
                        "evidence_quote": "Monthly rent is Rs. 30,000/-.",
                    },
                    "lock_in_months": {
                        "status": "not_found",
                        "value": None,
                        "evidence_quote": None,
                    },
                }
            }
        )

    pipeline = DocVerifyPipeline(
        domain=RENTAL_DOMAIN,
        llm_client=LLMClient(provider="mock"),
        retriever=HybridRetriever(),
        mock_extractor_fn=scripted_extractor,
    )
    out = pipeline.run(doc)
    assert calls["n"] == 2
    assert out.result.fields["monthly_rent_inr"].status == "found"
    assert out.result.fields["monthly_rent_inr"].value == 30000
    assert out.result.fields["monthly_rent_inr"].char_span is not None
    assert out.result.fields["lock_in_months"].status == "not_found"


def test_ask_mode_cites_or_refuses() -> None:
    doc = parse_text(
        "1. Monthly Rent: The monthly rent is Rs. 24,000/- payable on the 5th.\n"
        "2. Security Deposit: Interest-free deposit of Rs. 72,000/-.\n",
        doc_id="ask_doc_1",
    )
    retriever = HybridRetriever()
    retriever.index_chunks(doc.doc_id, chunk_document(doc, min_chunk_chars=10))
    qa = GroundedQA(retriever=retriever, llm_client=LLMClient(provider="mock"))

    answered = qa.ask(doc, "What is the monthly rent?")
    assert answered.status == "answered"
    assert answered.citations
    assert "24,000" in answered.citations[0].quote

    refused = qa.ask(doc, "What is the pet vaccination policy and swimming pool fee?")
    assert refused.status == "refused"
    assert refused.citations == []
