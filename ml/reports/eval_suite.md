# Evaluation suite (Roadmap Step 5.1)

Written by `make eval` from the latest snapshot of each model in `eval_snapshots`, which
the institutional dashboard also shows. Intervals are 95%: Wilson for proportions,
percentile bootstrap (1000 resamples) for Macro-F1. Timings are on this machine's CPU.

## Sign recognition — `slr_poet_autsl_vocab49`

_Run 2026-12-12T13:28:34+00:00._

AUTSL official test signers, 807 clips of the 49 vocabulary signs + 600 clips of other signs. Signers signer14, signer27, signer30, signer34, signer39, signer6 were never seen in training.

| Metric | Value |
|---|---|
| Top-1 (49 signs, vocabulary-masked) | 95.9% (95% CI 94.3%–97.1%) |
| Top-5 | 99.8% (95% CI 99.1%–99.9%) |
| Macro-F1 (bootstrap CI) | 95.7% (95% CI 94.1%–97.0%) |
| Tiers: confident / ambiguous / rejected | 757 / 30 / 20 |
| Precision of `confident` answers | 98.5% (95% CI 97.4%–99.2%) |
| Policy answers (coverage) / Top-1 of those | 97.5% / 96.6% |
| Other signs answered `confident` (false accept) | 3.8% (95% CI 2.6%–5.7%) |
| Other signs: confident / ambiguous / rejected | 23 / 8 / 569 |
| `slr_ms` p50 / p95 (CPU, one clip) | 3 / 3 |

Lowest recall: DAKIKA 57% (n=14), SAAT 76% (n=17), KALORIFER 82% (n=17), KAVSAK 82% (n=17), YOL 82% (n=17), ZAMAN 82% (n=17), ACELE 88% (n=16), TAMAM 88% (n=16), AGAC 88% (n=17), CUZDAN 94% (n=17).

Most frequent confusions (true → predicted): DAKIKA → DOKTOR ×4, KALORIFER → KAPI ×3, YOL → HIC ×3, ZAMAN → SAAT ×3, ACELE → POLIS ×2, SAAT → ZAMAN ×2, TAMAM → KAPI ×2, AGAC → KOMUR ×1, AGAC → OKUL ×1, CUZDAN → TELEFON ×1.

Reject-coverage curve (answer only when top-1 ≥ threshold):

| Threshold | Answered | Top-1 of answered |
|---:|---:|---:|
| 0.00 | 100.0% | 95.9% |
| 0.10 | 100.0% | 95.9% |
| 0.20 | 100.0% | 95.9% |
| 0.30 | 100.0% | 95.9% |
| 0.40 | 99.8% | 96.1% |
| 0.50 | 98.6% | 96.9% |
| 0.60 | 96.8% | 97.6% |
| 0.70 | 95.5% | 98.2% |
| 0.80 | 94.1% | 98.6% |
| 0.90 | 90.8% | 99.5% |
| 1.00 | 0.0% | — |

## Text classifiers — `ds6_linearsvc`

_Run 2026-12-12T13:28:42+00:00._

| Model | Test set | Accuracy | Macro-F1 (bootstrap CI) | Confusions |
|---|---|---|---|---|
| Municipal category | 63 held-out municipal texts (Claude-written, KB windows + RAG queries) | 92.1% (95% CI 82.7%–96.6%) | 91.8% (95% CI 81.0%–97.6%) | genel → vergi_odeme ×1, isinma → sosyal_destek ×1, su_tesisat → acil_tehlike ×1, su_tesisat → kayip_esya ×1, yol_altyapi → acil_tehlike ×1 |
| Complaint vs praise | Dataset #6 test fold, 1361 reviews (complaint vs praise) | 94.4% (95% CI 93.1%–95.5%) | 94.1% (95% CI 92.8%–95.3%) | şikâyet → övgü ×43, övgü → şikâyet ×33 |

Routing accuracy (the office the category routes to, with the 0.5 confidence floor): 87.3% (95% CI 76.9%–93.4%).

## Retrieval — `rag_hybrid_rerank`

_Run 2026-12-12T13:28:47+00:00._

30 Claude-written queries with one expected SOP each.

| Setting | Recall@3 | MRR@3 | `rag_ms` p50 / p95 |
|---|---|---|---|
| dense only | 96.7% (95% CI 83.3%–99.4%) | 0.917 | 18 / 20 |
| hybrid (BM25 + dense, RRF) | 100.0% (95% CI 88.6%–100.0%) | 0.944 | 15 / 16 |
| full pipeline (+ cross-encoder rerank) | 100.0% (95% CI 88.6%–100.0%) | 0.967 | 72 / 96 |
