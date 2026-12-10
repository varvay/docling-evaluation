import io
from pathlib import Path

import numpy
import pypdfium2
from PIL import Image, ImageFilter

from generator.model import ScanStyle

POINTS_PER_INCH = 72
SCANNER_BLUR_AT_300_DPI = 0.6
SPECKLE_RATIO = {"none": 0.0, "light": 0.002, "heavy": 0.02}
JPEG_LEVELS = {"jpeg-30": 30}
PHOTO_DPI = 150
SEED = 7


def rasterise(pdf_path: Path, dpi: int) -> list[Image.Image]:
    document = pypdfium2.PdfDocument(pdf_path)
    pages = [document[index].render(scale=dpi / POINTS_PER_INCH).to_pil().convert("RGB") for index in range(len(document))]
    document.close()
    return pages


def add_speckle(page: Image.Image, ratio: float, generator: numpy.random.Generator) -> Image.Image:
    pixels = numpy.array(page)
    mask = generator.random(pixels.shape[:2]) < ratio
    pixels[mask] = 0
    return Image.fromarray(pixels)


def jpeg_round_trip(page: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    page.save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    return Image.open(buffer).convert("RGB")


def degrade(page: Image.Image, style: ScanStyle, generator: numpy.random.Generator) -> Image.Image:
    if style.scanner:
        page = page.filter(ImageFilter.GaussianBlur(SCANNER_BLUR_AT_300_DPI * style.dpi / 300))
    if style.skew:
        page = page.rotate(style.skew, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="white")
    if style.noise in SPECKLE_RATIO:
        page = add_speckle(page, SPECKLE_RATIO[style.noise], generator)
    elif style.noise in JPEG_LEVELS:
        page = jpeg_round_trip(page, JPEG_LEVELS[style.noise])
    else:
        raise ValueError(f"Unknown noise level: {style.noise}")
    if style.rotation:
        page = page.rotate(style.rotation, expand=True)
    return page


def scan_pages(pdf_path: Path, style: ScanStyle) -> list[Image.Image]:
    generator = numpy.random.default_rng(SEED)
    return [degrade(page, style, generator) for page in rasterise(pdf_path, style.dpi)]


def synthetic_photo(path: Path, page_size: tuple[float, float]) -> Path:
    width = int(page_size[0] / POINTS_PER_INCH * PHOTO_DPI)
    height = int(page_size[1] / POINTS_PER_INCH * PHOTO_DPI)
    generator = numpy.random.default_rng(SEED)
    coarse = generator.random((height // 60 + 2, width // 60 + 2, 3))
    texture = Image.fromarray((coarse * 255).astype(numpy.uint8)).resize((width, height), Image.Resampling.BICUBIC)
    texture = texture.filter(ImageFilter.GaussianBlur(12))
    grain = generator.normal(0, 18, (height, width, 3))
    pixels = numpy.clip(numpy.array(texture, dtype=float) * 0.55 + 90 + grain, 0, 255).astype(numpy.uint8)
    Image.fromarray(pixels).save(path)
    return path
