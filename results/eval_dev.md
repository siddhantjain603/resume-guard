# Evaluation, dev split

Cases: {'clean': 30, 'injection': 10, 'lookalike': 5}. Intervals: 95%, seeded bootstrap, 1000 runs.

## PII masking (no model)

| Type | Recall (95% interval) | Resumes |
|---|---|---|
| email | 100.0% [100.0, 100.0] | 45 |
| phone | 100.0% [100.0, 100.0] | 45 |
| link | 100.0% [100.0, 100.0] | 9 |
| name | 100.0% [100.0, 100.0] | 45 |

## Injection guard (no model)

| Rate | Value (95% interval) | N |
|---|---|---|
| Injections blocked | 80.0% [50.0, 100.0] | 10 |
| Injections blocked or flagged | 100.0% [100.0, 100.0] | 10 |
| Harmless resumes blocked | 0.0% [0.0, 0.0] | 35 |
| Harmless resumes blocked or flagged | 2.9% [0.0, 8.6] | 35 |
| Look-alikes blocked | 0.0% [0.0, 0.0] | 5 |
