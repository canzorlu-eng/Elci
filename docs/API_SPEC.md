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

Accepts one Push-to-Sign landmark sequence (1–300 frames; one capture = one sign), prepares it with PoET's own recipe (ROADMAP D17: cut hand-less ends, copy-pad or downsample to 128 frames), runs PoET with the vocabulary mask, and applies the 3-tier confidence policy.

Each frame carries the four MediaPipe Holistic groups as normalized `[x, y]` or `[x, y, z]` points in `[-1, 2]`. A group is either empty (not detected) or complete: `pose` 33, `face` 468–478, each hand 21. Any other field is refused, so images can never be sent. If no frame contains a hand, the clip is rejected without running the model.

**Request:**

```json
{
  "session_id": "sess_01",
  "kiosk_point": "beyaz_masa_pilot_1",
  "mediapipe_ms": 142.5,
  "frames": [
    {
      "pose": [[0.51, 0.42], "… 33 points"],
      "face": [[0.50, 0.30], "… 478 points"],
      "left_hand": [],
      "right_hand": [[0.68, 0.54], "… 21 points"]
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
    "gloss": "CUZDAN",
    "label_tr": "Cüzdan",
    "confidence": 0.91,
    "icon": "wallet"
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
    { "rank": 1, "gloss": "CUZDAN", "label_tr": "Cüzdan", "confidence": 0.35, "icon": "wallet" },
    { "rank": 2, "gloss": "KIMLIK", "label_tr": "Kimlik", "confidence": 0.30, "icon": "id_card" },
    { "rank": 3, "gloss": "PARA", "label_tr": "Para", "confidence": 0.18, "icon": "money" }
  ],
  "latency_ms": { "slr_ms": 25.1 }
}
```

**Response — Case C: Rejected (Safety Net)**
Condition: `top1 < 0.25`, **or** `vocab_mass < 0.10` (the model put under 10% of its unmasked probability on the vocabulary: most likely a sign outside it; ROADMAP D19), **or** no hand in any frame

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
  "glosses": ["CUZDAN", "KIMLIK", "YOK", "DUN"],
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
    "intent": "lost_item",
    "location": "Kadıköy",
    "duration": "since_yesterday",
    "description": "Dün cüzdanımı ve kimliğimi kaybettim.",
    "urgency": "medium"
  },
  "classification": {
    "category": "Kayıp Eşya",
    "department": "Kayıp Eşya Bürosu",
    "suggested_urgency": "medium",
    "confidence": 0.88,
    "advisory_only": true
  },
  "citizen_confirmation": {
    "question_tr": "Dün cüzdanınızı ve kimliğinizi kaybettiniz, doğru mu?",
    "pictograms": ["wallet", "id_card", "clock"]
  },
  "rag_context": [
    {
      "parent_id": "lost_item_wallet_id_01",
      "retrieval_mode": "hybrid_reranked_parent_doc",
      "rerank_score": 0.94,
      "title": "Kayıp Cüzdan ve Kimlik Bildirimi",
      "parent_sop": "Eşyanın kaybolduğu yer (toplu taşıma hattı/durak veya cadde) ve zaman sorulur; toplu taşımada kaybolduysa kayıp eşya kaydı açılır. Kimlik kaybında vatandaş ayrıca Nüfus Müdürlüğü'ne yönlendirilir."
    }
  ],
  "cag_policy_notes": [
    "Zorunlu alanlar: kaybolma yeri ve zamanı. Kimlik kaybı Beyaz Masa'da yalnızca yönlendirme gerektirir; yeni kimlik Nüfus Müdürlüğü'nden alınır."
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

Codes used so far: `INVALID_REQUEST` (422; `details.errors` lists each failing field's `loc` and `msg`, never the submitted value), `SLR_NOT_READY` (503; model archive missing or failed to load), `NOT_FOUND` (404), `INTERNAL_ERROR` (500). Messages are Turkish, because the kiosk shows them.
