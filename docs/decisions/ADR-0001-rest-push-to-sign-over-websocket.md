# ADR-0001: Push-to-Sign over Stateless REST Instead of Real-Time WebSockets

## Status

Accepted

## Date

2026-12-12

## Context

Continuous real-time sign language recognition over WebSockets requires solving live gesture boundary segmentation amid hand jitter and maintaining persistent socket state across browser/backend restarts—both high-risk failure points in a 24-hour hackathon demo.

## Options Considered

1. **Real-time WebSocket streaming** with continuous sliding-window segmentation.
2. **Push-to-Sign batch capture** over stateless HTTP REST (`POST /api/v1/sign/recognize`).

## Decision

Use **Push-to-Sign over stateless REST HTTP**. The client collects MediaPipe Holistic landmarks between explicit Start/Stop triggers and submits a single JSON batch to FastAPI.

## Consequences

### Positive

- Eliminates false triggers from hand tremor or idle movement during live jury demos.
- Simplifies backend testing, error handling, latency measurement, and Docker deployment.
- Cleanly separates landmark capture from deterministic 48-frame uniform linear interpolation resampling.

### Negative

- Requires an explicit button press or Spacebar hold per sign/phrase (optional motion-threshold segmentation deferred to P2).
