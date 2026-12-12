"""A deliberately small, static SVG subset for inspection and re-serialization."""

import copy
import re
import xml.etree.ElementTree as ET

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
LINES = {"line", "polyline", "path"}
CANDIDATES = LINES | {"rect", "text"}
TAGS = CANDIDATES | {"svg", "g", "title", "desc", "defs", "marker",
                     "circle", "polygon", "ellipse", "tspan"}
MARKERS = {"marker-start", "marker-mid", "marker-end"}
PRESENTATION = MARKERS | {
    "stroke", "fill", "stroke-dasharray", "stroke-width", "stroke-linecap",
    "stroke-linejoin", "stroke-dashoffset", "stroke-miterlimit", "fill-rule",
    "font-size", "font-weight", "font-family", "font-style", "text-anchor",
    "dominant-baseline", "alignment-baseline", "letter-spacing",
    "opacity", "fill-opacity", "stroke-opacity", "display", "visibility",
    "color", "shape-rendering", "vector-effect",
}
ATTRS = PRESENTATION | {
    "id", "class", "x", "y", "dx", "dy", "x1", "x2", "y1", "y2", "cx",
    "cy", "r", "rx", "ry", "width", "height", "viewBox", "preserveAspectRatio",
    "transform", "d", "points", "version", "markerWidth", "markerHeight",
    "refX", "refY", "orient", "markerUnits", "role", "aria-label",
    "aria-labelledby", "aria-describedby", "aria-hidden",
    "{http://www.w3.org/XML/1998/namespace}space",
}
NAMES = dict(zip(
    "black silver gray white maroon red purple fuchsia green lime olive yellow "
    "navy blue teal aqua orange pink brown cyan magenta grey lightgray lightgrey "
    "darkgray darkgrey steelblue tomato gold coral rebeccapurple".split(),
    "000000 c0c0c0 808080 ffffff 800000 ff0000 800080 ff00ff 008000 00ff00 "
    "808000 ffff00 000080 0000ff 008080 00ffff ffa500 ffc0cb a52a2a 00ffff "
    "ff00ff 808080 d3d3d3 d3d3d3 a9a9a9 a9a9a9 4682b4 ff6347 ffd700 ff7f50 "
    "663399".split()))
NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
IDENT = r"[a-zA-Z_0-9][a-zA-Z_0-9.:-]*"
LOCAL = re.compile(r"url\(#(" + IDENT + r")\)")


def color(value):
    value = value.lower()
    if value == "none":
        return value
    if value in NAMES:
        return "#" + NAMES[value]
    if re.fullmatch("#[0-9a-f]{3}", value):
        return "#" + "".join(c * 2 for c in value[1:])
    if re.fullmatch("#[0-9a-f]{6}", value):
        return value
    rgb = re.fullmatch(r"rgb\(\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*\)", value)
    if rgb and max(map(int, rgb.groups())) <= 255:
        return "#" + "".join(f"{int(c):02x}" for c in rgb.groups())
    raise ValueError(f"unsupported paint {value[:60]!r}; use solid #rrggbb or rgb(r,g,b)")


def gray(paint):
    r, g, b = bytes.fromhex(paint[1:])
    return round(0.2126 * r + 0.7152 * g + 0.0722 * b)


def number(value):
    if not re.fullmatch(NUMBER, value) or abs(float(value)) > 1e8:
        raise ValueError(f"expected a finite number, got {value[:60]!r}")
    return float(value)


def numbers(value):
    return [number(s) for s in re.split(r"\s*,\s*|\s+", value.strip())]


def length(value):
    return number(value.removesuffix("px"))


def dash(value):
    if value == "none":
        return "solid"
    seq = [length(s) for s in re.split(r"\s*,\s*|\s+", value)]
    if min(seq) < 0 or len(seq) > 128:
        raise ValueError("use up to 128 non-negative dash lengths")
    if not any(seq):
        return "solid"
    if len(seq) % 2:
        seq *= 2
    if not any(seq[1::2]):
        return "solid"
    if not all(seq):
        raise ValueError("zero-length dash segments are unsupported")
    # Odd arrays repeat twice. Ignore repeated cycles and phase shifts.
    for size in range(2, len(seq) + 1, 2):
        if seq == seq[:size] * (len(seq) // size):
            seq = seq[:size]
            break
    seq = min(seq[i:] + seq[:i] for i in range(0, len(seq), 2))
    return " ".join(f"{n:.12g}" for n in seq)


def normalize(el):
    """Flatten inline declarations and allow only inert attribute values."""
    attrs = el.attrib
    for item in attrs.pop("style", "").split(";"):
        if not item.strip():
            continue
        key, sep, value = item.partition(":")
        key = key.strip().lower()
        if not sep or key not in PRESENTATION:
            raise ValueError(f"unsupported style {key[:60]!r}")
        attrs[key] = value.strip()
    for key, raw in list(attrs.items()):
        val = raw.strip()
        if key.startswith("data-"):
            del attrs[key]
            continue
        if key.lower().startswith("on") or key not in ATTRS:
            raise ValueError(f"unsupported attribute {key[:60]!r}")
        if key in PRESENTATION | {"id", "transform"} and len(val) > 1024:
            raise ValueError(f"{key} exceeds 1024 characters")
        if key in {"stroke", "fill", "color"}:
            attrs[key] = color(val)
        elif key in MARKERS:
            if val != "none" and not LOCAL.fullmatch(val):
                raise ValueError("only local marker references url(#id) are allowed")
        elif key.endswith("opacity"):
            if number(val) != 1:
                raise ValueError(f"{key} must be 1; transparency is unsupported")
        elif ((key == "visibility" and val != "visible") or
              (key == "display" and val != "inline")):
            raise ValueError("hidden elements are unsupported")
        elif key == "id" and (val != raw or not re.fullmatch(IDENT, val)):
            raise ValueError(f"unsupported id {raw[:60]!r}")
        elif key == "stroke-dasharray":
            dash(val)
        elif key in {"stroke-width", "font-size"}:
            if length(val) < 0:
                raise ValueError(f"negative {key}")
        elif key == "transform":
            transforms(val)
        elif key not in {"aria-label", "aria-labelledby", "aria-describedby"}:
            if not re.fullmatch(r"""[\w\s.,+%\-'"#]+""", val):
                raise ValueError(f"unsupported value for {key}")
        if key not in {"stroke", "fill", "color"}:
            attrs[key] = val


def transforms(value):
    counts = {"matrix": (6,), "translate": (1, 2), "rotate": (1, 3),
              "scale": (1, 2), "skewX": (1,), "skewY": (1,)}
    rest = value
    while rest:
        match = re.match(r"([A-Za-z]+)\(([^()]*)\)[,\s]*", rest)
        if not match:
            raise ValueError("invalid SVG transform")
        name, args = match.groups()
        nums = numbers(args)
        if len(nums) not in counts.get(name, ()):
            raise ValueError(f"invalid transform {name}")
        if ((name == "scale" and 0 in nums) or
                (name == "matrix" and nums[0]*nums[3] == nums[1]*nums[2])):
            raise ValueError("transform collapses geometry")
        rest = rest[match.end():]


def tag(el):
    return el.tag.rsplit("}", 1)[-1]


def viewport(root):
    if "viewBox" in root.attrib:
        bounds = numbers(root.get("viewBox"))
        if len(bounds) != 4 or min(bounds[2:]) <= 0:
            raise ValueError("expected a positive viewBox")
    else:
        width, height = root.get("width"), root.get("height")
        if not width or not height or min(length(width), length(height)) <= 0:
            raise ValueError("provide viewBox or positive dimensions in pixels")
        root.set("viewBox", f"0 0 {length(width):.15g} {length(height):.15g}")
    for key in ("width", "height"):
        if key in root.attrib and length(root.get(key).removesuffix("%")) <= 0:
            raise ValueError(f"invalid SVG {key}")


class Chart:
    def __init__(self, source):
        # Require decoded UTF-8 before scanning for declarations. ElementTree
        # would otherwise also accept UTF-16, defeating byte-level checks.
        if "\0" in source:
            raise ValueError("expected UTF-8 SVG without NUL characters")
        source = source.lstrip("\ufeff").strip()
        source = re.sub(r"^<\?xml\s+[^?]*\?>", "", source, count=1)
        if re.search(r"<!\s*(DOCTYPE|ENTITY)|<\?", source, re.I):
            raise ValueError("DTDs, entities and processing instructions are unsupported")
        try:
            self.root = ET.fromstring(source)
        except ET.ParseError as exc:
            raise ValueError(f"invalid SVG XML: {exc}") from exc
        if self.root.tag not in {"svg", f"{{{NS}}}svg"}:
            raise ValueError("expected an SVG root")
        self.ids = {}
        self.styles = {}
        self.refs = {}
        self.candidates = []
        self.markers = {}
        self.marker_shapes = {}
        self._walk(self.root, {}, 0, False)
        viewport(self.root)
        for el in self.styles:
            for attr in MARKERS:
                ref = el.get(attr, "none")
                if ref != "none" and LOCAL.fullmatch(ref)[1] not in self.markers:
                    raise ValueError(f"missing marker definition {ref}")

    def _walk(self, el, inherited, depth, definition):
        if depth > 48 or len(self.styles) >= 15000:
            raise ValueError("SVG exceeds 48 levels or 15,000 elements")
        kind = tag(el)
        if el.tag not in {kind, f"{{{NS}}}{kind}"} or kind not in TAGS or (kind == "svg" and depth):
            raise ValueError(f"unsupported element <{kind[:60]}>; export a plain SVG "
                             "with inline solid colors and no scripts or stylesheets")
        el.tag = f"{{{NS}}}{kind}"
        normalize(el)
        ident = el.get("id")
        if ident:
            if ident in self.ids:
                raise ValueError(f"duplicate id {ident!r}")
            self.ids[ident] = el
        style = inherited.copy()
        style.update({k: v for k, v in el.attrib.items() if k in PRESENTATION})
        self.styles[el] = style
        definition = definition or kind in {"defs", "marker"}
        if definition and any(style.get(k, "none") != "none" for k in MARKERS):
            raise ValueError("nested marker references are unsupported")
        if kind == "marker":
            if not ident:
                raise ValueError("marker requires an id")
            self.markers[ident] = el
        if kind in CANDIDATES and not definition:
            index = f"@{len(self.candidates)+1}"
            self.refs[index] = el
            if ident:
                self.refs[ident] = el
            self.candidates.append((ident or index, el))
        for child in el:
            if tag(child) not in {"title", "desc"} and not (
                kind in {"svg", "g", "defs", "marker"} or
                (kind in {"text", "tspan"} and tag(child) == "tspan")
            ):
                raise ValueError(f"unsupported child of <{kind}>")
            self._walk(child, style, depth + 1, definition)

    def images(self):
        gray_root = copy.deepcopy(self.root)
        for el in gray_root.iter():
            for prop in ("stroke", "fill", "color"):
                paint = el.get(prop, "none")
                if paint != "none":
                    el.set(prop, "#" + f"{gray(paint):02x}" * 3)
        return self.root, gray_root
