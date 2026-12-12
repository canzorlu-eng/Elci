# Product Requirements Document (PRD) — Elçi

## 1. Product Vision

- **Problem:** Municipal service channels in Istanbul increasingly rely on voice (e.g., ALO 153 supports Turkish, English, Arabic, and Kurdish, with no public TİD channel). For many congenitally deaf citizens, written Turkish is a second language, and certified TİD interpreters are scarce nationwide (77 interpreters across 52 provinces per Ministry of Family and Social Services, June 2024). Everyday requests (water outage, transit card, lost item, road damage) force dependence on others or go unreported.
- **Why It Matters:** An estimated 366,000–549,000 Istanbul residents experience hearing loss (~42,000 registered in the National Disability Data System), representing 100,000–1,000,000 affected individuals. Solving this restores independent, dignified, equal access to municipal services.
- **Proposed Solution:** **Elçi** — a local, offline, two-way AI desk running on a single tablet/laptop at İBB service points. It translates TİD gestures into structured Beyaz Masa service requests (integrating Hackathon Datasets #2 and #6) and translates staff speech back into plain Turkish and pictograms, with strict human-in-the-loop approval and zero video storage.

## 2. Target Users

- **Primary User A — Deaf / Hard-of-Hearing Citizens:** Istanbul residents whose primary language is TİD and who visit Beyaz Masa, metro booths, or municipal desks. Need fast, private, visually clear, low-friction interaction without relying on written essays or third parties.
- **Primary User B — İBB Service Desk Staff:** Beyaz Masa and municipal operators who do not know TİD. Need an accurate, pre-filled, categorized, prioritized request form with department routing recommendations and a simple way to reply verbally.
- **Secondary User — İBB Operations & Quality Teams:** Managers monitoring service demand, recognition accuracy, latency, and pilot performance via an anonymized institutional dashboard.

## 3. Feature Priorities (P0–P3)

| Feature | Priority | Description |
| --- | --- | --- |
| **PoET Pretrained Model** | **P0 — Must** | Pose-based TİD sign classifier initialized with AUTSL pretrained checkpoint |
| **MediaPipe Landmark Extraction** | **P0 — Must** | Client-side browser extraction of hand/pose/face keypoints (zero video upload) |
| **Push-to-Sign Capture** | **P0 — Must** | Explicit Start/Stop (or Spacebar) gesture recording over REST HTTP (no WebSockets) |
| **Top-3 Disambiguation + Reject Option** | **P0 — Must** | Auto-select when confident; present Top-3 when ambiguous; reject & fallback when low confidence |
| **Dataset #2 Augmentation & Balanced Sampling** | **P0 — Must** | Signer-independent split first, followed by Spatial + Temporal + Landmark augmentation (no blind horizontal flip) & Class/Signer balanced sampling on train set only |
| **Dataset #6 Integration + Advanced RAG** | **P0 — Must** | Common request schema -> TF-IDF+LinearSVC classifier, department routing, and Hybrid + Contextual + Reranked + CAG municipal RAG + Claude-augmented synthetic training examples |
| **Human-Approved Request Creation** | **P0 — Must** | Citizen confirmation + staff review before saving to SQLite |
| **Modern Accessible Kiosk UI** | **P0 — Must** | High-contrast, large-typography, pictogram-rich React PWA (Citizen, Staff, Dashboard views) |
| **Institutional Dashboard & Metrics** | **P1 — High** | Signer-independent metrics, confusion matrix, Top-1/Top-5, 95% CI, latency breakdown, anonymous stats |
| **`faster-whisper` Staff STT** | **P1 — High** | Offline speech-to-text (`small`, `int8`) for Staff → Citizen communication |
| **Offline Airplane-Mode Demo** | **P1 — High** | Verified 100% end-to-end operation with Wi-Fi disabled |
| **Ollama / `Qwen3.5-4B`** | **P2 — Medium** | Structured JSON sentence polishing, slot refinement, and staff-response simplification |
| **Automatic Sign Segmentation** | **P2 — Medium** | Motion-threshold segmentation as an optional mode alongside Push-to-Sign |
| **ONNX Optimization** | **P2 — Medium** | Export PoET to ONNX Runtime for lower CPU/GPU latency |
| **3D Avatar / TİD Generation** | **P3 — Out of Scope** | Excluded from hackathon MVP |

## 4. User Journeys

### Journey 1: Citizen Submits a TİD Request (Flow 1)

1. Citizen stands in front of the kiosk tablet and taps **"İşarete Başla"** (Push-to-Sign) or holds Spacebar.
2. Citizen performs TİD signs (e.g., `CÜZDAN`, `KİMLİK`, `YOK`, `DÜN` — "I lost my wallet and ID yesterday"), tapping **"Bitir"** after each sign.
3. Browser extracts MediaPipe Holistic landmarks locally, resamples to 48 frames per sign (deterministic uniform sampling at inference), and sends only coordinates to FastAPI via REST POST.
4. Backend runs PoET recognition and evaluates confidence:
   - **Clear Winner:** Proceeds directly without asking.
   - **Ambiguous (e.g., 35% vs 30%):** UI displays **Top-3** candidate meanings with icons; citizen taps the intended one.
   - **Below Reject Threshold:** UI displays a calm safety-net prompt to retry, switch to text, or request a remote interpreter.
5. Confirmed glosses are parsed into the **Common Request Schema** (`intent`, `location`, `duration`, `description`, `urgency`).
6. Orchestrator fans out to **Advanced Municipal RAG** (CAG core policies + Query-Routed Hybrid ChromaDB/BM25 + Sentence-Window/Parent-Doc + Cross-Encoder Reranker), **Request Classification** (Dataset #6), and **Department Routing** (e.g., İSKİ, İETT, Yol Bakım).
7. Citizen sees the plain Turkish summary + pictograms and taps **"EVET, Doğru"** (or **"HAYIR, Düzelt"**).
8. Staff screen receives the pre-filled Beyaz Masa form with suggested category, department, priority, and grounded RAG procedure notes.
9. Staff reviews/adjusts if needed and clicks **"Talebi Kaydet"**, persisting the record to SQLite and logging anonymous metrics.

### Journey 2: Staff Responds to Citizen (Flow 2 — P1/P2)

1. Staff presses the microphone button and speaks: *"Bölgenizde arıza var, akşam 6'ya kadar düzelecek."*
2. Audio buffer is sent via REST POST to `faster-whisper` (`small`, `int8`).
3. Transcript is simplified (rule-based or `Qwen3.5-4B` JSON schema) into short plain Turkish + icon keys (`["wrench", "clock"]`).
4. Citizen screen displays large, high-contrast text and pictograms.

### Journey 3: Error & Safety-Net Scenarios

- Camera occluded or low confidence → Reject state triggered; never fabricates a request.
- Citizen taps **"Yanlış Anlaşıldım"** → Resets current turn cleanly; optional anonymized coordinate + corrected label logged with consent.
- Ollama (`Qwen3.5-4B`) unavailable → System transparently falls back to deterministic gloss-to-template + TF-IDF/rule routing without breaking P0.

## 5. Functional Requirements

- **FR-001:** The client MUST extract MediaPipe Holistic landmarks locally in the browser and NEVER transmit or store raw video frames.
- **FR-002:** The client MUST support Push-to-Sign recording and submit sequences via REST HTTP endpoints (no WebSockets).
- **FR-003:** The SLR service MUST normalize landmarks relative to shoulder center and resample sequences to fixed frame counts (16/32/48 frames) via linear interpolation (no zero-padding).
- **FR-004:** The SLR service MUST implement a 3-tier confidence policy: auto-select high-confidence predictions, return Top-3 candidates for ambiguous predictions, and reject predictions below the minimum threshold.
- **FR-005:** The training pipeline MUST split Dataset #2 by signer ID BEFORE applying Spatial, Temporal, and Landmark augmentations or Class/Signer-balanced sampling, and MUST prohibit blind horizontal flipping.
- **FR-006:** The backend MUST map recognized TİD glosses into a Common Request Schema (`intent`, `location`, `duration`, `description`, `urgency`).
- **FR-007:** The Orchestrator MUST combine Dataset #6 classification (`TfidfVectorizer` word+char + `LinearSVC`), deterministic department routing, and the multi-stage local RAG pipeline (CAG + Query-Routed Hybrid Search + Parent-Doc + Reranking).
- **FR-008:** No municipal request MAY be persisted without explicit citizen confirmation AND staff approval.
- **FR-009 (P1):** The backend MUST transcribe staff Turkish speech offline via `faster-whisper` and return simplified text + pictogram keys.
- **FR-010 (P1):** The institutional dashboard MUST display anonymized request counts, signer-independent accuracy, confusion matrix, Top-1/Top-5 accuracy, 95% confidence intervals, and stage-wise latency metrics.

## 6. Non-Functional Requirements

- **Offline Operation:** 100% functional in Airplane Mode (all models, ChromaDB, BM25 index, SQLite, static assets hosted locally).
- **Privacy (KVKK):** Zero video storage, zero cloud API calls, anonymized dashboard telemetry.
- **Latency:** Target end-to-end P0 inference (landmarks → PoET → Orchestrator + Hybrid Reranked RAG → response) `< 1.5s` on local laptop/tablet hardware without LLM; `< 4.0s` when P2 `Qwen3.5-4B` is enabled.
- **Accessibility:** WCAG AAA-aligned contrast, minimum 24px body font on Citizen Kiosk, clear iconography, zero reliance on audio cues for citizens.
- **Reproducibility:** Single-command setup via `uv sync` and `make up` (Docker).

## 7. MVP Scope

### In Scope

- Targeted İBB service vocabulary (30–50 high-frequency municipal signs mapped from AUTSL / Dataset #2).
- Anti-leakage data augmentation & balanced sampling pipeline + Claude-augmented Turkish municipal complaint/gloss training data.
- Push-to-Sign isolated sign & short gloss-sequence recognition with Top-3 disambiguation and reject safety net.
- Dataset #6 integration (category, urgency, department routing) + Advanced local municipal RAG.
- Citizen confirmation + Staff review & SQLite persistence.
- Staff-to-citizen offline `faster-whisper` + simplified text/pictograms (P1).
- Institutional evaluation & telemetry dashboard (P1).
- Optional Ollama `Qwen3.5-4B` structured JSON polishing (P2).

### Out of Scope

- General-purpose continuous free-form TİD translation.
- Real-time WebSocket streaming.
- 3D signing avatar or synthetic TİD video generation (P3).
- Live production integration with real İBB Beyaz Masa external APIs.
- Unverified external datasets (VDYM / 153 district disability maps excluded unless officially provided).

## 8. Acceptance Criteria

- **AC-001:** Disconnecting Wi-Fi (Airplane Mode) does not break Citizen Push-to-Sign, Top-3 selection, Orchestrator routing, Staff approval, or Dashboard viewing.
- **AC-002:** Submitting an ambiguous sign sequence (e.g., top-1 = 0.35, top-2 = 0.30) returns `decision: "ambiguous"` with exactly 3 ranked candidates; submitting a clear sign (top-1 >= 0.75, margin >= 0.20) returns `decision: "confident"` with 1 auto-selected result; submitting noise (top-1 < 0.25) returns `decision: "rejected"`.
- **AC-003:** Network inspection proves zero video frames or images are sent to the backend during TİD capture.
- **AC-004:** Dataset #2 split audit proves zero signer overlap and zero augmented samples in `val`/`test` sets.
- **AC-005:** A confirmed TİD request (`CÜZDAN KİMLİK YOK DÜN`, gloss IDs `CUZDAN KIMLIK YOK DUN`) produces a structured Beyaz Masa `lost_item` draft routed to the correct unit (`Kayıp Eşya Bürosu`, with the ID-card Nüfus Müdürlüğü referral note) with reranked Parent-Doc RAG procedure context and is only saved to SQLite after both citizen and staff approval. (AUTSL has no `SU` sign, so the original water-outage phrase is not recognizable — see `docs/ROADMAP.md` D15.)

## 9. Risks & Assumptions

- **Risk — Dataset #2 Format / Vocabulary Mismatch:** Mitigated in Hours 0–2 by inspecting AUTSL/Dataset #2 class overlap and landmark compatibility; Signa (TCN+Transformer) serves as immediate Plan B if PoET fails to load.
- **Risk — Signer Overfitting & Data Leakage:** Mitigated by enforcing signer-independent train/val/test splits prior to any spatial/temporal/landmark augmentation or balanced sampling.
- **Risk — Semantic Corruption from Horizontal Flip:** Mitigated by explicitly disabling horizontal flip in spatial and landmark augmentation configs unless a sign class is verified symmetric.
- **Risk — Non-Commercial Dataset Licenses (AUTSL / PoET):** Explicitly disclosed in README, Architecture, and Jury presentation as hackathon-only prototype weights.

## 10. Success Metrics

- Signer-independent Top-1 and Top-5 sign accuracy (with 95% Wilson/bootstrap confidence intervals).
- Ambiguity / Reject calibration rate (% of low-confidence inputs safely caught instead of misrouted).
- Dataset #6 category & department routing Macro-F1 and confusion matrix + RAG Recall@3 / MRR@3.
- End-to-end request creation latency broken down by stage (`mediapipe_ms`, `slr_ms`, `orchestrator_ms`, `rag_ms`, `llm_ms`).
