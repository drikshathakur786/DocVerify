# DocVerify

Grounded structured extraction from long documents with source-evidence verification, calibrated abstention, and an evaluation harness.

> **Disclaimer:** DocVerify is an informational tool only and does not provide legal advice.

## Status
- **Phase 1 (Complete / In Progress):** Project scaffold, domain-agnostic core schemas, Indian residential rental domain, synthetic dataset generator (dev + held-out test) + public-style samples, provider-agnostic LLM client, single-call baseline extractor, and evaluation harness.

## Quick Start
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Run tests:
```bash
pytest --cov=docverify
ruff check .
```

Generate synthetic dataset and run baseline evaluation:
```bash
python -m docverify.eval.generator
python -m docverify.eval.runner --split dev --provider mock
```
