The test set of [docling-evaluation](https://github.com/varvay/docling-evaluation): a systematic evaluation of [Docling](https://github.com/docling-project/docling), measuring what it can and can't extract from documents against known ground truth.

## What's in it

Synthetic documents, each built by code so that the correct extraction is known exactly, plus that ground truth:

- **Documents:** one file per test case, in 9 formats: PDF, page images (PNG/TIFF, including scans), DOCX, PPTX, XLSX, HTML, Markdown, AsciiDoc and CSV. File names follow `feature-axis-level-format`, for example `table-colspan-3-pdf`.
- **`CASE.expected.json`:** the expected extraction for each case: elements, labels, text, table cells, nesting, and the attributes the grading checks.
- **`manifest.json`:** the SHA-256 and size of every file. The test-set **fingerprint** is the first 12 characters of the SHA-256 of this file.
- **`skipped.json`:** combinations a format cannot express, with the reason for each.

Each case changes one thing from a plain baseline, and pushes a feature through increasing difficulty: tables, text and headings, lists, reading order, pictures and charts, footnotes and page furniture, formulas and code, forms and checkboxes, markup-only constructs, scan quality, fonts and scripts. Composition cases nest elements inside each other. Pairwise cases combine difficulty levels.

## Versions

Every dataset version is a distinct test set; its version note names the fingerprint and the git commit that generated it. In the repository, `kaggle/test-sets.json` maps each fingerprint to its dataset version and commit, and `RESULTS.md` names the fingerprint it graded.

{versions}

## Using it

To reproduce an evaluation, check out the commit recorded for the version, then download and verify:

```sh
uv run kaggle/remote.py fetch --fingerprint be320f9669fd
```

Grade Docling's output with `check.py` from the same repository. The method and grading rules are in `SCENARIOS.md`. Results and their interpretation are in `RESULTS.md` and `FINDINGS.md`.

## Licence

The test set (documents, expected results, manifest) is licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/). Credit: Varid Vaya Yusuf, docling-evaluation (https://github.com/varvay/docling-evaluation).

The PDF documents embed subsets of open fonts: Liberation Serif, Sans and Mono, Great Vibes and Noto Sans SC (SIL Open Font License 1.1), and DejaVu Sans (Bitstream Vera / DejaVu licence). These licences permit embedding in documents and do not affect the documents' own licence; the fonts remain under their own licences, listed in the repository's `fonts/` folder. Test-set version 1 was generated with macOS system fonts instead (Times New Roman, Arial, Courier New, Brush Script and Arial Unicode); those embedded subsets belong to their owners and are not covered by this licence. The generator code is MIT-licensed in the repository.
