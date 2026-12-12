# ADR-0003: Advanced Hybrid + Reranked + CAG RAG Architecture and Dataset #6 Classifier

## Status

Accepted

## Date

2026-12-12

## Context

Elçi translates telegraphic TİD sign glosses into İBB Beyaz Masa service requests, requiring accurate category/urgency classification (Dataset #6) and grounded municipal SOP retrieval under strict `<100ms` offline retrieval latency without relying on a heavy LLM in the P0 critical path.

## Options Considered

1. **Simple Dense-Only Vector RAG:** Misses exact Turkish morphological suffixes and İBB unit keywords (`İSKİ`, `153`, `İstanbulkart`).
2. **Graph-RAG / RAPTOR / Microsoft DRIFT / IRCoT:** Heavy indexing and multi-hop LLM latency incompatible with 24-hour build time and `<1.5s` offline P0 budget.
3. **5-Layer Purpose-Built Advanced RAG + Dataset #6 Classifier:** Query-Routing + Contextual Retrieval + Hybrid Search (ChromaDB Dense + BM25 Sparse) + Sentence-Window-to-Parent-Doc + Local Cross-Encoder Reranking + CAG for static core rules, paired with `TfidfVectorizer` (word+char) + `LinearSVC`.

## Decision

Adopt the **5-Layer Advanced RAG Pipeline** alongside the **Dataset #6 `TF-IDF + LinearSVC` classifier** and deterministic department routing rules.

## Consequences

### Positive

- Combines semantic recall (dense vectors) with exact Turkish lexical precision (BM25 + char/word TF-IDF).
- Sentence-Window matching yields high precision while Parent-Doc expansion gives staff full SOP checklists.
- CAG provides zero-latency deterministic access to invariant Beyaz Masa escalation policies.

### Negative

- Requires indexing both dense ChromaDB vectors and sparse BM25 structures at startup/build time.
