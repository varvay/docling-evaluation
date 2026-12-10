from generator.common import ALL_FORMATS, REPORT_INTRO, REPORT_TITLE, TABLE_ONLY_FORMATS
from generator.model import Block, Case, Cell, Heading, PageStyle, ScanStyle, Table, Text, Title

LAYOUT_FORMATS = ["pdf", "image"]
FEATURE = "page"

SCRIPT_TEXT = {
    "latin": (
        REPORT_TITLE,
        REPORT_INTRO,
        "Regional Summary",
        "Each region reported its figures through the standard submission process before the quarterly deadline.",
    ),
    "latin-diacritics": (
        "Rapport trimestriel des opérations",
        "Ce rapport résume les données opérationnelles reçues à Zürich, São Paulo et Kraków au cours du dernier trimestre.",
        "Synthèse régionale",
        "Chaque région a transmis ses chiffres selon la procédure habituelle avant l'échéance.",
    ),
    "cyrillic": (
        "Квартальный операционный отчёт",
        "Этот отчёт обобщает операционные показатели всех региональных офисов за последний квартал.",
        "Региональная сводка",
        "Каждый регион представил свои данные в установленном порядке до конца квартала.",
    ),
    "greek": (
        "Τριμηνιαία έκθεση λειτουργιών",
        "Η έκθεση συνοψίζει τα λειτουργικά στοιχεία όλων των περιφερειακών γραφείων για το τελευταίο τρίμηνο.",
        "Περιφερειακή σύνοψη",
        "Κάθε περιφέρεια υπέβαλε τα στοιχεία της με την καθιερωμένη διαδικασία πριν από την προθεσμία.",
    ),
    "cjk": (
        "季度运营报告",
        "本报告总结了上一季度各地区办事处的运营数据。",
        "地区概况",
        "各地区均在季度截止日期前按标准流程提交了数据。",
    ),
    "arabic": (
        "تقرير العمليات الفصلي",
        "يلخص هذا التقرير البيانات التشغيلية لجميع المكاتب الإقليمية خلال الربع الأخير.",
        "ملخص إقليمي",
        "قدمت كل منطقة أرقامها وفق الإجراءات المعتادة قبل الموعد النهائي.",
    ),
    "devanagari": (
        "त्रैमासिक संचालन रिपोर्ट",
        "यह रिपोर्ट पिछली तिमाही में सभी क्षेत्रीय कार्यालयों के परिचालन आंकड़ों का सारांश प्रस्तुत करती है।",
        "क्षेत्रीय सारांश",
        "प्रत्येक क्षेत्र ने समय सीमा से पहले मानक प्रक्रिया के माध्यम से अपने आंकड़े जमा किए।",
    ),
}


def page_blocks(fmt: str, script: str = "latin") -> list[Block]:
    title, intro, heading, detail = SCRIPT_TEXT[script]
    if fmt in TABLE_ONLY_FORMATS:
        rows = [("Title", title), ("Summary", intro), ("Section", heading), ("Detail", detail)]
        cells = [Cell(0, 0, ["Field"], column_header=True), Cell(0, 1, ["Value"], column_header=True)]
        for row, (field, value) in enumerate(rows, start=1):
            cells += [Cell(row, 0, [field]), Cell(row, 1, [value])]
        return [Table(len(rows) + 1, 2, cells, under_test=True)]
    return [
        Title(title, under_test=True),
        Text(intro, under_test=True),
        Heading(heading, level=1, under_test=True),
        Text(detail, under_test=True),
        region_table(),
    ]


REGION_ROWS = [["Region", "Revenue", "Staff"], ["North", "1,240", "41"], ["South", "980", "58"], ["East", "1,105", "33"]]


def region_table() -> Table:
    cells = [Cell(r, c, [value], column_header=r == 0) for r, row in enumerate(REGION_ROWS) for c, value in enumerate(row)]
    return Table(len(REGION_ROWS), 3, cells, under_test=True)


def styled_cases(axis: str, levels: list[tuple[str, PageStyle, ScanStyle | None]], formats: list[str]) -> list[Case]:
    return [
        Case(FEATURE, axis, level, rank, fmt, page_blocks(fmt, page.script), page=page, scan=scan)
        for rank, (level, page, scan) in enumerate(levels)
        for fmt in formats
    ]


def source_axis() -> list[Case]:
    levels = [("born-digital", PageStyle(), None)] + [(f"scanned-{dpi}", PageStyle(), ScanStyle(dpi=dpi)) for dpi in [300, 200, 150, 100]]
    return styled_cases("source", levels, LAYOUT_FORMATS)


def skew_axis() -> list[Case]:
    levels = [(str(angle), PageStyle(), ScanStyle(skew=angle)) for angle in [0, 1, 3, 5, 10]]
    return styled_cases("skew", levels, LAYOUT_FORMATS)


def noise_axis() -> list[Case]:
    levels = [(noise, PageStyle(), ScanStyle(noise=noise)) for noise in ["none", "light", "heavy", "jpeg-30"]]
    return styled_cases("noise", levels, LAYOUT_FORMATS)


def rotation_axis() -> list[Case]:
    levels = [(str(angle), PageStyle(), ScanStyle(rotation=angle)) for angle in [0, 90, 180, 270]]
    return styled_cases("page-rotation", levels, LAYOUT_FORMATS)


def font_size_axis() -> list[Case]:
    levels = [(str(size), PageStyle(size=size), None) for size in [11, 8, 6, 4]]
    return styled_cases("font-size", levels, LAYOUT_FORMATS)


def font_style_axis() -> list[Case]:
    levels = [(font, PageStyle(font=font), None) for font in ["serif", "sans", "mono", "decorative"]]
    return styled_cases("font-style", levels, LAYOUT_FORMATS)


def script_axis() -> list[Case]:
    levels = [(script, PageStyle(script=script), None) for script in SCRIPT_TEXT]
    return styled_cases("script", levels, ALL_FORMATS)


def contrast_axis() -> list[Case]:
    levels = [(contrast, PageStyle(contrast=contrast), None) for contrast in ["black-on-white", "grey-on-white", "white-on-dark", "text-on-photo"]]
    return styled_cases("contrast", levels, LAYOUT_FORMATS)


def all_cases() -> list[Case]:
    return source_axis() + skew_axis() + noise_axis() + rotation_axis() + font_size_axis() + font_style_axis() + script_axis() + contrast_axis()
