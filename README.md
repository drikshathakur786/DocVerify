# DocVerify

Extract structured terms from long contracts, prove every value against verbatim source text, abstain when evidence is missing, and measure reliability with an automated evaluation harness.

> **Disclaimer:** DocVerify is an informational tool only and does not provide legal advice.

![How DocVerify Works](docs/assets/docverify_concept.gif)

## Architecture

```mermaid
flowchart LR
    D["PDF / Text"] --> P["Parse & Clause-Chunk"]
    P --> R["Hybrid Retrieval (Qdrant + BM25 + RRF)"]
    R --> E["Extract (Groq / OpenAI)"]
    E --> V["Verify (Rapidfuzz >= 90 + Rules + LLM Judge)"]
    V -->|"Pass"| F["Grounded Output"]
    V -->|"Fail"| RP["Repair Loop (1 Retry)"]
    RP --> V
    V -->|"Still Fails"| Q["Abstain / Review Queue"]
```

- **Domain-agnostic core (`docverify/core/`):** A domain is a Pydantic v2 schema + prompts + validators (`docverify/domains/rental/` for Indian residential rental agreements).
- **Grounded Ask Mode:** Answers document questions with verified page/span citations or refuses when retrieval lacks support.
- **Persistence & UI:** SQLite via SQLAlchemy, FastAPI service, and Streamlit UI with source evidence highlighting and a human review queue.

## Evaluation (`dev`, 50 synthetic agreements, offline mock mode)

| Configuration | F1 | Grounding | Hallucination | Abstain P / R |
| --- | ---: | ---: | ---: | --- |
| `baseline_single_call` | 0.8687 | 1.0000 | 0.0000 | 0.673 / 1.000 |
| `pipeline_no_verifier` | 0.8687 | 0.9784 | 0.0216 | 0.673 / 1.000 |
| `pipeline_verify_no_repair` | 0.8769 | 1.0000 | 0.0000 | 0.340 / 1.000 |
| `pipeline_hybrid_full` | **0.9028** | **1.0000** | **0.0000** | 0.393 / 1.000 |

Retrieval Recall@5 on `dev` (617 queries): **0.9951** (`hybrid` MRR: **0.9250** vs `dense` 0.9026 / `bm25` 0.9138). See [docs/ERROR_ANALYSIS.md](docs/ERROR_ANALYSIS.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick Start

### Local

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # add GROQ_API_KEY or OPENAI_API_KEY for live LLM runs

uvicorn docverify.api.app:app --reload
streamlit run docverify/ui/app.py
```

### Deploy

- **Streamlit Community Cloud (fastest free demo):** Point to `docverify/ui/app.py` and add `GROQ_API_KEY` in Streamlit Secrets — the UI runs standalone in-process when no remote API URL is set.
- **Docker / Split Production (`Render` / `Fly.io` + `Qdrant Cloud`):**
  ```bash
  cp .env.example .env
  docker compose up --build
  ```

### Checks & Eval

```bash
ruff check .
pytest --cov=docverify
python -m docverify.eval.ablations --split dev --provider mock   # or --provider groq
python -m docverify.eval.ci_gate --split dev --limit 20
```
