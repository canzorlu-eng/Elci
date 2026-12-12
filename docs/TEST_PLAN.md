# Test & Evaluation Plan — Elçi

## 1. Testing Strategy

Verification is split into four layers:

1. **Unit Tests:** Pure Python logic (48-frame uniform vs random temporal resampling, spatial/landmark augmentations, horizontal-flip prohibition check, Top-3 / Reject thresholds, Hybrid RRF + Reranker logic).
2. **Integration Tests:** FastAPI endpoints with SQLite test DB and ephemeral ChromaDB/BM25 index, verifying human-approval gates and graceful LLM fallback.
3. **ML & RAG Evaluation (Offline Statistical Rigor):** Signer-independent evaluation for Dataset #2 (PoET), stratified train/test evaluation for Dataset #6 (`TfidfVectorizer` + `LinearSVC`), and Recall@3 / MRR@3 for the Advanced RAG pipeline.
4. **Offline Airplane-Mode E2E Test:** Full citizen → staff → dashboard walkthrough with Wi-Fi disabled.

## 2. Test Environment

- Managed via `uv run pytest`.
- Uses temporary SQLite (`TEST_DATABASE_URL`) and temporary ChromaDB directory.

## 3. Unit Tests (`tests/unit/`)

- **Anti-Leakage & Augmentation (`test_augment_tid.py`):**
  - Assert `set(train_signers).isdisjoint(val_signers)` and `set(train_signers).isdisjoint(test_signers)`.
  - Assert augmented sample IDs appear **only** in `train` manifest.
  - Assert horizontal flip is disabled (`allow_horizontal_flip=False` by default) and landmark x-coordinates are never mirrored.
  - Verify deterministic uniform sampling returns identical frame indices across repeated calls on `val`/`test`.
- **Balanced Sampling (`test_samplers.py`):**
  - Verify `WeightedRandomSampler` equalizes expected batch representation between a 1,000-sample majority class and a 100-sample minority class.
- **Confidence Policy (`test_confidence_policy.py`):**
  - `top1=0.88, top2=0.05` → `decision == "confident"`, returns single item.
  - `top1=0.35, top2=0.30, top3=0.15` → `decision == "ambiguous"`, returns exactly 3 ranked items.
  - `top1=0.19` → `decision == "rejected"`, returns fallback options.
- **Advanced RAG (`test_rag_advanced.py`):**
  - Verify Hybrid (ChromaDB + BM25) RRF fusion boosts exact Turkish municipal keywords (`İSKİ`, `İstanbulkart`) and expands matched sentence windows to full `parent_sop`.
- **Approval State Machine:** Verify `staff-approve` raises `409 Conflict` if `citizen_confirmed` is `False`.

## 4. Integration Tests (`tests/integration/`)

- `POST /api/v1/sign/recognize` with fixture landmark JSON → validates schema and telemetry logging.
- `POST /api/v1/requests/draft` → verifies parallel execution of Advanced RAG, Dataset #6 classifier, and department router, plus deterministic fallback when Ollama is disabled.
- Full lifecycle: `recognize` → `draft` → `citizen-confirm` → `staff-approve` → `GET /api/v1/requests` + `GET /api/v1/metrics/dashboard`.
- `POST /api/v1/speech/transcribe` with sample Turkish `.wav` fixture → validates `faster-whisper` output and pictogram keys.

## 5. ML & RAG Evaluation Protocol (`ml/eval_suite.py`)

- **Dataset #2 (TİD / PoET):**
  - **Strict Signer-Independent Split:** Zero signer overlap between train, validation, and test sets; deterministic uniform sampling on validation/test.
  - **Metrics:** Top-1 Accuracy, Top-5 Accuracy, Macro-F1, Per-Class Recall, Confusion Matrix, 95% Confidence Intervals (Wilson / bootstrap), and Calibration / Reject Coverage curve.
- **Dataset #6 (Municipal Classification & Routing):**
  - Stratified 80/20 split on real complaint/category data (synthetic Claude-generated samples used only in train fold, never in test fold).
  - Baseline: `TfidfVectorizer(analyzer="word", ngram_range=(1, 2)) + LinearSVC()` vs. word+char n-gram union.
  - **Metrics:** Macro-F1, Accuracy, Confusion Matrix, Department Routing Accuracy.
- **Advanced RAG Benchmark:**
  - Curated 30-query municipal evaluation set comparing Dense-only vs. Hybrid (Dense+BM25) + Query-Routing + Cross-Encoder Reranking on `Recall@3`, `MRR@3`, and latency (`rag_ms`).

## 6. Offline Airplane-Mode E2E Checklist (Hours 17–21)

**Automated part (`make e2e`, `frontend/e2e/`):** Playwright drives the installed Chrome (`channel: 'chrome'`, no browser download) against the real backend on a throwaway database (`data/e2e.db`, Whisper and the LLM off) and the real Vite app, using kiosk replay fixtures. It covers the confident, ambiguous (pick the second of three) and reject flows; the full lifecycle (sign → citizen confirms → staff approves → typed staff reply shown on the kiosk → dashboard counts it); and the live-camera path with Chrome's fake webcam, which must load MediaPipe from `/mediapipe/`. Every test fails if any request leaves the machine (the guard aborts it, records it and fails), and every `/sign/recognize` body must hold exactly `session_id`, `kiosk_point`, `mediapipe_ms` and landmark `frames` (pose, face, hands), with no image or video data (AC-003). The PoET export and replay fixtures are gitignored, so the specs skip on a machine without them.

**Manual part (a person signs it off):** the automated run proves the app asks for nothing outside the machine; only the steps below prove the machine needs nothing outside itself.

1. Turn off Wi-Fi / enable Airplane Mode.
2. Run `make up` and verify `GET /api/v1/health` reports `offline_ready: true`.
3. Open browser DevTools Network tab: confirm zero external requests and zero video/image uploads during Push-to-Sign.
4. Complete a clear-confidence request, an ambiguous Top-3 selection request, and a low-confidence reject flow.
5. Record a staff voice response and confirm simplified Turkish + pictograms appear on the Citizen Kiosk.
6. Confirm Institutional Dashboard updates live from SQLite telemetry.

## 7. Definition of Done (DoD)

A task or PR is only complete when:

- [ ] `make test` passes with zero failures.
- [ ] `make lint` and `make typecheck` pass cleanly.
- [ ] Acceptance criteria in `docs/PRD.md` are verified.
- [ ] No secrets or `.env` files are staged; commit message is short, English, and has **no `Co-Authored-By`**.
