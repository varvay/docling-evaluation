import io
from pathlib import Path

import numpy
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.graphics import renderPM
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.charts.lineplots import ScatterPlot
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors

from generator.chartdata import CATEGORIES, CHART_KINDS, CHART_TITLE, SCATTER_POINTS, SCATTER_X_AXIS, SERIES, X_AXIS, Y_AXIS

SIZE = (900, 560)
FONT_PATH = Path(__file__).resolve().parents[2] / "fonts" / "LiberationSans-Regular.ttf"
PALETTE = [colors.HexColor("#2f6db3"), colors.HexColor("#d08a2e"), colors.HexColor("#3e9c6b"), colors.HexColor("#b5443b")]
DRAWING_SIZE = (400, 250)
RASTER_DPI = 200
SEED = 11


def chart_drawing(kind: str) -> Drawing:
    width, height = DRAWING_SIZE
    drawing = Drawing(width, height)
    drawing.add(String(width / 2, height - 16, CHART_TITLE, textAnchor="middle", fontName="Helvetica-Bold", fontSize=12))
    plot = dict(x=55, y=45, width=width - 80, height=height - 85)
    if kind == "pie":
        pie = Pie()
        pie.x, pie.y, pie.width, pie.height = width / 2 - 80, 20, 160, 160
        pie.data = SERIES["Revenue"]
        pie.labels = CATEGORIES
        for index, colour in enumerate(PALETTE):
            pie.slices[index].fillColor = colour
        drawing.add(pie)
        return drawing
    if kind == "scatter":
        chart = ScatterPlot()
        chart.data = [SCATTER_POINTS]
        chart.lines[0].strokeColor = PALETTE[0]
        chart.xLabel = SCATTER_X_AXIS
        chart.yLabel = Y_AXIS
        chart.lineLabelFormat = None
    elif kind == "line":
        chart = HorizontalLineChart()
        chart.data = [SERIES["Revenue"]]
        chart.categoryAxis.categoryNames = CATEGORIES
        chart.lines[0].strokeColor = PALETTE[0]
        chart.lines[0].strokeWidth = 2
        chart.valueAxis.valueMin = 0
    else:
        chart = VerticalBarChart()
        chart.data = [SERIES["Revenue"]] if kind == "bar" else [SERIES["Revenue"], SERIES["Costs"]]
        chart.categoryAxis.categoryNames = CATEGORIES
        if kind == "stacked-bar":
            chart.categoryAxis.style = "stacked"
        for index, colour in enumerate(PALETTE[: len(chart.data)]):
            chart.bars[index].fillColor = colour
        chart.valueAxis.valueMin = 0
    chart.x, chart.y, chart.width, chart.height = plot["x"], plot["y"], plot["width"], plot["height"]
    drawing.add(chart)
    if kind != "scatter":
        drawing.add(String(width / 2, 8, X_AXIS, textAnchor="middle", fontName="Helvetica", fontSize=10))
        drawing.add(String(plot["x"], plot["y"] + plot["height"] + 6, Y_AXIS, textAnchor="middle", fontName="Helvetica", fontSize=10))
    return drawing


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_PATH), size)


def photo() -> Image.Image:
    width, height = SIZE
    generator = numpy.random.default_rng(SEED)
    sky = numpy.linspace([110, 160, 225], [215, 230, 245], height)[:, None, :].repeat(width, axis=1)
    image = Image.fromarray(sky.astype(numpy.uint8))
    draw = ImageDraw.Draw(image)
    draw.ellipse([660, 70, 780, 190], fill=(250, 220, 120))
    for offset, shade in [(0, (70, 120, 70)), (90, (50, 95, 55)), (170, (35, 75, 40))]:
        points = [(x, height - 230 + offset + 40 * numpy.sin(x / 90 + offset)) for x in range(0, width + 20, 20)]
        draw.polygon(points + [(width, height), (0, height)], fill=shade)
    grain = generator.normal(0, 10, (height, width, 3))
    pixels = numpy.clip(numpy.array(image, dtype=float) + grain, 0, 255).astype(numpy.uint8)
    return Image.fromarray(pixels).filter(ImageFilter.GaussianBlur(1.2))


def diagram() -> Image.Image:
    image = Image.new("RGB", SIZE, "white")
    draw = ImageDraw.Draw(image)
    labels = ["Order", "Approve", "Ship"]
    for index, label in enumerate(labels):
        left = 60 + index * 290
        draw.rectangle([left, 220, left + 200, 340], outline="black", width=4, fill="#eef2f7")
        draw.text((left + 100, 280), label, fill="black", font=font(36), anchor="mm")
        if index < len(labels) - 1:
            draw.line([(left + 200, 280), (left + 290, 280)], fill="black", width=4)
            draw.polygon([(left + 290, 280), (left + 270, 268), (left + 270, 292)], fill="black")
    return image


def logo() -> Image.Image:
    image = Image.new("RGB", (700, 240), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse([20, 20, 220, 220], fill="#2f6db3")
    draw.polygon([(120, 50), (190, 180), (50, 180)], fill="white")
    draw.text((250, 120), "Example Co.", fill="#1f2a37", font=font(64), anchor="lm")
    return image


def icon() -> Image.Image:
    image = Image.new("RGB", (24, 24), "white")
    draw = ImageDraw.Draw(image)
    draw.polygon([(12, 2), (22, 21), (2, 21)], fill="#d08a2e")
    draw.rectangle([11, 8, 13, 15], fill="black")
    draw.rectangle([11, 17, 13, 19], fill="black")
    return image


def chart_image(kind: str) -> Image.Image:
    buffer = io.BytesIO()
    renderPM.drawToFile(chart_drawing(kind), buffer, fmt="PNG", dpi=RASTER_DPI)
    buffer.seek(0)
    return Image.open(buffer).convert("RGB")


def image_for(kind: str) -> Image.Image:
    if kind in CHART_KINDS:
        return chart_image(kind)
    return {"photo": photo, "diagram": diagram, "logo": logo, "icon": icon}[kind]()


def png_bytes(kind: str) -> io.BytesIO:
    buffer = io.BytesIO()
    image_for(kind).save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def aspect(kind: str) -> float:
    image = image_for(kind)
    return image.height / image.width
