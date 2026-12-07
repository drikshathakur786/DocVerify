# DocVerify Learning Notes (Interview Prep)

---

## Module 1: `docverify/core/schemas.py`

### What it does in plain English
Defines the standard data contracts (`FieldResult`, `DocumentRecord`, `ExtractionResult`, `LLMCallMetrics`) that every extractor and evaluator shares, regardless of document type.

### Why this design
Using a generic `FieldResult[T]` forces every extracted value to carry its provenance (`evidence_quote`, `page`, `char_span`, `confidence`) and explicit `status` (`found`, `not_found`, `needs_review`). A Pydantic `@model_validator` enforces invariants at construction time—for example, a `not_found` field cannot sneak through with a stale `value`.

### Trade-offs
- **Pro:** Bugs like returning `status="found"` with `value=None` fail fast at the boundary instead of corrupting downstream metrics.
- **Con:** Slightly more verbose JSON payloads than flat key-value dictionaries, and nested generics require careful JSON parsing in baseline extractors.

### Interview Questions
1. **Why separate `status="not_found"` from `value=None`?**
   *Answer:* `value=None` alone is ambiguous between "not mentioned in the document", "failed extraction", and "explicitly zero". An explicit status enum makes abstention precision/recall unambiguous.
2. **Why store `char_span` alongside `evidence_quote`?**
   *Answer:* An `evidence_quote` can appear multiple times in a long contract; `(start, end)` character offsets disambiguate the exact location for UI highlighting and retrieval evaluation.
3. **Why enforce invariants inside Pydantic `model_validator` rather than in callers?**
   *Answer:* Putting invariants in the schema guarantees every producer (baseline, LangGraph, tests) obeys the contract automatically without duplicating checks.

---

## Module 2: `docverify/core/config.py` and `docverify/core/logging.py`

### What they do in plain English
`config.py` loads all runtime settings and API keys from `.env` using Pydantic v2 `BaseSettings`. `logging.py` outputs structured JSON logs where every log line automatically includes the active `request_id`.

### Why this design
`SecretStr` prevents accidental leakage of `GROQ_API_KEY` or `OPENAI_API_KEY` in tracebacks or debug logs. Using Python `contextvars` for `request_id` avoids passing a `request_id` argument through every helper function signature while still correlating all logs from one document run.

### Trade-offs
- **Pro:** Clean function signatures and log lines directly ingestible by Datadog/ELK/CloudWatch.
- **Con:** `get_settings()` uses `@lru_cache`, so tests that mutate environment variables must instantiate `Settings(_env_file=None)` directly instead of relying on the global cache.

### Interview Questions
1. **How does `contextvars` differ from `threading.local` in FastAPI/async apps?**
   *Answer:* `threading.local` leaks or mixes state across async coroutines sharing an event-loop thread, whereas `contextvars` isolates state per async task automatically.
2. **Why log single-line JSON instead of human-readable strings?**
   *Answer:* Structured JSON lets you filter and aggregate `latency_ms`, `cost_usd`, and error counts per `request_id` without fragile regex log parsing.
3. **How do you prevent secrets from leaking in Python configs?**
   *Answer:* Wrap keys in Pydantic `SecretStr`, keep `.env` in `.gitignore`, and only commit `.env.example` with empty values.

---

## Module 3: `docverify/core/domain.py`

### What it does in plain English
Defines the `DomainSpec` abstract base class and `DomainRegistry` so DocVerify's extraction, verification, and evaluation code never hardcodes rental-specific field names.

### Why this design
The core pipeline asks `domain.build_extraction_prompt()`, `domain.normalize_value()`, and `domain.validate_extraction()`. Adding a new domain (e.g., invoices or resumes) only requires implementing those three methods and registering the domain.

### Trade-offs
- **Pro:** Zero changes to core orchestration, metrics, or API routes when adding a new document type.
- **Con:** Domain authors must implement a normalization function so evaluation exact-match comparisons remain fair across formatting variations.

### Interview Questions
1. **How is this different from just passing a Pydantic schema to an LLM?**
   *Answer:* A schema alone cannot express cross-field business rules (like `lock_in_months <= tenure_months`) or domain-specific normalization (like converting Indian `"Rs. 25,000/-"` to `25000`).
2. **Why use a registry pattern here?**
   *Answer:* API requests and CLI flags pass a string like `domain="rental"`; a registry decouples name lookup from concrete imports.
3. **What happens if a domain has free-text fields where exact string match is too strict?**
   *Answer:* The evaluator delegates value comparison to domain-aware matching (e.g., token F1 for `termination_penalty`, exact normalized match for numbers and dates).

---

## Module 4: `docverify/core/llm.py`

### What it does in plain English
A provider-agnostic HTTP client supporting Groq (`llama-3.3-70b-versatile`), OpenAI, and an offline `mock` mode, with `temperature=0`, exponential backoff retries, and per-call token/latency/cost tracking.

### Why this design
Both Groq and OpenAI expose the OpenAI Chat Completions REST contract, so calling them via `httpx` keeps dependencies small, avoids SDK version churn, and lets tests inject `httpx.MockTransport` without monkeypatching globals.

### Trade-offs
- **Pro:** Deterministic testing of retry/429/timeout paths via `MockTransport` and `sleep_fn` injection, plus exact cost accounting in eval runs.
- **Con:** If a future provider uses a non-OpenAI-compatible REST schema (e.g., Anthropic Messages API), we will add a small adapter branch inside `LLMClient`.

### Interview Questions
1. **Why set `temperature=0.0` for document extraction?**
   *Answer:* Extraction is a deterministic grounding task, not creative writing; `temperature=0` minimizes variance across runs and makes eval regressions reproducible.
2. **Why add jitter to exponential backoff?**
   *Answer:* Without jitter, concurrent workers hitting a 429 rate limit retry at the exact same instant (thundering herd), causing repeated failures.
3. **Why track token cost inside the client rather than estimating it post-hoc?**
   *Answer:* Providers return exact `prompt_tokens` and `completion_tokens` in the API response; capturing them per call lets us compare cost-vs-F1 across ablations accurately.

---

## Module 5: `docverify/domains/rental/` (`schema.py`, `prompts.py`, `validators.py`)

### What it does in plain English
Implements the 13-field Indian residential rental agreement schema, prompt instructions emphasizing verbatim quotes and abstention, Indian format normalizers (`Rs./INR/₹`, `DD/MM/YYYY`, ordinal dates), and cross-field rule validators.

### Why this design
Indian rental agreements mix formats heavily ("11 months", "Rs. 25,000/-", "1st April 2025", "2 months notice" vs "60 days"). Normalizing at the domain boundary lets both the LLM and deterministic validators speak canonical units (`INR` int, `days` int, ISO dates).

### Trade-offs
- **Pro:** Deterministic rule checks catch impossible LLM outputs (e.g., `lock_in_months > tenure_months` or `lease_end_date <= lease_start_date`) for free with zero extra LLM tokens.
- **Con:** Rule checks only catch structural/consistency errors, not plausible wrong numbers (e.g., confusing parking fee with rent) — which is why Phase 3 adds quote grounding and an LLM entailment judge.

### Interview Questions
1. **Why allow a ±1 month tolerance when checking `tenure_months` against `lease_start_date` and `lease_end_date`?**
   *Answer:* In India, 11-month Leave & License agreements are variously written as `2025-05-01` to `2026-03-31` (10m 30d) or `2026-04-01` (11m 0d), so strict day arithmetic causes false validation failures.
2. **Why represent `maintenance_responsibility` as a strict Literal (`tenant | landlord | shared`)?**
   *Answer:* Free-text answers like "Tenant pays society charges" vs "Lessee bears maintenance" are hard to evaluate fairly; canonicalizing to an enum makes metrics crisp.
3. **What is the role of deterministic validators in an LLM pipeline?**
   *Answer:* They act as cheap, high-precision unit tests on model outputs before expensive LLM-judge calls or final delivery.

---

## Module 6: `docverify/eval/generator.py`

### What it does in plain English
Generates 70 seeded synthetic Indian rental agreements (50 `dev`, 20 held-out `test`) with varied layouts, shuffled clauses, Indian formatting variations, and controlled noise (missing fields, distractor numbers, typos, superseded draft figures), alongside 6 hand-labeled public-style templates.

### Why this design
Real rental agreements contain PII and lack reliable field-level ground truth. Generating documents from known parameters guarantees exact ground-truth values and exact `evidence_quote` character spans while isolating a held-out `test` split with a disjoint RNG seed offset.

### Trade-offs
- **Pro:** Lets us measure abstention precision/recall on truly absent fields and slice errors by noise type (`distractors`, `typos`, `contradictory_clause`).
- **Con:** Synthetic templates are cleaner and shorter than messy scanned 20-page PDFs, which is why we also include public-style templates and test multi-page PDF parsing in Phase 2.

### Interview Questions
1. **Why hold out a `test` split and never tune prompts on it?**
   *Answer:* Tuning prompts or thresholds on the test set causes prompt overfitting and inflates reported F1, hiding generalization failures on unseen phrasing.
2. **Why inject distractor numbers like previous rent, parking fees, and brokerage?**
   *Answer:* Naive regexes and shallow LLM prompts latch onto the first currency figure near "rent"; distractors directly test whether retrieval and verification distinguish target terms from noise.
3. **How do missing fields in the generator enable abstention evaluation?**
   *Answer:* Without true `not_found` labels, you cannot compute abstention recall (catching hallucinations on absent fields) separately from over-abstention on present fields.

---

## Module 7: `docverify/core/baseline.py`, `docverify/eval/metrics.py`, and `docverify/eval/runner.py`

### What they do in plain English
`baseline.py` runs a single LLM call over the whole document with no retrieval or verification. `metrics.py` computes field-level precision/recall/F1, exact match, grounding rate, hallucination rate, abstention precision/recall, and latency/cost, logging every failure. `runner.py` runs the benchmark over a split and saves JSON and Markdown reports.

### Why this design
Measuring a simple baseline first establishes a scientific control. Every future component (hybrid retrieval, fuzzy quote grounding, repair loop) must beat the baseline on F1, grounding rate, or hallucination rate to justify its added latency and cost.

### Trade-offs
- **Pro:** Single-call baseline has low latency (1 LLM call) and zero retrieval setup, making it a strong, honest floor.
- **Con:** Fails when documents exceed context limits, misses superseded clauses, and has no mechanism to catch or repair ungrounded hallucinations.

### Interview Questions
1. **How do you define `hallucination_rate` vs `grounding_rate` in your eval harness?**
   *Answer:* `grounding_rate` is the fraction of predicted `"found"` fields whose `evidence_quote` actually appears in the source text; `hallucination_rate` is the fraction of predicted `"found"` fields that are either ungrounded in the source or invented on a truly absent (`not_found`) field.
2. **Why measure `abstention_precision` AND `abstention_recall`?**
   *Answer:* A system that always says `"not_found"` gets 100% abstention recall and 0% hallucination, but terrible abstention precision (it refuses real answers). Both must be tracked together.
3. **Why log structured `FailureRecord` objects during evaluation?**
   *Answer:* Aggregate F1 hides *why* the model failed; storing each failure with its `failure_type` and `noise_tags` enables KMeans failure clustering and targeted fixes in Phase 5.
