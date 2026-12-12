"""Shared SVG loading and addressable-element inventory."""

import re

from .svg import Chart, LINES, NUMBER, tag


def read_file(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name}: file exceeds {limit} bytes")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path.name}: save this file as UTF-8 (invalid byte at offset {exc.start})") from exc


def load_chart(path):
    return Chart(read_file(path, 4 * 1024 * 1024))


def text_content(el):
    def collect(node):
        yield node.text or ""
        for child in node:
            if tag(child) == "tspan":
                yield from collect(child)
            yield child.tail or ""
    return " ".join("".join(collect(el)).split())


def position(el):
    if tag(el) == "line":
        return f"{el.get('x1', '0')}, {el.get('y1', '0')}"
    if tag(el) in {"polyline", "path"}:
        data = el.get("points", el.get("d", ""))
        return ", ".join(re.findall(NUMBER, data[:100])[:2])
    return f"{el.get('x', '0')}, {el.get('y', '0')}"


def inventory(path):
    return rows_for(load_chart(path))


def rows_for(chart):
    """List positions from the exact chart that the guide will analyze."""
    rows = []
    for i, (_, el) in enumerate(chart.candidates, 1):
        style = chart.styles[el]
        paint = style.get("stroke", "none") if tag(el) in LINES else style.get("fill", "#000000")
        rows.append({"ref": f"@{i}", "id": el.get("id"), "tag": tag(el),
                     "text": text_content(el) if tag(el) == "text" else "",
                     "color": None if paint == "none" else paint,
                     "position": position(el)})
    return rows
