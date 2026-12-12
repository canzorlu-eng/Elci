# Data Model — Elçi

## 1. Common Request Schema (Bridge Between Dataset #2 and Dataset #6)

All recognized TİD sequences are normalized into this canonical structure before hitting the Orchestrator:

```json
{
  "intent": "lost_item",
  "location": "Kadıköy / Caferağa (optional or staff-filled)",
  "duration": "since_yesterday",
  "description": "Dün cüzdanımı ve kimliğimi kaybettim.",
  "urgency": "medium",
  "source_glosses": ["CUZDAN", "KIMLIK", "YOK", "DUN"]
}
```

## 2. Landmark Payload & Training Tensor Schema

- **Client → Backend REST Payload:** Raw video is never serialized. Each recorded sign clip is an array of frames `T x K x 3` (`x, y, z` normalized coordinates), resampled server-side to `48 x K x 3` (`float32`) via deterministic uniform linear interpolation.
- **Coordinate Normalization:** Centered at midpoint of left/right shoulders, scaled by Euclidean shoulder distance.
- **Training vs. Eval Tensor Pipeline:**
  - `train`: Signer-independent split -> Spatial + Temporal + Landmark augmentation (horizontal flip OFF) -> Random temporal sampling (preserving start/transition/end) -> Class & Signer balanced batches.
  - `val` / `test`: Untouched original videos -> Deterministic uniform sampling (16/32/48 frames).

## 3. SQLite Relational Schema (`data/elci.db`)

### `service_requests`

Stores municipal requests across their lifecycle (`DRAFT → CITIZEN_CONFIRMED → APPROVED | REJECTED`). Only `APPROVED` rows count as saved Beyaz Masa requests (see `docs/ROADMAP.md` D1).

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `TEXT` (UUID) | PRIMARY KEY | Unique request identifier |
| `created_at` | `TEXT` (ISO-8601) | NOT NULL | Creation timestamp |
| `status` | `TEXT` | NOT NULL | `DRAFT`, `CITIZEN_CONFIRMED`, `APPROVED`, `REJECTED` |
| `source_glosses` | `TEXT` (JSON) | NOT NULL | Confirmed TİD gloss array |
| `turkish_summary` | `TEXT` | NOT NULL | Plain Turkish request sentence |
| `intent` | `TEXT` | NOT NULL | Normalized intent key |
| `category` | `TEXT` | NOT NULL | Predicted/confirmed municipal category (Dataset #6) |
| `department` | `TEXT` | NOT NULL | Routed İBB department (e.g., `İSKİ`, `İETT`, `Yol Bakım`) |
| `urgency` | `TEXT` | NOT NULL | `low`, `medium`, `high`, `critical` (advisory until staff approves) |
| `location` | `TEXT` | NULLABLE | District / neighborhood / address |
| `duration` | `TEXT` | NULLABLE | Reported duration (e.g., `since_yesterday`) |
| `rag_references` | `TEXT` (JSON) | NULLABLE | Retrieved Parent-Doc IDs, scores & titles |
| `citizen_confirmed` | `INTEGER` (0/1) | NOT NULL DEFAULT 0 | Explicit citizen confirmation flag |
| `staff_approved` | `INTEGER` (0/1) | NOT NULL DEFAULT 0 | Explicit staff approval flag |
| `staff_edited` | `INTEGER` (0/1) | NOT NULL DEFAULT 0 | Whether staff modified AI suggestion |

### `telemetry_events` (Strictly Anonymized — Institutional Dashboard)

Never stores citizen identity, addresses, or raw video.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `INTEGER` | PRIMARY KEY AUTOINCREMENT | Event ID |
| `timestamp` | `TEXT` (ISO-8601) | NOT NULL | Event timestamp |
| `kiosk_point` | `TEXT` | NOT NULL | Service point ID (e.g., `beyaz_masa_pilot_1`) |
| `decision_type` | `TEXT` | NOT NULL | `confident_auto`, `ambiguous_top3`, `rejected` |
| `top1_confidence` | `REAL` | NOT NULL | Highest softmax probability |
| `margin` | `REAL` | NOT NULL | `top1 - top2` probability gap |
| `user_selected_rank` | `INTEGER` | NULLABLE | `1`, `2`, `3` if Top-3 was shown, `NULL` if auto/rejected |
| `category` | `TEXT` | NULLABLE | Anonymous request topic |
| `department` | `TEXT` | NULLABLE | Routed unit |
| `mediapipe_ms` | `REAL` | NULLABLE | Client-reported landmark extraction time |
| `slr_ms` | `REAL` | NOT NULL | PoET inference time (ms) |
| `rag_ms` | `REAL` | NULLABLE | Hybrid + Reranked RAG retrieval time (ms) |
| `orchestrator_ms` | `REAL` | NULLABLE | Total Orchestrator fan-out time (ms) |
| `llm_ms` | `REAL` | NULLABLE | Optional Qwen3.5-4B latency (ms) |

### `eval_snapshots` (Offline Model Benchmarks)

Stores offline signer-independent evaluation runs so the Institutional Dashboard renders confusion matrices, 95% confidence intervals, and RAG Recall@3 / MRR@3 reliably during the demo.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `INTEGER` | PRIMARY KEY AUTOINCREMENT | Run ID |
| `model_name` | `TEXT` | NOT NULL | e.g., `poet_autsl_aug_ibb40`, `ds6_linearsvc_v1` |
| `created_at` | `TEXT` | NOT NULL | Evaluation timestamp |
| `metrics_json` | `TEXT` (JSON) | NOT NULL | Top-1, Top-5, Macro-F1, 95% CIs, confusion matrix |

## 4. Advanced RAG Storage Schema (`data/chroma/` & `data/bm25_index.pkl`)

- **Collection Name:** `ibb_municipal_kb`
- **Index Granularity (Sentence-Window → Parent-Doc):**
  - **Child / Sentence-Window Entry:** Contextualized header + 1–2 sentence symptom/trigger description (indexed in both ChromaDB dense vectors and `rank_bm25` sparse corpus).
  - **Parent Document (`parent_text` in metadata/store):** Full İBB Beyaz Masa SOP, required citizen fields, SLA window, and escalation protocol.
- **Static CAG Cache (`data/cag_core_policies.json`):** Pre-loaded core municipal routing and emergency escalation rules held in RAM for instant lookup.
- **Metadata Fields:**
  - `parent_id`: e.g., `"lost_item_wallet_id_01"`, `"iski_water_outage_01"`
  - `department`: e.g., `"Kayıp Eşya Bürosu"`, `"İSKİ"`, `"İETT"`, `"Yol Bakım ve Altyapı"`, `"Zabıta"`
  - `category`: e.g., `"kayip_esya"`, `"su_kesintisi"`, `"ulasim_kart"`, `"yol_hasari"`
  - `default_urgency`: `"low" | "medium" | "high"`
  - `source`: `"ibb_cozum_merkezi" | "dataset_6_curated" | "claude_synthetic_validated"`
