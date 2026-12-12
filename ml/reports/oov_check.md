# Out-of-vocabulary check (held-out AUTSL test signers)

Sample: OOV clips come from 2 of the 6 held-out test signers (the first ones in shard order); in-vocabulary clips cover all 6

| | value |
|---|---|
| in-vocabulary clips | 807 |
| out-of-vocabulary clips | 600 |
| OOV answered **confident** (false accept) | 33.8% |
| OOV answered ambiguous (Top-3 of wrong signs) | 62.8% |
| OOV rejected | 3.3% |
| in-vocabulary confident / ambiguous / rejected | 94.8% / 5.2% / 0.0% |

## What a `vocab_mass` floor would do (not applied)

| floor | confident OOV caught | all OOV caught | in-vocab rejected | correct confident in-vocab rejected |
|---|---|---|---|---|
| 0.05 | 82.3% | 92.0% | 1.4% | 0.5% |
| 0.10 | 88.7% | 94.8% | 2.5% | 0.9% |
| 0.20 | 90.1% | 96.5% | 3.6% | 1.5% |
| 0.30 | 92.1% | 97.2% | 5.0% | 2.3% |
| 0.50 | 96.1% | 98.5% | 7.1% | 4.1% |
