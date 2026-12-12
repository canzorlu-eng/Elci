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
  "source_glosses": ["CUZDAN", "KIMLIK", "YOK", "DUN"],
  "missing_slots": []
}
```

Built by `backend/services/intent_slot.py` with deterministic rules (ROADMAP Step 3.1). `description` is one plain Turkish sentence (with the demo phrase and no location: `"Dün cüzdan ve kimlik kayboldu."`, `missing_slots: ["location"]`). `duration` is one of `since_yesterday`, `since_a_while`, `for_hours`, `for_minutes`, or `null`; it is never guessed. `missing_slots` lists the intent's required slots that are still empty, for staff to fill.

## 2. Landmark Payload & Training Tensor Schema

- **Client → Backend REST Payload:** Raw video is never serialized. Each Push-to-Sign capture is 1–300 frames of MediaPipe Holistic landmarks as normalized `[x, y]` points (`pose` 33, `face` 468–478, each hand 21; a group is empty when not detected), validated by `backend/schemas/sign.py` (API_SPEC §2).
- **Model input (ROADMAP D17):** PoET's own recipe, reproduced exactly: 94 selected points → 188 features per frame (per-part centring + clip-level scaling, `backend/services/preprocessing.py`), then cut hand-less ends and copy-pad / downsample to 128 frames (`backend/services/sequence.py`).
- **Training vs. Eval Tensor Pipeline:**
  - `train`: signer-independent split → landmark augmentation on the selected points (rotation, aspect, jitter, speed, frame drop, crop; **horizontal flip OFF**, `ml/augment_tid.py`) → class- and signer-balanced batches (`ml/samplers.py`).
  - `val` / `test`: untouched original clips through the same deterministic preprocessing as inference.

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

A row is written per recognized sign, before any request exists, so `user_selected_rank`, `category`, `department`, `rag_ms`, `orchestrator_ms` and `llm_ms` stay `NULL` in the MVP: the draft-stage timings go to `draft_events` (ROADMAP D23) and the dashboard takes topics from `service_requests.category`.

### `draft_events` (Strictly Anonymized — Draft-Stage Timings)

One row per `POST /requests/draft`. Timings only: no glosses, summary, category or session ID, so a row cannot be joined back to a request or a citizen.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `INTEGER` | PRIMARY KEY AUTOINCREMENT | Event ID |
| `timestamp` | `TEXT` (ISO-8601) | NOT NULL | Event timestamp |
| `orchestrator_ms` | `REAL` | NOT NULL | Whole draft fan-out (classifier, routing, RAG, optional LLM) |
| `rag_ms` | `REAL` | NULLABLE | Hybrid + reranked retrieval time |
| `llm_ms` | `REAL` | NULLABLE | Optional local LLM time; `NULL` when it is off or was not used |

### `eval_snapshots` (Offline Model Benchmarks)

Stores offline signer-independent evaluation runs so the Institutional Dashboard renders confusion matrices, 95% confidence intervals, and RAG Recall@3 / MRR@3 reliably during the demo.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `INTEGER` | PRIMARY KEY AUTOINCREMENT | Run ID |
| `model_name` | `TEXT` | NOT NULL | e.g., `poet_autsl_aug_ibb40`, `ds6_linearsvc_v1` |
| `created_at` | `TEXT` | NOT NULL | Evaluation timestamp |
| `metrics_json` | `TEXT` (JSON) | NOT NULL | Top-1, Top-5, Macro-F1, 95% CIs, confusion matrix |

`metrics_json` is one of the `SlrSnapshot` / `ClassifierSnapshot` / `RagSnapshot` models in `backend/schemas/metrics.py` (discriminated by `kind`); `make eval` writes it and `GET /metrics/dashboard` validates it back through the same models. Model names in use: `slr_poet_autsl_vocab49`, `ds6_linearsvc`, `rag_hybrid_rerank`.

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
