# Evaluation Report: `phase1_baseline_mock_public`

- **Split:** `public_samples` (6 documents)
- **Provider / Model:** `mock` / `mock-baseline-v1`
- **Precision / Recall / F1:** 0.9423 / 0.6712 / **0.7840**
- **Exact Match (present fields):** 0.6712
- **Overall Accuracy (incl. abstentions):** 0.6667
- **Grounding Rate:** 0.9615
- **Hallucination Rate:** 0.0385
- **Abstention Precision / Recall:** 0.1923 / 1.0000
- **Latency (mean / p95):** 0.28 ms / 0.38 ms
- **Cost (mean / total):** $0.000000 / $0.000000
- **Total Failures Logged:** 26

## Per-Field Breakdown

| Field | Support | TP | FP | FN | TN | Precision | Recall | F1 | Grounding |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `landlord_name` | 6 | 2 | 0 | 4 | 0 | 1.000 | 0.333 | 0.500 | 1.000 |
| `tenant_name` | 6 | 2 | 0 | 4 | 0 | 1.000 | 0.333 | 0.500 | 1.000 |
| `property_address` | 6 | 0 | 0 | 6 | 0 | 0.000 | 0.000 | 0.000 | 0.000 |
| `monthly_rent_inr` | 6 | 4 | 0 | 2 | 0 | 1.000 | 0.667 | 0.800 | 1.000 |
| `security_deposit_inr` | 6 | 5 | 1 | 1 | 0 | 0.833 | 0.833 | 0.833 | 1.000 |
| `tenure_months` | 6 | 6 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `lock_in_months` | 5 | 3 | 0 | 2 | 1 | 1.000 | 0.600 | 0.750 | 1.000 |
| `notice_period_days` | 6 | 4 | 0 | 2 | 0 | 1.000 | 0.667 | 0.800 | 1.000 |
| `rent_escalation_pct` | 4 | 4 | 0 | 0 | 2 | 1.000 | 1.000 | 1.000 | 0.500 |
| `maintenance_responsibility` | 6 | 6 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `termination_penalty` | 4 | 2 | 1 | 2 | 2 | 0.667 | 0.500 | 0.571 | 1.000 |
| `lease_start_date` | 6 | 6 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `lease_end_date` | 6 | 5 | 1 | 1 | 0 | 0.833 | 0.833 | 0.833 | 1.000 |
