# Transcript semantic equivalence: calibration

Calibrated 2026-12-03 on 99 labelled variants of 10 passages, spoken with macOS `say` and transcribed by `small.en`. Embedding `sentence-transformers/all-mpnet-base-v2`, NLI `cross-encoder/nli-deberta-v3-base`. Split by passage: dev ['bakery', 'cricket', 'doctor', 'garden', 'library', 'museum'], held-out test ['office', 'recipe', 'river', 'train'].

## Chosen thresholds (dev macro-F1 0.969)

| Threshold | Value |
|---|---|
| gap | 0.3 |
| entail | 0.5 |
| cosine | 0.6 |
| cosine_same | 0.92 |
| contradiction | 0.7 |
| coverage_equivalent | 0.85 |
| coverage_partial | 0.3 |
| similarity_equivalent | 0.7 |

## Held-out test (macro-F1 0.954)

| True \ predicted | EQUIVALENT | PARTIAL | NOT EQUIVALENT |
|---|---|---|---|
| EQUIVALENT | 10 | 2 | 0 |
| PARTIAL | 0 | 20 | 0 |
| NOT EQUIVALENT | 0 | 0 | 8 |

| Class | Precision | Recall |
|---|---|---|
| EQUIVALENT | 1.00 | 0.83 |
| PARTIAL | 0.91 | 1.00 |
| NOT EQUIVALENT | 1.00 | 1.00 |

## Test errors

- train / paraphrase_audio: expected EQUIVALENT, got PARTIAL
- recipe / original: expected EQUIVALENT, got PARTIAL

## Limits

- Synthetic TTS speech is cleaner than real recordings; real audio will lower coverage through ASR errors, so re-calibrate with real pairs when they exist.
- Perturbations are rule-based (one edit per variant); the corpus is small (99 variants), so the test estimates are coarse.
- A pass means these two transcripts agree in meaning as judged by these models — not that either transcript is correct.
