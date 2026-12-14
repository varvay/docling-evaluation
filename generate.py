import argparse
import hashlib
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

from generator.formats import asciidoc, csv, docx, html, image, md, pdf, pptx, xlsx
from generator import links
from generator.model import Unsupported, expected_spec
from generator import catalog

SAMPLES = Path(__file__).parent / "samples"
RENDERERS = {
    "pdf": pdf.render,
    "image": image.render,
    "docx": docx.render,
    "pptx": pptx.render,
    "xlsx": xlsx.render,
    "html": html.render,
    "md": md.render,
    "asciidoc": asciidoc.render,
    "csv": csv.render,
}


OFFICE_SUFFIXES = {".docx", ".pptx", ".xlsx"}
FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
FIXED_TIMESTAMP = "2026-01-01T00:00:00Z"
TIMESTAMP_ELEMENT = re.compile(r"(<dcterms:(?:created|modified)[^>]*>)[^<]*(</dcterms:(?:created|modified)>)")


COMMENT_DATE = re.compile(r'(w:date=")[^"]*(")')


def deterministic_zip(data: bytes) -> bytes:
    """An Office zip with fixed timestamps: entry times, document properties, comment dates, and embedded workbooks (chart data) the same way."""
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        entries = [(info.filename, source.read(info.filename)) for info in source.infolist()]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for name, content in entries:
            if name == "docProps/core.xml":
                content = TIMESTAMP_ELEMENT.sub(rf"\g<1>{FIXED_TIMESTAMP}\g<2>", content.decode("utf-8")).encode("utf-8")
            elif name.endswith("comments.xml"):
                content = COMMENT_DATE.sub(rf"\g<1>{FIXED_TIMESTAMP}\g<2>", content.decode("utf-8")).encode("utf-8")
            elif name.endswith((".xlsx", ".docx", ".pptx")) and zipfile.is_zipfile(io.BytesIO(content)):
                content = deterministic_zip(content)
            target.writestr(zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME), content, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


def make_deterministic(path: Path) -> None:
    if path.suffix not in OFFICE_SUFFIXES:
        return
    path.write_bytes(deterministic_zip(path.read_bytes()))


MANIFEST = SAMPLES / "manifest.json"


def write_manifest() -> None:
    files = sorted(path for path in SAMPLES.iterdir() if path.is_file() and path != MANIFEST)
    entries = {path.name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size} for path in files}
    MANIFEST.write_text(json.dumps(entries, indent=1, sort_keys=True), encoding="utf-8")
    print(f"manifest: {len(entries)} files, fingerprint {fingerprint()}")


def fingerprint() -> str:
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest()[:12]


def generate() -> None:
    shutil.rmtree(SAMPLES, ignore_errors=True)
    SAMPLES.mkdir()
    generated, skipped = [], []
    for case in catalog.all_cases():
        try:
            make_deterministic(RENDERERS[case.fmt](case, SAMPLES / case.case_id))
        except Unsupported as reason:
            skipped.append({"case": case.case_id, "reason": str(reason)})
            continue
        generated.append(case)
    for case in links.link(generated):
        (SAMPLES / f"{case.case_id}.expected.json").write_text(json.dumps(expected_spec(case), indent=2), encoding="utf-8")
    (SAMPLES / "skipped.json").write_text(json.dumps(skipped, indent=2), encoding="utf-8")
    print(f"generated {len(generated)} cases, skipped {len(skipped)} (see samples/skipped.json)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the test set into samples/ and write its manifest.")
    parser.add_argument("--manifest-only", action="store_true", help="only rebuild samples/manifest.json from the files already in samples/")
    if not parser.parse_args().manifest_only:
        generate()
    write_manifest()


if __name__ == "__main__":
    main()
