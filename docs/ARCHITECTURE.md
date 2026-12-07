# DocVerify Architecture

> **Disclaimer:** DocVerify is an informational document verification system and does not provide legal advice.

## High-Level Design

DocVerify separates a **domain-agnostic core** (`docverify/core/`) from pluggable **domain packs** (`docverify/domains/<domain>/`).
A domain pack is simply a Pydantic v2 schema, extraction prompt builder, normalization rules, and deterministic cross-field validators.

## Pipeline Diagram (Phase 1 Baseline + Target Full Pipeline)

```mermaid
flowchart LR
    D["Input Document (PDF / Text)"] --> P1{"Phase 1 Baseline"}
    P1 -->|"Single LLM Call (No Retrieval/Verifier)"| B["BaselineExtractor"]
    B --> E["Eval Harness (EM, F1, Grounding, Abstention)"]

    D -->|"Phase 2+: Parse & Chunk"| PA["PyMuPDF / Clause Chunker"]
    PA --> RET["Hybrid Retrieval (Qdrant + BM25 + RRF)"]
    RET --> EXT["LangGraph: Retrieve -> Extract"]
    EXT --> VER["Verify (Fuzzy Quote + Rules + LLM Judge)"]
    VER -->|"Pass"| FIN["Finalize Output (Grounded + Provenance)"]
    VER -->|"Fail"| REP["Repair Loop (Retry Once w/ Error Reason)"]
    REP -->|"Fixed"| FIN
    REP -->|"Still Unverified"| AB["Abstain (not_found) / Review Queue"]
    FIN --> E
    AB --> E
```

## Phase 1 Module Responsibilities

- `docverify/core/config.py`: Pydantic `BaseSettings` loading `.env` safely with `SecretStr`.
- `docverify/core/logging.py`: JSON structured logging carrying `request_id` via `contextvars`.
- `docverify/core/schemas.py`: `FieldResult[T]`, `DocumentRecord`, `ExtractionResult`, `LLMCallMetrics`.
- `docverify/core/domain.py`: Abstract `DomainSpec` and `DomainRegistry`.
- `docverify/core/llm.py`: Provider-agnostic `LLMClient` (Groq / OpenAI / Mock) with backoff retries and token/cost telemetry.
- `docverify/core/baseline.py`: Single-call `BaselineExtractor` benchmark.
- `docverify/domains/rental/`: Indian residential rental schema, prompts, normalization, and sanity validators.
- `docverify/eval/`: Deterministic synthetic agreement generator (`dev` + held-out `test`), public-style samples, metrics engine, and CLI runner.
