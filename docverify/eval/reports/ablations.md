# Ablation Results (`dev`, 50 documents)

## Retrieval Ablation

| Mode | Queries | Recall@1 | Recall@3 | Recall@5 | MRR |
| --- | ---: | ---: | ---: | ---: | ---: |
| `dense` | 617 | 0.8347 | 0.9724 | 0.9951 | 0.9026 |
| `bm25` | 617 | 0.8476 | 0.9757 | 0.9951 | 0.9138 |
| `hybrid` | 617 | 0.8639 | 0.9935 | 0.9951 | 0.9250 |

## Extraction, Verification & Repair Ablations

| Configuration | Model | Precision | Recall | F1 | Grounding | Hallucination | Abstain P / R | Mean Latency (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| `baseline_single_call` | `mock-baseline-v1` | 0.8802 | 0.8574 | **0.8687** | 1.0000 | 0.0000 | 0.673 / 1.000 | 0.94 |
| `pipeline_no_verifier` | `mock-standard-v1` | 0.8802 | 0.8574 | **0.8687** | 0.9784 | 0.0216 | 0.673 / 1.000 | 0.50 |
| `pipeline_verify_no_repair` | `mock-standard-v1` | 0.9277 | 0.8314 | **0.8769** | 1.0000 | 0.0000 | 0.340 / 1.000 | 0.50 |
| `pipeline_dense_full` | `mock-strict-v1` | 0.9435 | 0.8655 | **0.9028** | 1.0000 | 0.0000 | 0.393 / 1.000 | 0.78 |
| `pipeline_bm25_full` | `mock-strict-v1` | 0.9435 | 0.8655 | **0.9028** | 1.0000 | 0.0000 | 0.393 / 1.000 | 0.78 |
| `pipeline_hybrid_full` | `mock-strict-v1` | 0.9435 | 0.8655 | **0.9028** | 1.0000 | 0.0000 | 0.393 / 1.000 | 0.78 |
| `pipeline_hybrid_alt_model` | `mock-standard-v1` | 0.9293 | 0.8525 | **0.8892** | 1.0000 | 0.0000 | 0.393 / 1.000 | 0.82 |
