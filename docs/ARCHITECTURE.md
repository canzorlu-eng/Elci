# System Architecture — Elçi

## 1. Architecture Overview

- **Pattern:** Local Edge Modular Monolith (Single-device offline architecture). Frontend React PWA communicates exclusively over localhost REST HTTP with a FastAPI backend, SQLite, local Hybrid RAG (ChromaDB + BM25 + Cross-Encoder), and optional local Ollama (`Qwen3.5-4B`).
- **No WebSockets:** All TİD interactions use **Push-to-Sign** batch capture over stateless REST HTTP endpoints, eliminating framing jitter, reconnection bugs, and continuous-segmentation false triggers during live demos.
- **System Boundaries:** Everything executes inside a single laptop/tablet (orchestrated via Docker Compose or local `uv` + Vite). Zero outbound internet traffic is required at runtime.

## 2. Technology Stack

| Layer | Technology | Rationale |
| --- | --- | --- |
| **Frontend (PWA)** | React + TypeScript + Vite + Tailwind CSS | Fast iteration; single codebase for Citizen Kiosk, Staff Desk, and Institutional Dashboard |
| **Landmark Extraction** | MediaPipe Holistic (Tasks Vision JS) | Runs in-browser; only float32 coordinates leave the browser (KVKK compliance) |
| **Backend API** | FastAPI (Python 3.11+, managed by `uv`) | Async REST endpoints, Pydantic v2 validation, OpenAPI auto-docs |
| **SLR Engine (P0)** | PyTorch PoET (AUTSL pretrained) / Signa fallback | High Top-1/Top-5 accuracy on TİD; optional ONNX Runtime export (P2) |
| **Request Classifier (P0)** | scikit-learn (`TfidfVectorizer` word+char + `LinearSVC`) | Fast, explainable, deterministic baseline for Dataset #6 Turkish text classification |
| **Advanced RAG (P0)** | ChromaDB + `rank_bm25` + Cross-Encoder + CAG | Sub-100ms offline municipal SOP retrieval tailored to telegraphic Turkish queries |
| **Database (P0)** | SQLite (`aiosqlite` / SQLAlchemy) | Zero-ops local persistence for approved requests and anonymous quality metrics |
| **Staff STT (P1)** | `faster-whisper` (`small`, `int8`) | Offline Turkish speech recognition with 4x speedup and low RAM |
| **Local LLM (P2)** | Ollama (`Qwen3.5-4B`) with JSON Schema Structured Outputs | Polishes TİD glosses into natural Turkish and simplifies staff replies; optional with fallback |
| **Containerization** | Docker + Docker Compose + `Makefile` | Eliminates environment drift across team laptops; single-command `make up` / `make down` |

## 3. System Components & Module Boundaries

```text
backend/
├── api/
│   ├── sign.py            # POST /api/v1/sign/recognize (Push-to-Sign landmark batch)
│   ├── requests.py        # Orchestrator draft, citizen confirm, staff approve/save
│   ├── speech.py          # POST /api/v1/speech/transcribe (faster-whisper + simplify)
│   └── metrics.py         # GET /api/v1/metrics/dashboard (anonymous telemetry & evals)
├── services/
│   ├── preprocessing.py   # Shoulder-center normalization & deterministic uniform resampling
│   ├── slr_poet.py        # PoET inference + Top-3 / Reject confidence policy
│   ├── intent_slot.py     # Gloss sequence -> Common Request Schema (rule + optional Qwen3.5-4B)
│   ├── orchestrator.py    # Parallel fan-out: Advanced RAG + Classifier + Department Routing
│   ├── rag_advanced.py    # CAG + Query-Routing + Hybrid (ChromaDB+BM25) + Parent-Doc + Reranker
│   ├── classifier_ds6.py  # Dataset #6 TF-IDF + LinearSVC category & urgency predictor
│   ├── router_dept.py     # Deterministic + ML İBB department routing
│   ├── stt_whisper.py     # faster-whisper offline transcription
│   └── llm_ollama.py      # Optional Qwen3.5-4B Structured Outputs client with fallback
├── db/
│   ├── sqlite.py          # Connection & schema initialization
│   └── repositories.py    # CRUD for requests and telemetry
└── schemas/               # Pydantic v2 request/response & Common Request Schema models

ml/
├── inspect_datasets.py    # Class, signer, duration & overlap audit for Dataset #2 & #6
├── split_signers.py       # Strict signer-independent train/val/test splitter (runs FIRST)
├── augment_tid.py         # Spatial + Temporal + Landmark augmentation (train-only, no H-flip)
├── samplers.py            # Class-balanced (WeightedRandomSampler) + Signer-balanced samplers
├── synth_municipal.py     # Claude-assisted synthetic Turkish complaint & gloss-pair generator
├── train_poet.py          # Fine-tuning script with Focal Loss / class weights
├── train_ds6.py           # Dataset #6 TF-IDF (word+char) + LinearSVC training
└── eval_suite.py          # Top-1/Top-5, Macro-F1, 95% CI, Confusion Matrix snapshot exporter
```

## 4. System Diagrams

### 4.1 High-Level Orchestrated Request Pipeline (Flow 1)

```mermaid
flowchart TB
    TID["TİD Input<br/>(Push-to-Sign: MediaPipe Holistic JS -> 48-Frame Uniform Resampled Landmarks)"]
    POET["PoET Recognition<br/>(SLR + Confidence Policy: Auto Top-1 / Top-3 / Reject)"]
    INTENT["Intent & Slot Extraction<br/>(Common Schema: intent, location, duration, description, urgency)"]
    ORCH["Orchestrator"]

    RAG["Advanced Municipal RAG<br/>(CAG + Query-Routing + Hybrid ChromaDB/BM25 + Parent-Doc + Reranker)"]
    CLS["Request Classification<br/>(Dataset #6: TF-IDF + LinearSVC)"]
    ROUTE["Department Routing<br/>(İBB Units: İSKİ, İETT, Yol Bakım, etc.)"]

    APPROVAL["Human Approval<br/>(1. Citizen Confirm -> 2. Staff Review)"]
    TOOL["Create Request Tool"]
    DB[("SQLite / Municipal API")]
    RESP["Citizen Response<br/>(Confirmation + Staff Reply via faster-whisper & Pictograms)"]

    TID --> POET --> INTENT --> ORCH
    ORCH --> RAG
    ORCH --> CLS
    ORCH --> ROUTE
    RAG --> APPROVAL
    CLS --> APPROVAL
    ROUTE --> APPROVAL
    APPROVAL --> TOOL --> DB --> RESP
```

### 4.2 Confidence & Disambiguation Decision Flow

```mermaid
flowchart LR
    LOGITS["PoET Softmax Probabilities"] --> CHECK1{"top1 < 0.25?"}
    CHECK1 -- "Yes" --> REJ["REJECT<br/>Prompt Retry / Text / Interpreter"]
    CHECK1 -- "No" --> CHECK2{"top1 >= 0.75 AND<br/>(top1 - top2) >= 0.20?"}
    CHECK2 -- "Yes" --> AUTO["AUTO-SELECT Top-1<br/>Proceed without asking"]
    CHECK2 -- "No (e.g. 35% vs 30%)" --> TOP3["AMBIGUOUS<br/>Return Top-3 for Citizen Selection"]
```

### 4.3 Advanced RAG Pipeline Architecture (Dataset #6 & İBB Knowledge Base)

```mermaid
flowchart LR
    SCHEMA["Common Request Schema<br/>(intent, glosses, description)"] --> QR["1. Query-Routing &<br/>Gloss Expansion"]
    QR --> CAG["2a. CAG Cache<br/>(Static Core İBB Escalation Rules)"]
    QR --> HYB["2b. Hybrid Search<br/>(ChromaDB Dense + BM25 Sparse<br/>on Contextual Chunks)"]
    HYB --> WIN["3. Sentence-Window -><br/>Parent-Doc Expansion"]
    WIN --> RERANK["4. Local Cross-Encoder<br/>Reranker (Top-3)"]
    CAG --> MERGE["Grounded Staff &<br/>Routing Context"]
    RERANK --> MERGE
```

### 4.4 Data Augmentation & Anti-Leakage Training Pipeline (Dataset #2 & #6)

```mermaid
flowchart TB
    RAW["Original AUTSL / Dataset #2 Videos"] --> AUDIT["Dataset Analysis<br/>(Class, Signer & Duration Audit)"]
    AUDIT --> SPLIT["Signer-Independent Split (FIRST)<br/>Zero Signer Overlap"]
    SPLIT --> TRAIN["Train Split ONLY"]
    SPLIT --> VALTEST["Val & Test Splits<br/>(Untouched: Deterministic Uniform Sampling)"]
    TRAIN --> AUG["3-Level Augmentation (No Blind H-Flip)<br/>1. Spatial (Rot ±5-10°, Crop, Brightness, Noise)<br/>2. Temporal (0.8x-1.2x Speed, Random Drop, Crop)<br/>3. Landmark (Jitter, Scale, Rot, Temporal Smooth)"]
    AUG --> SAMP["Balanced Sampling<br/>(Class-Balanced WeightedRandomSampler +<br/>Signer-Balanced + Focal Loss)"]
    SAMP --> FIT["PoET Fine-Tuning"]
    VALTEST --> EVAL["Signer-Independent Eval<br/>(Top-1/Top-5, Macro-F1, 95% CI, Confusion Matrix)"]
    FIT --> EVAL
```

## 5. Advanced RAG Architecture Rationale

We evaluated 17 RAG patterns (`Hybrid`, `HyDE`, `Multi-Query`, `RAG-Fusion`, `Contextual Retrieval`, `Reranking`, `Graph-RAG`, `RAPTOR`, `Multimodal RAG`, `Microsoft DRIFT`, `CAG`, `Parent-Doc RAG`, `IRCoT`, `Speculative RAG`, `Sentence-Window RAG`, `Step-Back RAG`, `Query-Routing RAG`) against Elçi's operational profile: **100% offline execution, <100ms retrieval budget, telegraphic Turkish TİD-derived queries, and semi-structured municipal SOPs/Dataset #6 categories**.

### Selected 5-Layer Pipeline

1. **Query-Routing RAG + Step-Back / Gloss Expansion:** Uses the predicted `intent` and candidate `department` to filter metadata (`İSKİ`, `İETT`, `Yol Bakım`, `Zabıta`) before searching, while expanding telegraphic glosses (`CUZDAN KIMLIK YOK DUN`) into clean Turkish symptom queries.
2. **Contextual Retrieval + Hybrid Search (ChromaDB Dense + BM25 Sparse):**
   - *Index time (Contextual Retrieval):* Prepends each chunk with its department, category, and SLA header (e.g., `[Birim: İSKİ | Kategori: Su Kesintisi | SLA: 24 Saat]`) so embeddings retain administrative context.
   - *Query time (Hybrid Search):* Fuses dense multilingual embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) with sparse lexical `rank_bm25` via Reciprocal Rank Fusion (RRF), preserving exact Turkish morphological roots and İBB terms (`İstanbulkart`, `153`, `İSKİ`).
3. **Sentence-Window Search → Parent-Doc Retrieval:** Indexes granular symptom/trigger sentences for high-precision matching, then expands the matched window to return the full parent municipal SOP checklist to the staff member.
4. **Local Cross-Encoder Reranking:** Re-scores top-10 hybrid candidates down to top-3 using a lightweight local cross-encoder (`bge-reranker-v2-m3` or quantized MiniLM cross-encoder) to eliminate false-positive unit routing.
5. **CAG (Cache-Augmented Generation) for Static Core Policies:** High-frequency, invariant Beyaz Masa rules (emergency escalation thresholds, mandatory address/contact fields, remote interpreter handoff criteria) are pre-loaded directly in memory/system prompt for zero-latency deterministic access.

### Explicitly Rejected Patterns (And Why)

- **Graph-RAG / Microsoft DRIFT / RAPTOR:** Designed for multi-hop synthesis across massive, evolving corpora; adds heavy indexing/LLM overhead unnecessary for structured municipal SOPs.
- **IRCoT / Speculative RAG / Multi-Query LLM Fan-Out:** Require multiple sequential LLM calls per query, violating our `<1.5s` offline P0 latency target and P2-optional LLM constraint.
- **HyDE:** Generating hypothetical Turkish bureaucratic documents from short sign glosses risks hallucinating non-existent İBB regulations before retrieval.

## 6. Data Augmentation, Sampling & Synthetic Data Strategy

### 6.1 Dataset #2 (TİD) — 3-Level Augmentation & Balanced Sampling

1. **Strict Anti-Leakage Split First:** Original videos are partitioned strictly by `signer_id` into `train`, `val`, and `test`. Augmentation and oversampling run **exclusively on `train`**.
2. **Spatial Augmentation (Frame-level):** Random rotation (`±5°–10°`), brightness/contrast jitter, random crop & resize, small translation, light Gaussian noise, and background variation.
3. **Temporal Augmentation (Sequence-level):** Random temporal crop, speed perturbation (`0.8x–1.2x`), random frame dropping, and linear temporal interpolation. Training uses **random temporal sampling** (preserving start, transition, and end phases); validation/test and live inference use **deterministic uniform temporal sampling** (16/32/48 frames).
4. **Landmark Augmentation (MediaPipe Holistic):** Coordinate Gaussian jitter, random translation, small 2D/3D rotation, scale variation, and temporal landmark smoothing.
   - **Critical Linguistic Guardrail:** **Horizontal flip is disabled by default.** Mirroring left/right hands alters sign phonology and meaning in TİD; flipping is only permitted for classes explicitly verified as bilaterally symmetric.
5. **Three-Axis Balanced Sampling:**
   - **Class-Balanced Sampling:** `WeightedRandomSampler`, minority class oversampling, class weights / Focal Loss, and class-diverse mini-batches so rare municipal signs (e.g., 100 samples) are not drowned out by common signs (e.g., 1,000 samples).
   - **Signer-Balanced Sampling:** Balances sampling weights across signers so the model does not overfit to a single frequent signer's movement style.
   - **Temporal Uniform Sampling:** Ensures start, transition, and completion keyframes are consistently represented.

### 6.2 Role of Claude Code vs. Video Generation

- **What Claude Code Does (Active):**
  1. Authors and tests the Spatial, Temporal, and Landmark augmentation & Balanced Sampling Python pipelines (`ml/augment_tid.py`, `ml/samplers.py`).
  2. Performs automated class/signer/duration imbalance analysis (`ml/inspect_datasets.py`).
  3. Generates **synthetic Turkish municipal complaint variations and gloss-to-schema training pairs** (`ml/synth_municipal.py`) to expand Dataset #6 (`nanelimon/complaint-classification-dataset` adaptation) and ChromaDB evaluation queries.
- **What Claude Code Does NOT Do Alone:** Claude Code does not generate raw TİD sign videos. Any future synthetic video generation requires dedicated video/pose generative models validated by TİD signers/experts after baseline metrics are established.

## 7. Database, Infrastructure & Constraints

- **SQLite (`data/elci.db`):** Stores human-approved requests, anonymous telemetry, and offline evaluation snapshots.
- **Local Vector & Sparse Index (`data/chroma/` + `data/bm25_index.pkl`):** Pre-built offline municipal knowledge base.
- **Docker Compose + `uv` + `Makefile`:** Single-command reproducible deployment (`make up` / `make down`), `.env` secret management, graceful fallback when P2 Ollama (`Qwen3.5-4B`) is disabled.
