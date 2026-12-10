import io

from PIL import Image, ImageDraw

SIZE = (900, 560)
BAR_VALUES = [42, 68, 55, 81, 63]
BAR_COLOURS = ["#2f6db3", "#3e9c6b", "#d08a2e", "#b5443b", "#6b5aa8"]


def chart() -> Image.Image:
    image = Image.new("RGB", SIZE, "white")
    draw = ImageDraw.Draw(image)
    left, bottom, top = 80, SIZE[1] - 60, 40
    draw.line([(left, top), (left, bottom), (SIZE[0] - 40, bottom)], fill="black", width=3)
    slot = (SIZE[0] - left - 60) // len(BAR_VALUES)
    for index, (value, colour) in enumerate(zip(BAR_VALUES, BAR_COLOURS)):
        x = left + 20 + index * slot
        height = (bottom - top) * value / 100
        draw.rectangle([x, bottom - height, x + slot - 30, bottom], fill=colour)
    return image


def png_bytes(kind: str) -> io.BytesIO:
    builders = {"chart": chart}
    buffer = io.BytesIO()
    builders[kind]().save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
