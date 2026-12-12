# CLAUDE.md — Elçi Project Instructions

## Project Overview
- **Project Name:** Elçi (Tech Istanbul "Şehrin Geleceğini Kodla" AI Hackathon, Dec 12–13, 2026)
- **Description:** Offline, on-device, two-way AI accessibility desk enabling deaf/hard-of-hearing citizens to submit İBB (Beyaz Masa) service requests via Turkish Sign Language (TİD) and receive simplified Turkish + pictogram responses.
- **Themes:** Digital Accessibility & Inclusive Technologies (Primary) + Local & Offline AI (Secondary).
- **Stage:** 24-hour Hackathon MVP (100% open-source, zero paid APIs, 100% Airplane-Mode offline).

## Tech Stack
- **Frontend:** React + TypeScript + Vite + Tailwind CSS (PWA, MediaPipe Holistic JS in browser).
- **Backend:** FastAPI (Python 3.11+, REST HTTP only — **NO WebSockets**, **NO real-time streaming**).
- **SLR Engine (P0):** PyTorch PoET (AUTSL pretrained primary) / Signa TCN+Transformer (fallback).
- **Dataset #6 Classifier & Routing (P0):** scikit-learn (`TfidfVectorizer` word+char n-grams + `LinearSVC`) + deterministic İBB routing rules.
- **Advanced RAG (P0):** Hybrid Search (ChromaDB dense + BM25 sparse) + Contextual Chunking + Query Routing + Parent-Doc/Sentence-Window + Cross-Encoder Reranking + CAG for static core İBB rules.
- **Database (P0):** SQLite (approved requests + anonymous telemetry/eval snapshots).
- **Staff STT (P1):** `faster-whisper` (`small`, `int8`, offline).
- **Local LLM (P2):** Ollama (`Qwen3.5-4B`) with strict Pydantic JSON Schema Structured Outputs.
- **Tooling:** `uv` (`uv sync`), `Makefile`, Docker & Docker Compose.

## Repository Structure
```text
elci/
├── CLAUDE.md                 # Auto-loaded Claude Code instructions (this file)
├── Makefile                  # Unified up/down/test/lint/eval/augment commands
├── docker-compose.yml        # Full offline stack orchestration
├── pyproject.toml            # uv dependency specification
├── uv.lock                   # Locked Python environment
├── .env.example              # Environment variable template (never commit .env)
├── docs/                     # All project documentation (PRD, Architecture, Data, API, Tests, ADRs)
├── backend/                  # FastAPI app, PoET inference, Dataset #6 classifier, Advanced RAG, SQLite
├── frontend/                 # React PWA (Citizen Kiosk, Staff Screen, Institutional Dashboard)
├── ml/                       # Dataset inspection, augmentation, balanced sampling, training, evaluation
└── tests/                    # Pytest unit, integration, and offline E2E tests
```

## Development Commands

Always use `uv` (`uv sync` / `uv run`, never `pip install`) and `Makefile` targets:

- **Setup env:** `uv sync`
- **Start full stack:** `make up`
- **Stop full stack:** `make down`
- **Run backend:** `make dev-backend`
- **Run frontend:** `make dev-frontend`
- **Run tests:** `make test`
- **Lint & format:** `make lint`
- **Typecheck:** `make typecheck`
- **Run augmentation & eval:** `make eval`

## Core Architectural & ML Rules

1. **Push-to-Sign REST, NOT WebSockets:** Capture MediaPipe landmarks in browser between Start/Stop, resample to 48 frames (linear interpolation, shoulder-centered normalization), and POST a single payload. Never add WebSockets.
2. **Privacy by Design (KVKK):** Raw video frames NEVER leave the browser and are NEVER saved to disk.
3. **Human-in-the-Loop Approval:** Never auto-submit a request. Citizens must confirm intent/form, and staff must approve before saving to SQLite.
4. **Confidence & Top-3 Disambiguation Policy:**
   - **Confident** (`top1 >= 0.75` and `top1 - top2 >= 0.20`): Return single top-1 prediction directly without asking.
   - **Ambiguous** (`0.25 <= top1 < 0.75` or `top1 - top2 < 0.20`, e.g., 35% vs 30%): Return **Top-3** candidates and ask citizen to choose.
   - **Rejected** (`top1 < 0.25`): Do not guess; request retry or offer written/remote-interpreter fallback.
   - **Out-of-vocabulary floor:** also **Rejected** when `vocab_mass < 0.10` (`SLR_VOCAB_MASS_MIN`), i.e. the model's unmasked probability barely touches the vocabulary, however confident the masked top-1 looks (ROADMAP D19).
5. **Data Augmentation & Anti-Leakage Rules (Dataset #2 & #6):**
   - **Strict Split Order:** Split original videos into signer-independent `train / val / test` **FIRST**. Apply augmentation and oversampling **ONLY to `train`** (never `val` or `test`).
   - **NO Blind Horizontal Flip:** Never apply horizontal flip to TİD videos/landmarks without per-class semantic verification (flipping changes dominant hand and sign meaning).
   - **Claude Code Data Generation:** Use Claude Code to generate synthetic Turkish municipal complaint variations (Dataset #6 / RAG KB) and gloss-to-schema pairs, plus build the Spatial + Temporal + Landmark augmentation & Balanced Sampling pipelines—never claim Claude alone generates valid raw TİD sign videos.
6. **Secrets:** Keep all secrets/config in `.env` (gitignored). Never hardcode credentials.

## Git & Commit Rules

- Write **short, clear commit messages in English** (e.g., `feat: add hybrid rag reranker`, `fix: enforce signer split before augment`).
- **CRITICAL:** NEVER add `Co-Authored-By` (or any Claude/AI co-author trailer) to commits.

## Coding Standards & Workflow

- Python: Strict typing, Pydantic v2 schemas, Ruff lint/format; business logic in `backend/services/`, routers in `backend/api/`.
- Workflow: Read docs -> plan non-trivial tasks -> implement P0 first -> write tests -> run `make lint`, `make typecheck`, `make test`.

## Documentation References

- `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, `docs/API_SPEC.md`, `docs/TEST_PLAN.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/decisions/`
- **Execution order & locked decisions:** `docs/ROADMAP.md` (its §2 decisions override conflicting docs)
