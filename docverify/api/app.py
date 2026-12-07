"""FastAPI application exposing ingestion, extraction, Ask mode, and review queue."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from docverify.core.ask import AskResponse, GroundedQA
from docverify.core.chunking import chunk_document
from docverify.core.config import Settings, get_settings
from docverify.core.domain import domain_registry
from docverify.core.graph import DocVerifyPipeline, PipelineOutput
from docverify.core.llm import LLMClient
from docverify.core.logging import get_logger, set_request_id
from docverify.core.parsing import DocumentParseError, parse_pdf_bytes, parse_text
from docverify.core.retrieval import HashingEmbedder, HybridRetriever, SentenceTransformerEmbedder
from docverify.core.schemas import DocumentRecord, ExtractionResult
from docverify.core.storage import StorageRepository, StoredReviewItem
from docverify.domains.rental.validators import register_rental_domain

logger = get_logger(__name__)


class IngestTextRequest(BaseModel):
    """JSON payload for ingesting raw text directly."""

    text: str = Field(min_length=1)
    domain: str = "rental"
    filename: str | None = None


class IngestResponse(BaseModel):
    """Response returned after idempotent document ingestion."""

    doc_id: str
    domain: str
    pages: int
    chunks_indexed: int
    already_existed: bool


class ExtractRequest(BaseModel):
    """Request body for running the grounded extraction pipeline."""

    doc_id: str
    domain: str = "rental"


class AskRequest(BaseModel):
    """Request body for Ask Mode Q&A over an ingested document."""

    doc_id: str
    question: str = Field(min_length=2)


class ReviewResolveRequest(BaseModel):
    """Payload for resolving a pending review queue item."""

    status: Literal["approved", "rejected", "edited"]
    resolved_value: Any | None = None
    reviewer_note: str | None = None


class DocumentDetailResponse(BaseModel):
    """Document text + latest extraction result."""

    document: DocumentRecord
    latest_extraction: ExtractionResult | None = None


@dataclass
class AppContainer:
    """Dependency container attached to FastAPI `app.state`."""

    settings: Settings
    storage: StorageRepository
    retriever: HybridRetriever
    llm_client: LLMClient
    mock_extractor_fn: Callable[..., str] | None = None


def _build_container(
    settings: Settings,
    *,
    storage: StorageRepository | None = None,
    retriever: HybridRetriever | None = None,
    llm_client: LLMClient | None = None,
    mock_extractor_fn: Callable[..., str] | None = None,
) -> AppContainer:
    register_rental_domain()
    embedder = (
        SentenceTransformerEmbedder(settings.embedding_model)
        if settings.use_local_bge
        else HashingEmbedder()
    )
    qdrant_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
    resolved_retriever = retriever or HybridRetriever(
        embedder=embedder,
        qdrant_url=settings.qdrant_url,
        qdrant_api_key=qdrant_key,
    )
    resolved_storage = storage or StorageRepository(settings.database_url)
    resolved_llm = llm_client or LLMClient(settings=settings)
    return AppContainer(
        settings=settings,
        storage=resolved_storage,
        retriever=resolved_retriever,
        llm_client=resolved_llm,
        mock_extractor_fn=mock_extractor_fn,
    )


def create_app(
    settings: Settings | None = None,
    *,
    storage: StorageRepository | None = None,
    retriever: HybridRetriever | None = None,
    llm_client: LLMClient | None = None,
    mock_extractor_fn: Callable[..., str] | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    container = _build_container(
        cfg,
        storage=storage,
        retriever=retriever,
        llm_client=llm_client,
        mock_extractor_fn=mock_extractor_fn,
    )

    app = FastAPI(
        title="DocVerify API",
        version="0.2.0",
        description="Informational document extraction with grounding verification and Ask mode.",
    )
    app.state.container = container

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        rid = set_request_id(request.headers.get("X-Request-ID"))
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = rid
        logger.info(
            "HTTP request completed",
            extra={
                "event": "http_request",
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "latency_ms": elapsed_ms,
            },
        )
        return response

    @app.get("/health")
    def health() -> dict[str, Any]:
        c: AppContainer = app.state.container
        return {
            "status": "ok",
            "provider": c.llm_client.provider,
            "model": c.llm_client.model,
            "domains": domain_registry.list_domains(),
        }

    @app.post("/documents/ingest", response_model=IngestResponse)
    async def ingest_document(
        file: Annotated[UploadFile | None, File()] = None,
        text: Annotated[str | None, Form()] = None,
        domain: Annotated[str, Form()] = "rental",
    ) -> IngestResponse:
        c: AppContainer = app.state.container
        _validate_domain(domain)

        try:
            if file is not None:
                raw = await file.read()
                fname = file.filename or "upload"
                if fname.lower().endswith(".pdf"):
                    doc = parse_pdf_bytes(raw, domain=domain, filename=fname)
                else:
                    doc = parse_text(
                        raw.decode("utf-8", errors="replace"),
                        domain=domain,
                        filename=fname,
                    )
            elif text is not None:
                doc = parse_text(text, domain=domain, filename="pasted_text.txt")
            else:
                raise HTTPException(status_code=400, detail="Provide either `file` or `text`.")
        except DocumentParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        stored_doc, created = c.storage.save_document(doc)
        chunks = chunk_document(stored_doc)
        indexed = c.retriever.index_chunks(stored_doc.doc_id, chunks)
        return IngestResponse(
            doc_id=stored_doc.doc_id,
            domain=stored_doc.domain,
            pages=len(stored_doc.page_offsets),
            chunks_indexed=indexed,
            already_existed=not created,
        )

    @app.post("/documents/ingest-text", response_model=IngestResponse)
    def ingest_text_json(payload: IngestTextRequest) -> IngestResponse:
        c: AppContainer = app.state.container
        _validate_domain(payload.domain)
        try:
            doc = parse_text(payload.text, domain=payload.domain, filename=payload.filename)
        except DocumentParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        stored_doc, created = c.storage.save_document(doc)
        chunks = chunk_document(stored_doc)
        indexed = c.retriever.index_chunks(stored_doc.doc_id, chunks)
        return IngestResponse(
            doc_id=stored_doc.doc_id,
            domain=stored_doc.domain,
            pages=len(stored_doc.page_offsets),
            chunks_indexed=indexed,
            already_existed=not created,
        )

    @app.get("/documents")
    def list_documents() -> list[dict[str, Any]]:
        c: AppContainer = app.state.container
        return c.storage.list_documents()

    @app.get("/documents/{doc_id}", response_model=DocumentDetailResponse)
    def get_document(doc_id: str) -> DocumentDetailResponse:
        c: AppContainer = app.state.container
        doc = c.storage.get_document(doc_id)
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Document {doc_id!r} not found.")
        return DocumentDetailResponse(
            document=doc,
            latest_extraction=c.storage.get_latest_extraction(doc_id),
        )

    @app.post("/extract", response_model=PipelineOutput)
    def extract_document(payload: ExtractRequest) -> PipelineOutput:
        c: AppContainer = app.state.container
        doc = c.storage.get_document(payload.doc_id)
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Document {payload.doc_id!r} not found.")
        spec = _validate_domain(payload.domain)

        pipeline = DocVerifyPipeline(
            domain=spec,
            llm_client=c.llm_client,
            retriever=c.retriever,
            mock_extractor_fn=c.mock_extractor_fn,
        )
        out = pipeline.run(doc)
        c.storage.save_extraction(out.result)
        c.storage.enqueue_review_items(out.review_items)
        return out

    @app.post("/ask", response_model=AskResponse)
    def ask_document(payload: AskRequest) -> AskResponse:
        c: AppContainer = app.state.container
        doc = c.storage.get_document(payload.doc_id)
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Document {payload.doc_id!r} not found.")
        # Ensure chunks are indexed even after process restart.
        if doc.doc_id not in c.retriever._chunks_by_doc:
            c.retriever.index_chunks(doc.doc_id, chunk_document(doc))
        qa = GroundedQA(retriever=c.retriever, llm_client=c.llm_client)
        return qa.ask(doc, payload.question)

    @app.get("/review-queue", response_model=list[StoredReviewItem])
    def list_review_queue(
        status: str | None = None,
        doc_id: str | None = None,
    ) -> list[StoredReviewItem]:
        c: AppContainer = app.state.container
        return c.storage.list_review_queue(status=status, doc_id=doc_id)

    @app.patch("/review-queue/{item_id}", response_model=StoredReviewItem)
    def resolve_review_item(item_id: int, payload: ReviewResolveRequest) -> StoredReviewItem:
        c: AppContainer = app.state.container
        updated = c.storage.resolve_review_item(
            item_id,
            status=payload.status,
            resolved_value=payload.resolved_value,
            reviewer_note=payload.reviewer_note,
        )
        if updated is None:
            raise HTTPException(status_code=404, detail=f"Review item {item_id} not found.")
        return updated

    return app


def _validate_domain(domain: str):
    try:
        return domain_registry.get(domain)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


app = create_app()
