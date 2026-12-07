"""Grounded Ask Mode: question answering with verified citations or explicit refusal."""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, Field

from docverify.core.baseline import _strip_json_fences
from docverify.core.llm import LLMClient
from docverify.core.logging import set_request_id
from docverify.core.retrieval import HybridRetriever, RetrievalHit, tokenize
from docverify.core.schemas import DocumentRecord, LLMCallMetrics
from docverify.core.verify import match_quote_in_source

_ASK_SYSTEM_PROMPT = """You answer questions strictly from the provided document excerpts.
Rules:
1. Only answer if the excerpts directly support the answer.
2. Include at least one exact verbatim `evidence_quote` copied from the excerpts.
3. If the excerpts do not contain enough information, set `supported: false` and `answer: ""`.
4. Return ONLY valid JSON:
   {"supported": true|false, "answer": "<concise answer>", "citations": ["<verbatim quote>"]}"""


class Citation(BaseModel):
    """A source-verified citation backing an Ask Mode answer."""

    quote: str
    page: int
    char_span: tuple[int, int]
    fuzzy_score: float


class AskResponse(BaseModel):
    """Answer payload returned by Ask Mode."""

    doc_id: str
    question: str
    request_id: str
    status: Literal["answered", "refused"]
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    refusal_reason: str | None = None
    metrics: LLMCallMetrics | None = None


_STOPWORDS = frozenset(
    {
        "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
        "the", "and", "for", "with", "from", "that", "this", "these", "those",
        "are", "was", "were", "does", "did", "can", "could", "should", "would",
        "will", "shall", "there", "about", "into", "under", "have", "has", "had",
    }
)


def _content_tokens(text: str) -> set[str]:
    return {t for t in tokenize(text) if len(t) > 2 and t not in _STOPWORDS}


def _has_lexical_overlap(question: str, hits: list[RetrievalHit]) -> bool:
    q_tokens = _content_tokens(question)
    if not q_tokens:
        return bool(hits)
    combined = set()
    for h in hits:
        combined.update(_content_tokens(h.chunk.text))
    return bool(q_tokens & combined)


def _mock_ask_answer(question: str, hits: list[RetrievalHit]) -> str:
    q_tokens = _content_tokens(question)
    best_line = ""
    best_overlap = 0
    for hit in hits:
        for line in hit.chunk.text.splitlines():
            clean = line.strip()
            if not clean:
                continue
            overlap = len(q_tokens & _content_tokens(clean))
            if overlap > best_overlap:
                best_overlap = overlap
                best_line = clean
    if best_overlap == 0 or not best_line:
        return json.dumps({"supported": False, "answer": "", "citations": []})
    return json.dumps(
        {
            "supported": True,
            "answer": best_line,
            "citations": [best_line],
        }
    )


class GroundedQA:
    """Question-answering service with retrieval gating and quote grounding."""

    def __init__(
        self,
        *,
        retriever: HybridRetriever,
        llm_client: LLMClient,
        top_k: int = 4,
        min_fuzzy_score: float = 90.0,
    ) -> None:
        self.retriever = retriever
        self.llm_client = llm_client
        self.top_k = top_k
        self.min_fuzzy_score = min_fuzzy_score

    def ask(
        self,
        document: DocumentRecord,
        question: str,
        *,
        request_id: str | None = None,
    ) -> AskResponse:
        """Answer `question` about `document` with verified citations, or refuse."""
        rid = set_request_id(request_id)
        hits = self.retriever.retrieve(document.doc_id, question, top_k=self.top_k, mode="hybrid")
        if not hits or not _has_lexical_overlap(question, hits):
            return AskResponse(
                doc_id=document.doc_id,
                question=question,
                request_id=rid,
                status="refused",
                answer="Not found in document: retrieved sections contain no supporting evidence.",
                refusal_reason="no_retrieval_support",
            )

        if self.llm_client.provider == "mock":
            raw = _mock_ask_answer(question, hits)
            metrics = LLMCallMetrics(provider="mock", model=self.llm_client.model, attempts=1)
        else:
            excerpts = "\n\n".join(
                f"[Page {h.chunk.page}]\n{h.chunk.text}" for h in hits
            )
            user_prompt = f"QUESTION: {question}\n\nDOCUMENT EXCERPTS:\n{excerpts}"
            resp = self.llm_client.complete(_ASK_SYSTEM_PROMPT, user_prompt, json_mode=True)
            raw = resp.content
            metrics = resp.metrics

        try:
            payload = json.loads(_strip_json_fences(raw))
        except json.JSONDecodeError:
            payload = {"supported": False, "answer": "", "citations": []}

        if not payload.get("supported") or not str(payload.get("answer", "")).strip():
            return AskResponse(
                doc_id=document.doc_id,
                question=question,
                request_id=rid,
                status="refused",
                answer="Not found in document: insufficient evidence to answer safely.",
                refusal_reason="llm_abstained",
                metrics=metrics,
            )

        verified_citations: list[Citation] = []
        for raw_quote in payload.get("citations", []):
            quote_clean = re.sub(r"^\[Page[^\]]+\]\s*", "", str(raw_quote)).strip()
            match = match_quote_in_source(
                quote_clean, document, min_fuzzy_score=self.min_fuzzy_score
            )
            if match.matched and match.char_span is not None and match.page is not None:
                verified_citations.append(
                    Citation(
                        quote=quote_clean,
                        page=match.page,
                        char_span=match.char_span,
                        fuzzy_score=match.score,
                    )
                )

        if not verified_citations:
            return AskResponse(
                doc_id=document.doc_id,
                question=question,
                request_id=rid,
                status="refused",
                answer="Refused: generated answer could not be grounded to verbatim source quotes.",
                refusal_reason="ungrounded_citations",
                metrics=metrics,
            )

        return AskResponse(
            doc_id=document.doc_id,
            question=question,
            request_id=rid,
            status="answered",
            answer=str(payload["answer"]).strip(),
            citations=verified_citations,
            metrics=metrics,
        )
