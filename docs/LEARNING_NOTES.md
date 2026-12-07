# DocVerify Learning Notes (Interview Prep)

---

## Module 1: `docverify/core/schemas.py`

### What it does in plain English
Defines the standard data contracts (`FieldResult`, `DocumentRecord`, `ExtractionResult`, `LLMCallMetrics`) shared across every extractor, verifier, API endpoint, and evaluator.

### Why this design
Using a generic `FieldResult[T]` forces every extracted value to carry provenance (`evidence_quote`, `page`, `char_span`, `confidence`) and explicit `status` (`found`, `not_found`, `needs_review`). A Pydantic `@model_validator` enforces invariants at construction time so a `not_found` field cannot sneak through with a stale `value`.

### Trade-offs
- **Pro:** Bugs like returning `status="found"` with `value=None` fail fast at the boundary instead of corrupting downstream metrics.
- **Con:** Slightly more verbose JSON payloads than flat key-value dictionaries.

### Interview Questions
1. **Why separate `status="not_found"` from `value=None`?**
   *Answer:* `value=None` alone is ambiguous between "absent in document", "failed extraction", and "explicitly zero". An explicit status enum makes abstention precision/recall unambiguous.
2. **Why store `char_span` alongside `evidence_quote`?**
   *Answer:* An `evidence_quote` can appear multiple times in a long contract; `(start, end)` character offsets disambiguate the exact span for UI highlighting and retrieval evaluation.
3. **Why enforce invariants inside a Pydantic `model_validator` rather than in callers?**
   *Answer:* Centralizing invariants in the schema guarantees every producer obeys the contract automatically without duplicating checks.

---

## Module 2: `docverify/core/config.py` and `docverify/core/logging.py`

### What they do in plain English
`config.py` loads runtime settings and secrets from `.env` via Pydantic v2 `BaseSettings`. `logging.py` writes single-line structured JSON logs with automatic `request_id` propagation via `contextvars`.

### Why this design
`SecretStr` prevents API keys from leaking into logs or repr strings. `contextvars` isolates `request_id` per async coroutine/request without threading a `request_id` parameter through every function call.

### Trade-offs
- **Pro:** Clean signatures and machine-parseable telemetry (`latency_ms`, `cost_usd`, `status_code`).
- **Con:** Cached `get_settings()` requires test fixtures that mutate env vars to instantiate `Settings(_env_file=None)` directly.

### Interview Questions
1. **How does `contextvars` differ from `threading.local` in FastAPI?**
   *Answer:* `threading.local` leaks across async tasks sharing a worker thread; `contextvars` isolates state per async task automatically.
2. **Why use JSON logging instead of plain text logs?**
   *Answer:* Structured JSON enables filtering and aggregating latency, token cost, and errors by `request_id` without fragile regex parsing.
3. **How do you prevent secret leaks in Python services?**
   *Answer:* Use `SecretStr`, keep `.env` gitignored, and commit only `.env.example` with blank credentials.

---

## Module 3: `docverify/core/domain.py` & `docverify/domains/rental/`

### What they do in plain English
`domain.py` defines `DomainSpec` and `DomainRegistry` so core extraction, verification, and evaluation never hardcode rental fields. `domains/rental/` implements the 13-field Indian rental schema, prompts, format normalizers (`Rs./INR/₹`, `DD/MM/YYYY`), and cross-field rule validators.

### Why this design
Adding a new domain (invoices, employment contracts, resumes) requires only implementing a schema, prompt builder, normalizer, and validator pack—zero changes to LangGraph, Qdrant, FastAPI, or metrics.

### Trade-offs
- **Pro:** Clean separation between domain knowledge and verification mechanics.
- **Con:** Domain authors must maintain deterministic normalization rules for fair evaluation.

### Interview Questions
1. **Why pair an LLM with deterministic domain rule validators?**
   *Answer:* Deterministic checks catch impossible outputs (`lock_in_months > tenure_months`, `lease_end_date <= lease_start_date`) instantaneously with zero token cost.
2. **Why allow a ±1 month tolerance between `tenure_months` and lease dates?**
   *Answer:* Indian 11-month Leave & License agreements are written inconsistently (e.g., `May 1` to `Mar 31` vs `May 1` to `Apr 1`), so strict day math causes false rejections.
3. **How do you swap in a new document domain without rewriting the evaluator?**
   *Answer:* The evaluator iterates over `domain.field_names` and calls `domain.normalize_value()` dynamically via `DomainSpec`.

---

## Module 4: `docverify/core/llm.py`

### What it does in plain English
Provider-agnostic chat completion wrapper supporting Groq (`llama-3.3-70b-versatile`), OpenAI, and offline `mock` mode at `temperature=0`, with exponential backoff + jitter retries and token/latency/cost tracking.

### Why this design
Both Groq and OpenAI expose the same OpenAI Chat Completions REST format, so using `httpx` directly keeps dependencies lean and allows `httpx.MockTransport` unit tests for 429/503 retries without monkeypatching SDK internals.

### Trade-offs
- **Pro:** Deterministic retry testing and exact per-call cost accounting.
- **Con:** Non-OpenAI-compatible APIs (e.g., Anthropic Messages) would require an extra request/response adapter branch.

### Interview Questions
1. **Why set `temperature=0.0` for extraction?**
   *Answer:* Extraction is deterministic grounding, not creative generation; `temperature=0` reduces variance across eval runs.
2. **Why add random jitter to exponential backoff?**
   *Answer:* Jitter breaks synchronization across concurrent requests hitting rate limits, avoiding thundering-herd retry storms.
3. **Why log token counts and cost per LLM call?**
   *Answer:* Ablations must weigh accuracy gains (verifier + repair) against latency and USD cost per document.

---

## Module 5: `docverify/core/parsing.py` & `docverify/core/chunking.py`

### What they do in plain English
`parsing.py` extracts page-aligned text from PDFs using PyMuPDF with a `pdfplumber` fallback and computes SHA-256 content IDs. `chunking.py` splits contracts on numbered clauses and headings, falling back to recursive overlap splitting for long clauses while preserving exact character offsets.

### Why this design
Arbitrary fixed-size token windows cut mid-sentence across rent amounts and legal conditions. Clause-aware boundaries keep each obligation intact while recursive fallback bounds chunk length for embedding models.

### Trade-offs
- **Pro:** Exact `(char_start, char_end)` mapping enables UI highlighting and Retrieval Recall@k evaluation against ground-truth spans.
- **Con:** Scanned image-only PDFs without an embedded text layer raise `DocumentParseError` until OCR (e.g., Tesseract) is enabled.

### Interview Questions
1. **Why have `pdfplumber` as a fallback after PyMuPDF?**
   *Answer:* PyMuPDF is fast for standard PDFs, whereas `pdfplumber` handles certain layout/table PDFs where PyMuPDF text extraction is malformed or empty.
2. **How do you make document ingestion idempotent?**
   *Answer:* Derive `doc_id` from a SHA-256 hash of the raw bytes/text, check SQLite before inserting, and delete/upsert Qdrant points cleanly for that `doc_id`.
3. **Why keep exact character offsets on every chunk?**
   *Answer:* Offsets bridge the gap between chunk-level retrieval and document-level provenance (`page`, UI `<mark>` spans, and exact span overlap in Recall@k).

---

## Module 6: `docverify/core/retrieval.py` & `docverify/eval/retrieval_eval.py`

### What they do in plain English
Indexes chunks into Qdrant (dense vectors via `BAAI/bge-small-en-v1.5` or deterministic `HashingEmbedder`) and `rank_bm25` (sparse keyword scores), fusing rankings via Reciprocal Rank Fusion (RRF) with strict `doc_id` filtering.

### Why this design
Dense embeddings capture paraphrases ("monthly license fee" vs "rent"), while BM25 excels at exact legal identifiers, percentages, and INR numbers. RRF fuses both without needing score-scale calibration.

### Trade-offs
- **Pro:** Hybrid RRF consistently outperforms either dense or BM25 alone on mixed legal terminology and exact numbers.
- **Con:** Maintaining two indexes (Qdrant + in-memory BM25) requires keeping both synchronized on ingestion.

### Interview Questions
1. **Why use Reciprocal Rank Fusion (`1 / (k + rank)`) instead of summing cosine similarity and BM25 scores?**
   *Answer:* Cosine similarity lies in `[-1, 1]` while BM25 scores are unbounded; RRF uses ranks rather than raw scores, avoiding brittle normalization weights.
2. **Why filter Qdrant queries by `doc_id`?**
   *Answer:* Cross-document leakage during contract extraction would contaminate terms from one tenant's lease into another's.
3. **Why prepend `"Represent this sentence for searching relevant passages: "` for BGE queries?**
   *Answer:* `BAAI/bge-small-en-v1.5` was trained asymmetrically with that instruction on queries (and no prefix on passages), improving retrieval alignment.

---

## Module 7: `docverify/core/verify.py`, `docverify/core/graph.py`, & `docverify/core/ask.py`

### What they do in plain English
`verify.py` validates every extracted field through 3 gates: `rapidfuzz` quote grounding (`>= 90`), domain rule validators, and an LLM-as-judge entailment check. `graph.py` wires `retrieve -> extract -> verify -> repair -> finalize` in LangGraph so failed fields retry once with failure reasons and different chunks before abstaining or entering the review queue. `ask.py` answers questions with grounded citations or refuses.

### Why this design
An LLM extractor alone confidently fabricates plausible numbers or misreads superseded clauses. Separating extraction from verification and bounding repair to 1 retry keeps latency predictable while enforcing a hard guarantee: **never emit an ungrounded value as `found`**.

### Trade-offs
- **Pro:** Eliminates ungrounded hallucinations from final outputs and gives human reviewers actionable failure reasons.
- **Con:** Adds extra LLM calls for the entailment judge and repair pass, trading latency/tokens for reliability.

### Interview Questions
1. **Why use `rapidfuzz >= 90` instead of requiring 100% exact string match?**
   *Answer:* Minor whitespace differences, hyphenation, or OCR typos in source text would falsely reject valid quotes under strict `==` matching.
2. **Why exclude previously used chunk IDs during the `repair` node?**
   *Answer:* Re-running the same prompt on the exact same context often repeats the same error; excluding prior chunks surfaces missed clauses or addenda.
3. **How does Ask Mode prevent hallucinated answers?**
   *Answer:* It gates on retrieval overlap first, demands verbatim citations from the LLM, verifies every citation against the source with `rapidfuzz`, and refuses if zero citations ground.

---

## Module 8: `docverify/core/storage.py`, `docverify/api/app.py`, & `docverify/ui/app.py`

### What they do in plain English
`storage.py` persists documents, extraction runs, and review queue items in SQLite via SQLAlchemy 2.0. `api/app.py` exposes REST endpoints with `X-Request-ID` tracing. `ui/app.py` provides a Streamlit interface with upload, highlighted source evidence, Ask mode, and review-queue resolution.

### Why this design
Separating the FastAPI backend from Streamlit keeps business logic testable via `TestClient`, enables Docker multi-service scaling, and ensures every extraction and human override is auditable in SQLite.

### Trade-offs
- **Pro:** Clean REST boundary, idempotent ingestion, and XSS-safe HTML source highlighting (`html.escape` before `<mark>`).
- **Con:** SQLite works great for single-node portfolios and tests, whereas high-concurrency production deployments would swap `DOCVERIFY_DATABASE_URL` to PostgreSQL.

### Interview Questions
1. **How do you ensure highlighted source text in the UI isn't vulnerable to HTML/XSS injection?**
   *Answer:* Escape every character slice of the document with `html.escape()` before wrapping verified `(char_start, char_end)` slices in `<mark>` tags.
2. **Why persist extraction runs alongside the review queue?**
   *Answer:* Auditability—reviewers see the candidate value, exact failure reason, and quote, and resolved decisions are stored separately from automated predictions.

---

## Module 9: `docverify/eval/` (`generator.py`, `metrics.py`, `ablations.py`, `error_analysis.py`, `ci_gate.py`)

### What it does in plain English
Generates 70 seeded synthetic agreements (`50 dev`, `20 held-out test`) with controlled noise plus 6 public-style samples, runs systematic ablations (retrieval modes, verifier on/off, repair on/off, two model profiles), clusters failures with `KMeans`, and gates CI on minimum F1 and grounding thresholds.

### Why this design
Quantitative evaluation turns prompt/pipeline engineering from guesswork into controlled experiments. Holding out a disjoint `test` split prevents overfitting, and `KMeans` failure clustering highlights systemic failure modes rather than anecdotes.

### Trade-offs
- **Pro:** Reproducible ablations and automated CI regression gating without requiring live API spend on every PR.
- **Con:** Offline mock runs test structural pipeline behavior and error handling rather than live model reasoning—which is why the CLI seamlessly switches to `--provider groq` or `openai` for real LLM benchmarks.

### Interview Questions
1. **Why measure `abstention_precision` and `abstention_recall` separately from extraction F1?**
   *Answer:* A model can achieve 0% hallucination simply by abstaining on everything; tracking both precision and recall on absent fields exposes over-abstention vs under-abstention.
2. **How does `KMeans` failure clustering help improve the pipeline?**
   *Answer:* Embedding failure metadata (`field_name`, `failure_type`, `noise_tags`) groups recurring failure patterns (e.g., superseded draft clauses or tabular layouts) so one structural fix resolves an entire cluster.
3. **Why include an eval quality gate in GitHub Actions?**
   *Answer:* Unit tests verify code mechanics, whereas the eval gate blocks changes that silently degrade extraction F1 or grounding rate below thresholds.
