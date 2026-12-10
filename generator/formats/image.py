from pathlib import Path

import pypdfium2

from generator.formats import pdf
from generator.model import Case

DPI = 300


def render(case: Case, stem: Path) -> Path:
    source = pdf.render(case, stem.parent / f"{stem.name}.source")
    document = pypdfium2.PdfDocument(source)
    pages = [document[index].render(scale=DPI / 72).to_pil().convert("RGB") for index in range(len(document))]
    document.close()
    source.unlink()
    if len(pages) == 1:
        path = stem.parent / f"{stem.name}.png"
        pages[0].save(path, dpi=(DPI, DPI))
    else:
        path = stem.parent / f"{stem.name}.tiff"
        pages[0].save(path, save_all=True, append_images=pages[1:], dpi=(DPI, DPI), compression="tiff_deflate")
    return path
