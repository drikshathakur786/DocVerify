# DocVerify Architecture

> **Disclaimer:** DocVerify is an informational tool only and does not provide legal advice.

## System Overview

DocVerify separates a **domain-agnostic core** (`docverify/core/`) from pluggable **domain packs** (`docverify/domains/<domain>/`).
A domain pack consists of a Pydantic v2 schema, extraction prompt builder, normalization rules, and deterministic cross-field validators.

```mermaid
flowchart LR
    IN["Document Input (PDF / Text)"] --> PARSE["Parser (PyMuPDF + pdfplumber fallback)"]
    PARSE --> CHUNK["Clause-Aware Chunker (with Recursive Fallback)"]
    CHUNK --> IDX["Hybrid Index (Qdrant + BM25)"]
    IDX --> RET["Retrieve (Dense + BM25 + RRF)"]
    RET --> EXT["Extract (Provider-Agnostic LLM Client)"]
    EXT --> VER["Verify (Rapidfuzz >= 90 + Rules + LLM Judge)"]
    VER -->|"All Fields Pass"| FIN["Finalize Grounded Output"]
    VER -->|"Failures (First Pass)"| REP["Repair Node (Failure Reason + Alt Chunks)"]
    REP --> VER
    VER -->|"Still Fails"| AB["Abstain (not_found) or Review Queue"]
    FIN --> DB[("SQLite (Documents, Runs, Review Queue)")]
    AB --> DB
    DB --> API["FastAPI Service"]
    API --> UI["Streamlit UI (Highlights, Ask Mode, Review)"]
```

## Module Map

- `docverify/core/parsing.py`: PyMuPDF primary PDF extraction with `pdfplumber` fallback and SHA-256 content-addressed IDs for idempotent ingestion.
- `docverify/core/chunking.py`: Clause/heading boundary chunking with recursive overlap splitting and exact `(char_start, char_end)` provenance.
- `docverify/core/retrieval.py`: `BAAI/bge-small-en-v1.5` (and deterministic `HashingEmbedder`) + Qdrant payload-filtered dense search + `rank_bm25` + Reciprocal Rank Fusion (RRF).
- `docverify/core/verify.py`: Exact + `rapidfuzz` (`>= 90`) quote grounding, domain rule validation, and LLM-as-judge entailment check.
- `docverify/core/graph.py`: LangGraph `StateGraph` (`retrieve -> extract -> verify -> repair -> finalize`) guaranteeing ungrounded values never finalize as `found`.
- `docverify/core/ask.py`: Grounded Q&A returning verified citations or refusing when retrieval/grounding lacks support.
- `docverify/core/storage.py`: SQLAlchemy 2.0 SQLite repository for documents, extraction runs, and human review queue items.
- `docverify/api/app.py` & `docverify/ui/app.py`: FastAPI endpoints with `X-Request-ID` middleware and Streamlit UI with source highlighting, Ask mode, and review queue actions.
- `docverify/eval/`: Synthetic dataset generator (`dev` + held-out `test`), public-style samples, metrics engine, retrieval eval (`Recall@k`), ablation runner, `KMeans` failure clustering, and CI quality gate.
