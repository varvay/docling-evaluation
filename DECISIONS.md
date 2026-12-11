# Decisions

Design decisions that are not obvious from the code, with the reasons for them and the alternatives considered. The newest is at the bottom.

## 1. Spread Kaggle work across GPUs with the standard library, not Ray

**Context.** A full run took 8 hours on one GPU while the second Kaggle GPU sat idle. The run splits into chunks (one config plus a batch of cases), and the chunks need to be spread across all available GPUs without a hand-written scheduling strategy.

**Decision.** `kaggle/job.py` uses `concurrent.futures.ThreadPoolExecutor`, with one thread per GPU. Each chunk runs as its own `run.py` process pinned to one GPU through `CUDA_VISIBLE_DEVICES`. The executor's queue hands out the next chunk to whichever GPU is free; that queue is the load balancing. Our code only defines the chunks.

**Alternative considered: Ray.** Ray schedules GPU tasks natively and has real advantages:
- long-lived actors keep a config's models loaded, where we reload them for every chunk (about 10–15 minutes per run in total)
- built-in retries and actor restarts after a crash
- GPU accounting
- scaling to several machines without redesign

**Why not Ray, for now:**
- **Local tests:** Ray's support for Intel macOS is uncertain, and the local test suite (including the dry run of the job) must keep running on the Intel Mac where the project is developed.
- **Weight:** a large dependency and its own runtime, for a job on one machine with 2 GPUs.
- **Isolation:** one process per chunk already isolates crashes simply. The `run.py` supervisor records a crashed case and continues.

**Revisit when** runs need more than one machine, or the model-reload overhead becomes significant. Then Ray actors (one per GPU and config) are the natural next step.

## 2. CPU-only PyTorch on Linux in the lockfile

**Context.** The test suite runs on GitHub's Linux runners. The default PyTorch wheels for Linux pull in several GB of CUDA libraries that the tests never use (they never convert anything with Docling; it is mocked).

**Decision.** `pyproject.toml` routes `torch` and `torchvision` on Linux to the PyTorch CPU index (`[tool.uv.sources]`). Intel macOS keeps its pins (torch 2.2.2); other platforms use the default PyPI wheels.

**Consequence.** A Linux machine with a GPU that runs `uv sync` gets CPU torch. Kaggle runs are unaffected: the notebook installs Docling with pip and keeps Kaggle's own CUDA build of torch. To run Docling on a local Linux GPU, install a CUDA torch into the environment yourself.
