# ADR-0004: PoET Pretrained TİD Model, Anti-Leakage Augmentation & 3-Tier Confidence Policy

## Status

Accepted

## Date

2026-12-12

## Context

Fine-tuning TİD recognition on limited hackathon timeframes risks signer overfitting, class imbalance, data leakage from naive augmentation, and semantic errors if signs are mirrored. Additionally, forcing a single top-1 prediction when uncertain (e.g., 35% vs 30%) erodes citizen trust.

## Options Considered

1. **Custom model trained from scratch** with random video splitting and standard image flips.
2. **PoET (AUTSL pretrained)** fine-tuned after strict **signer-independent splitting**, **3-level train-only augmentation (Spatial + Temporal + Landmark, horizontal flip disabled)**, **Class/Signer/Temporal balanced sampling**, and a **3-tier confidence policy (Auto / Top-3 / Reject)**.

## Decision

Adopt **PoET (AUTSL pretrained)** with the strict anti-leakage augmentation & balanced sampling pipeline and the 3-tier confidence policy (`Auto Top-1` when `top1 >= 0.75` and `margin >= 0.20`; `Top-3` selection when ambiguous; `Reject` when `top1 < 0.25`).

## Consequences

### Positive

- Prevents train/test leakage and preserves TİD left/right hand semantics by prohibiting blind horizontal flips.
- Equalizes rare municipal classes and diverse signers via `WeightedRandomSampler` and Focal Loss.
- Prevents misrouted requests on ambiguous signs while keeping confident signs frictionless.

### Negative

- AUTSL/PoET weights are restricted to non-commercial research/hackathon use and must be replaced with commercially licensed data before production rollout.
