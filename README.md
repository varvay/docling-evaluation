# docling-evaluation

Systematic evaluation of [Docling](https://github.com/docling-project/docling): what it can and can't extract from documents, measured against known ground truth.

Every test document is synthetic and built by code, so the correct extraction is known exactly. Docling converts each document, and a deterministic checker compares Docling's output with that ground truth. The result is a map of where extraction holds up and where it breaks, feature by feature and format by format.

- **[FINDINGS.md](FINDINGS.md)**: every evaluation run, each presented in full. Start here and pick a run.
- **`evaluations/<run>/`**: one run's reports. `FINDINGS.md` says what its results mean, `RESULTS.md` has every verdict, and `LINES.md` shows where each feature breaks. The last two are generated; don't edit them.
- **[SCENARIOS.md](SCENARIOS.md)**: the method: features, difficulty axes, combinations and grading rules.

## How it works

1. **Generate.** The generator in `generator/` writes one small document per test case, in 9 formats: PDF, scanned and photographed pages (images), DOCX, PPTX, XLSX, HTML, Markdown, AsciiDoc and CSV.
   - Each case changes one thing at a time from a plain baseline: a feature (tables, lists, headings, footnotes, formulas, forms and so on) is pushed through increasing difficulty levels.
   - Pairwise combinations cover how difficulties interact. Composition cases cover elements nested inside other elements.
   - The same code that writes a document also writes its expected result (`samples/<case>.expected.json`).
2. **Convert.** `run.py` runs Docling on every case and saves its `DoclingDocument` JSON. Optional configurations switch on OCR, accurate table mode, enrichment or the vision-model pipeline.
3. **Grade.** `check.py` compares each output with its expected result. Expected results describe the ideal output in DoclingDocument's own terms, as recorded in [SCHEMA.md](SCHEMA.md). A verdict is a severity (`PASS`, `DEGRADED`, `FAIL`) plus the kinds of error found: `text`, `structure`, `role`, `inline`, `nesting`, `split`, `merged`, `order` or `missing`. `INVALID` marks a case the checker could not grade (it raised an exception).

## Baseline, then evaluation

Every test set goes through two kinds of run:

1. **Baseline.** The bottom of the pyramid (SCENARIOS.md, Structure): every atom (one element alone in a document) and every pair (two atoms, or an atom with its context), in every format (`generator/pyramid.py`). Each pair is compared with its parent atoms. The baseline checks our own understanding of Docling's output (the expectations, the generator and the grader), and is iterated until every non-pass is explained.
   ```sh
   uv run baseline.py local                      # markup formats, on this machine, in seconds (no models)
   uv run kaggle/remote.py push --baseline       # PDF and image baseline cases on Kaggle, default settings
   uv run kaggle/remote.py pull                  # baseline outputs go to output-baseline/
   uv run baseline.py report                     # writes BASELINE.md for review
   ```
   When the baseline is agreed, the commit is marked settled with a tag: `git tag baseline/<fingerprint> <commit> && git push origin baseline/<fingerprint>`.
2. **Evaluation.** The rest of the pyramid, run once per settled baseline. `push` refuses to start it unless the `baseline/<fingerprint>` tag for the current test set is on GitHub and nothing that affects grading (the grader, the generator or the expected results) has changed since. The run **climbs fail-fast** (`climb.py`): every case has parents one step simpler (the previous difficulty step, the factor levels it combines, or the container and content it holds, down to the atoms and pairs), and the job runs the pyramid depth by depth, running a case only when every parent held (did not fail). Cases it skips are reported as *not run*, naming the parent that broke. `JOB_CLIMB=full` runs every case instead, to measure how often fail-fast stopped a branch that would have held. After the run:
   ```sh
   uv run kaggle/remote.py push --docling X.Y.Z   # starts the evaluation; the Docling release must be named
   uv run kaggle/remote.py push --docling X.Y.Z --climb full   # every case runs, to measure fail-fast (climb_accuracy.py)
   uv run kaggle/remote.py pull      # outputs and climb.json into output/ and runs/<run>/
   uv run check.py                   # a first look: RESULTS.md for output/ (local, not committed)
   uv run lines.py                   # LINES.md for output/ (local, not committed)
   uv run results_page.py <run>      # the results page, its data, and the run's RESULTS.md and LINES.md in evaluations/<run>/
   # write evaluations/<run>/FINDINGS.md by hand and list the run in FINDINGS.md
   uv run kaggle/remote.py archive <run>   # raw outputs as a version of the Kaggle results dataset
   uv run kaggle/remote.py release <run>   # the GitHub release of this evaluation
   ```

## Quick start

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest        # unit tests; Docling is mocked, takes under a minute
```

### Get the test set

The sample documents are not stored in git; only their expected results and a manifest of checksums (`samples/manifest.json`) are. The documents are published as versions of the Kaggle dataset [`varvay/docling-evaluation-test-set`](https://www.kaggle.com/datasets/varvay/docling-evaluation-test-set), one version per distinct test set. `kaggle/test-sets.json` maps each test-set fingerprint to its dataset version and the commit it came from.

```sh
uv run kaggle/remote.py fetch --fingerprint e1d58c6bb4b1   # or --version N: downloads and verifies against the manifest
uv run generate.py                                          # or regenerate locally
```

The fingerprint is the first 12 characters of the SHA-256 of `samples/manifest.json`. RESULTS.md names the fingerprint it graded. Check out the commit recorded for a test set before fetching it, so that the manifests match.

### Run an evaluation

On your own machine, a handful of cases at a time:

```sh
uv run run.py [--config CONFIG] CASE...       # output/<config>/<case>.json
uv run check.py                               # rebuilds RESULTS.md from output/
uv run results_page.py [RUN...]               # regrades runs and republishes docs/ (all runs when none given)
```

`CONFIG` is `default`, `ocr-full`, `table-accurate`, `enrich`, `vlm` (Granite Docling 258M), `vlm-v2-500m` or `vlm-v2-2b` (Granite Docling V2, which needs transformers 5.23 or later); SCENARIOS.md §1 describes each one.

The full test set runs on a Kaggle GPU notebook. The notebook clones this repository at a pinned commit, and attaches the test-set dataset at the matching fingerprint:

```sh
uv run kaggle auth login                      # once
git push                                      # the notebook clones the commit from GitHub
uv run kaggle/remote.py push                  # an evaluation: runs the tests, checks the baseline tag, uploads the test set if new, starts the notebook
uv run kaggle/remote.py status
uv run kaggle/remote.py pull                  # downloads the outputs into output/ and runs/<run>; then run check.py
uv run kaggle/remote.py describe              # updates the dataset's Kaggle page from kaggle/dataset-description.md
```

`push` refuses to start unless the working tree is committed and HEAD is on GitHub. Runs are started by hand, when needed. By default a run uses the Docling release in `uv.lock` and re-runs under `vlm`, `table-accurate`, `ocr-full` and `enrich`; both can be chosen:

```sh
uv run kaggle/remote.py push --docling 2.158.0 --configs vlm,vlm-v2-500m
```

Each pulled run is kept in `runs/<run>` (for example `runs/kaggle-v7`) and recorded in `kaggle/runs.json`. To compare Docling releases:

```sh
uv run kaggle/remote.py archive kaggle-v7     # uploads the run's outputs as a version of the results dataset
uv run kaggle/remote.py release kaggle-v7 --dry-run   # prints the release's tag, title, files and notes; publishes nothing
uv run kaggle/remote.py release kaggle-v7     # publishes the run's results as a GitHub release
uv run kaggle/remote.py fetch-run kaggle-v6   # downloads an archived run into runs/
uv run releases.py kaggle-v6 kaggle-v7        # regrades both runs with the current grader; writes RELEASES.md
```

A release is named after what was evaluated: tag `docling-<release>/testset-<fingerprint>/<mode>`, for example `docling-2.158.0/testset-7a3962cd7df3/full`. The mode is `fail-fast` or `full`; running the same evaluation again adds `-2`, `-3` and so on. The notes always have the same sections: what ran, results, fail-fast accuracy, corrections and assets. Corrections come from the run's optional `corrections` list in `kaggle/runs.json`. The files attached are the run's own, from `evaluations/<run>/`. A run has one release: running `release` again, for example after a regrade, updates it in place.

To compare two runs, both must use the same test set. They are regraded with the same grader, so differences come from Docling, not from changes to the grader.

On Kaggle, the job:
1. Clones the pinned commit and copies the test set in, verifying every file against the commit's manifest. It refuses to run on a mismatch.
2. Runs `default` on every case, split across both GPUs.
3. Re-runs the PDF and image cases that did not pass under the chosen configurations. Both GPUs take work from one queue, so neither sits idle.

## Results

The results site in `docs/` has one page per topic: overview, findings, results by feature and format, breaking points, configurations, how to read, and data. The reader picks a run, latest first, and it stays picked from page to page. After changing a design file in `report/` or a run's findings, `uv run pages.py` rebuilds the pages. The same results are published for machines:

| File | Contents |
|---|---|
| `docs/data/index.json` | every published run: Docling release, test set, code and grader commits, configurations, default totals, and links to its files |
| `docs/data/RUN.json` | one run: the fields above plus, per configuration, every case with its feature, axis, level, format, severity, kinds and reasons |
| `docs/data/RUN.csv` | the same cases as one row per case and configuration |

They can be read straight from GitHub, for example `https://raw.githubusercontent.com/varvay/docling-evaluation/master/docs/data/index.json`. Each file carries `schema_version`; a change to the fields raises it.

## Repository layout

| Path | What it is |
|---|---|
| `generator/` | the test-set generator: one module per feature area, one renderer per format |
| `generate.py` | writes `samples/`, including expected results and the manifest |
| `run.py` | runs Docling on samples, one worker process per batch, tolerant of crashes |
| `check.py` | grades outputs against expected results and writes `RESULTS.md` |
| `releases.py` | compares two runs, regraded with the same grader, and writes `RELEASES.md` |
| `baseline.py` | runs the baseline and writes `BASELINE.md` for review |
| `judgements.json` | our judgement on individual cases in one file: why a case does not pass (a Docling limit, a deliberate Docling choice, an expectation fixed, an open question), and overrides (`accept`) for findings where Docling's output is faithful to the source. The checker applies overrides case by case and names them in the reasons; an override that no longer occurs is reported as unused (`judgements.py`) |
| `preflight.py` | checks run by `push` before anything is published: baseline unchanged since its tag, parent links, open decisions, GPU quota, and the climb simulated against the last run |
| `climb.py` | every case's parents and depth in the pyramid, read from the expected results; the fail-fast rule |
| `lines.py` | writes `LINES.md`: where each feature stops passing and stops being usable, per axis and format |
| `climb_accuracy.py` | for a full run (`push --climb full`, every case runs): replays fail-fast on its real verdicts and writes `CLIMB-ACCURACY.md` (how many pruned cases would have held, interactions, agreement with the fail-fast run) |
| `results_page.py` | grades every run in `runs/`, publishes the results page and its data under `docs/`, and writes each run's `RESULTS.md` and `LINES.md` |
| `pages.py` | builds the pages of the results site from `report/` and renders each run's findings and lines for it |
| `evaluations/` | one folder per run: its findings, every verdict, and where each feature breaks |
| `kaggle/` | the Kaggle job, push, pull, archive and fetch helpers, and the records of test sets (`test-sets.json`) and runs (`runs.json`) |
| `tests/` | unit tests and an end-to-end test of the Kaggle job with Docling mocked |

## Status

The test set covers every axis in SCENARIOS.md, apart from those it marks as deferred (handwriting; Arabic and Devanagari in PDF). Every section is graded; FINDINGS.md and the results page both list every published run.

## Licence

- **Code:** [MIT](LICENSE).
- **Test set** (the Kaggle dataset): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The PDFs embed subsets of the open fonts in [`fonts/`](fonts/), which keep their own licences (SIL OFL 1.1 and the DejaVu licence).
- **Fonts:** see [fonts/README.md](fonts/README.md).
