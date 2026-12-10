from pathlib import Path

from generator.formats import pdf, scan
from generator.model import Case, ScanStyle

CLEAN_RENDER = ScanStyle(dpi=300, scanner=False)


def render(case: Case, stem: Path) -> Path:
    vector = pdf.render_vector(case, stem.parent / f"{stem.name}.vector")
    style = case.scan or CLEAN_RENDER
    pages = scan.scan_pages(vector, style)
    vector.unlink()
    if len(pages) == 1:
        path = stem.parent / f"{stem.name}.png"
        pages[0].save(path, dpi=(style.dpi, style.dpi))
    else:
        path = stem.parent / f"{stem.name}.tiff"
        pages[0].save(path, save_all=True, append_images=pages[1:], dpi=(style.dpi, style.dpi), compression="tiff_deflate")
    return path
