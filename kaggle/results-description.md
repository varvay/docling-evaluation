# Docling Evaluation Results

The raw outputs of every run of the Docling evaluation (https://github.com/varvay/docling-evaluation). Each dataset version holds one run.

## What a run is

A run converts every document of one test-set version with one Docling release, then converts the PDF and image cases that did not pass again under other configurations. A run is identified by:

- the Docling release, for example 2.157.0
- the test-set fingerprint (see the Docling Evaluation Test Set dataset)
- the code commit of the evaluation repository, which includes the grader
- the configurations used
- the hardware

The version note of each dataset version names the run and these values. `kaggle/runs.json` in the repository maps each run to its dataset version.

## Contents of a version

One zip, named after the run, holding:

- `output/CONFIG/CASE.json`: Docling's DoclingDocument JSON for each case and configuration
- `environment.txt`: the commit, test set, GPUs and package versions of the run
- `RESULTS.md`: the verdicts as graded at the time of the run

Verdicts depend on the grader version. To compare two runs, regrade both with the same grader rather than comparing their `RESULTS.md` files:

```
uv run kaggle/remote.py fetch-run kaggle-v7
uv run releases.py kaggle-v6 kaggle-v7
```

## Licence

CC BY 4.0, credit Varid Vaya Yusuf. The outputs are produced by Docling (MIT) from the evaluation's test set.
