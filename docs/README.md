# Elçi — Offline Two-Way TİD Municipal Service Desk

**Tech Istanbul — "Şehrin Geleceğini Kodla" AI Hackathon (12–13 December 2026)**

Elçi is an offline, on-device AI accessibility desk for Istanbul Metropolitan Municipality (İBB) service points (Beyaz Masa, metro booths, kiosks). It enables deaf and hard-of-hearing citizens to submit municipal service requests using **Turkish Sign Language (TİD)** and receive simplified Turkish + pictogram responses from staff—without sending video over the network or requiring internet access.

## Hackathon Themes

- **Primary:** Digital Accessibility & Inclusive Technologies
- **Secondary:** Local & Offline AI

## Key Capabilities

1. **Citizen → Staff (TİD to Structured Request):** Browser-based MediaPipe Holistic extracts anonymized skeletal landmarks during a **Push-to-Sign** recording. The local backend runs PoET sign recognition, applies a **Confident Auto-Select / Top-3 Disambiguation / Reject** policy, parses into the Common Request Schema, and fans out through an Orchestrator to an **Advanced Hybrid + Reranked + CAG RAG** pipeline, Dataset #6 Request Classification, and Department Routing.
2. **Human Approval Gate:** Citizens confirm the interpreted request (Yes/No or Top-3 choice); staff review and approve before persisting to SQLite.
3. **Staff → Citizen (Speech to Simplified Visuals):** Offline `faster-whisper` transcribes staff speech into short, plain Turkish sentences paired with clear pictograms.
4. **Data Augmentation & Balanced Training Pipeline:** 3-level TİD augmentation (Spatial, Temporal, Landmark without unsafe horizontal flips) + Class/Signer/Temporal Balanced Sampling + Claude-assisted synthetic Dataset #6 text augmentation.
5. **Institutional Quality Dashboard:** Tracks anonymous request volumes, signer-independent accuracy, confusion matrices, 95% confidence intervals, and stage-by-stage latency.

## Screenshots

Captured from the running offline stack (`make up`, replay fixtures for the signing clips).

| Citizen stage (`/sahne`) | Ambiguous sign: Top-3 choice |
| --- | --- |
| ![A confident sign joins the sentence directly](images/sahne-emin.png) | ![An unsure sign asks the citizen to pick one of three](images/sahne-top3.png) |
| **Confident** (`top1 ≥ 0.75`, margin `≥ 0.20`): added to the sentence without a question. | **Ambiguous**: Elçi does not guess; the citizen picks one of three. |

| Citizen confirms | Staff review (`/staff`) |
| --- | --- |
| ![Citizen confirms the plain-Turkish request](images/sahne-onay.png) | ![Staff screen with pre-filled category, unit, urgency and procedures](images/personel.png) |
| Plain Turkish + pictogram, "Evet, doğru" / "Hayır, düzelt". Nothing is sent without this. | Pre-filled category, unit, urgency, retrieved procedures and core rules; staff press "Talebi Kaydet". |

![Institutional dashboard](images/panel.png)

*Institutional dashboard (`/dashboard`): anonymous counts and timings only, plus offline model evaluations. The numbers in this capture come from local test runs, not real citizens.*

## Quickstart

### Prerequisites

- Python 3.11+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 20+
- Docker & Docker Compose
- Ollama and `Qwen3.5-4B` need no host install: `make up` runs them in Docker

### Environment Setup

```bash
cp .env.example .env
uv sync
```

### Run Everything with Docker

```bash
make up        # Build and start the stack: UI on http://localhost:8080, API on :8000
make down      # Stop and remove containers
make logs      # Follow the containers' logs
```

`make up` is self-contained. On the first run it downloads only what is missing (reranker,
Whisper, Dataset #6, MediaPipe, PoET; about 1 GB) and pulls `qwen3.5:4b` into the `ollama`
volume (about 3 GB). It trains the category classifier and builds the RAG index inside the
backend image, then starts `ollama`, `backend` and `frontend`, and fails unless `/health`
reports `offline_ready`. Later runs touch no network, so they work in Airplane Mode.

Qwen is on by default in Docker. Set `OLLAMA_ENABLED=false` in `.env` to turn it off (ROADMAP
D22: on a slow CPU every call times out and the rule-based text is used).

### Local Development & Evaluation

```bash
make dev-backend    # Starts FastAPI on http://localhost:8000
make dev-frontend   # Starts React PWA on http://localhost:5173
make test           # Runs pytest unit & integration suite
make lint           # Runs ruff check & format check
make typecheck      # Runs mypy
make eval           # Runs signer-independent SLR & Dataset #6 evaluation
```

## Datasets & Third-Party Licenses (Hackathon Rule #31 & #32)

All software components are free and open-source; zero paid APIs are used.

| Resource | Purpose | License / Notes |
| --- | --- | --- |
| **AUTSL** (Hugging Face dataset `aipieces/AUTSL`) | 226 isolated TİD signs, 43 signers, 38,336 videos (Dataset #2); official signer-independent train/val/test split | Academic / Research only (non-commercial) |
| **TSL Alfabe Veri Seti** (GitHub) | 22 static TİD letters, 27,064 images (Dataset #2) | MIT |
| **Google Isolated SLR** (Kaggle) | 250 ASL signs, 543 MediaPipe landmarks (pretraining reference) | Kaggle competition rules |
| **PoET** (GitHub `JulieLascar/PoET`, commit `dca74c3`; AUTSL weights from the authors' Nextcloud) | Primary pose-based TİD model (AUTSL pretrained, 93.3% Top-1 reported) | **No LICENSE file in the repo** (all rights reserved by default). Used only for this non-commercial prototype, with citation (Lascar et al., VISAPP'26). Code and weights are fetched into gitignored `models/` and are **not** redistributed in this repo. |
| **nanelimon/complaint-classification-dataset** (Hugging Face dataset) | 6,914 Turkish complaint texts (Dataset #6) | Apache-2.0 (verify on the dataset card) |
| **İBB Çözüm Merkezi İstatistikleri** | Beyaz Masa category & channel distributions (Dataset #6) | İBB Açık Veri Lisansı |
| **Lucide** (`lucide-react`) | Citizen-facing pictograms, bundled into the frontend build (no runtime fetch) | ISC |
| **MediaPipe Holistic**, **ChromaDB**, **Rank-BM25**, **FastAPI**, **React**, **faster-whisper**, **Ollama + Qwen3.5-4B** | Core offline runtime stack | Apache-2.0 / MIT |

> **Licensing Note:** AUTSL and PoET pretrained weights are strictly used for this non-commercial hackathon prototype. Any future commercial deployment requires re-training on commercially licensed or İBB-collected TİD data.

## Documentation Map

- `CLAUDE.md` — Claude Code instructions & engineering guardrails (repo root)
- `docs/PRD.md` — Product requirements, user journeys, P0–P3 scope, acceptance criteria
- `docs/ARCHITECTURE.md` — System architecture, Advanced RAG design, Augmentation pipeline, Mermaid diagrams
- `docs/DATA_MODEL.md` — Common request schema, SQLite tables, ChromaDB/BM25 layout, landmark tensors
- `docs/API_SPEC.md` — REST API endpoints and JSON contracts
- `docs/TEST_PLAN.md` — Verification strategy, ML evaluation protocol, Definition of Done
- `docs/IMPLEMENTATION_PLAN.md` — 24-hour phased execution plan
- `docs/ROADMAP.md` — Step-by-step solo execution roadmap (pre-flight, phases, locked decisions, cut ladder, traceability)
- `docs/decisions/` — Architecture Decision Records (ADRs)
