import argparse
import json
import os
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path

from docling_core.types.doc import DoclingDocument

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"
OUTPUT = ROOT / "output"
CURRENT_MARKER = ".current"


def pipeline_options(config: str):
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode

    options = PdfPipelineOptions()
    if config == "ocr-full":
        options.do_ocr = True
        options.ocr_options.force_full_page_ocr = True
    elif config == "table-accurate":
        options.table_structure_options.mode = TableFormerMode.ACCURATE
    elif config == "enrich":
        options.do_formula_enrichment = True
        options.do_code_enrichment = True
        options.do_picture_classification = True
        options.do_picture_description = True
    elif config == "structure":
        options.heading_hierarchy_options.enabled = True
        options.script_position_options.enabled = True
    elif config == "forms":
        options.extract_form_fields = True
    elif config != "default":
        raise ValueError(f"Unknown config: {config}")
    return options


CONFIGS = ["default", "ocr-full", "table-accurate", "enrich", "structure", "forms", "vlm", "vlm-v2-500m", "vlm-v2-2b"]
VLM_PRESETS = {"vlm-v2-500m": "granite_docling_v2_500m", "vlm-v2-2b": "granite_docling_v2_2b"}
VLM_CONFIGS = {"vlm", *VLM_PRESETS}


def vlm_options(config: str):
    if config == "vlm":
        from docling.datamodel import vlm_model_specs

        return vlm_model_specs.GRANITEDOCLING_TRANSFORMERS
    from docling.datamodel.pipeline_options import VlmConvertOptions

    return VlmConvertOptions.from_preset(VLM_PRESETS[config])


def build_converter(config: str):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmPipelineOptions
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption
    from docling.pipeline.vlm_pipeline import VlmPipeline

    if config in VLM_CONFIGS:
        options = VlmPipelineOptions(vlm_options=vlm_options(config))
        return DocumentConverter(format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_cls=VlmPipeline, pipeline_options=options),
            InputFormat.IMAGE: ImageFormatOption(pipeline_cls=VlmPipeline, pipeline_options=options),
        })
    options = pipeline_options(config)
    return DocumentConverter(format_options={
        InputFormat.PDF: PdfFormatOption(pipeline_options=options),
        InputFormat.IMAGE: ImageFormatOption(pipeline_options=options),
    })


def sample_files(case_ids: list[str]) -> list[Path]:
    cases = sorted(spec.name.removesuffix(".expected.json") for spec in SAMPLES.glob("*.expected.json"))
    if case_ids:
        cases = [case for case in cases if case in case_ids]
    return [next(p for p in SAMPLES.glob(f"{case}.*") if not p.name.endswith(".expected.json")) for case in cases]


FAKE_CONVERT = os.environ.get("RUN_FAKE_CONVERT") == "1"


def fake_document(case_id: str) -> DoclingDocument:
    return DoclingDocument(name=case_id)


def marker(out_dir: Path, shard: str) -> Path:
    return out_dir / f"{CURRENT_MARKER}-{re.sub(r'[^A-Za-z0-9]+', '-', shard)}"


def case_config(config: str, path: Path) -> str:
    """Under "default", a case whose feature only exists with an option on (its spec's "config") runs with that option."""
    spec = path.with_name(f"{path.name.split('.')[0]}.expected.json")
    if config != "default" or not spec.exists():
        return config
    return json.loads(spec.read_text(encoding="utf-8")).get("config", config)


def convert_all(config: str, paths: list[Path], out_dir: Path, shard: str) -> None:
    converters: dict[str, object] = {}
    current = marker(out_dir, shard)
    for path in paths:
        case_id = path.name.split(".")[0]
        current.write_text(case_id, encoding="utf-8")
        started = time.perf_counter()
        try:
            chosen = case_config(config, path)
            if not FAKE_CONVERT and chosen not in converters:
                converters[chosen] = build_converter(chosen)
            document = fake_document(case_id) if FAKE_CONVERT else converters[chosen].convert(path).document
            (out_dir / f"{case_id}.json").write_text(json.dumps(document.export_to_dict()), encoding="utf-8")
            (out_dir / f"{case_id}.error").unlink(missing_ok=True)
            status = "ok"
        except Exception:
            (out_dir / f"{case_id}.error").write_text(traceback.format_exc(), encoding="utf-8")
            (out_dir / f"{case_id}.json").unlink(missing_ok=True)
            status = "error"
        print(f"[{config} {shard}] {status:5} {time.perf_counter() - started:6.1f}s  {case_id}", flush=True)
    current.unlink(missing_ok=True)


def supervise(config: str, paths: list[Path], out_dir: Path, shard: str) -> None:
    pending = [path.name.split(".")[0] for path in paths]
    current = marker(out_dir, shard)
    while pending:
        current.unlink(missing_ok=True)
        worker = subprocess.run([sys.executable, __file__, "--worker", "--config", config, "--label", shard, "--out", str(out_dir.parent), *pending])
        if worker.returncode == 0:
            return
        crashed = current.read_text(encoding="utf-8").strip() if current.exists() else pending[0]
        message = f"process crashed with exit code {worker.returncode} while converting {crashed}"
        (out_dir / f"{crashed}.error").write_text(message, encoding="utf-8")
        (out_dir / f"{crashed}.json").unlink(missing_ok=True)
        print(f"[{config} {shard}] crash          {crashed}", flush=True)
        pending = pending[pending.index(crashed) + 1:]


def shard_of(text: str) -> tuple[int, int]:
    index, count = (int(part) for part in text.split("/"))
    if not 0 <= index < count:
        raise ValueError(f"Invalid shard {text}: expected i/n with 0 <= i < n")
    return index, count


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert samples with Docling and save DoclingDocument JSON.")
    parser.add_argument("--config", default="default", choices=CONFIGS)
    parser.add_argument("--shard", default="0/1", help="i/n: convert every n-th case starting at i (for parallel workers)")
    parser.add_argument("--label", help="name for this process in logs and its crash marker (defaults to the shard)")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--out", default=str(OUTPUT), help="folder for the per-config outputs (default: output/)")
    parser.add_argument("cases", nargs="*", help="case ids to run; all when omitted")
    args = parser.parse_args()

    out_dir = Path(args.out) / args.config
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = sample_files(args.cases)
    label = args.label or args.shard
    if args.worker:
        convert_all(args.config, paths, out_dir, label)
    else:
        index, count = shard_of(args.shard)
        supervise(args.config, paths[index::count], out_dir, label)


if __name__ == "__main__":
    main()
