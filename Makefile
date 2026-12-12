# Elçi — unified developer commands (see docs/ROADMAP.md D8)

UV        ?= uv
NPM       ?= npm
API_URL   ?= http://127.0.0.1:8000/api/v1

.PHONY: help setup up down dev-backend dev-frontend test test-backend test-frontend \
        lint format typecheck offline-check e2e \
        fetch-models extract-landmarks split export-slr replay-fixtures \
        train-slr synth-ds6 train-ds6 build-index eval latency-check live-check

help: ## List targets
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

setup: ## Install Python and frontend dependencies
	$(UV) sync
	cd frontend && $(NPM) ci

up: ## Build and start the full offline stack (Docker)
	docker compose up --build -d

down: ## Stop and remove containers
	docker compose down

dev-backend: ## Run FastAPI with reload on :8000
	$(UV) run uvicorn --factory backend.main:create_app --reload --host 127.0.0.1 --port 8000

dev-frontend: ## Run the Vite dev server on :5173
	cd frontend && $(NPM) run dev

test: test-backend test-frontend ## Run all tests

test-backend: ## Pytest with coverage
	$(UV) run pytest --cov --cov-report=term-missing

test-frontend: ## Vitest
	cd frontend && $(NPM) run test

lint: ## Ruff + ESLint
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	cd frontend && $(NPM) run lint

format: ## Auto-format Python
	$(UV) run ruff format .
	$(UV) run ruff check --fix .

typecheck: ## mypy (strict) + tsc
	$(UV) run mypy backend ml tests
	cd frontend && $(NPM) run typecheck

e2e: ## Playwright flows in installed Chrome: replay signs, approve lifecycle, no outbound requests (Step 5.3)
	cd frontend && $(NPM) run e2e

offline-check: ## Fail unless the running API reports offline_ready
	@curl -fsS $(API_URL)/health | $(UV) run python -c "import json,sys; h=json.load(sys.stdin); print(json.dumps(h, indent=2)); sys.exit(0 if h['offline_ready'] else 1)"

# ---- ML / data pipeline (implemented step by step, see docs/ROADMAP.md) ----
define not_yet
	@echo "'$@' is not implemented yet — see docs/ROADMAP.md $(1)"; exit 1
endef

fetch-models: ## Download all models, datasets and MediaPipe assets (idempotent; ARGS="--skip-train --with-llm")
	$(UV) run --no-sync python -m scripts.fetch_assets $(ARGS)

extract-landmarks: ## Extract Holistic landmarks for AUTSL, resumable (ARGS="--split test --limit 40")
	GLOG_minloglevel=2 $(UV) run --no-sync python -m ml.extract_landmarks $(ARGS)

split: ## Write the locked signer-independent split manifests (ARGS=--all-classes for all 226)
	$(UV) run --no-sync python -m ml.split_signers $(ARGS)

export-slr: ## Export PoET to the self-contained archive the backend loads (Step 2.4)
	GLOG_minloglevel=2 $(UV) run --no-sync python -m ml.export_poet $(ARGS)

replay-fixtures: ## Write local ?replay= demo fixtures from held-out test clips (Step 2.6)
	$(UV) run --no-sync python -m ml.replay_fixtures

train-slr: ## Fine-tune PoET's head on the augmented train split (Step 2.7)
	GLOG_minloglevel=2 $(UV) run --no-sync python -m ml.train_poet $(ARGS)

synth-ds6: ## Curate the Claude-written municipal texts (Step 3.2)
	$(UV) run --no-sync python -m ml.synth_municipal

train-ds6: ## Train the Dataset #6 and municipal category classifiers (Step 3.3)
	$(UV) run --no-sync python -m ml.train_ds6

build-index: ## Build the ChromaDB knowledge-base index (Step 3.5)
	HF_HUB_OFFLINE=1 $(UV) run --no-sync python -m ml.build_index $(ARGS)

eval: ## Score SLR, classifiers and RAG; store dashboard snapshots (Step 5.1; ARGS="--only rag")
	GLOG_minloglevel=2 HF_HUB_OFFLINE=1 $(UV) run --no-sync python -m ml.eval_suite $(ARGS)

live-check: ## Live-camera diagnosis (docs/LIVE_CHECK.md; ARGS="score data/live_check/*.json" | "simulate" | "export" | "compare ...")
	GLOG_minloglevel=2 $(UV) run --no-sync python -m ml.live_check $(ARGS)

latency-check: ## Time sign + draft over HTTP against the 1.5 s NFR; API must run with the LLM off on a throwaway DB (Step 5.4)
	$(UV) run --no-sync python -m ml.latency_check --api $(API_URL) $(ARGS)
