"""LangGraph orchestration: retrieve -> extract -> verify -> repair -> finalize."""

from __future__ import annotations

import json
import re
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from pydantic import BaseModel

from docverify.core.baseline import _strip_json_fences
from docverify.core.chunking import Chunk, chunk_document
from docverify.core.domain import DomainSpec
from docverify.core.llm import LLMClient
from docverify.core.logging import get_logger, set_request_id
from docverify.core.retrieval import HybridRetriever, RetrievalMode
from docverify.core.schemas import (
    DocumentRecord,
    ExtractionResult,
    FieldResult,
    LLMCallMetrics,
)
from docverify.core.verify import DocumentVerifier, VerificationReport

logger = get_logger(__name__)


class ReviewQueueItem(BaseModel):
    """A field routed to human review after failing verification/repair."""

    doc_id: str
    field_name: str
    candidate_value: Any | None = None
    evidence_quote: str | None = None
    failure_reasons: list[str]


class PipelineOutput(BaseModel):
    """Full output returned by the LangGraph extraction pipeline."""

    result: ExtractionResult
    verification: VerificationReport | None = None
    review_items: list[ReviewQueueItem] = []
    repaired_fields: list[str] = []
    chunks_used: int = 0


class ExtractionState(TypedDict):
    """Typed state passed across LangGraph nodes."""

    document: DocumentRecord
    request_id: str
    all_chunks: list[Chunk]
    retrieved_chunks: list[Chunk]
    used_chunk_ids: set[str]
    fields: dict[str, FieldResult[Any]]
    verification: VerificationReport | None
    repair_attempts: int
    repaired_fields: list[str]
    review_items: list[ReviewQueueItem]
    metrics: LLMCallMetrics
    raw_responses: list[str]


def _merge_metrics(acc: LLMCallMetrics, delta: LLMCallMetrics | None) -> LLMCallMetrics:
    if delta is None:
        return acc
    return LLMCallMetrics(
        provider=delta.provider,
        model=delta.model,
        prompt_tokens=acc.prompt_tokens + delta.prompt_tokens,
        completion_tokens=acc.completion_tokens + delta.completion_tokens,
        total_tokens=acc.total_tokens + delta.total_tokens,
        latency_ms=round(acc.latency_ms + delta.latency_ms, 2),
        cost_usd=round(acc.cost_usd + delta.cost_usd, 8),
        attempts=acc.attempts + delta.attempts,
    )


def _format_chunks_context(chunks: list[Chunk]) -> str:
    parts = [
        f"[Chunk {c.chunk_id} | Page {c.page} | Chars {c.char_start}-{c.char_end}]\n{c.text}"
        for c in chunks
    ]
    return "\n\n".join(parts)


class DocVerifyPipeline:
    """LangGraph-orchestrated extraction pipeline with retrieval, verification, and repair."""

    def __init__(
        self,
        *,
        domain: DomainSpec,
        llm_client: LLMClient,
        retriever: HybridRetriever,
        retrieval_mode: RetrievalMode = "hybrid",
        top_k_per_query: int = 4,
        enable_verifier: bool = True,
        enable_repair: bool = True,
        use_llm_judge: bool = True,
        min_fuzzy_score: float = 90.0,
        mock_extractor_fn: Any | None = None,
    ) -> None:
        self.domain = domain
        self.llm_client = llm_client
        self.retriever = retriever
        self.retrieval_mode = retrieval_mode
        self.top_k_per_query = top_k_per_query
        self.enable_verifier = enable_verifier
        self.enable_repair = enable_repair
        self.verifier = DocumentVerifier(
            domain=domain,
            llm_client=llm_client,
            min_fuzzy_score=min_fuzzy_score,
            use_llm_judge=use_llm_judge,
        )
        self.mock_extractor_fn = mock_extractor_fn
        self._graph = self._compile_graph()

    def _compile_graph(self):
        graph = StateGraph(ExtractionState)
        graph.add_node("retrieve", self._node_retrieve)
        graph.add_node("extract", self._node_extract)
        graph.add_node("verify", self._node_verify)
        graph.add_node("repair", self._node_repair)
        graph.add_node("finalize", self._node_finalize)

        graph.set_entry_point("retrieve")
        graph.add_edge("retrieve", "extract")
        graph.add_edge("extract", "verify")
        graph.add_conditional_edges(
            "verify",
            self._route_after_verify,
            {"repair": "repair", "finalize": "finalize"},
        )
        graph.add_edge("repair", "verify")
        graph.add_edge("finalize", END)
        return graph.compile()

    def run(
        self,
        document: DocumentRecord,
        *,
        request_id: str | None = None,
        chunks: list[Chunk] | None = None,
    ) -> PipelineOutput:
        """Execute the full retrieve -> extract -> verify -> repair -> finalize graph."""
        rid = set_request_id(request_id)
        doc_chunks = chunks if chunks is not None else chunk_document(document)
        self.retriever.index_chunks(document.doc_id, doc_chunks)

        init_state: ExtractionState = {
            "document": document,
            "request_id": rid,
            "all_chunks": doc_chunks,
            "retrieved_chunks": [],
            "used_chunk_ids": set(),
            "fields": {name: FieldResult.not_found() for name in self.domain.field_names},
            "verification": None,
            "repair_attempts": 0,
            "repaired_fields": [],
            "review_items": [],
            "metrics": LLMCallMetrics(
                provider=self.llm_client.provider,
                model=self.llm_client.model,
                attempts=1,
            ),
            "raw_responses": [],
        }
        final_state: ExtractionState = self._graph.invoke(init_state)

        result = ExtractionResult(
            doc_id=document.doc_id,
            domain=self.domain.name,
            request_id=rid,
            fields=final_state["fields"],
            metrics=final_state["metrics"],
            raw_response=final_state["raw_responses"][-1] if final_state["raw_responses"] else None,
        )
        return PipelineOutput(
            result=result,
            verification=final_state["verification"],
            review_items=final_state["review_items"],
            repaired_fields=final_state["repaired_fields"],
            chunks_used=len(final_state["used_chunk_ids"]),
        )

    def _retrieve_for_fields(
        self,
        doc_id: str,
        field_names: list[str],
        *,
        exclude_ids: set[str] | None = None,
    ) -> list[Chunk]:
        seen: dict[str, Chunk] = {}
        for fname in field_names:
            query = fname.replace("_", " ")
            hits = self.retriever.retrieve(
                doc_id,
                query,
                top_k=self.top_k_per_query,
                mode=self.retrieval_mode,
                exclude_chunk_ids=exclude_ids,
            )
            for hit in hits:
                seen[hit.chunk.chunk_id] = hit.chunk
        # Preserve document reading order so overriding clauses appear in natural sequence.
        return sorted(seen.values(), key=lambda c: c.char_start)

    def _node_retrieve(self, state: ExtractionState) -> dict[str, Any]:
        chunks = self._retrieve_for_fields(state["document"].doc_id, self.domain.field_names)
        if not chunks:
            chunks = state["all_chunks"]
        used = {c.chunk_id for c in chunks}
        return {"retrieved_chunks": chunks, "used_chunk_ids": used}

    def _node_extract(self, state: ExtractionState) -> dict[str, Any]:
        doc = state["document"]
        context_text = _format_chunks_context(state["retrieved_chunks"]) or doc.text
        fields, metrics, raw = self._call_extractor(doc, context_text, self.domain.field_names)
        return {
            "fields": fields,
            "metrics": _merge_metrics(state["metrics"], metrics),
            "raw_responses": [*state["raw_responses"], raw],
        }

    def _node_verify(self, state: ExtractionState) -> dict[str, Any]:
        if not self.enable_verifier:
            return {"verification": None}
        report = self.verifier.verify(state["document"], state["fields"])
        metrics = _merge_metrics(state["metrics"], report.judge_metrics)

        # Populate char_span and page from verified quote matches.
        updated_fields = dict(state["fields"])
        for fname, outcome in report.outcomes.items():
            res = updated_fields[fname]
            if res.status == "found" and outcome.quote_match.matched:
                updated_fields[fname] = res.model_copy(
                    update={
                        "char_span": outcome.quote_match.char_span,
                        "page": outcome.quote_match.page,
                    }
                )
        return {"verification": report, "fields": updated_fields, "metrics": metrics}

    def _route_after_verify(self, state: ExtractionState) -> str:
        report = state["verification"]
        if (
            self.enable_verifier
            and self.enable_repair
            and report is not None
            and report.failing_fields
            and state["repair_attempts"] == 0
        ):
            return "repair"
        return "finalize"

    def _node_repair(self, state: ExtractionState) -> dict[str, Any]:
        report = state["verification"]
        assert report is not None
        failing = report.failing_fields
        doc = state["document"]

        alt_chunks = self._retrieve_for_fields(
            doc.doc_id,
            failing,
            exclude_ids=state["used_chunk_ids"],
        )
        # If short document had all chunks in initial retrieval, supply all chunks for fresh context.
        if not alt_chunks:
            alt_chunks = state["all_chunks"]

        failure_context = "\n".join(
            f"- {fname}: {'; '.join(report.outcomes[fname].failure_reasons)}"
            for fname in failing
        )
        context_text = (
            "REPAIR INSTRUCTIONS (previous extraction failed verification):\n"
            f"{failure_context}\n"
            "Use ONLY the excerpts below. If no verbatim quote supports the field, return status='not_found'.\n\n"
            + _format_chunks_context(alt_chunks)
        )
        repaired_candidates, metrics, raw = self._call_extractor(doc, context_text, failing)

        updated_fields = dict(state["fields"])
        repaired_names: list[str] = []
        for fname in failing:
            if fname in repaired_candidates:
                updated_fields[fname] = repaired_candidates[fname]
                repaired_names.append(fname)

        new_used = set(state["used_chunk_ids"]) | {c.chunk_id for c in alt_chunks}
        return {
            "fields": updated_fields,
            "used_chunk_ids": new_used,
            "repair_attempts": state["repair_attempts"] + 1,
            "repaired_fields": repaired_names,
            "metrics": _merge_metrics(state["metrics"], metrics),
            "raw_responses": [*state["raw_responses"], raw],
        }

    def _node_finalize(self, state: ExtractionState) -> dict[str, Any]:
        report = state["verification"]
        doc = state["document"]
        final_fields = dict(state["fields"])
        review_items: list[ReviewQueueItem] = []

        if report is not None:
            for fname, outcome in report.outcomes.items():
                res = final_fields[fname]
                if res.status != "found":
                    continue
                if not outcome.passed:
                    # Never return an ungrounded value as final!
                    review_items.append(
                        ReviewQueueItem(
                            doc_id=doc.doc_id,
                            field_name=fname,
                            candidate_value=res.value,
                            evidence_quote=res.evidence_quote if outcome.quote_match.matched else None,
                            failure_reasons=outcome.failure_reasons,
                        )
                    )
                    if not outcome.quote_match.matched:
                        final_fields[fname] = FieldResult.not_found(
                            "; ".join(outcome.failure_reasons)
                        )
                    else:
                        final_fields[fname] = FieldResult(
                            status="needs_review",
                            value=None,
                            evidence_quote=res.evidence_quote,
                            page=outcome.quote_match.page,
                            char_span=outcome.quote_match.char_span,
                            confidence=0.0,
                            notes=outcome.failure_reasons,
                        )

        return {"fields": final_fields, "review_items": review_items}

    def _call_extractor(
        self,
        document: DocumentRecord,
        context_text: str,
        field_names: list[str],
    ) -> tuple[dict[str, FieldResult[Any]], LLMCallMetrics, str]:
        if self.llm_client.provider == "mock" and self.mock_extractor_fn is not None:
            raw = self.mock_extractor_fn(document, context_text, field_names)
            from docverify.core.llm import LLMResponse

            resp = LLMResponse(
                content=raw,
                metrics=LLMCallMetrics(
                    provider="mock",
                    model=self.llm_client.model,
                    prompt_tokens=max(1, len(context_text) // 4),
                    completion_tokens=max(1, len(raw) // 4),
                    total_tokens=max(2, (len(context_text) + len(raw)) // 4),
                    latency_ms=0.5,
                    cost_usd=0.0,
                    attempts=1,
                ),
            )
        else:
            sys_prompt, user_prompt = self.domain.build_extraction_prompt(
                context_text, field_names=field_names
            )
            resp = self.llm_client.complete(sys_prompt, user_prompt, json_mode=True)

        parsed = self._parse_fields(resp.content, document, field_names)
        return parsed, resp.metrics, resp.content

    def _parse_fields(
        self,
        raw_content: str,
        document: DocumentRecord,
        field_names: list[str],
    ) -> dict[str, FieldResult[Any]]:
        out: dict[str, FieldResult[Any]] = {name: FieldResult.not_found() for name in field_names}
        try:
            payload = json.loads(_strip_json_fences(raw_content))
        except json.JSONDecodeError:
            return out

        raw_fields = payload.get("fields", payload) if isinstance(payload, dict) else {}
        if not isinstance(raw_fields, dict):
            return out

        for name in field_names:
            entry = raw_fields.get(name)
            if not isinstance(entry, dict):
                continue
            if entry.get("status") != "found" or entry.get("value") is None:
                continue
            norm_val = self.domain.normalize_value(name, entry["value"])
            quote = entry.get("evidence_quote")
            quote_str = str(quote).strip() if quote else None
            # Strip chunk metadata header if model accidentally copied `[Chunk ...]` prefix.
            if quote_str:
                quote_str = re.sub(r"^\[Chunk[^\]]+\]\s*", "", quote_str).strip()
            try:
                conf = min(1.0, max(0.0, float(entry.get("confidence", 0.7))))
            except (TypeError, ValueError):
                conf = 0.7

            idx = document.text.find(quote_str) if quote_str else -1
            out[name] = FieldResult(
                status="found",
                value=norm_val,
                evidence_quote=quote_str,
                page=document.page_for_offset(idx) if idx != -1 else None,
                char_span=(idx, idx + len(quote_str)) if idx != -1 and quote_str else None,
                confidence=conf,
            )
        return out
