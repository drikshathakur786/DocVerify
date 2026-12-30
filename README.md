# DocVerify

Extract structured terms from long contracts, prove every value against verbatim source quotes, abstain when evidence is missing, and measure reliability with an automated evaluation harness.

> **Disclaimer:** DocVerify is an informational tool only and does not provide legal advice.

![DocVerify — From contract anxiety to verified clarity](docs/assets/docverify_concept.gif)

## How It Works

```mermaid
flowchart LR
    D["PDF / Text"] --> P["Parse & Clause-Chunk"]
    P --> R["Hybrid Retrieval (Qdrant + BM25 + RRF)"]
    R --> E["Extract (Groq / Gemini / OpenAI)"]
    E --> V["Verify (Rapidfuzz >= 90 + Rules + LLM Judge)"]
    V -->|"Pass"| F["Grounded Output"]
    V -->|"Fail"| RP["Repair Loop (1 Retry)"]
    RP --> V
    V -->|"Still Fails"| Q["Abstain / Review Queue"]
```

- **Domain-agnostic core (`docverify/core/`):** A domain is a Pydantic v2 schema + prompts + validators (`docverify/domains/rental/` for Indian residential rental agreements).
- **Grounded Ask Mode:** Answers document questions with verified page/span citations or refuses when retrieval lacks support.
- **Persistence & UI:** SQLite via SQLAlchemy, FastAPI service, and a responsive editorial Streamlit UI with source evidence highlighting and a human review queue.

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Language & Validation** | Python 3.11+, Pydantic v2, `pydantic-settings`, `httpx` |
| **Orchestration & Verification** | LangGraph, Rapidfuzz |
| **Document Parsing** | PyMuPDF, `pdfplumber` |
| **Hybrid Retrieval & Embeddings** | Qdrant, `rank-bm25`, `sentence-transformers` (`BAAI/bge-small-en-v1.5`) |
| **LLM Providers** | Groq (`llama-3.3-70b-versatile`), Gemini, OpenAI, offline `mock` mode |
| **API, Storage & UI** | FastAPI, Uvicorn, SQLAlchemy 2.0, SQLite, Streamlit |
| **Evaluation & Analysis** | `pandas`, `numpy`, `scikit-learn` (`KMeans`), `matplotlib` |
| **Infra & Tooling** | Docker, Docker Compose, GitHub Actions, `pytest`, `ruff` |

## Evaluation (`dev`, 50 synthetic agreements, offline mock mode)

| Configuration | F1 | Grounding | Hallucination | Abstain P / R |
| --- | ---: | ---: | ---: | --- |
| `baseline_single_call` | 0.8687 | 1.0000 | 0.0000 | 0.673 / 1.000 |
| `pipeline_no_verifier` | 0.8687 | 0.9784 | 0.0216 | 0.673 / 1.000 |
| `pipeline_verify_no_repair` | 0.8769 | 1.0000 | 0.0000 | 0.340 / 1.000 |
| `pipeline_hybrid_full` | **0.9028** | **1.0000** | **0.0000** | 0.393 / 1.000 |

- **Retrieval (`dev`, 617 queries):** Hybrid RRF achieves **Recall@5 0.9951** and **MRR 0.9250** (vs dense `0.9026` / BM25 `0.9138`).
- Full analysis: [docs/ERROR_ANALYSIS.md](docs/ERROR_ANALYSIS.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## Quick Start

### Local (API + UI)

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # add GROQ_API_KEY, GEMINI_API_KEY, or OPENAI_API_KEY

uvicorn docverify.api.app:app --reload
streamlit run docverify/ui/app.py
```

### Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

### Tests & Eval

```bash
ruff check .
pytest --cov=docverify
python -m docverify.eval.ablations --split dev --provider mock   # or --provider groq
python -m docverify.eval.ci_gate --split dev --limit 20
```
