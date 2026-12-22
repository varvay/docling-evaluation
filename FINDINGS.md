# Findings

Every evaluation run is presented in full. Pick the one you want to read:

| Run | Docling | Test set | Mode | Cases run | Pass | Degraded | Fail | Not run | Read |
|---|---|---|---|---|---|---|---|---|---|
| `kaggle-v2`, 15 Dec 2026 | 2.158.0 | `7a3962cd7df3` | full | 1,926 | 889 | 493 | 544 | 0 | [findings](evaluations/kaggle-v2/FINDINGS.md) · [verdicts](evaluations/kaggle-v2/RESULTS.md) · [lines](evaluations/kaggle-v2/LINES.md) · [results page](https://varvay.github.io/docling-evaluation/#kaggle-v2) |
| `kaggle-v1`, 14 Dec 2026 | 2.158.0 | `7a3962cd7df3` | fail-fast | 1,455 | 880 | 414 | 161 | 471 | [findings](evaluations/kaggle-v1/FINDINGS.md) · [verdicts](evaluations/kaggle-v1/RESULTS.md) · [lines](evaluations/kaggle-v1/LINES.md) · [results page](https://varvay.github.io/docling-evaluation/#kaggle-v1) |

Totals are for Docling's default settings.

**Which one to read:**

- **Full run:** every case ran, so it shows what happens to every document in the test set, including beyond the first failure.
- **Fail-fast run:** a case ran only if every simpler case it builds on held. It shows where each feature first breaks, and names the simpler case that explains each skipped one.

The two runs agree on all 1,455 cases both ran. How well fail-fast predicts the cases it skips is measured in [CLIMB-ACCURACY.md](CLIMB-ACCURACY.md).
