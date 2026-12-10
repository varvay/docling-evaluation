import json
import shutil
from pathlib import Path

from generator.formats import asciidoc, csv, docx, html, image, md, pdf, pptx, xlsx
from generator.model import Unsupported, expected_spec
from generator.scenarios import all_cases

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


def main() -> None:
    shutil.rmtree(SAMPLES, ignore_errors=True)
    SAMPLES.mkdir()
    generated, skipped = [], []
    for case in all_cases():
        try:
            RENDERERS[case.fmt](case, SAMPLES / case.case_id)
        except Unsupported as reason:
            skipped.append({"case": case.case_id, "reason": str(reason)})
            continue
        (SAMPLES / f"{case.case_id}.expected.json").write_text(json.dumps(expected_spec(case), indent=2), encoding="utf-8")
        generated.append(case.case_id)
    (SAMPLES / "skipped.json").write_text(json.dumps(skipped, indent=2), encoding="utf-8")
    print(f"generated {len(generated)} cases, skipped {len(skipped)} (see samples/skipped.json)")


if __name__ == "__main__":
    main()
