# 24-Hour Phased Implementation Plan — Elçi

Coordinated by **working vertical product milestones** rather than isolated silos.

## Phase 1 (Hours 0–2): Data Audit, Split Lock & Model Verification (Critical Gate)

- **Objective:** Validate Datasets #2 and #6, lock signer-independent splits before augmentation, confirm PoET pretrained weights run locally, and initialize repo scaffolding.
- **Tasks:**
  1. Initialize repo with `uv`, `Makefile`, `docker-compose.yml`, `.env.example`, and `docs/`.
  2. Run `ml/inspect_datasets.py` on Dataset #2 (AUTSL / hackathon set): verify format (video vs keypoints), class count, AUTSL overlap, signer count, duration distribution, FPS/resolution.
  3. Run `ml/split_signers.py` to create immutable signer-independent `train / val / test` manifests **before** any augmentation.
  4. Load PoET pretrained checkpoint and run inference on 5 sample clips. **Gate:** If PoET fails within 60 minutes, immediately switch to Signa (TCN+Transformer) Plan B.
  5. Inspect Dataset #6 (`nanelimon/complaint-classification-dataset` on Hugging Face, `İBB Çözüm Merkezi İstatistikleri`). The road-issues image dataset is not publicly reachable and is dropped (Elçi does no image classification).
- **Deliverables:** Running PoET smoke test; immutable signer split manifests; working `make up` skeleton.

## Phase 2 (Hours 2–6): Vertical Slice 1 + Augmentation & Balanced Sampling Pipeline

- **Objective:** Complete Citizen Kiosk Push-to-Sign capture to FastAPI PoET inference (Top-3 / Reject UI) while running 3-level augmentation + balanced sampling on `train`.
- **Tasks:**
  1. Build React PWA Citizen Kiosk with MediaPipe Holistic JS and Push-to-Sign (Start/Stop + Spacebar).
  2. Implement `backend/services/preprocessing.py` (shoulder normalization + deterministic uniform 48-frame linear interpolation) and `POST /api/v1/sign/recognize` with 3-tier confidence policy.
  3. Render Top-3 selection cards and Reject safety-net prompt on Citizen Kiosk.
  4. Implement `ml/augment_tid.py` (Spatial + Temporal + Landmark augmentation on `train` only, horizontal flip disabled) and `ml/samplers.py` (Class-balanced `WeightedRandomSampler` + Signer-balanced sampling) and fine-tune PoET head on target İBB classes.
- **Deliverables:** End-to-end live webcam landmark capture → REST POST → PoET prediction on screen + fine-tuned checkpoint.

## Phase 3 (Hours 6–12): Municipal Integration (Dataset #6 + Advanced RAG + Approval)

- **Objective:** Connect Dataset #2 outputs to Dataset #6 classification, Advanced RAG, and human-approved SQLite persistence.
- **Tasks:**
  1. Implement Intent & Slot parser (Common Request Schema: `intent`, `location`, `duration`, `description`, `urgency`).
  2. Use Claude Code (`ml/synth_municipal.py`) to generate validated synthetic Turkish municipal complaint variations and gloss-to-schema pairs to augment Dataset #6 training data.
  3. Train & serialize Dataset #6 `TfidfVectorizer` (word+char n-grams) + `LinearSVC` classifier; add deterministic İBB department routing table.
  4. Build `backend/services/rag_advanced.py`: CAG core policies + Query-Routing + Contextual Chunking + Hybrid Search (ChromaDB dense + `rank_bm25` sparse) + Sentence-Window → Parent-Doc expansion + local Cross-Encoder Reranker.
  5. Build `Orchestrator` fan-out, Citizen Confirmation (`EVET / HAYIR`), and Staff Approval + SQLite persistence.
- **Deliverables:** Complete Flow 1 from TİD sign to saved Beyaz Masa request in SQLite.

## Phase 4 (Hours 12–17): Two-Way Communication (P1) & Optional Local LLM (P2)

- **Objective:** Add Staff → Citizen offline speech translation and optionally enable `Qwen3.5-4B` polishing.
- **Tasks:**
  1. Integrate `faster-whisper` (`small`, `int8`) behind `POST /api/v1/speech/transcribe`.
  2. Build rule-based Turkish simplifier + pictogram mapper (`clock`, `wrench`, `bus`, `wallet`, `id_card`, `home`).
  3. Add Staff microphone button and Citizen large-text/pictogram response panel.
  4. *(P2 — only if P0 & P1 are green)* Enable Ollama `Qwen3.5-4B` Structured Outputs for gloss-to-Turkish polishing and staff-reply simplification, keeping deterministic fallback intact.
- **Deliverables:** Full two-way offline communication working on one device.

## Phase 5 (Hours 17–21): Evaluation, Dashboard & Airplane-Mode Verification

- **Objective:** Produce rigorous statistical evidence and verify 100% offline reliability.
- **Tasks:**
  1. Run `ml/eval_suite.py`: signer-independent PoET eval (Top-1, Top-5, Macro-F1, 95% CI, confusion matrix), Dataset #6 classifier eval, and Hybrid+Reranked RAG Recall@3 / MRR@3; export snapshots to SQLite.
  2. Complete Institutional Dashboard charts (anonymous volume, decision-tier breakdown, confusion matrix, latency breakdown).
  3. Execute full Airplane-Mode E2E test checklist (`docs/TEST_PLAN.md`).
- **Deliverables:** Verified offline demo stack + live Institutional Dashboard with real benchmark metrics.

## Phase 6 (Hours 21–24): Code Freeze, Demo Rehearsal & Pitch

- **Objective:** Freeze codebase and eliminate demo risk.
- **Tasks:**
  1. Code freeze (bugfixes only; no new features).
  2. Record a backup end-to-end demo video in Airplane Mode.
  3. Rehearse live demo (clear sign, ambiguous Top-3 sign, reject safety net, staff voice reply, dashboard) and verify dataset/model license citations.
