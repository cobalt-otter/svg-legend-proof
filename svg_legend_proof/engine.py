"""Check explicitly mapped SVG series and their legend samples."""

from itertools import groupby
from math import dist, fsum, hypot
import xml.etree.ElementTree as ET

from ._path import validate_path
from .inventory import load_chart, text_content
from .svg import LINES, LOCAL, MARKERS, dash, gray, length, numbers, tag


def check_keys(obj, required, optional, where):
    if not isinstance(obj, dict) or not required.issubset(obj):
        raise ValueError(f"{where} requires {', '.join(sorted(required))}")
    extra = set(obj) - required - optional
    if extra:
        raise ValueError(f"{where}: unknown field {sorted(extra)[0]!r}")


def shape(chart, marker):
    for key in ("markerWidth", "markerHeight"):
        if length(marker.get(key, "3")) <= 0:
            raise ValueError(f"marker {key} must be positive")
    if "viewBox" in marker.attrib:
        bounds = numbers(marker.get("viewBox"))
        if len(bounds) != 4 or min(bounds[2:]) <= 0:
            raise ValueError("expected a positive marker viewBox")
    shapes = [child for child in marker if tag(child) not in {"title", "desc"}]
    if len(shapes) != 1 or tag(shapes[0]) not in {"circle", "rect", "polygon"}:
        raise ValueError("use one filled circle, rect or polygon per marker")
    child = shapes[0]
    if chart.styles[child].get("fill") == "none":
        raise ValueError("use a filled marker")
    kind = tag(child)
    if kind == "polygon":
        # Exporters may repeat points or subdivide straight edges.
        points = [p for p, _ in groupby(vertices(child, 3))]
        if points[-1] == points[0]:
            points.pop()
        corners = area = 0
        for i, (x, y) in enumerate(points):
            ax, ay = points[i - 1]
            bx, by = points[(i + 1) % len(points)]
            area += x * by - bx * y
            if (x - ax) * (by - y) != (y - ay) * (bx - x):
                corners += 1
        if corners < 3 or area == 0:
            raise ValueError("invalid marker polygon")
        return {3: "triangle", 4: "rect"}.get(corners, "polygon")
    keys = ("r",) if kind == "circle" else ("width", "height")
    dimensions = [length(child.get(key, "0")) for key in keys]
    if min(dimensions) <= 0:
        raise ValueError(f"marker {kind} must have positive dimensions")
    if kind == "rect":
        width, height = dimensions
        rx = length(child.get("rx", child.get("ry", "0")))
        ry = length(child.get("ry", child.get("rx", "0")))
        if min(rx, ry) < 0:
            raise ValueError("marker corner radii must be non-negative")
        if width == height and min(rx, ry) >= width / 2:
            return "circle"
    return kind


def vertices(el, minimum):
    coords = numbers(el.get("points", ""))
    if len(coords) % 2 or len(coords) < 2 * minimum:
        raise ValueError(f"{tag(el)} requires at least {minimum} coordinate pairs")
    return list(zip(coords[::2], coords[1::2]))


def mark_style(chart, el):
    return _inspect_mark(chart, el)[0]


def _inspect_mark(chart, el):
    """Return the declared style and whether the first dash fills the line."""
    style = chart.styles[el]
    kind = tag(el)
    if kind == "rect":
        if any(length(el.get(k, "0")) <= 0 for k in ("width", "height")):
            raise ValueError("mapped rect needs positive width and height in px")
        paint = style.get("fill", "#000000")
        if paint == "none":
            raise ValueError("mapped rect needs a solid fill")
        return ("bar", paint, "solid", "none"), False
    if kind not in LINES:
        raise ValueError("select a line, path, polyline or rect")
    paint = style.get("stroke", "none")
    if paint == "none" or length(style.get("stroke-width", "1")) <= 0:
        raise ValueError("mapped line needs a visible stroke")
    short = False
    pattern = style.get("stroke-dasharray", "none")
    normalized = dash(pattern)
    if kind == "line":
        span = hypot(*(length(el.get(k+"1", "0")) - length(el.get(k+"2", "0")) for k in "xy"))
        if span == 0:
            raise ValueError("mapped line has zero length")
    elif kind == "polyline":
        points = vertices(el, 2)
        span = fsum(dist(points[i - 1], points[i]) for i in range(1, len(points)))
        if span == 0:
            raise ValueError("mapped polyline has zero length")
    if kind in {"line", "polyline"} and normalized != "solid":
        if length(style.get("stroke-dashoffset", "0").removesuffix("%")) == 0:
            # Normalization can rotate the sequence. Read its actual first dash.
            short = span <= length(pattern.replace(",", " ").split()[0])
    if kind == "path":
        validate_path(el.get("d", ""))
    markers = set()
    for key in MARKERS:
        ref = style.get(key, "none")
        if ref == "none":
            continue
        if key == "marker-mid":
            if kind == "line" or kind == "polyline" and len(points) == 2:
                continue
            if kind == "path":
                raise ValueError("use marker-start or marker-end on paths")
        marker = chart.markers[LOCAL.fullmatch(ref)[1]]
        if marker not in chart.marker_shapes:
            chart.marker_shapes[marker] = shape(chart, marker)
        markers.add(chart.marker_shapes[marker])
    if len(markers) > 1:
        raise ValueError("use one marker shape per line")
    return ("line", paint, normalized, next(iter(markers), "none")), short


def describe(chart, item, used):
    check_keys(item, {"name", "marks", "legend"}, {"label"}, "series entry")
    name, refs = item["name"], item["marks"]
    if not isinstance(name, str) or not name.strip() or name != name.strip() or len(name) > 200:
        raise ValueError("series name must be a trimmed string of 1–200 characters")
    if not name.isprintable():
        raise ValueError("series names must contain printable characters only")
    if not isinstance(refs, list) or not refs:
        raise ValueError(f"{name}: marks must be a nonempty list of references")

    def resolve(ref):
        if not isinstance(ref, str) or ref not in chart.refs:
            raise ValueError(f"{name}: unknown reference {ref!r}; check --list")
        el = chart.refs[ref]
        if el in used:
            raise ValueError(f"{name}: reused reference {ref!r}; each mark, legend and label must be distinct")
        used.add(el)
        return el

    def inspect(ref):
        try:
            return _inspect_mark(chart, resolve(ref))
        except ValueError as exc:
            raise ValueError(f"{name}, {ref!r}: {exc}") from exc

    first, short = inspect(refs[0])
    for ref in refs[1:]:
        style, too_short = inspect(ref)
        if style != first:
            raise ValueError(f"{name}: marks differ in kind, paint, dash or marker")
        short |= too_short
    key, key_short = inspect(item["legend"])
    if first[0] == "bar" and key[0] != "bar":
        raise ValueError(f"{name}: bar series need a rectangular legend sample")
    if "label" in item:
        label = resolve(item["label"])
        if tag(label) != "text" or text_content(label) != " ".join(name.split()):
            raise ValueError(f"{name}: direct label must be a text element matching the series name")
        for el in label.iter():
            style = chart.styles[el]
            if style.get("fill") == "none" or length(style.get("font-size", "16")) <= 0:
                raise ValueError(f"{name}: direct label must have visible text")
    fields = ["color", "dash", "marker"]
    flags = {}
    if short:
        flags["short_dash"] = True
    if key_short:
        flags["legend_short_dash"] = True
    return {**item, "kind": first[0], "label": item.get("label"),
            **flags,
            **dict(zip(fields, first[1:])), "gray": gray(first[1]),
            **{"legend_" + k: v for k, v in zip(fields, key[1:])},
            "legend_kind": "swatch" if key[0] == "bar" else "line",
            "legend_gray": gray(key[1]),
            "mismatches": [k for i, k in enumerate(fields, 1)
                           if first[i] != key[i] or (k == "dash" and short != key_short)]}


def compare(a, b, threshold):
    delta = abs(a["gray"] - b["gray"])
    legend_delta = abs(a["legend_gray"] - b["legend_gray"])
    cues = [field for field in ("dash", "marker") if a[field] != b[field]
            and all(field not in s["mismatches"] for s in (a, b))]
    if "dash" in cues and any(s.get("short_dash") or s.get("legend_short_dash") for s in (a, b)):
        cues.remove("dash")
    if a["label"] and b["label"]:
        cues.append("label")
    return {"a": a["name"], "b": b["name"], "delta": delta,
            "legend_delta": legend_delta, "cues": cues,
            "warning": min(delta, legend_delta) <= threshold and not cues}


def analyze(path, mapping):
    report, color, gray_image = analyze_chart(load_chart(path), path.name, mapping)
    return report, ET.tostring(color, encoding="unicode"), ET.tostring(gray_image, encoding="unicode")


def analyze_chart(chart, source, mapping):
    """Return the report and two SVG trees. The color tree belongs to chart."""
    check_keys(mapping, {"series"}, {"threshold", "pairs"}, "map")
    threshold = mapping.get("threshold", 12)
    if type(threshold) is not int or not 0 <= threshold <= 255:
        raise ValueError("threshold must be an integer between 0 and 255")
    entries = mapping["series"]
    if not isinstance(entries, list) or not 2 <= len(entries) <= 200:
        raise ValueError("map must contain 2–200 series")
    used = set()
    series = [describe(chart, item, used) for item in entries]
    lookup = {s["name"]: s for s in series}
    if len({" ".join(n.split()) for n in lookup}) != len(series):
        raise ValueError("series names must be unique")
    names = list(lookup)
    pairs = mapping.get("pairs", [[a, b] for a, b in zip(names, names[1:])])
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 2000:
        raise ValueError("pairs must contain 1–2,000 adjacent pairs")
    checked = set()
    comparisons = []
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2 or not all(
                isinstance(name, str) and name in lookup for name in pair):
            raise ValueError(f"expected a pair of known series names, got {pair!r}")
        key = frozenset(pair)
        if len(key) < 2 or key in checked:
            raise ValueError(f"self or duplicate pair {pair!r}")
        checked.add(key)
        comparisons.append(compare(lookup[pair[0]], lookup[pair[1]], threshold))
    count = sum(p["warning"] for p in comparisons) + sum(bool(s["mismatches"]) for s in series)
    report = {"source": source, "threshold": threshold, "series": series,
              "pairs": comparisons, "warning_count": count}
    return report, *chart.images()
