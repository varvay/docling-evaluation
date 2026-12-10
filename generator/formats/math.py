import io

import latex2mathml.converter
import ziamath
from reportlab.graphics import renderPM
from reportlab.graphics.shapes import Drawing
from svglib.svglib import svg2rlg

ziamath.config.svg2 = False

FORMULAS = {
    "a-plus-b": r"a + b",
    "fraction": r"\frac{a + b}{c}",
    "sum-integral": r"\sum_{i=1}^{n} x_i = \int_0^1 f(t)\,dt",
    "matrix": r"A = \begin{bmatrix} 1 & 2 \\ 3 & 4 \end{bmatrix}",
    "aligned": r"\begin{aligned} x &= a + b \\ y &= c - d \end{aligned}",
}
POINT_SIZE = 20
RASTER_DPI = 300


def drawing(latex: str, size: float = POINT_SIZE) -> Drawing:
    return svg2rlg(io.StringIO(ziamath.Latex(latex, size=size).svg()))


def png(latex: str, size: float = POINT_SIZE) -> io.BytesIO:
    buffer = io.BytesIO()
    renderPM.drawToFile(drawing(latex, size), buffer, fmt="PNG", dpi=RASTER_DPI)
    buffer.seek(0)
    return buffer


def mathml(latex: str, display: bool) -> str:
    return latex2mathml.converter.convert(latex, display="block" if display else "inline")


def run(text: str) -> str:
    return f"<m:r><m:t xml:space=\"preserve\">{text}</m:t></m:r>"


def element(content: str) -> str:
    return f"<m:e>{content}</m:e>"


def nary(symbol: str, lower: str, upper: str, body: str) -> str:
    return (
        f'<m:nary><m:naryPr><m:chr m:val="{symbol}"/></m:naryPr>'
        f"<m:sub>{run(lower)}</m:sub><m:sup>{run(upper)}</m:sup>{element(body)}</m:nary>"
    )


OMML = {
    FORMULAS["a-plus-b"]: run("a+b"),
    FORMULAS["fraction"]: f"<m:f><m:num>{run('a+b')}</m:num><m:den>{run('c')}</m:den></m:f>",
    FORMULAS["sum-integral"]: (
        nary("∑", "i=1", "n", f"<m:sSub><m:e>{run('x')}</m:e><m:sub>{run('i')}</m:sub></m:sSub>")
        + run("=")
        + nary("∫", "0", "1", run("f(t) dt"))
    ),
    FORMULAS["matrix"]: (
        run("A=")
        + '<m:d><m:dPr><m:begChr m:val="["/><m:endChr m:val="]"/></m:dPr><m:e><m:m>'
        + f"<m:mr>{element(run('1'))}{element(run('2'))}</m:mr><m:mr>{element(run('3'))}{element(run('4'))}</m:mr>"
        + "</m:m></m:e></m:d>"
    ),
    FORMULAS["aligned"]: f"<m:eqArr>{element(run('x') + run('&amp;=a+b'))}{element(run('y') + run('&amp;=c−d'))}</m:eqArr>",
}


def omml(latex: str) -> str:
    return f"<m:oMath>{OMML[latex]}</m:oMath>"
