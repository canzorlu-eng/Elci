# API Specification — Elçi

**Protocol:** Localhost REST HTTP/1.1 (`http://localhost:8000/api/v1`)
**Constraint:** Stateless request/response only. **No WebSockets.** All payloads validated with Pydantic v2.

## 1. Health Check

### `GET /api/v1/health`

Returns service readiness and offline component status.

```json
{
  "status": "ok",
  "offline_ready": true,
  "components": {
    "slr_model": "poet_loaded",
    "ds6_classifier": "loaded",
    "rag_hybrid_reranker": "ready",
    "cag_cache": "loaded",
    "sqlite": "ready",
    "whisper": "ready",
    "ollama_qwen35": "optional_disabled"
  }
}
```

## 2. Sign Recognition (Push-to-Sign)

### `POST /api/v1/sign/recognize`

Accepts one Push-to-Sign landmark sequence, resamples deterministically to 48 frames, runs PoET, and applies the 3-tier confidence policy.

**Request:**

```json
{
  "session_id": "sess_01",
  "kiosk_point": "beyaz_masa_pilot_1",
  "mediapipe_ms": 142.5,
  "frames": [
    {
      "pose": [[0.51, 0.42, -0.10]],
      "left_hand": [[0.32, 0.55, -0.05]],
      "right_hand": [[0.68, 0.54, -0.04]]
    }
  ]
}
```

**Response — Case A: High Confidence (Auto-Select, no user prompt needed)**
Condition: `top1 >= 0.75` AND `(top1 - top2) >= 0.20`

```json
{
  "decision": "confident",
  "selected": {
    "gloss": "SU",
    "label_tr": "Su",
    "confidence": 0.91,
    "icon": "water_drop"
  },
  "candidates": [],
  "latency_ms": { "slr_ms": 24.3 }
}
```

**Response — Case B: Ambiguous (Prompt Citizen to Pick from Top-3)**
Condition: `0.25 <= top1 < 0.75` OR `(top1 - top2) < 0.20` (e.g., 35% vs 30%)

```json
{
  "decision": "ambiguous",
  "selected": null,
  "candidates": [
    { "rank": 1, "gloss": "SU", "label_tr": "Su", "confidence": 0.35, "icon": "water_drop" },
    { "rank": 2, "gloss": "ELEKTRIK", "label_tr": "Elektrik", "confidence": 0.30, "icon": "bolt" },
    { "rank": 3, "gloss": "ARIZA", "label_tr": "Arıza", "confidence": 0.18, "icon": "wrench" }
  ],
  "latency_ms": { "slr_ms": 25.1 }
}
```

**Response — Case C: Rejected (Safety Net)**
Condition: `top1 < 0.25`

```json
{
  "decision": "rejected",
  "selected": null,
  "candidates": [],
  "fallback_options": ["retry_sign", "text_input", "remote_interpreter"],
  "message_tr": "İşaret net anlaşılamadı. Lütfen tekrar deneyin veya yazılı/tercüman desteğini seçin.",
  "latency_ms": { "slr_ms": 23.8 }
}
```

## 3. Orchestrator: Draft Request from Glosses

### `POST /api/v1/requests/draft`

Converts confirmed glosses into the Common Request Schema, then fans out to Advanced RAG (CAG + Query-Routed Hybrid ChromaDB/BM25 + Parent-Doc + Reranker), Dataset #6 Classifier, and Department Routing.

**Request:**

```json
{
  "session_id": "sess_01",
  "glosses": ["EV", "SU", "YOK", "DÜN"],
  "location": "Kadıköy",
  "use_llm": true
}
```

**Response:**

```json
{
  "request_id": "req_9f8a7b",
  "status": "DRAFT",
  "common_schema": {
    "intent": "water_outage",
    "location": "Kadıköy",
    "duration": "since_yesterday",
    "description": "Dünden beri evimde su yok.",
    "urgency": "medium"
  },
  "classification": {
    "category": "Su Kesintisi / Arıza",
    "department": "İSKİ",
    "suggested_urgency": "medium",
    "confidence": 0.88,
    "advisory_only": true
  },
  "citizen_confirmation": {
    "question_tr": "Dünden beri evinizde su yok, doğru mu?",
    "pictograms": ["water_off", "home", "clock"]
  },
  "rag_context": [
    {
      "parent_id": "iski_water_outage_01",
      "retrieval_mode": "hybrid_reranked_parent_doc",
      "rerank_score": 0.94,
      "title": "İSKİ Planlı/Plansız Su Kesintisi Bildirimi",
      "parent_sop": "24 saati aşan bireysel veya bölgesel kesintilerde ilçe/mahalle bilgisi alınarak İSKİ arıza kaydı açılır; bina içi tesisat arızası hariç tutulur."
    }
  ],
  "cag_policy_notes": [
    "Zorunlu alanlar: İlçe/Mahalle ve arıza süresi. Hayati tehlike/su baskını varsa Acil statüsüne yükselt."
  ],
  "latency_ms": { "rag_ms": 42.1, "orchestrator_ms": 68.4, "llm_ms": 410.0 }
}
```

## 4. Human Approval & Request Creation

### `POST /api/v1/requests/{request_id}/citizen-confirm`

Citizen explicitly confirms (`confirmed: true`) or rejects (`confirmed: false`) the draft.

### `POST /api/v1/requests/{request_id}/staff-approve`

Staff reviews, optionally edits `category`, `department`, `urgency`, or `location`, and persists the approved request to SQLite. Fails with `409 Conflict` if `citizen_confirmed` is not `true`.

### `GET /api/v1/requests`

Lists recent approved requests for the Staff Desk view.

## 5. Staff Speech-to-Citizen Visuals (P1)

### `POST /api/v1/speech/transcribe`

Multipart `audio/wav` upload from Staff microphone. Runs offline `faster-whisper` (`small`, `int8`) and simplifies for Citizen Kiosk.

## 6. Institutional Dashboard Metrics (P1)

### `GET /api/v1/metrics/dashboard`

Returns anonymized request aggregates, decision-tier breakdown (`confident` / `ambiguous_top3` / `rejected`), stage latency percentiles, and latest signer-independent ML & RAG evaluation snapshots.

## 7. Error Handling

Standard JSON error envelope for all `4xx`/`5xx` responses:

```json
{
  "error_code": "CITIZEN_CONFIRMATION_REQUIRED",
  "message": "Staff cannot approve a request before citizen confirmation.",
  "details": {}
}
```
