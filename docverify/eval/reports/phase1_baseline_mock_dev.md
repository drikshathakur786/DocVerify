# Evaluation Report: `phase1_baseline_mock_dev`

- **Split:** `dev` (50 documents)
- **Provider / Model:** `mock` / `mock-baseline-v1`
- **Precision / Recall / F1:** 0.8802 / 0.8574 / **0.8687**
- **Exact Match (present fields):** 0.8574
- **Overall Accuracy (incl. abstentions):** 0.7784
- **Grounding Rate:** 1.0000
- **Hallucination Rate:** 0.0000
- **Abstention Precision / Recall:** 0.6735 / 1.0000
- **Latency (mean / p95):** 0.82 ms / 1.25 ms
- **Cost (mean / total):** $0.000000 / $0.000000
- **Total Failures Logged:** 88

## Per-Field Breakdown

| Field | Support | TP | FP | FN | TN | Precision | Recall | F1 | Grounding |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `landlord_name` | 50 | 50 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `tenant_name` | 50 | 50 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `property_address` | 50 | 29 | 21 | 21 | 0 | 0.580 | 0.580 | 0.580 | 1.000 |
| `monthly_rent_inr` | 50 | 37 | 13 | 13 | 0 | 0.740 | 0.740 | 0.740 | 1.000 |
| `security_deposit_inr` | 50 | 50 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `tenure_months` | 50 | 31 | 19 | 19 | 0 | 0.620 | 0.620 | 0.620 | 1.000 |
| `lock_in_months` | 40 | 40 | 0 | 0 | 10 | 1.000 | 1.000 | 1.000 | 1.000 |
| `notice_period_days` | 45 | 45 | 0 | 0 | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| `rent_escalation_pct` | 46 | 41 | 0 | 5 | 4 | 1.000 | 0.891 | 0.943 | 1.000 |
| `maintenance_responsibility` | 41 | 31 | 0 | 10 | 9 | 1.000 | 0.756 | 0.861 | 1.000 |
| `termination_penalty` | 45 | 25 | 19 | 20 | 5 | 0.568 | 0.556 | 0.562 | 1.000 |
| `lease_start_date` | 50 | 50 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
| `lease_end_date` | 50 | 50 | 0 | 0 | 0 | 1.000 | 1.000 | 1.000 | 1.000 |
