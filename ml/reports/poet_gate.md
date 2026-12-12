# PoET gate — AUTSL test signers (Roadmap Steps 0.4 + 1.3)

Path under test: Tasks `HolisticLandmarker` (same `.task` as the browser) → `poet_features`
(188-dim, numerically equal to PoET's `articulators_to_array`) → PoET `preprocess`
(cut, copy-pad / downsample to 128) → `Transformer_CLS` (AUTSL checkpoint, loaded with
`weights_only=True`). Test signers are AUTSL's official held-out signers.

| Metric | Value |
| --- | --- |
| Clips scored (vocabulary manifest) | 807 of 807 |
| Top-1, all 226 classes | 91.3% |
| Top-5, all 226 classes | 98.5% |
| Top-1, 49-sign İBB vocabulary (807 clips) | 95.9% |
| Top-3, vocabulary-masked | 99.4% |
| Confidence tiers (vocabulary-masked) | confident 765, ambiguous 42, rejected 0 |
| Precision of `confident` answers | 98.4% |

Gate rule (D6): pass if vocabulary Top-1 is close to PoET's published AUTSL accuracy
(about 93%); a collapse to near chance would mean a keypoint-layout mismatch.
