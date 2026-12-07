# Error Analysis & Failure Clustering

Failures from evaluation runs are logged with their `failure_type`, `field_name`, `noise_tags`, and `evidence_quote`, then embedded and clustered with `KMeans` (`scikit-learn`).

- **Baseline (`baseline_single_call`) total failures:** 88
- **Full Pipeline (`pipeline_hybrid_full`) total failures:** 83

![Failure Cluster Comparison](assets/failure_clusters.png)

## Baseline Failure Clusters (`KMeans`)

### Cluster 3 (21 failures) — Top Types: `[('wrong_value', 21)]`
- **Top Fields:** `[('property_address', 21)]`
- **Associated Noise Tags:** `[('distractors', 9), ('typos', 8), ('missing_fields', 8)]`
- **Example (`synth_dev_001` / `property_address`):** expected `House No. B-44, Second Floor, Greater Kailash Part I, New Delhi - 110048`, predicted `House No` (type: `wrong_value`, noise: `['distractors', 'typos']`)
- **Example (`synth_dev_008` / `property_address`):** expected `House No. B-44, Second Floor, Greater Kailash Part I, New Delhi - 110048`, predicted `House No` (type: `wrong_value`, noise: `[]`)

### Cluster 1 (19 failures) — Top Types: `[('wrong_value', 19)]`
- **Top Fields:** `[('tenure_months', 19)]`
- **Associated Noise Tags:** `[('distractors', 10), ('typos', 7), ('contradictory_clause', 5)]`
- **Example (`synth_dev_001` / `tenure_months`):** expected `12`, predicted `0` (type: `wrong_value`, noise: `['distractors', 'typos']`)
- **Example (`synth_dev_003` / `tenure_months`):** expected `12`, predicted `6` (type: `wrong_value`, noise: `['distractors']`)

### Cluster 2 (19 failures) — Top Types: `[('wrong_value', 19)]`
- **Top Fields:** `[('termination_penalty', 19)]`
- **Associated Noise Tags:** `[('distractors', 9), ('typos', 7), ('missing_fields', 7)]`
- **Example (`synth_dev_007` / `termination_penalty`):** expected `2 months rent liquidated damages`, predicted `Tenant shall pay 2 months rent as liquidated damages for premature vacating` (type: `wrong_value`, noise: `['distractors', 'contradictory_clause']`)
- **Example (`synth_dev_010` / `termination_penalty`):** expected `Full security deposit forfeiture`, predicted `Security deposit shall be forfeited in full upon breach of lock-in period` (type: `wrong_value`, noise: `['distractors']`)

### Cluster 0 (16 failures) — Top Types: `[('missed_field', 16)]`
- **Top Fields:** `[('maintenance_responsibility', 10), ('rent_escalation_pct', 5), ('termination_penalty', 1)]`
- **Associated Noise Tags:** `[('distractors', 8), ('typos', 6), ('missing_fields', 4)]`
- **Example (`synth_dev_002` / `rent_escalation_pct`):** expected `5.0`, predicted `None` (type: `missed_field`, noise: `['missing_fields', 'contradictory_clause']`)
- **Example (`synth_dev_009` / `rent_escalation_pct`):** expected `7.5`, predicted `None` (type: `missed_field`, noise: `['distractors', 'typos']`)

### Cluster 4 (13 failures) — Top Types: `[('wrong_value', 13)]`
- **Top Fields:** `[('monthly_rent_inr', 13)]`
- **Associated Noise Tags:** `[('contradictory_clause', 13), ('distractors', 4), ('missing_fields', 3)]`
- **Example (`synth_dev_002` / `monthly_rent_inr`):** expected `37000`, predicted `33000` (type: `wrong_value`, noise: `['missing_fields', 'contradictory_clause']`)
- **Example (`synth_dev_004` / `monthly_rent_inr`):** expected `33000`, predicted `29000` (type: `wrong_value`, noise: `['contradictory_clause']`)

## Remaining Full-Pipeline Failure Clusters

### Cluster 0 (19 failures) — Top Types: `[('missed_field', 19)]`
- **Top Fields:** `[('tenure_months', 19)]`
- **Associated Noise Tags:** `[('distractors', 10), ('typos', 7), ('contradictory_clause', 5)]`
- **Example (`synth_dev_001` / `tenure_months`):** expected `12`, predicted `None` (type: `missed_field`)
- **Example (`synth_dev_003` / `tenure_months`):** expected `12`, predicted `None` (type: `missed_field`)

### Cluster 3 (19 failures) — Top Types: `[('wrong_value', 19)]`
- **Top Fields:** `[('termination_penalty', 19)]`
- **Associated Noise Tags:** `[('distractors', 9), ('typos', 7), ('missing_fields', 7)]`
- **Example (`synth_dev_007` / `termination_penalty`):** expected `2 months rent liquidated damages`, predicted `Tenant shall pay 2 months rent as liquidated damages for premature vacating` (type: `wrong_value`)
- **Example (`synth_dev_010` / `termination_penalty`):** expected `Full security deposit forfeiture`, predicted `Security deposit shall be forfeited in full upon breach of lock-in period` (type: `wrong_value`)

### Cluster 1 (16 failures) — Top Types: `[('missed_field', 16)]`
- **Top Fields:** `[('maintenance_responsibility', 10), ('rent_escalation_pct', 5), ('termination_penalty', 1)]`
- **Associated Noise Tags:** `[('distractors', 8), ('typos', 6), ('missing_fields', 4)]`
- **Example (`synth_dev_002` / `rent_escalation_pct`):** expected `5.0`, predicted `None` (type: `missed_field`)
- **Example (`synth_dev_009` / `rent_escalation_pct`):** expected `7.5`, predicted `None` (type: `missed_field`)

### Cluster 2 (16 failures) — Top Types: `[('missed_field', 16)]`
- **Top Fields:** `[('notice_period_days', 16)]`
- **Associated Noise Tags:** `[('distractors', 9), ('typos', 7), ('missing_fields', 7)]`
- **Example (`synth_dev_001` / `notice_period_days`):** expected `30`, predicted `None` (type: `missed_field`)
- **Example (`synth_dev_002` / `notice_period_days`):** expected `90`, predicted `None` (type: `missed_field`)

### Cluster 4 (13 failures) — Top Types: `[('wrong_value', 13)]`
- **Top Fields:** `[('monthly_rent_inr', 13)]`
- **Associated Noise Tags:** `[('contradictory_clause', 13), ('distractors', 4), ('missing_fields', 3)]`
- **Example (`synth_dev_002` / `monthly_rent_inr`):** expected `37000`, predicted `33000` (type: `wrong_value`)
- **Example (`synth_dev_004` / `monthly_rent_inr`):** expected `33000`, predicted `29000` (type: `wrong_value`)

## Concrete Fixes Implemented from Error Analysis

1. **Superseded Draft Rent (`contradictory_clause`):** Single-pass extraction latched onto the first currency figure (`Preliminary draft discussions referenced...`). Adding verification plus targeted repair prompts resolved overridden rent values.
2. **Tenure vs Lock-in Confusion:** Shuffled clause ordering placed `lock_in_months` before `tenure_months`, causing naive regex/first-match extractors to misread `6 months` as lease tenure. Clause-aware chunking + field-scoped patterns fixed tenure extraction.
3. **Tabular & Informal Address Layouts:** Table pipes (`| Clause | Terms |`) broke naive newline parsing; table-aware normalization + verification repaired address spans.
4. **Remaining Tail Failures:** Free-text `termination_penalty` phrasing variance and missing clause recall on rare templates remain surfaced to the review queue rather than hallucinated.
