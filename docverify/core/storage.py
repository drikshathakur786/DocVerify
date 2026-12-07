"""SQLite persistence via SQLAlchemy 2.0 for documents, extractions, and review queue."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from docverify.core.graph import ReviewQueueItem
from docverify.core.schemas import DocumentRecord, ExtractionResult


class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""


class DocumentRow(Base):
    """Stored parsed document record."""

    __tablename__ = "documents"

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    domain: Mapped[str] = mapped_column(String(32), index=True)
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    page_offsets_json: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class ExtractionRunRow(Base):
    """Stored structured extraction run for a document."""

    __tablename__ = "extraction_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.doc_id"), index=True)
    domain: Mapped[str] = mapped_column(String(32))
    request_id: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class ReviewQueueRow(Base):
    """Human review queue item generated when verification/repair fails."""

    __tablename__ = "review_queue"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.doc_id"), index=True)
    field_name: Mapped[str] = mapped_column(String(64))
    candidate_value_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_reasons_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    resolved_value_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StoredReviewItem(BaseModel):
    """API-facing representation of a review queue row."""

    id: int
    doc_id: str
    field_name: str
    candidate_value: Any | None = None
    evidence_quote: str | None = None
    failure_reasons: list[str]
    status: str
    resolved_value: Any | None = None
    reviewer_note: str | None = None


class StorageRepository:
    """Repository encapsulating idempotent SQLite persistence operations."""

    def __init__(self, database_url: str = "sqlite:///docverify.db") -> None:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine = create_engine(database_url, connect_args=connect_args)
        Base.metadata.create_all(self.engine)
        self._session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

    def _session(self) -> Session:
        return self._session_factory()

    def save_document(self, doc: DocumentRecord) -> tuple[DocumentRecord, bool]:
        """Persist `doc` idempotently. Returns `(doc, created)`."""
        with self._session() as session:
            existing = session.get(DocumentRow, doc.doc_id)
            if existing is not None:
                return self._row_to_doc(existing), False

            row = DocumentRow(
                doc_id=doc.doc_id,
                domain=doc.domain,
                filename=doc.metadata.get("filename"),
                text=doc.text,
                page_offsets_json=json.dumps(doc.page_offsets),
                metadata_json=json.dumps(doc.metadata),
            )
            session.add(row)
            session.commit()
            return doc, True

    def get_document(self, doc_id: str) -> DocumentRecord | None:
        """Fetch a stored document by ID."""
        with self._session() as session:
            row = session.get(DocumentRow, doc_id)
            return self._row_to_doc(row) if row is not None else None

    def list_documents(self) -> list[dict[str, Any]]:
        """List stored document summaries ordered newest first."""
        with self._session() as session:
            rows = session.scalars(
                select(DocumentRow).order_by(DocumentRow.created_at.desc())
            ).all()
            return [
                {
                    "doc_id": r.doc_id,
                    "domain": r.domain,
                    "filename": r.filename,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]

    def save_extraction(self, result: ExtractionResult) -> str:
        """Persist an `ExtractionResult` and return its `run_id`."""
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        with self._session() as session:
            row = ExtractionRunRow(
                run_id=run_id,
                doc_id=result.doc_id,
                domain=result.domain,
                request_id=result.request_id,
                provider=result.metrics.provider,
                model=result.metrics.model,
                result_json=result.model_dump_json(),
            )
            session.add(row)
            session.commit()
        return run_id

    def get_latest_extraction(self, doc_id: str) -> ExtractionResult | None:
        """Return the most recent `ExtractionResult` for `doc_id`, if any."""
        with self._session() as session:
            row = session.scalar(
                select(ExtractionRunRow)
                .where(ExtractionRunRow.doc_id == doc_id)
                .order_by(ExtractionRunRow.created_at.desc())
            )
            if row is None:
                return None
            return ExtractionResult.model_validate_json(row.result_json)

    def enqueue_review_items(self, items: list[ReviewQueueItem]) -> list[int]:
        """Insert review queue candidates and return generated row IDs."""
        if not items:
            return []
        ids: list[int] = []
        with self._session() as session:
            for item in items:
                row = ReviewQueueRow(
                    doc_id=item.doc_id,
                    field_name=item.field_name,
                    candidate_value_json=json.dumps(item.candidate_value, default=str),
                    evidence_quote=item.evidence_quote,
                    failure_reasons_json=json.dumps(item.failure_reasons),
                    status="pending",
                )
                session.add(row)
                session.flush()
                ids.append(row.id)
            session.commit()
        return ids

    def list_review_queue(
        self,
        *,
        status: str | None = None,
        doc_id: str | None = None,
    ) -> list[StoredReviewItem]:
        """List review queue items optionally filtered by `status` and/or `doc_id`."""
        with self._session() as session:
            stmt = select(ReviewQueueRow).order_by(ReviewQueueRow.created_at.desc())
            if status:
                stmt = stmt.where(ReviewQueueRow.status == status)
            if doc_id:
                stmt = stmt.where(ReviewQueueRow.doc_id == doc_id)
            rows = session.scalars(stmt).all()
            return [self._row_to_review(r) for r in rows]

    def resolve_review_item(
        self,
        item_id: int,
        *,
        status: str,
        resolved_value: Any | None = None,
        reviewer_note: str | None = None,
    ) -> StoredReviewItem | None:
        """Mark a review item as approved, rejected, or edited."""
        with self._session() as session:
            row = session.get(ReviewQueueRow, item_id)
            if row is None:
                return None
            row.status = status
            row.resolved_value_json = (
                json.dumps(resolved_value, default=str) if resolved_value is not None else None
            )
            row.reviewer_note = reviewer_note
            row.resolved_at = datetime.now(UTC)
            session.commit()
            session.refresh(row)
            return self._row_to_review(row)

    @staticmethod
    def _row_to_doc(row: DocumentRow) -> DocumentRecord:
        offsets = [tuple(pair) for pair in json.loads(row.page_offsets_json)]
        return DocumentRecord(
            doc_id=row.doc_id,
            domain=row.domain,
            text=row.text,
            page_offsets=offsets,
            metadata=json.loads(row.metadata_json or "{}"),
        )

    @staticmethod
    def _row_to_review(row: ReviewQueueRow) -> StoredReviewItem:
        return StoredReviewItem(
            id=row.id,
            doc_id=row.doc_id,
            field_name=row.field_name,
            candidate_value=(
                json.loads(row.candidate_value_json) if row.candidate_value_json else None
            ),
            evidence_quote=row.evidence_quote,
            failure_reasons=json.loads(row.failure_reasons_json),
            status=row.status,
            resolved_value=(
                json.loads(row.resolved_value_json) if row.resolved_value_json else None
            ),
            reviewer_note=row.reviewer_note,
        )
