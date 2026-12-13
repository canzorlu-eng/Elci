# Execution Roadmap — Elçi (Solo + Claude Code)

This is the single, ordered path from an empty repo to a rehearsed, Airplane-Mode demo. It merges `PRD.md`, `ARCHITECTURE.md`, `DATA_MODEL.md`, `API_SPEC.md`, `TEST_PLAN.md`, `IMPLEMENTATION_PLAN.md` and ADR-0001..0004. It is built for **one developer working with Claude Code** and **preparation allowed before the 24-hour clock starts**.

## 0. How to Use This Roadmap

- **Sources of truth:** *what* to build → `PRD.md` · *how it fits together* → `ARCHITECTURE.md` · *shapes of data* → `DATA_MODEL.md` / `API_SPEC.md` · *how to prove it* → `TEST_PLAN.md` · *in what order* → **this file**. If a decision in §2 conflicts with another doc, §2 wins, and that doc gets updated in the same commit.
- **Work top to bottom.** Every step uses the same format:
  - **Files** — what to create or change (paths follow the ARCHITECTURE module map; modules marked *(new)* are added by this roadmap).
  - **Tests first** — write these before the implementation (RED → GREEN → refactor).
  - **Done when** — an observable exit condition.
  - **Traces** — the FR/AC IDs from `PRD.md` that the step satisfies.
  - **Commit** — a suggested message: short, English, **no `Co-Authored-By`**.
- **Checkpoints:** each phase ends with a demoable state, tagged `demo-hN`. If anything later breaks, you can always demo the last tag.
- **Behind schedule?** Use the cut ladder in §6. Don't skip tests on the "never cut" items.

## 1. Critical Path at a Glance

Phase 0 runs before the clock and isn't shown here. Background jobs use the same laptop: start them, keep coding, and check them at the times listed in §5.

```mermaid
gantt
    title Elçi 24h critical path (solo + Claude Code)
    dateFormat HH:mm
    axisFormat %H:%M
    section Foreground
    P1 Data audit, split lock, model gate   :p1, 00:00, 2h
    P2 SLR vertical slice                   :p2, after p1, 4h
    P3 Municipal integration + approval     :p3, after p2, 6h
    P4 Two-way communication                :p4, after p3, 5h
    P5 Eval, dashboard, airplane mode       :p5, after p4, 4h
    P6 Freeze, rehearsal, pitch             :p6, after p5, 3h
    section Background jobs
    Landmark extraction (finish)            :bg1, 00:00, 3h
    PoET fine-tune on augmented train       :bg2, 04:30, 5h
    DS6 training + KB index build           :bg3, 08:00, 2h
    Full eval suite                         :bg4, 17:00, 2h
    section Checkpoints
    demo-h2                                 :milestone, m1, 02:00, 0m
    demo-h6                                 :milestone, m2, 06:00, 0m
    demo-h12                                :milestone, m3, 12:00, 0m
    demo-h17                                :milestone, m4, 17:00, 0m
    demo-h21                                :milestone, m5, 21:00, 0m
```

## 2. Decisions to Lock Before Coding

These settle gaps and contradictions found when the docs were reviewed together.

| # | Decision | Amends |
| --- | --- | --- |
| D1 | **Drafts are stored in SQLite.** `service_requests.status` follows `DRAFT → CITIZEN_CONFIRMED → APPROVED \| REJECTED`. `GET /api/v1/requests?status=` filters by status (default `APPROVED`); the Staff Desk polls `status=CITIZEN_CONFIRMED`. | `DATA_MODEL.md`, `API_SPEC.md` §4 |
| D2 | **One Push-to-Sign capture = one sign.** The kiosk keeps a "gloss tray" of confirmed glosses (`CUZDAN`, `KIMLIK`, `YOK`, `DUN`) and sends the whole list to `POST /requests/draft`. | `PRD.md` Journey 1 |
| D3 | **Landmark + temporal augmentation is primary.** Frame-level spatial augmentation means re-running MediaPipe on videos, so it's optional and limited to the vocabulary subset. Horizontal flip stays **off**. | `ARCHITECTURE.md` §6.1 |
| D4 | **MediaPipe Tasks Vision WASM and `.task` models are served from `frontend/public/mediapipe/`**, never a CDN. Otherwise AC-001 fails. | `ARCHITECTURE.md` §2 |
| D5 | **Every model weight is pre-fetched** into `models/` (gitignored) by `make fetch-models`. At runtime, set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, so any accidental download fails loudly. | `README.md` Quickstart |
| D6 | **Keypoint layout gate:** browser MediaPipe Holistic landmarks (order, count, coordinate space) must match what PoET was trained on, or a tested adapter must map between them. If not resolved in 60 minutes → Signa (Plan B). | ADR-0004 |
| D7 | **Artifact registry** (below) defines every data file the docs reference but never specify. | `DATA_MODEL.md` |
| D8 | **Makefile targets:** `up`, `down`, `dev-backend`, `dev-frontend`, `test`, `lint`, `typecheck`, `eval`, plus `fetch-models`, `extract-landmarks`, `split`, `train-slr`, `train-ds6`, `build-index`, `offline-check`. | `CLAUDE.md` |
| D9 | **Confidence thresholds are config, not literals:** `SLR_CONFIDENT_MIN=0.75`, `SLR_MARGIN_MIN=0.20`, `SLR_REJECT_BELOW=0.25` in `pydantic-settings`, with defaults in `.env.example`. | `API_SPEC.md` §2 |
| D10 | **Vocabulary mask:** PoET outputs 226 AUTSL classes. At inference, logits are restricted to the 30–50 İBB vocabulary class IDs, then re-normalized with softmax. This works even before any fine-tune exists. | `ARCHITECTURE.md` §3 |
| D11 | **Kiosk ↔ Staff sync uses REST short polling (every 1.5–2s), no WebSockets.** Staff replies are kept **in memory** per `session_id` with a TTL and are never persisted. The citizen kiosk polls `GET /api/v1/speech/replies?session_id=`. | `API_SPEC.md` §5, ADR-0001 |
| D12 | **Dataset #6 confidence:** `LinearSVC` has no probabilities, so wrap it in `CalibratedClassifierCV` to get the `classification.confidence` the API returns. | `ARCHITECTURE.md` §2 |
| D13 | **Staff audio:** accept `audio/webm` (the browser `MediaRecorder` default) as well as `audio/wav`; faster-whisper decodes both through PyAV. Enforce a size cap and a duration cap (≤ 30s). | `API_SPEC.md` §5 |
| D14 | **Split source:** if Dataset #2 is AUTSL, reuse its official signer-independent split. `split_signers.py` still writes manifests and a test still asserts zero signer overlap. | `TEST_PLAN.md` §5 |
| D15 | **Demo phrase is `CÜZDAN KİMLİK YOK DÜN`** (lost wallet + ID → `lost_item` → `Kayıp Eşya Bürosu`, with a Nüfus Müdürlüğü referral note for the ID card). AUTSL's 226 signs include `EV`, `YOK`, `DÜN` but **no `SU`**, so the original water-outage phrase can't be recognized. | `PRD.md` AC-005, `API_SPEC.md`, `DATA_MODEL.md` |
| D16 | **Gloss IDs are ASCII, uppercased from AUTSL's own labels** (`CUZDAN`, `KIMLIK`, `DUN`). Turkish diacritics appear only in `label_tr` (`Cüzdan`, `Kimlik`, `Dün`). Identifiers are never case-folded, so the dotted/dotless-i problem can't touch them. Free text still goes through one Turkish-aware normalizer (İ→i, I→ı before lowercasing). | `API_SPEC.md` §2–3 |
| D17 | **Keypoint layout = PoET's feature recipe, replicated exactly.** PoET extracts with legacy MediaPipe Holistic (pose 33, face 468, hands 21 each) and keeps **x, y only → 188 features/frame** (PoET's docstring says 194, but its code and the AUTSL checkpoint's `keypoints: 188` / input layer agree on 188): 12 upper-body points (pose 11–22) centred on the shoulder midpoint and scaled by shoulder distance; 43 selected face points, 42 after the nose centre is dropped (all indices < 468, so the browser's 478-point Tasks Vision mesh needs no adapter), centred on the nose and scaled by face width; 20 points per hand centred on the wrist and scaled by the max mid-finger length. Scales are a **max over the whole clip** (fine for Push-to-Sign). Missing parts become zeros. `backend/services/preprocessing.py` reimplements this and is tested for numeric equivalence against PoET's own function. **Sequence length / padding come from the checkpoint's `data_preprocessing`**, which overrides the 48-frame default in FR-003: `max_seq_length 128`, `padding copy` (centre-out frame repeats), `troncate downsampling`, `cut 1` (trim leading/trailing frames with fewer than 10 non-zero hand values). mediapipe 1.x dropped the legacy `mp.solutions.holistic`, so extraction uses the Tasks `HolisticLandmarker` with the **same `.task` file as the browser**. The checkpoint loads with `weights_only=True` after allowlisting exactly two numpy globals (scalar, dtype). | `PRD.md` FR-003, ADR-0004 |
| D18 | **PoET licensing & safety:** the repo has no LICENSE, so its code (pinned commit `dca74c3`) and weights stay in gitignored `models/poet/` and are never committed. Cite the VISAPP'26 paper. Label pickles are checked with `pickletools` and converted to JSON once, so the app never unpickles. Checkpoints load with `torch.load(..., weights_only=True)`. | `README.md` license table |
| D19 | **Out-of-vocabulary floor:** reject when `vocab_mass` (the model's *unmasked* probability on the 49 vocabulary signs) is below `SLR_VOCAB_MASS_MIN` = 0.10, however confident the masked answer looks. Measured on held-out test clips (`ml/reports/oov_check.md`): without the floor, 33.8% of out-of-vocabulary signs are answered `confident`; at 0.10 the floor catches 88.7% of those (≈3.8% of OOV signs stay confident) and rejects 2.5% of in-vocabulary clips (0.9% of correct confident ones), which the citizen retries. Approved by the owner 2026-12-12. | `CLAUDE.md` rule 4, `API_SPEC.md` §2 |
| D20 | **Dataset #6 is used for what it is.** `nanelimon/complaint-classification-dataset` holds e-commerce reviews labelled complaint/praise only, with no municipal categories. The same TF-IDF + LinearSVC pipeline is therefore trained twice: on the real Dataset #6 as a complaint-vs-praise model (reported, not served), and on curated Claude-written texts as the municipal **category** classifier, which is only asked when no intent was found and only used at ≥ `DS6_MIN_CONFIDENCE` (0.5). Reports say which data each model learned from. | `PRD.md` FR-007, `ARCHITECTURE.md` §2 |
| D21 | **Staff replies are addressed to a request, not a session** (amends D11). The stored request carries no `session_id`, and the staff desk only knows requests, so `POST /speech/transcribe` and `POST /speech/replies` take a `request_id` (only `CITIZEN_CONFIRMED` or `APPROVED`), and the kiosk polls `GET /speech/replies?request_id=` for the request it just sent. The 128-bit id is unguessable, and the next citizen at the kiosk never sees an earlier citizen's replies. Replies stay in memory only (TTL `SPEECH_REPLY_TTL_S`). | `API_SPEC.md` §5 |
| D22 | **The local LLM only rewrites wording, and stays off for the demo** (Step 4.5). With `OLLAMA_ENABLED=true`, Qwen3.5-4B (Ollama, JSON-schema output, thinking off, temperature 0, 3 s timeout) may polish the draft sentence and rewrite staff replies. Intent, slots, urgency, routing, RAG and pictograms stay rule-based, and an unclear (`other`) request is never sent. Guardrails keep its text only if the facts survive (sign stems, numbers, no new names or questions, length caps); otherwise the rule-based text is shown and the draft reports `degraded: ["llm"]`. Measured on the demo laptop (i7-13620H, CPU only, about 14 tokens/s): 4.3–9.4 s per call, so at the 3 s timeout every call falls back. The 4-letter stem guardrail also let a meaning change through (`SAAT`, "for hours", became "saati", the watch). Enable it only on hardware where `ml/llm_check.py` shows p95 under the timeout, and after a person has read `ml/reports/llm_check.md`. **Revised 2026-12-13: the LLM is on for the demo**, with `OLLAMA_TIMEOUT_S=12` and `num_predict` 80, a deliberate trade against the PRD's < 4 s target; the kiosk says the sentence is being written on the device. The prompt now gives each sign by meaning (Konu / Yer / Süre / Durum), so `SAAT` reaches the model as "saatlerdir", and the guardrail requires every topic, place and urgency sign and rejects unsigned states. | ROADMAP §4 Step 4.5, API_SPEC §3, §5 |
| D23 | **Draft-stage timings get their own anonymous table, `draft_events`** (Step 5.2). A `telemetry_events` row is written per recognized sign, before any request exists, so its draft columns (`orchestrator_ms`, `rag_ms`, `llm_ms`) would stay empty. `POST /requests/draft` writes one `draft_events` row (timestamp and timings only, nothing to join back to a request). Dashboard topics come from `service_requests.category`. `user_selected_rank` stays unrecorded in the MVP. | DATA_MODEL §3, API_SPEC §6 |

### Artifact Registry

| Path | Contents | Created in |
| --- | --- | --- |
| `data/vocab_ibb.json` | gloss → `label_tr`, `icon`, `autsl_class_id`, `intent_hints[]` | Phase 0 |
| `data/intents.json` | intent key → `label_tr`, default category, required slots | Phase 0 |
| `data/department_routing.json` | category → İBB department, default urgency | Phase 0 |
| `data/ds6_label_map.json` | nanelimon labels → Elçi categories | Phase 1 |
| `data/cag_core_policies.json` | escalation thresholds, mandatory fields, interpreter hand-off rules | Phase 0 |
| `data/kb/sops.jsonl` | parent SOP docs + sentence-window children, with `source` tag | Phase 0/3 |
| `data/eval/rag_queries.jsonl` | 30 labelled queries → expected `parent_id` | Phase 3 |
| `ml/manifests/{train,val,test}.json` | signer-independent splits (committed, immutable) | Phase 1 |
| `frontend/src/features/pictograms/pictogramMap.ts` | One pictogram per `icon` key in `vocab_ibb.json` (`wallet`, `id_card`, `money`, `clock`, `danger`, `tap`, …), drawn from Lucide (ISC) and bundled at build time; unknown keys fall back to a generic symbol. A test fails if a vocabulary icon has no pictogram. | Phase 0 |
| `frontend/public/mediapipe/` | Tasks Vision WASM + holistic landmarker model | Phase 0 |
| `models/` *(gitignored)* | PoET, embeddings, cross-encoder, whisper, DS6 artifacts | Phase 0+ |

## 3. Phase 0 — Pre-Flight (Before the Clock)

> **First, read the hackathon rules on pre-written code.** If code written before the start isn't allowed, Phase 0 is limited to steps 0.1–0.3 and 0.5 (rules, toolchain, downloads, vocabulary research). Steps 0.4 and 0.6–0.8 then move to the start of Phase 1, and the cut ladder (§6) applies sooner.

### Step 0.1 — Rules & License Check
- Confirm Rule #31/#32 requirements. Confirm the PoET code/weights license and AUTSL terms (non-commercial).
- **Done when:** the license table in `docs/README.md` is verified, and any change is noted.

### Step 0.2 — Toolchain
- Install `uv`, Python 3.11+, Node 20+, Docker + Compose, Ollama. Record versions in `docs/README.md` if they differ.
- **Done when:** `uv --version`, `node -v`, `docker compose version`, `ollama --version` all succeed.

### Step 0.3 — Fetch Everything Offline (`make fetch-models`)
- **Files:** `scripts/fetch_assets.py` *(new)*, `Makefile`.
- Download to fixed paths (all gitignored):
  - PoET repo + AUTSL checkpoint → `models/poet/`; Signa (Plan B) → `models/signa/`
  - `paraphrase-multilingual-MiniLM-L12-v2` → `models/embeddings/`
  - Cross-encoder (`bge-reranker-v2-m3`, or a smaller MiniLM cross-encoder as CPU fallback) → `models/reranker/`
  - `faster-whisper` `small` (CTranslate2) → `models/whisper-small/`
  - `ollama pull` of the Qwen3.5-4B tag (P2 only)
  - MediaPipe Tasks Vision WASM + holistic model → `frontend/public/mediapipe/`
  - Datasets → `data/raw/` (AUTSL from the Hugging Face dataset `aipieces/AUTSL`: label CSVs, then test, val and train shards, about 25 GB, skipping the duplicate 13 GB `AUTSL.zip`; nanelimon complaints from Hugging Face; İBB Çözüm Merkezi stats). The road-issues image dataset isn't publicly reachable and is dropped.
  - Docker base images (`docker compose pull` / `build`)
- **Done when:** `make fetch-models` is idempotent (a second run downloads nothing), and every path above exists.
- **Status (2026-12-12):** `scripts/fetch_assets.py` is built and tested (idempotent; zip-path and pickle checks). Fetched: PoET source + weights, MediaPipe web assets, AUTSL labels/test/val (train still downloading). **Not yet fetched:** embeddings, reranker, faster-whisper, Dataset #6, Docker images. Signa isn't needed (Step 1.3 passed).

### Step 0.4 — PoET Smoke Test
- Run the PoET reference inference on 5 AUTSL clips and record Top-1 output. Inspect the expected input tensor: keypoint set, order, normalization (this is pre-work for D6).
- **Done when:** 5/5 clips produce predictions, and the keypoint layout is written down in `ml/reports/poet_gate.md`.
- **Done 2026-12-12** with `ml/poet_gate.py`, run on all 807 held-out test clips instead of 5. PoET's own `inference()` can't be used: it needs the legacy MediaPipe API (gone in 1.x) and loads the checkpoint with `weights_only=False`. Layout: D17.

### Step 0.5 — Select the İBB Vocabulary
- Pick 30–50 AUTSL classes useful for municipal requests (objects, problems, time words, yes/no). **Check that every demo-phrase sign actually exists in AUTSL.** (Done 2026-12-12: `SU` is missing, so the demo phrase changed to `CÜZDAN KİMLİK YOK DÜN`; see D15.)
- **Files:** `data/vocab_ibb.json`.
- **Done when:** each entry has an `autsl_class_id`, `label_tr`, `icon`, and `intent_hints`.

### Step 0.6 — Start Landmark Extraction (**Background**)
- **Files:** `ml/extract_landmarks.py` *(new)*. It uses MediaPipe Holistic in Python (same landmark layout as the JS client) and writes `data/landmarks/{video_id}.npy` plus `signer_id`, class and frame count.
- Run it on the vocabulary subset first, then the rest if time allows. It must be resumable (skip existing files).
- **Done when:** the job is running, and a partial output passes a shape check.
- **Running since 2026-12-12:** `make extract-landmarks` (vocabulary classes, test → val → train), about 1.2 clips/s on 12 workers, 0 failures so far. Each clip is `data/landmarks/{video_id}.npz` with raw x, y, z plus signer, class and frame count. Rerun after the train download finishes to pick up the remaining shards.

### Step 0.7 — Scaffold the Repo
- **Files:** `pyproject.toml` (fastapi, pydantic-settings, torch, scikit-learn, chromadb, rank-bm25, sentence-transformers, faster-whisper, aiosqlite, pytest, pytest-cov, ruff, mypy), `uv.lock`, `Makefile` (D8), `docker-compose.yml`, `.env.example` (D9 thresholds, paths, `OLLAMA_ENABLED=false`), `.gitignore` (`.env`, `models/`, `data/raw/`, `data/landmarks/`, `data/*.db`), `backend/main.py` + `backend/config.py` *(new)* + `backend/api/health.py` *(new)*, `frontend/` (Vite + React + TS + Tailwind + Vitest), `tests/{unit,integration,e2e}/`.
- **Tests first:** `tests/integration/test_health.py` checks that `/api/v1/health` returns `status: ok`.
- **Commit:** `chore: scaffold backend, frontend and tooling`

### Step 0.8 — Author Static Knowledge (Claude-Assisted)
- **Files:** `data/intents.json`, `data/department_routing.json`, `data/cag_core_policies.json`, first draft of `data/kb/sops.jsonl` (about 10–20 SOPs: İSKİ, İETT/İstanbulkart, Yol Bakım, Zabıta, Kayıp Eşya, …), pictogram SVGs.
- Tag every Claude-written record `source: "claude_synthetic_validated"` only after you've reviewed it yourself.
- **Commit:** `feat: add municipal intents, routing table and kb drafts`

### Phase 0 Exit Gate
- With Wi-Fi **off**: `make up` starts the stack, `GET /api/v1/health` responds, and the frontend loads MediaPipe from `/mediapipe/` (DevTools shows **zero** external requests).
- **Partial check 2026-12-12:** the backend image (`--no-default-groups`, 2.84 GB) starts with `data/` and `models/` mounted. `/health` reports `slr_model` and `sqlite` ready, and a replay clip is recognized (confident CUZDAN, `slr_ms` 186). Still to do: the full `make up` with Wi-Fi off, plus the frontend container.

## 4. Phases 1–6 — The 24-Hour Clock

### Phase 1 (Hours 0–2): Data Audit, Split Lock & Model Gate

**Step 1.1 — Dataset audit**
- **Files:** `ml/inspect_datasets.py` → `ml/reports/dataset_audit.md`.
- Reports class counts, signers per class, duration/FPS distribution, the vocabulary ∩ dataset overlap, and Dataset #6 label distribution.
- **Done when:** the report exists, and any class in the vocabulary with fewer than ~20 training samples is flagged.

**Step 1.2 — Signer-independent split (runs before any augmentation)**
- **Files:** `ml/split_signers.py`, `ml/manifests/*.json`.
- **Tests first:** `tests/unit/test_split_signers.py`: train/val/test signer sets are pairwise disjoint; manifests are deterministic (same seed → same bytes); no augmented IDs appear in any manifest.
- **Traces:** FR-005, AC-004 · **Commit:** `feat: add signer-independent split manifests`
- **Done 2026-12-12:** AUTSL's official split is kept and verified signer-disjoint (31 / 6 / 6 signers; 6,094 / 965 / 807 vocabulary clips). Re-splitting would leak PoET's pre-training signers into val/test.

**Step 1.3 — Keypoint layout gate (D6), time-boxed to 60 minutes**
- Feed browser-equivalent Holistic landmarks (from `data/landmarks/`) through PoET. If the layouts differ, write `backend/services/keypoint_adapter.py` *(new)* with a unit test that checks index mapping and shape.
- **Fail path:** switch to Signa (TCN+Transformer), record it in `docs/decisions/ADR-0005-*.md`, and continue. The rest of the roadmap doesn't change: only the inside of `slr_poet.py` differs.
- **Done when:** a real landmark file runs through the full SLR forward pass and gives a sensible Top-5.
- **Passed 2026-12-12** (`ml/reports/poet_gate.md`): on 807 held-out test clips, Top-1 91.3% over 226 classes (PoET reports 93.3%), vocabulary Top-1 95.9% / Top-3 99.4%; 765 answered `confident` with 98.4% precision, 42 `ambiguous`, 0 `rejected`. No keypoint adapter and no Signa. **Open:** measure out-of-vocabulary signs, because masking logits to the vocabulary before softmax (D10) can make an unknown sign look confident.
- **OOV measured 2026-12-12** (`ml/reports/oov_check.md`): under the current policy, **33.8%** of 600 out-of-vocabulary test clips are answered `confident` (a wrong sign goes straight to the tray), 62.8% `ambiguous`, 3.3% `rejected`. A floor on `vocab_mass` would catch most of them: at 0.10 it rejects 88.7% of the confident OOV answers and costs 2.5% of in-vocabulary clips (0.9% of correct confident ones). The floor was then **applied at 0.10 (D19)**. Caveat: the OOV clips come from only 2 of the 6 test signers.

**Step 1.4 — Dataset #6 mapping**
- **Files:** `data/ds6_label_map.json`. Map nanelimon labels and İBB categories into Elçi categories that match `department_routing.json`.

**✅ Checkpoint `demo-h2`:** health endpoint, locked manifests, SLR forward pass works on real landmarks.

### Phase 2 (Hours 2–6): SLR Vertical Slice (Kiosk → PoET → Decision)

**Step 2.1 — Schemas & validation**
- **Files:** `backend/schemas/sign.py` (`LandmarkFrame`, `RecognizeRequest`, `RecognizeResponse`, `Candidate`).
- **Tests first:** reject an empty `frames` list, more than 300 frames, NaN or out-of-range coordinates, and missing landmark groups. All errors use the standard envelope (`API_SPEC.md` §7).
- **Done 2026-12-12:** `extra="forbid"` also refuses any field besides landmarks (KVKK). Each group is empty or has the exact Holistic point count. Responses form a discriminated union that matches the kiosk's zod schema.

**Step 2.2 — Preprocessing**
- **Files:** `backend/services/preprocessing.py`.
- **Tests first:** `tests/unit/test_preprocessing.py`: shoulder-centred, scale-normalized output; any input length T → exactly 48 frames by linear interpolation (no zero padding); deterministic indices on repeated calls; missing-hand frames handled (interpolate, else zero plus mask).
- **Traces:** FR-003 · **Commit:** `feat: add landmark normalization and 48-frame resampling`
- **Superseded by D17 (2026-12-12):** PoET was trained on its own recipe, not the 48-frame linear resample. `poet_features` (Step 1.3) plus `backend/services/sequence.py` reproduce it: cut hand-less ends, copy-pad or downsample to 128 frames. `tests/unit/test_sequence.py` checks exact equality with PoET's `preprocess`. Commit: `feat: add poet-compatible sequence preparation`.

**Step 2.3 — Confidence policy**
- **Files:** `backend/services/confidence_policy.py` *(new, pure function; thresholds from D9)*.
- **Tests first:** `tests/unit/test_confidence_policy.py`: `0.88/0.05` → `confident` (1 item); `0.35/0.30/0.15` → `ambiguous` (exactly 3, ranked); `0.19` → `rejected` + fallback options; boundary cases `0.75/0.55` (margin exactly 0.20 → confident), `0.80/0.65` (margin < 0.20 → ambiguous), `0.25` (not rejected).
- **Traces:** FR-004, AC-002 · **Commit:** `feat: add three-tier confidence policy`

**Step 2.4 — SLR service**
- **Files:** `backend/services/slr_poet.py`. The model loads once at app startup (lifespan), applies the vocabulary mask (D10), returns top-k plus `slr_ms`, and `/health` reports `slr_model`.
- **Tests:** a unit test with a stub model checks that masking and re-normalization sum to 1 and that out-of-vocabulary classes are never returned.
- **Done 2026-12-12:** `ml/export_poet.py` writes a `torch.export` archive (`models/poet/poet_autsl.pt2`, gitignored; max difference from PoET 6e-6). The backend loads only that archive, with no PoET source and no unpickling. Backend path on the 807 test clips: vocabulary Top-1 95.9% (same as the gate); `slr_ms` p50 163 / p95 279 on CPU. `vocab_mass` (unmasked probability inside the vocabulary) is returned for the open OOV risk; its p5 on in-vocabulary clips is 0.32, so it isn't a reject signal yet.

**Step 2.5 — Recognize endpoint + DB bootstrap**
- **Files:** `backend/api/sign.py`, `backend/db/sqlite.py` (schema from `DATA_MODEL.md` §3, created at startup), `backend/db/repositories.py` (telemetry insert).
- **Tests first:** `tests/integration/test_sign_recognize.py`: a fixture landmark JSON returns a valid response, and one `telemetry_events` row is written with `decision_type`, `top1_confidence`, `margin` and `slr_ms`.
- **Traces:** FR-002, FR-004 · **Commit:** `feat: add sign recognition endpoint with telemetry`
- **Done 2026-12-12:** a clip with no hand in any frame is rejected without running the model. Body validation runs before the model-ready check (422 before 503). Validation errors list fields but never echo values. A failed telemetry insert is logged and doesn't fail the citizen's request.

**Step 2.6 — Citizen Kiosk: Push-to-Sign**
- **Files:** `frontend/src/features/kiosk/*` (MediaPipe loader from `/mediapipe/`, a capture hook with a Start/Stop button and Spacebar, the API client, decision views: confident, Top-3 cards, reject prompt with retry/text/interpreter, the gloss tray).
- Accessibility: body text ≥ 24px, AAA contrast, visible focus states, no audio-only cues.
- **Tests first:** Vitest + RTL. Ambiguous response → 3 selectable cards; selecting one adds its gloss to the tray; rejected → no gloss is added.
- **Done 2026-12-12:** `KioskScreen` gets its capture source as a prop: the camera (`cameraSource.ts`: Tasks Holistic from `/mediapipe/`, VIDEO mode, CPU, same as training) or `?replay=<name>`. Confident signs go straight to the tray (the citizen can remove one); Top-3 picks are added on choice; rejected adds nothing. Coordinates are clamped to the API bounds, so off-screen legs at a close camera can't fail a request. Replay fixtures (`make replay-fixtures`) come from held-out test signers and are scored through the real endpoint path: `cuzdan`, `kimlik`, `yok`, `dun` (confident), `ambiguous`, `no_hands` (rejected). They're gitignored because they hold real signers' face meshes. **Not yet verified:** the live camera path in a real browser (frame rate, CPU load, framing at the kiosk). Check it on the demo laptop before `demo-h6`.
- **Replay mode:** `?replay=<fixture>` sends recorded landmark JSON instead of the camera. It's used by E2E tests and is the backup if the camera or lighting fails during the demo.
- **Traces:** FR-001, FR-002, AC-003 · **Commit:** `feat: add citizen kiosk push-to-sign flow`

**Step 2.7 — Augmentation, samplers, fine-tune (start, then **background**)**
- **Files:** `ml/augment_tid.py` (landmark jitter/translate/rotate/scale/smooth + temporal speed 0.8–1.2×, drop, crop; `allow_horizontal_flip=False`), `ml/samplers.py` (class-balanced `WeightedRandomSampler` + signer weighting), `ml/train_poet.py` (head fine-tune, focal loss / class weights, early stopping on the val split).
- **Tests first:** `tests/unit/test_augment_tid.py` (x-coordinates are never mirrored; augmentation only reads from the train manifest; output shapes are preserved), `tests/unit/test_samplers.py` (1,000 vs 100 sample classes → roughly equal expected batch share).
- Launch with `make train-slr` and keep coding. The checkpoint goes to `models/poet/finetuned.pt`. Production loads it only if it beats the pretrained model on the val split.
- **Traces:** FR-005 · **Commit:** `feat: add train-only tid augmentation and balanced samplers`
- **Done 2026-12-12 (code):** augmentation runs on `PoetPoints`, the 94 raw points PoET reads (`poet_features` = `points_features(poet_points(clip))`, still exactly equal to PoET). PoET's per-part centring and clip-level scaling cancel translation and uniform scale, so only rotation (±10°), aspect (±10%), jitter, speed (0.8–1.2×), frame drop and crop are used. All of them keep undetected parts at zero. `ml/train_poet.py` trains the head on the vocabulary-masked loss with balanced, signer-weighted sampling and early stopping on val. It writes `models/poet/finetuned.pt` only if it beats the pretrained model on val; `make export-slr ARGS=--finetuned` then builds the archive. `ml/oov_check.py` measures how often out-of-vocabulary signs are answered confident (report: `ml/reports/oov_check.md`).
- **Fine-tune skipped 2026-12-12 (owner's decision):** the remaining train-landmark extraction (~45 min of CPU) was stopped, so production keeps the pretrained PoET with the vocabulary mask (cut ladder item 5). The code stays, tested, for later: finish with `make extract-landmarks ARGS="--split train"`, then `make train-slr`.

**✅ Checkpoint `demo-h6`:** live webcam (or replay) → prediction on screen, with all three decision states reachable.
- **Phase 2 done 2026-12-12** (tag `demo-h6`; the OOV floor D19 came right after). Replay fixtures reach all three decision states through the real app, and the backend image serves them. Skipped by decision: the PoET fine-tune (pretrained model + vocabulary mask in production). Carried over: test the live camera in a real browser on the demo laptop, and run the full `make up` with Wi-Fi off (Step 5.3).

### Phase 3 (Hours 6–12): Municipal Integration (Dataset #6 + Advanced RAG + Approval)

**Step 3.1 — Intent & slot extraction**
- **Files:** `backend/schemas/request.py` (Common Request Schema), `backend/services/intent_slot.py` (rules from `vocab_ibb.json` + `intents.json`; time glosses → `duration`).
- **Tests first:** `CUZDAN KIMLIK YOK DUN` → `lost_item`, `since_yesterday`, a Turkish description; unknown glosses → `intent: "other"` with no invented slots.
- **Traces:** FR-006
- **Done 2026-12-12:** voting over `intent_hints` (shared hints split the vote; ties go to the earliest sign's first hint); urgency is the route default raised to the escalation floors in `cag_core_policies.json` (TEHLİKE, KAZA → critical; ACELE, HASTA → high; the catalog validates that file at startup); place signs are described, never turned into an address; `missing_slots` lists required slots that are still empty. `backend/services/text_tr.py` is the shared Turkish-aware normalizer (İ→i, I→ı) for every later text step.

**Step 3.2 — Synthetic Dataset #6 expansion**
- **Files:** `ml/synth_municipal.py`. It validates, deduplicates and tags the JSONL that Claude Code writes during development (no runtime generation). Output: `data/ds6/synthetic.jsonl`.
- Rules: synthetic rows are used **only in the train fold**; spot-check about 10% by hand; drop anything that names a real person or address.
- **Tests:** schema validation, and synthetic IDs never appear in the test fold.
- **Done 2026-12-12:** Dataset #6 turned out to be e-commerce reviews labelled complaint/praise only (see Step 3.3), so these texts are the **only** training data for the municipal category classifier. 260 texts, 20 per routed category, written by Claude Code in `data/ds6/synthetic_raw.jsonl`; `make synth-ds6` keeps 259 in `data/ds6/synthetic.jsonl`. It dropped one that repeated a RAG eval query: the category **test set** is the 33 KB windows + 30 RAG queries, and any training text equal to a test text (after Turkish normalization) is removed. Rows with phone/ID numbers, emails or street addresses are refused. All rows stay `claude_synthetic_draft`; the review sheet is `ml/reports/synthetic_spotcheck.md` (26 rows).

**Step 3.3 — Dataset #6 classifier (**background** training)**
- **Files:** `ml/train_ds6.py` (stratified 80/20; word (1,2) + char n-gram union; `LinearSVC` inside `CalibratedClassifierCV` (D12); baseline vs union comparison), `backend/services/classifier_ds6.py` (joblib load, `predict → category, urgency, confidence`).
- **Tests:** a tiny fixture model gives a deterministic prediction, and confidence is in [0, 1].
- **Traces:** FR-007 · **Commit:** `feat: add dataset 6 tfidf linearsvc classifier`
- **Done 2026-12-12** (D20). `make train-ds6` (3 s) writes `ml/reports/ds6_classifier.md` and `ml/reports/ds6_metrics.json`:

  | Model | Trained on | Tested on | Macro-F1 (union) | word-only |
  |---|---|---|---|---|
  | complaint vs praise | 5,442 real Dataset #6 reviews | 1,361 held-out real reviews | 0.941 | 0.947 |
  | municipal category | 259 Claude-written texts | 63 unseen KB windows + RAG queries (also Claude-written) | 0.918 | 0.868 |

  The union ships for both, as decided before testing; on real reviews the word-only baseline is slightly better, and the report says so. 111 Dataset #6 rows were dropped first (96 duplicates, 15 with the same text under both labels). Only `models/ds6/category.joblib` is served; joblib is pickle, so only this locally built file is loaded. With today's vocabulary an `other` request carries no topic sign, so the classifier is rarely confident and those requests go to Beyaz Masa: the classifier matters once typed or spoken text reaches it.

**Step 3.4 — Department routing**
- **Files:** `backend/services/router_dept.py` (deterministic table first, classifier as fallback).
- **Tests:** every category in `department_routing.json` resolves; `kayip_esya` → `Kayıp Eşya Bürosu`; `su_kesintisi` → `İSKİ`.
- **Done 2026-12-12:** a known intent always routes through the table and the classifier cannot override it; only `other` asks the classifier, and only a confident (≥ 0.5) suggestion for a known category is used, else Beyaz Masa (`genel`). The water category is `su_tesisat`, not `su_kesintisi`.

**Step 3.5 — Knowledge base + index build**
- **Files:** finalize `data/kb/sops.jsonl`; `ml/build_index.py` *(new)*: contextual header `[Birim | Kategori | SLA]` on each child, ChromaDB persistent collection `ibb_municipal_kb`, BM25 corpus pickled to `data/bm25_index.pkl` (only ever loaded from this locally built file); `data/eval/rag_queries.jsonl`.
- Run `make build-index` in the background.
- **Done 2026-12-12:** 14 SOPs → 87 contextual chunks (`[Birim | Konu | SLA]` + title / each sentence / each example window), indexed in 1.8 s. **No pickle:** BM25 is rebuilt in memory from `sops.jsonl` at startup (milliseconds), so only the ChromaDB collection is a build artifact; a collection whose chunk ids no longer match the KB is refused as stale. Chroma telemetry is off and the collection has no embedding function, so Chroma never downloads a model. BM25 tokens are 5-letter prefixes of Turkish-lowercased words (cüzdanımı → cüzda). `data/eval/rag_queries.jsonl`: 30 queries (`claude_synthetic_draft`), 15 routed and 15 free-text.

**Step 3.6 — Advanced RAG, layer by layer (each layer with its own test)**
- **Files:** `backend/services/rag_advanced.py`.
  1. Dense + BM25 → RRF fusion. *Test:* an exact keyword (`İSKİ`, `İstanbulkart`) ranks its SOP in the top 3.
  2. Sentence-window → parent-doc expansion. *Test:* a child hit returns the full `parent_sop`.
  3. Cross-encoder rerank, top-10 → top-3. *Test:* the reranker is called once per query, output has length ≤ 3, and it can be disabled by config.
  4. CAG policies loaded once into memory. *Test:* notes for the routed department are returned with no index access.
  5. Query routing + gloss expansion. *Test:* the department filter is applied; `CUZDAN KIMLIK YOK DUN` expands to a clean Turkish query.
- **Done when:** `rag_ms` < 100ms (p95) on the 30-query set, measured.
- **Traces:** FR-007 · **Commit:** `feat: add hybrid reranked parent-doc rag with cag`
- **Done 2026-12-12**, measured on the 30-query set with the real models (CPU):

  | Setting | Recall@3 | MRR@3 | p50 / p95 `rag_ms` |
  |---|---|---|---|
  | hybrid + RRF, no rerank | 1.000 | 0.944 | 15 / 16 |
  | rerank 10 parents | 1.000 | 0.950 | 87 / 142 |
  | **rerank 3 parents (default)** | **1.000** | **0.967** | **66 / 83** |

  The cross-encoder dominates latency, so `RAG_RERANK_PARENTS=3` keeps p95 under 100 ms. With the reranker off (`RAG_RERANK_ENABLED=false`) it is 16 ms. The query set is small and Claude-written, so these numbers show the pipeline works, not real-world quality. Without the index or models the service answers from BM25 and `/health` reports `rag_hybrid_reranker` not loaded.

**Step 3.7 — Orchestrator**
- **Files:** `backend/services/orchestrator.py`: `asyncio.gather` over RAG, classifier and router (CPU-bound work through `asyncio.to_thread`); per-stage timings; if one branch fails, return a partial result flagged in the response instead of a 500.
- **Tests:** integration test shows all three branches run and timings are present; a failing RAG still yields a classification and routing.
- **Done 2026-12-12**, with one deliberate change: stages run **in order**, not through `asyncio.gather`. Routing takes microseconds and a TF-IDF classifier under 1 ms, so only the RAG (~30–70 ms) matters and concurrency would gain nothing. The endpoint is a plain `def` (FastAPI's thread pool). A failing RAG returns the routed draft with `degraded: ["rag"]`, never a 500. Measured with the real models: app startup 2.9 s, draft 29–72 ms end to end. The category classifier (Step 3.3) is asked only when no intent was found; the stages are bundled in a frozen `Orchestrator` built at startup.

**Step 3.8 — Request lifecycle API**
- **Files:** `backend/api/requests.py` (`draft`, `citizen-confirm`, `staff-approve`, `GET /requests?status=`), repositories for `service_requests`.
- **Tests first:** state machine. Approving before citizen confirmation → `409` with `CITIZEN_CONFIRMATION_REQUIRED`; a rejected draft can't be approved; a staff edit sets `staff_edited=1`; only `APPROVED` rows appear in the default list.
- **Traces:** FR-008 · **Commit:** `feat: add request draft, confirm and approve lifecycle`
- **Done 2026-12-12** (built before 3.2–3.7, while the models downloaded): pure state machine in `backend/services/request_lifecycle.py`; atomic transitions in `backend/db/request_repository.py`; Staff changing `category` moves `department` with it.

**Step 3.9 — Confirmation + Staff Desk UI**
- **Files:** `frontend/src/features/kiosk/Confirm*` (plain Turkish sentence, pictograms, **EVET, Doğru / HAYIR, Düzelt**), `frontend/src/features/staff/*` (polls `status=CITIZEN_CONFIRMED`; editable category/department/urgency/location; RAG context + CAG notes; **Talebi Kaydet**). Routes: `/kiosk`, `/staff`, `/dashboard`. For the demo, open two windows on one device.
- **Tests:** RTL. The Approve button is disabled until the draft is citizen-confirmed; edits are sent in the approve payload.
- **Done 2026-12-12.** Kiosk: **Talebi Gönder** drafts the tray's glosses; `ConfirmPanel` shows the plain Turkish question, pictograms and **EVET, Doğru / HAYIR, Düzelt**. EVET sends it to staff and clears the tray; HAYIR rejects that draft and keeps the signs to fix. Staff desk (`/staff`): polls `CITIZEN_CONFIRMED` every 3 s, opens the first request, edits category (the department follows), department, urgency and location, shows the stored SOPs and the category's core rules from the new `GET /catalog/categories`, and **Talebi Kaydet** sends only the fields that changed; recent saves are listed. Checked through the Vite proxy against the real backend and models: draft → confirm → queue (with SOP) → approve with an edit. **Not yet looked at in a browser.**

**✅ Checkpoint `demo-h12`:** AC-005 passes. `tests/integration/test_ac005_request_flow.py` runs `recognize → draft → citizen-confirm → staff-approve → GET /requests` and checks the routing to `Kayıp Eşya Bürosu`.
- **Phase 3 done 2026-12-12**, tagged `demo-h12`. `/health` reports `offline_ready: true` with all P0 components loaded (SLR, category classifier, hybrid RAG + reranker, CAG, SQLite).

### Phase 4 (Hours 12–17): Two-Way Communication (P1) & Optional LLM (P2)

**Step 4.1 — Offline STT**
- **Files:** `backend/services/stt_whisper.py` (load once; `language="tr"`, `compute_type="int8"`, VAD filter).
- **Tests:** a short Turkish `.wav` fixture gives a non-empty transcript (marked slow; skipped when the model is absent).

**Step 4.2 — Simplifier + pictogram mapper**
- **Files:** `backend/services/simplify.py` *(new)*: split into sentences of at most ~10 words, map keywords to icons (`arıza` → `wrench`, `saat`/`akşam` → `clock`, `otobüs` → `bus`, …).
- **Tests:** the reference sentence from PRD Journey 2 → short sentences plus `["fault", "clock"]` (`fault` is the existing wrench pictogram key).

**Step 4.3 — Speech endpoints**
- **Files:** `backend/api/speech.py`: `POST /speech/transcribe` (multipart, `audio/wav` or `audio/webm`, size and duration caps per D13; stores the reply in memory per D11), `GET /speech/replies?session_id=`.
- **Traces:** FR-009 · **Commit:** `feat: add offline staff speech transcription and simplification`
- **Done 2026-12-12 (4.1–4.3).** `faster-whisper` 1.2.1 (`uv add`) loads `models/whisper-small` once at startup with `local_files_only`; `/health` reports `whisper` (optional, never blocks `offline_ready`). Audio is decoded in memory through PyAV (wav, webm/opus, ogg/opus), capped at 6 MB / 30 s, and short silence captions Whisper is known to invent ("Altyazı M.K.") are dropped. `backend/services/simplify.py` + `data/reply_pictograms.json` (26 keyword rules; short stems such as `su` and `ev` match whole words only, so `evet` is never a house). Replies are addressed to a request (D21) and kept in memory. A typed reply (`POST /speech/replies`) takes the same path, as the mic fallback from §6. Checked on the real stack: a webm/opus clip decodes and silence is refused as `NO_SPEECH`. **Not yet checked: real Turkish speech**, because there is no Turkish recording or synthesizer on this machine; record one into the gitignored `tests/fixtures/audio/staff_reply_tr.wav` and the slow test runs it.

**Step 4.4 — Staff mic + citizen reply panel**
- **Files:** `frontend/src/features/staff/MicButton*`, `frontend/src/features/kiosk/ReplyPanel*` (polling, large text + pictograms).
- **Done 2026-12-12.** Staff: `ReplyComposer` (in `staff/`, replacing the planned `MicButton`) under the review panel. **Konuş** starts the MediaRecorder, **Bitir ve gönder** (or the 30 s limit) uploads the clip, a typed reply goes through **Gönder**, and staff see exactly what the citizen's screen shows. After **Talebi Kaydet** the composer stays on the saved request; any saved request can be picked to answer again. Kiosk: after **EVET, Doğru**, `ReplyPanel` polls every 2 s and shows the newest reply in large text with pictograms, until the citizen presses **Kapat**. Checked in Chrome on 2026-12-12: replay fixture → **EVET, Doğru** → **Talebi Kaydet** → typed reply, which reached the kiosk with its pictograms. That check found the review panel duplicated on every poll (the review and reply panels are siblings keyed by the same request id); fixed, and the vitest setup now fails any test that logs a React `console.error`. **The microphone is still untested.**

**Step 4.5 — (P2, only if everything above is green) Ollama Qwen3.5-4B**
- **Files:** `backend/services/llm_ollama.py`: JSON Schema structured output (Pydantic model), 3s timeout, `OLLAMA_ENABLED` flag; used by `intent_slot` (polishing) and `simplify` (reply rewrite).
- **Tests first:** with Ollama down or timing out → the deterministic output is returned unchanged; invalid JSON → fallback; `llm_ms` is recorded.
- **Traces:** FR-006, FR-009 (optional wording only) · **Commit:** `feat: add optional local llm polishing with guardrails`
- **Done 2026-12-12.** `backend/services/llm_ollama.py` (`httpx` to `/api/chat`; every failure becomes an error kind, and only that kind is logged, never citizen or staff text), `intent_slot.polish`, `simplify.rewrite_reply`, wired into the orchestrator and both reply endpoints. The kiosk sends `use_llm: true`; the server decides. Drafts report `latency_ms.llm_ms` and `degraded: ["llm"]` on a fallback; replies report `simplified_by` and `llm_ms`, and the staff preview says when the model wrote the wording. `/health` reports `ollama_qwen35`, which never blocks `offline_ready`. Tests: fake-model unit and API tests for every fallback, plus a slow test on the real model (`tests/integration/test_llm_live.py`). Measured with `uv run python -m ml.llm_check` → `ml/reports/llm_check.md`: guardrails kept 10/10 polished drafts and 2/6 rewritten replies, but every call took 4.3–9.4 s on this CPU, so it stays off (D22).

**✅ Checkpoint `demo-h17`:** full two-way flow on one device, with the LLM toggled off.
- **Phase 4 done 2026-12-12**, tagged `demo-h17`. Checked end to end in Chrome on one machine: replay fixture → confirm → approve → typed staff reply shown on the kiosk; the LLM is off (D22). Carried over: a spoken reply with real Turkish speech (record the gitignored `tests/fixtures/audio/staff_reply_tr.wav`) and the staff microphone in the browser.

### Phase 5 (Hours 17–21): Evaluation, Dashboard & Airplane Mode

**Step 5.1 — Evaluation suite (**background** run)**
- **Files:** `ml/eval_suite.py`: SLR Top-1/Top-5, Macro-F1, per-class recall, confusion matrix, 95% Wilson + bootstrap CIs, reject-coverage curve; DS6 Macro-F1 / accuracy / confusion / routing accuracy; RAG dense-only vs full pipeline on Recall@3, MRR@3 and `rag_ms`. Writes to `eval_snapshots`.
- **Tests:** unit tests for the metric helpers (Wilson CI against known values; MRR on a hand-computed case).
- **Traces:** FR-010
- **Done 2026-12-12.** `make eval` (`ml/eval_suite.py`, `--only slr|ds6|rag`) runs `ml/eval_slr.py`, `ml/eval_ds6.py` and `ml/eval_rag.py` and writes one snapshot each, typed by `backend/schemas/metrics.py`, then renders `ml/reports/eval_suite.md`. Wilson intervals come from SciPy, bootstrap intervals from `scipy.stats.bootstrap` (1000 resamples, fixed seed). The SLR eval uses the production policy object (`RecognitionPolicy.decide`, OOV floor included) on 807 test-signer clips and 600 out-of-vocabulary clips. Results: Top-1 95.9% (94.3–97.1), Macro-F1 95.7%, OOV “confident” answers 3.8% (2.6–5.7); category accuracy 92.1% on 63 held-out texts (Claude-written, so read as a sanity check), routing 87.3%, complaint vs praise 94.4% on 1361 real reviews; RAG Recall@3 96.7% dense only → 100% hybrid and full pipeline, MRR@3 0.917 → 0.967, full pipeline p95 96 ms. The reject-coverage curve showed that every policy rejection on in-vocabulary clips comes from the OOV floor (no clip has top-1 below 0.35), which costs about 0.6 points of accuracy at equal coverage.

**Step 5.2 — Metrics API + dashboard**
- **Files:** `backend/api/metrics.py` (aggregates, decision-tier breakdown, p50/p95 stage latency, latest snapshots), `frontend/src/features/dashboard/*` (charts bundled locally, no CDN).
- **Tests:** an integration test seeds telemetry and checks the aggregates; there are no identity or address fields in the response.
- **Done 2026-12-12.** `GET /metrics/dashboard` (`backend/services/dashboard.py`, `backend/db/metrics_repository.py`; `503 METRICS_UNAVAILABLE` if SQLite fails) and the dashboard page: live counts, a segmented bar for sign decisions (status colours with icons and a legend), ranked bars for request status and topics, a stage-latency table, and the latest evaluations with their intervals, a reject-coverage line chart and the 49×49 confusion heatmap. Every chart has hover tooltips and a table view; charts are hand-written SVG and HTML, so nothing loads from a CDN. It polls every 5 s and keeps the last numbers on screen if a refresh fails. Draft timings are stored per D23. Tests: `tests/integration/test_metrics.py`, `tests/unit/test_metrics_repository.py`, `frontend/src/features/dashboard/*.test.ts(x)`. Checked in Chrome against the real snapshots.

**Step 5.3 — E2E + Airplane Mode**
- **Files:** `frontend/e2e/` (Playwright, using kiosk replay mode): confident, ambiguous → pick #2, and reject flows; full approve lifecycle.
- Run `make offline-check` (health `offline_ready: true`, no outbound DNS) and the manual checklist in `TEST_PLAN.md` §6, with Wi-Fi off.
- **Traces:** AC-001, AC-003
- **Status 2026-12-12: written, not yet run green.** `make e2e` (`frontend/playwright.config.ts`, `frontend/e2e/`): five specs (confident, ambiguous → second of three, reject, live camera loads MediaPipe from `/mediapipe/`, full approve-and-reply lifecycle through the dashboard), each behind a guard that aborts and fails any request leaving the machine and checks every `/sign/recognize` body (AC-003). The specs typecheck and every selector matches the UI; they skip without the gitignored PoET export and replay fixtures. Left: a green `make e2e` run, `make offline-check` and the signed-off `TEST_PLAN.md` §6 checklist on the demo machine.

**Step 5.4 — Latency check**
- Measure end to end against the NFR (< 1.5s without the LLM). If over: smaller cross-encoder → reranker top-k 10 → 5 → ONNX export for PoET (cut ladder §6).
- **Status 2026-12-12: written, not yet run.** `make latency-check` (`ml/latency_check.py`, tested in `tests/unit/test_latency_check.py`) posts one replay sign plus a four-sign draft (`use_llm: false`) over HTTP, 2 warm-up + 40 timed runs, and writes p50/p95/max per stage and the verdict to `ml/reports/latency_check.md`. Run it against an API started with `DATABASE_PATH=data/latency.db OLLAMA_ENABLED=false`; left: the report from the demo machine and any cut it calls for.

**✅ Checkpoint `demo-h21` (release candidate):** all tests green, dashboard shows real snapshots, the airplane-mode checklist is signed off.

### Phase 6 (Hours 21–24): Freeze, Rehearse, Pitch
1. **Code freeze:** bug fixes only, each with a regression test.
2. **Backup video:** record the full demo in Airplane Mode (replay mode is fine as a fallback).
3. **Rehearsal script:** confident sign → ambiguous sign (Top-3 pick) → reject safety net → citizen confirm → staff approve → staff voice reply → dashboard.
4. **Pitch materials:** problem stats (PRD §1), architecture diagram, signer-independent metrics with CIs, the license/non-commercial slide (README table).
5. Tag `v1.0-demo`.

## 5. Background Job Schedule

| Job | Start | Command | Check at | Fallback if it fails |
| --- | --- | --- | --- | --- |
| Landmark extraction (vocabulary subset) | Phase 0 | `make extract-landmarks` | Phase 0 exit, H1 | Fewer samples per class; drop classes with too few samples from the vocabulary |
| PoET head fine-tune | ~H4.5 (Step 2.7) | `make train-slr` | H7, H9.5 | Keep the pretrained model + vocabulary mask (D10) |
| DS6 classifier training | ~H8 (Step 3.3) | `make train-ds6` | H9 | Word-only TF-IDF baseline |
| KB index build | ~H9 (Step 3.5) | `make build-index` | H10 | Dense-only index; BM25 rebuilt at startup |
| Full eval suite | H17 (Step 5.1) | `make eval` | H19 | Fall back to the last snapshot in `eval_snapshots` |

Training competes with dev servers for CPU/GPU. Run it at lower priority (`nice`), and don't run two background jobs at once.

## 6. Cut Ladder (If Behind Schedule)

Cut from the top, one rung at a time, and re-check the schedule after each cut:

1. Ollama / Qwen3.5-4B (P2)
2. Automatic sign segmentation and ONNX export (P2)
3. Frame-level spatial augmentation (keep landmark + temporal)
4. Cross-encoder reranker (keep hybrid + RRF + parent-doc + CAG)
5. PoET fine-tune (ship pretrained + vocabulary mask)
6. Staff STT (replace with a typed staff reply going through the same simplifier + pictograms)

**Never cut:** Airplane-Mode operation · no raw video leaving the browser · citizen + staff approval gate · the 3-tier confidence policy · the leakage-free signer split.

## 7. Traceability Matrix

| Requirement | Step(s) | Verifying test |
| --- | --- | --- |
| FR-001 Landmarks in browser, no video | 0.3 (D4), 2.6 | `frontend/e2e/` network assertion + manual DevTools check |
| FR-002 Push-to-Sign over REST | 2.5, 2.6 | `tests/integration/test_sign_recognize.py` |
| FR-003 Normalize + resample (PoET recipe, D17) | 1.3, 2.2 | `tests/unit/test_preprocessing.py`, `tests/unit/test_sequence.py` |
| FR-004 3-tier confidence policy | 2.3, 2.4 | `tests/unit/test_confidence_policy.py` |
| FR-005 Split before augmentation, no flip | 1.2, 2.7 | `tests/unit/test_split_signers.py`, `tests/unit/test_augment_tid.py` |
| FR-006 Glosses → Common Request Schema | 3.1, 4.5 | `tests/unit/test_intent_slot.py`, `tests/unit/test_intent_polish.py` |
| FR-007 Classifier + routing + RAG | 3.3–3.7 | `tests/unit/test_rag_advanced.py`, `tests/integration/test_orchestrator.py` |
| FR-008 No save without both approvals | 3.8 | `tests/unit/test_request_lifecycle.py`, `tests/integration/test_requests_api.py` (409 cases), `tests/integration/test_ac005_request_flow.py` |
| FR-009 Offline STT + simplification | 4.1–4.5 | `tests/unit/test_simplify.py`, `tests/unit/test_reply_rewrite.py`, `tests/integration/test_llm_fallback.py`, `tests/unit/test_stt_whisper.py`, `tests/unit/test_reply_store.py`, `tests/integration/test_speech_api.py`, `frontend/src/features/{kiosk/ReplyPanel,staff/ReplyComposer}.test.tsx` |
| FR-010 Dashboard metrics | 5.1, 5.2 | `tests/unit/test_eval_metrics.py`, `tests/unit/test_eval_suite.py`, `tests/integration/test_metrics.py`, `frontend/src/features/dashboard/Dashboard.test.tsx` |
| AC-001 Works in Airplane Mode | 0 exit gate, 5.3 | `make offline-check` + `TEST_PLAN.md` §6 checklist |
| AC-002 Confident / ambiguous / rejected | 2.3 | `tests/unit/test_confidence_policy.py` |
| AC-003 Zero video/image uploads | 2.6, 5.3 | `frontend/e2e/` request-payload assertion (`make e2e`) |
| AC-004 Zero signer overlap, no augmented val/test | 1.2, 2.7 | `tests/unit/test_split_signers.py` |
| AC-005 `CÜZDAN KİMLİK YOK DÜN` → Kayıp Eşya Bürosu, saved only after both approvals | 3.1–3.9 | `tests/integration/test_ac005_request_flow.py` |

## 8. Risk Register

| Risk | Trigger | Response |
| --- | --- | --- |
| Keypoint layout mismatch (D6) | Gate 1.3 not passed after 60 min | Switch to Signa (Plan B), ADR-0005 |
| PoET won't load or run | Smoke test 0.4 fails | Signa; or a small GRU/Transformer trained on extracted landmarks as a last resort |
| Demo-phrase sign missing from AUTSL | Step 0.5 | Change the demo phrase to signs that exist; keep the intent |
| Extraction too slow | Under 50% of the vocabulary subset done by H1 | Shrink the vocabulary to the 20–30 best-covered classes |
| CPU latency over 1.5s | Step 5.4 measurement | Smaller reranker → lower top-k → ONNX PoET → disable reranker |
| Fine-tune worse than pretrained | Val Top-1 drops | Ship pretrained + vocabulary mask; report both in the eval |
| Camera / lighting at the venue | Rehearsal | Replay mode + backup video; bring a ring light |
| License questions from the jury | Pitch | Non-commercial disclosure slide; re-training path on İBB-collected data |
| Hidden network calls | `make offline-check` / DevTools | D4/D5 offline env flags; local fonts and icons; no analytics |

## 9. Definition of Done

A step is done when it meets the Definition of Done in `TEST_PLAN.md` §7 **and**:
- the step's "Done when" condition has been observed (not assumed);
- coverage on `backend/services/` and `ml/` stays at **≥ 80%** (`uv run pytest --cov`);
- new config values are in `.env.example`, not hardcoded;
- any decision that changes the architecture is reflected in §2 or a new ADR in the same commit.
