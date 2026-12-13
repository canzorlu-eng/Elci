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
    "cag_cache": "ready",
    "ds6_classifier": "ready",
    "ollama_qwen35": "disabled",
    "rag_hybrid_reranker": "ready",
    "slr_model": "ready",
    "sqlite": "ready",
    "whisper": "ready"
  }
}
```

Each component is `ready`, `not_loaded`, `disabled` or `error`. `offline_ready` needs only the P0 components (`slr_model`, `ds6_classifier`, `rag_hybrid_reranker`, `cag_cache`, `sqlite`); `whisper` and `ollama_qwen35` are reported but never block it. `ollama_qwen35` is `disabled` unless `OLLAMA_ENABLED=true`, and `not_loaded` when Ollama is unreachable or has not pulled `OLLAMA_MODEL`.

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
    "pictograms": ["wallet", "id_card", "clock"],
    "alternatives": []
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
- `use_llm` (default `false`; the kiosk sends `true`): when the server runs the optional local LLM (`OLLAMA_ENABLED=true`, Step 4.5), the rule-based `description` is polished into a more natural sentence (one or two sentences), which becomes `question_tr` and the stored `turkish_summary`. The LLM never changes intent, slots, urgency, routing or pictograms, and an unclear (`other`) request never reaches it. The polished text is kept only if it still names every topic, place and urgency sign and the duration, adds no number, no capitalised name, no question and no unsigned state ("hasarlı", "arızalı", "kırık"…), and has at most 28 words. Otherwise, or if Ollama is down or slower than `OLLAMA_TIMEOUT_S` (12 s; CPU Qwen takes 4–8 s), the rule-based sentence stays and `degraded` contains `"llm"`. `latency_ms.llm_ms` is set whenever the LLM was asked.
- `citizen_confirmation.alternatives` (at most 2, each `{intent, sentence_tr}`): other readings of the same signs, offered when the vote was unclear: a runner-up intent with at least half the winner's votes, or a topic sign the winner does not explain (`KOPRU` + `PARA` → road problem, lost money or a payment). The rule-based sentence never asserts a state the citizen did not sign, and a sign the intent does not explain is still shown ("Ayrıca: para.").
- `intent` (optional): the reading the citizen picked. The kiosk first answers the old draft with `confirmed: false`, then drafts again with this `intent`, which skips the vote and offers no alternatives. An intent not in the catalog is refused with `422 UNKNOWN_INTENT`.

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

A staff reply belongs to **one request** (ROADMAP D21): staff answer the request they have open (or the one they just saved), and the kiosk that sent it polls for replies with its `request_id`. Only `CITIZEN_CONFIRMED` and `APPROVED` requests can be answered. Replies live **in memory only** (`SPEECH_REPLY_TTL_S`, default 15 min; at most `SPEECH_MAX_REPLIES` per request) and are never written to SQLite or disk.

### `POST /api/v1/speech/transcribe`

Multipart form: `request_id` plus `audio`, either `audio/wav` or what the browser's MediaRecorder produces (`audio/webm` or `audio/ogg`, Opus). Audio is decoded in memory, capped at `SPEECH_MAX_BYTES` (6 MB) and `SPEECH_MAX_SECONDS` (30 s), and transcribed offline by `faster-whisper` (`small`, `int8`, `language="tr"`, VAD filter). The transcript is then simplified:
- it is cut into sentences at sentence ends and clause commas, and a clause over 10 words is cut once more before a connector (`ama`, `çünkü`, …);
- keyword rules in `data/reply_pictograms.json` pick at most 4 pictograms, in order of first mention.

**Response `201 Created`:**

```json
{
  "reply": {
    "reply_id": "rep_5f0c…",
    "request_id": "req_8c1f…",
    "created_at": "2026-12-12T12:40:00+00:00",
    "source": "speech",
    "transcript": "Bölgenizde arıza var, akşam 6'ya kadar düzelecek.",
    "sentences": ["Bölgenizde arıza var.", "Akşam 6'ya kadar düzelecek."],
    "pictograms": ["fault", "clock"],
    "simplified_by": "rules"
  },
  "latency_ms": { "stt_ms": 950.0, "simplify_ms": 0.2, "llm_ms": null }
}
```

### `POST /api/v1/speech/replies`

A **typed** staff reply, `{"request_id": "req_…", "text": "…"}` (1–500 characters). It uses the same simplifier and the same store; it is the fallback when there is no microphone or STT (ROADMAP §6). `source` is `"text"` and `stt_ms` is `null`.

### `GET /api/v1/speech/replies?request_id=req_…`

`{"items": [StaffReply, …]}`, oldest first. The citizen kiosk polls this every 2 s (D11) and shows the newest reply in large text with its pictograms.

**Optional LLM (Step 4.5).** With `OLLAMA_ENABLED=true`, every reply (spoken or typed) is also offered to the local LLM for plainer wording. Its sentences are used only if each has at most 10 words, every number staff said is kept and none is added, every pictogram topic is still mentioned, and the whole is at most 1.5× (+2 words) as long as what staff said. Otherwise the rule-based split above is used. `reply.simplified_by` says which (`"rules"` or `"llm"`), `latency_ms.llm_ms` is the LLM's share, and pictograms always come from the staff's own words.

**Errors:** `REQUEST_NOT_FOUND` (404), `REQUEST_NOT_OPEN` (409; a draft or a rejected request), `UNSUPPORTED_AUDIO` (415), `AUDIO_TOO_LARGE` (413), `INVALID_AUDIO` / `AUDIO_TOO_LONG` / `NO_SPEECH` (422; nothing reaches the citizen), `STT_UNAVAILABLE` (503; the message asks staff to type instead).

## 6. Institutional Dashboard Metrics (P1)

### `GET /api/v1/metrics/dashboard`

Returns anonymized request aggregates, decision-tier breakdown, stage latency percentiles, and the latest signer-independent ML & RAG evaluation snapshots. Every field is a count, a rate or a timing: the queries never read a summary, a gloss, a location or any staff or citizen text. Shares are 0–1; each `Rate` carries a 95% Wilson interval (`ci`) and its `n`; macro-F1 is an `Estimate` with a percentile-bootstrap interval (1000 resamples). The dashboard polls it every 5 s.

**Response `200 OK` (shortened: one snapshot shown; `per_class`, `confusion` and `coverage` lists cut):**
```json
{
  "generated_at": "2026-12-12T13:30:00+00:00",
  "requests": {
    "by_status": { "DRAFT": 0, "CITIZEN_CONFIRMED": 0, "APPROVED": 1, "REJECTED": 1 },
    "approved_by_department": [ { "name": "Kayıp Eşya Bürosu", "count": 1 } ],
    "staff_edited": { "value": 0.0, "ci": [0.0, 0.793], "n": 1 }
  },
  "recognition": { "confident": 20, "ambiguous": 9, "rejected": 29 },
  "topics": [ { "name": "kayip_esya", "count": 1 } ],
  "latency": [
    { "stage": "mediapipe_ms", "summary": { "n": 60, "p50": 77.0, "p95": 77.0 } },
    { "stage": "slr_ms", "summary": { "n": 60, "p50": 3.0, "p95": 5.0 } },
    { "stage": "orchestrator_ms", "summary": null },
    { "stage": "rag_ms", "summary": null },
    { "stage": "llm_ms", "summary": null }
  ],
  "snapshots": [
    {
      "model_name": "slr_poet_autsl_vocab49",
      "created_at": "2026-12-12T13:28:34+00:00",
      "metrics": {
        "kind": "slr",
        "eval_set": "AUTSL official test split, 49-sign İBB vocabulary",
        "signers": ["signer14", "signer27", "signer30", "signer34", "signer39", "signer6"],
        "classes": 49,
        "top1": { "value": 0.959, "ci": [0.943, 0.971], "n": 807 },
        "top5": { "value": 0.998, "ci": [0.991, 0.999], "n": 807 },
        "macro_f1": { "value": 0.957, "ci": [0.941, 0.970] },
        "tiers": { "confident": 757, "ambiguous": 30, "rejected": 20 },
        "confident_precision": { "value": 0.985, "ci": [0.974, 0.992], "n": 757 },
        "oov": { "clips": 600, "tiers": { "confident": 23, "ambiguous": 8, "rejected": 569 },
                 "false_accept": { "value": 0.038, "ci": [0.026, 0.057], "n": 600 } },
        "per_class": [ { "label": "DAKIKA", "recall": 0.571, "n": 14 } ],
        "confusion": { "labels": ["ACELE", "AGAC"], "matrix": [[16, 0], [0, 17]] },
        "coverage": [ { "threshold": 0.5, "coverage": 0.986, "accuracy": 0.969 } ],
        "operating_point": { "threshold": 0.25, "coverage": 0.975, "accuracy": 0.966 },
        "slr_ms": { "n": 1407, "p50": 3.0, "p95": 3.0 }
      }
    }
  ]
}
```

- `recognition` counts telemetry decisions: `confident_auto` → `confident`, `ambiguous_top3` → `ambiguous`, `rejected` → `rejected`.
- `latency`: `mediapipe_ms` / `slr_ms` come from `telemetry_events` (one row per recognized sign), `orchestrator_ms` / `rag_ms` / `llm_ms` from `draft_events` (one row per drafted request). Each is over the latest 5000 rows; `summary` is `null` until a stage has a measurement (`llm_ms` stays `null` while the LLM is off).
- `snapshots`: the newest `eval_snapshots` row per `model_name`, written by `make eval`. `metrics.kind` is `slr`, `classifier` (category accuracy, routing accuracy, complaint vs praise on Dataset #6) or `rag` (Recall@3, MRR@3, `rag_ms` per retrieval setting). A row that no longer matches the schema is skipped and logged, not returned.

**Errors:** `503 METRICS_UNAVAILABLE` when the SQLite store cannot be read.

## 7. Error Handling

Standard JSON error envelope for all `4xx`/`5xx` responses:

```json
{
  "error_code": "CITIZEN_CONFIRMATION_REQUIRED",
  "message": "Staff cannot approve a request before citizen confirmation.",
  "details": {}
}
```

Codes used so far: `INVALID_REQUEST` (422; `details.errors` lists each failing field's `loc` and `msg`, never the submitted value), `SLR_NOT_READY` (503; model archive missing or failed to load), `NOT_FOUND` (404), `REQUEST_NOT_FOUND` (404), `UNKNOWN_CATEGORY` (422), `CITIZEN_CONFIRMATION_REQUIRED` / `REQUEST_REJECTED` / `ALREADY_APPROVED` / `INVALID_TRANSITION` (409), the speech codes in §5, `METRICS_UNAVAILABLE` (503, §6), `INTERNAL_ERROR` (500). Messages are Turkish, because the kiosk shows them.
