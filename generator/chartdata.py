CHART_KINDS = {"bar", "line", "pie", "stacked-bar", "scatter"}
CHART_TITLE = "Revenue by region (EUR m)"
X_AXIS = "Region"
Y_AXIS = "Revenue"
SCATTER_X_AXIS = "Staff (hundreds)"
CATEGORIES = ["North", "South", "East", "West"]
SERIES = {"Revenue": [42, 68, 55, 81], "Costs": [30, 41, 38, 52]}
SCATTER_POINTS = [(12, 42), (18, 68), (15, 55), (24, 81), (9, 30)]


def axes(kind: str) -> list[str]:
    if kind == "pie":
        return list(CATEGORIES)
    if kind == "scatter":
        return [SCATTER_X_AXIS, Y_AXIS]
    return [X_AXIS, Y_AXIS]


def values(kind: str) -> list[float]:
    if kind == "scatter":
        return [coordinate for point in SCATTER_POINTS for coordinate in point]
    if kind == "stacked-bar":
        return SERIES["Revenue"] + SERIES["Costs"]
    return list(SERIES["Revenue"])


def table_rows(kind: str) -> list[list[str]]:
    if kind == "scatter":
        return [["Staff", "Revenue"]] + [[str(x), str(y)] for x, y in SCATTER_POINTS]
    names = ["Revenue", "Costs"] if kind == "stacked-bar" else ["Revenue"]
    return [["Region"] + names] + [[category] + [str(SERIES[name][index]) for name in names] for index, category in enumerate(CATEGORIES)]
