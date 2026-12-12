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

**Response (`201`)**, abridged from a real run:

```json
{
  "request_id": "req_3b0c…",
  "status": "DRAFT",
  "common_schema": {
    "intent": "lost_item",
    "location": "Kadıköy",
    "duration": "since_yesterday",
    "description": "Dün cüzdan ve kimlik kayboldu.",
    "urgency": "medium",
    "source_glosses": ["CUZDAN", "KIMLIK", "YOK", "DUN"],
    "missing_slots": []
  },
  "classification": {
    "category": "kayip_esya",
    "department": "Kayıp Eşya Bürosu",
    "suggested_urgency": "medium",
    "routing_source": "intent",
    "confidence": null,
    "advisory_only": true
  },
  "citizen_confirmation": {
    "question_tr": "Dün cüzdan ve kimlik kayboldu. Doğru mu?",
    "pictograms": ["wallet", "id_card", "clock"]
  },
  "rag_context": [
    {
      "parent_id": "lost_item_wallet_id_01",
      "title": "Kayıp Cüzdan ve Kimlik Bildirimi",
      "department": "Kayıp Eşya Bürosu",
      "category": "kayip_esya",
      "sla": "3 iş günü",
      "text": "Vatandaşa eşyanın kaybolduğu yer … ve zaman sorulur. …",
      "score": 0.4233
    }
  ],
  "cag_policy_notes": [
    "Toplu taşımada kaybolan eşya için kayıp eşya kaydı açılır.",
    "Gerekli bilgi: kaybolma yeri (hat/durak veya cadde), kaybolma zamanı, eşyanın tanımı."
  ],
  "degraded": [],
  "latency_ms": { "orchestrator_ms": 72.0, "rag_ms": 71.7 }
}
```

- `routing_source`: `intent` (routing table), `classifier` or `fallback` (Beyaz Masa); see ROADMAP Step 3.4. `confidence` is set only when the classifier routed.
- `rag_context` is at most `RAG_TOP_K` SOPs (default 3), restricted to the routed category; `score` is the cross-encoder logit (only the order matters), or the RRF score with reranking off.
- `degraded: ["rag"]` means retrieval failed: the draft is still valid and routed, `rag_context` is empty and `rag_ms` is `null`.
- `glosses`: 1–20 vocabulary-style ids (`^[A-Z_]+$`); unknown glosses are kept but never invent slots.

## 4. Human Approval & Request Creation

Every draft is stored as `DRAFT` and moves only through two human steps (CLAUDE.md rule 3):

```text
DRAFT ──citizen confirmed:true──▶ CITIZEN_CONFIRMED ──staff-approve──▶ APPROVED
  └────citizen confirmed:false──▶ REJECTED
```

Each transition reads and writes the row in one `BEGIN IMMEDIATE` transaction, so two staff windows cannot both approve, and a refused transition leaves the row unchanged. `request_id` matches `^req_[0-9a-f]{32}$`; anything else is a 422, an unknown id a 404 `REQUEST_NOT_FOUND`.

### `POST /api/v1/requests/{request_id}/citizen-confirm`

Body `{"confirmed": true}` or `{"confirmed": false}`. Returns the updated request. Answering a request that is no longer `DRAFT` → `409 INVALID_TRANSITION`.

### `POST /api/v1/requests/{request_id}/staff-approve`

Body: any of `category`, `department`, `urgency`, `location` (all optional; an empty body approves the suggestion as is). Returns the `APPROVED` request; `staff_edited` is `true` only if a value actually differs from the suggestion.

- A new `category` must exist in `department_routing.json` (else `422 UNKNOWN_CATEGORY`); its department follows unless `department` is also given.
- `409 CITIZEN_CONFIRMATION_REQUIRED` while still `DRAFT`; `409 REQUEST_REJECTED` if the citizen said no; `409 ALREADY_APPROVED` on a second approval.

### `GET /api/v1/requests?status=APPROVED&limit=50`

Newest first. `status` defaults to `APPROVED` (one of `DRAFT`, `CITIZEN_CONFIRMED`, `APPROVED`, `REJECTED`; the Staff Desk polls `CITIZEN_CONFIRMED` for its queue); `limit` is 1–200. Returns `{"items": [ServiceRequest, ...]}`.

### `GET /api/v1/requests/{request_id}`

One request, as stored (DATA_MODEL §3 fields).

### `GET /api/v1/catalog/categories`

The staff form's category menu and rules panel: every routed category, sorted, with its `department`, `default_urgency`, and the core-policy `notes` and `mandatory_fields` from `cag_core_policies.json`. The frontend keeps no copy of these files.

A stored request's `rag_references` holds the full SOPs its draft retrieved (the `rag_context` items), so staff review the same procedures the citizen's draft was grounded on.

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

Codes used so far: `INVALID_REQUEST` (422; `details.errors` lists each failing field's `loc` and `msg`, never the submitted value), `SLR_NOT_READY` (503; model archive missing or failed to load), `NOT_FOUND` (404), `REQUEST_NOT_FOUND` (404), `UNKNOWN_CATEGORY` (422), `CITIZEN_CONFIRMATION_REQUIRED` / `REQUEST_REJECTED` / `ALREADY_APPROVED` / `INVALID_TRANSITION` (409), `INTERNAL_ERROR` (500). Messages are Turkish, because the kiosk shows them.
