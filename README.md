# docling-evaluation

Systematic evaluation of [Docling](https://github.com/docling-project/docling): what it can and can't extract from documents, measured against known ground truth.

Every test document is synthetic and built by code, so the correct extraction is known exactly. Docling converts each document, and a deterministic checker compares Docling's output with that ground truth. The result is a map of where extraction holds up and where it breaks, feature by feature and format by format.

- **[FINDINGS.md](FINDINGS.md)**: what the results mean. Start here.
- **[RESULTS.md](RESULTS.md)**: every verdict, plus the level at which each difficulty axis breaks. Generated; don't edit.
- **[SCENARIOS.md](SCENARIOS.md)**: the method: features, difficulty axes, combinations and grading rules.

## How it works

1. **Generate.** The generator in `generator/` writes one small document per test case, in 9 formats: PDF, scanned and photographed pages (images), DOCX, PPTX, XLSX, HTML, Markdown, AsciiDoc and CSV.
   - Each case changes one thing at a time from a plain baseline: a feature (tables, lists, headings, footnotes, formulas, forms and so on) is pushed through increasing difficulty levels.
   - Pairwise combinations cover how difficulties interact. Composition cases cover elements nested inside other elements.
   - The same code that writes a document also writes its expected result (`samples/<case>.expected.json`).
2. **Convert.** `run.py` runs Docling on every case and saves its `DoclingDocument` JSON. Optional configurations switch on OCR, accurate table mode, enrichment or the vision-model pipeline.
3. **Grade.** `check.py` compares each output with its expected result. A verdict is a severity (`PASS`, `DEGRADED`, `FAIL`) plus the kinds of error found: `text`, `structure`, `role`, `inline`, `nesting`, `split`, `merged`, `order` or `missing`. `INVALID` marks a case whose filler content was not found at all, which points to a generator problem rather than a Docling one.

## Quick start

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest        # unit tests; Docling is mocked, takes under a minute
```

### Get the test set

The sample documents are not stored in git; only their expected results and a manifest of checksums (`samples/manifest.json`) are. Either generate them or download the exact files an evaluation used.

```sh
uv run generate.py                            # writes samples/ (needs the macOS system fonts it renders with)
uv run kaggle/remote.py fetch --version N     # or: download test-set version N and verify it against the manifest
```

`RESULTS.md` names the test-set fingerprint it graded: the first 12 characters of the SHA-256 of `samples/manifest.json`.

### Run an evaluation

On your own machine, a handful of cases at a time:

```sh
uv run run.py [--config CONFIG] CASE...       # output/<config>/<case>.json
uv run check.py                               # rebuilds RESULTS.md from output/
```

`CONFIG` is `default`, `ocr-full`, `table-accurate`, `enrich` or `vlm`; SCENARIOS.md §1 describes each one.

The full test set runs on a Kaggle GPU notebook:

```sh
uv run kaggle auth login                      # once
uv run kaggle/remote.py push                  # runs the tests, uploads the test set, starts the notebook
uv run kaggle/remote.py status
uv run kaggle/remote.py pull                  # downloads the outputs; then run check.py
```

On Kaggle, the job runs `default` on every case. It then re-runs the PDF and image cases that did not pass under `table-accurate`, `ocr-full`, `enrich` and `vlm`. A job refuses to start if its attached test set does not match the pinned fingerprint.

## Repository layout

| Path | What it is |
|---|---|
| `generator/` | the test-set generator: one module per feature area, one renderer per format |
| `generate.py` | writes `samples/`, including expected results and the manifest |
| `run.py` | runs Docling on samples, one worker process per batch, tolerant of crashes |
| `check.py` | grades outputs against expected results and writes `RESULTS.md` |
| `kaggle/` | the Kaggle job, plus push, pull and fetch helpers |
| `tests/` | unit tests and an end-to-end test of the Kaggle job with Docling mocked |

## Status

Work in progress. The test set covers every axis in SCENARIOS.md, apart from those it marks as deferred (handwriting; Arabic and Devanagari in PDF). FINDINGS.md says which sections have been graded so far.

## Licence

[MIT](LICENSE).
