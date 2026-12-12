# ADR-0002: Local Edge Architecture and Optional Qwen3.5-4B via Ollama

## Status

Accepted

## Date

2026-12-12

## Context

Running MediaPipe WASM, ONNX Runtime, Whisper, and LLM inference simultaneously inside the browser is fragile to debug in 24 hours. Meanwhile, the hackathon requires 100% Airplane-Mode offline operation, KVKK privacy, and zero paid APIs.

## Options Considered

1. **Pure browser (WASM + TF.js/ONNX.js)** for all ML models.
2. **Cloud API backend** (violates offline theme and KVKK video/data locality).
3. **Local Edge Architecture** (MediaPipe Holistic in browser JS + localhost FastAPI Python ML stack + optional local Ollama `Qwen3.5-4B`).

## Decision

Adopt a **Local Edge Architecture** orchestrated with `uv`, `Makefile`, and Docker Compose. Keep MediaPipe Holistic in the browser so raw video never leaves the client, run PyTorch/scikit-learn/ChromaDB/BM25/`faster-whisper` in localhost FastAPI, and use Ollama serving **`Qwen3.5-4B`** as a **P2 enhancement** with a deterministic fallback.

## Consequences

### Positive

- 100% Airplane-Mode offline compliance and strict KVKK privacy (zero raw video leaves the browser).
- Full access to Python ML ecosystem (PyTorch PoET, scikit-learn, ChromaDB, Cross-Encoder, `faster-whisper`).
- P0/P1 flows remain fast and reliable even on CPU-only laptops when `Qwen3.5-4B` is toggled off.

### Negative

- Requires local machine resources (RAM/CPU/GPU) to run containers alongside the browser.
