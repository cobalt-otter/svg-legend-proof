"""Offline, bilingual presentation of evidence from the SVG checker."""

from base64 import b64encode
from copy import deepcopy
from html import escape
import re
import xml.etree.ElementTree as ET

from .svg import ATTRS, LOCAL, MARKERS, NS, PRESENTATION, TAGS, tag


def _e(value):
    return escape(str(value))


def _check_panel(root):
    """Defense in depth for callers that pass unvalidated trees to render()."""
    for element in root.iter():
        kind = tag(element)
        if element.tag not in {kind, f"{{{NS}}}{kind}"} or kind not in TAGS:
            raise ValueError(f"unsupported element <{kind[:60]}> in chart")
        for key, value in element.attrib.items():
            if key not in ATTRS or key.lower().startswith("on"):
                raise ValueError(f"unsupported attribute {key[:60]!r} in chart")
            if key in MARKERS:
                if value != "none" and not LOCAL.fullmatch(value):
                    raise ValueError("only local marker references url(#id) are allowed")
            elif key in PRESENTATION and "url(" in value.lower():
                raise ValueError("external or non-marker url() paint is unsupported")


def _panel(svg, prefix):
    """Scope local IDs (including marker references) to one chart."""
    if isinstance(svg, ET.Element):
        root = deepcopy(svg)
    else:
        text = svg.lstrip("\ufeff").strip()
        text = re.sub(r"^<\?xml\s+[^?]*\?>", "", text, count=1)
        if "\0" in text or re.search(r"<!\s*(DOCTYPE|ENTITY)|<\?", text, re.I):
            raise ValueError("DTDs, entities and processing instructions are unsupported")
        root = ET.fromstring(text)
    _check_panel(root)
    _, _, width, height = map(float, re.split(r"[\s,]+", root.attrib["viewBox"].strip()))
    for element in root.iter():
        if "id" in element.attrib:
            element.set("id", prefix + element.get("id"))
        for key, value in element.items():
            if key in {"aria-labelledby", "aria-describedby"}:
                element.set(key, " ".join(prefix + name for name in value.split()))
            elif key in {"marker-start", "marker-mid", "marker-end"}:
                element.set(key, value.replace("url(#", "url(#" + prefix))
    return root, min(760, 560 * height / width)


def _comparison(color_svg, gray_svg):
    color, ch = _panel(color_svg, "color-")
    gray, gh = _panel(gray_svg, "gray-")
    h = round(max(1, ch, gh), 3)
    height = h + 126
    panels = []
    for chart, x, heading in ((color, 26, "Color  /  彩色"), (gray, 614, "Grayscale  /  灰度")):
        chart.attrib.update(x=str(x), y="64", width="560", height=str(h),
                            preserveAspectRatio="xMidYMid meet", overflow="hidden")
        panels.append(f"""
  <text fill="#1c3246" font-family="Arial, sans-serif" x="{x}" y="41" font-size="21" font-weight="bold">{heading}</text>
  <rect x="{x - 1}" y="63" width="562" height="{h + 2}" fill="white" stroke="#cbd4dc"/>
  {ET.tostring(chart, encoding='unicode')}""")
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}"
     width="1200" height="{height}">
  <title>Color and estimated grayscale / 彩色与估算灰度对照</title>
  <rect width="1200" height="{height}" fill="#f5f7f9"/>
  <g>{''.join(panels)}
  <text fill="#1c3246" font-family="Arial, sans-serif" x="26" y="{height - 24}" font-size="16">Match each series to its key.  /  请逐项核对数据和图例。</text>
  <text fill="#1c3246" font-family="Arial, sans-serif" x="614" y="{height - 24}" font-size="16">Estimate only. Check a printed copy.  /  灰度为估算，请打样核对。</text>
  </g>
</svg>"""
    return svg, height


_CUES = {"color": "color 颜色", "dash": "dash pattern 线型",
         "marker": "marker 标记", "label": "direct label 直接标注"}


def _terms(items):
    return ", ".join(_CUES.get(item, _e(item)) for item in items)


def _pair(pair):
    if pair["warning"]:
        result = '<strong class="alert">Close grays, no matching cue / 灰度接近且无匹配的辅助区分</strong>'
    elif pair["cues"]:
        result = _terms(pair["cues"])
    else:
        result = "Above threshold / 超出阈值"
    return f"""<tr><th scope="row">{_e(pair['a'])} ↔ {_e(pair['b'])}</th>
      <td data-label="Chart gap / 图中差值">{_e(pair['delta'])}</td>
      <td data-label="Key gap / 图例差值">{_e(pair['legend_delta'])}</td>
      <td data-label="Finding / 结果">{result}</td></tr>"""


def _sample(series, prefix):
    color = series[prefix + "color"]
    gray = series[prefix + "gray"]
    swatches = ""
    if re.fullmatch(r"#[0-9a-fA-F]{6}", color) and isinstance(gray, int) and 0 <= gray <= 255:
        swatches = (f'<i style="background:{color}"></i>'
                    f'<i style="background:#{gray:02x}{gray:02x}{gray:02x}"></i> ')
    tone = f"{swatches}<code>{_e(color)}</code> → {_e(gray)}"
    if series["kind"] == "bar":
        return tone
    if prefix and series.get("legend_kind") == "swatch":
        return f"{tone}<br><small>Swatch 色块</small>"
    dash = series[prefix + "dash"]
    marker = series[prefix + "marker"]
    style = "solid 实线" if dash == "solid" else "dash 虚线 " + _e(dash)
    if series.get(prefix + "short_dash"):
        style += ' <strong class="alert">(no visible gap / 看不到间隔)</strong>'
    shape = "no marker 无标记" if marker == "none" else "marker 标记 " + _e(marker)
    return f"""{tone}<br>
          <small>{style} · {shape}</small>"""


def _reference(value):
    return ("" if str(value).startswith("@") else "#") + _e(value)


def _series(series):
    label = _reference(series["label"]) if series["label"] else "—"
    ids = ", ".join(map(_reference, series["marks"]))
    refs = f"<code>{ids}</code>"
    if len(ids) > 72:
        count = len(series["marks"])
        refs = (f"<details><summary>References / 图形编号 ({count})</summary>"
                f"{refs}</details>")
    mismatch = _terms(series["mismatches"])
    result = (f'<strong class="alert">Mismatch / 不符<br>{mismatch}</strong>'
              if mismatch else "Match / 一致")
    kind = "Line 折线" if series["kind"] == "line" else "Bar 柱形"
    return f"""<tr><th scope="row">{_e(series['name'])}<br><small>{kind}</small></th>
      <td data-label="Chart / 图中"><div>{refs}</div>{_sample(series, '')}</td>
      <td data-label="Key / 图例"><code>{_reference(series['legend'])}</code><br>{_sample(series, 'legend_')}</td>
      <td data-label="Label / 直接标注">{label}</td>
      <td data-label="Key check / 图例核对">{result}</td></tr>"""


_STYLE = """
*{box-sizing:border-box}
body{font:16px/1.5 system-ui,sans-serif;color:#192f44;margin:0 auto;padding:1.5rem 4%;max-width:1296px;overflow-wrap:anywhere}
header,nav,fieldset{display:flex;align-items:center;flex-wrap:wrap}
header{justify-content:space-between;gap:.25rem 1rem;border-top:4px solid #192f44;padding-top:.8rem}
h1,h2,p,figure,fieldset{margin:0}h1{font-size:clamp(1.25rem,4vw,1.8rem)}h2{font-size:1.25rem;margin-bottom:.55em}
h2:focus{outline:none}section{margin-top:1.6em;scroll-margin-top:1rem}
header strong{font-size:1.15rem}code{font-size:.9em}small,p{color:#445769}small{font-weight:400}
nav{gap:.3em 1.25em;margin:.5em 0}
a,summary{color:#005b72;text-underline-offset:3px}nav a,summary{padding:.4em 0}
summary,label,input{cursor:pointer}
:focus-visible{outline:3px solid #006986;outline-offset:3px}
.alert{color:#953200}
aside{padding:.8em 1em;border-left:4px solid #ad450b;background:#fff6ef;margin:0 0 1.2em}
aside p{color:#592a14}aside p+p{margin-top:.5em}
fieldset{margin:.5em 0;padding:0;min-width:0;gap:.4em 1em;border:none}
legend{position:absolute;clip-path:inset(50%)}
fieldset label{display:flex;align-items:center;gap:.35em;padding:.35rem 0}
input{margin:0;accent-color:#005b72;width:1.05rem;height:1.05rem}
input:checked+span{font-weight:650;text-decoration:underline;text-underline-offset:.25rem}
img{display:block;width:100%;height:auto}
figure:has(#color:checked) img,figure:has(#gray:checked) img{aspect-ratio:var(--half);object-fit:cover;object-position:left}
figure:has(#gray:checked) img{object-position:right}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:.94rem;margin-top:.8em}
td,th{padding:.72em;text-align:left;vertical-align:top;border-bottom:1px solid #d5dde4}
thead{background:#edf2f6}
i{display:inline-block;width:.85em;height:.85em;outline:1px solid #8394a5;margin-right:3px}
footer{margin-top:1.5em;border-top:2px solid #192f44;padding-top:1em;font-size:.93rem}
footer p+p{margin-top:.55em}
@media screen and (max-width:760px){
 body{padding:1rem 4%}nav{gap:.2em .9em}fieldset,nav{font-size:.9rem}
 table,tbody,tr,th,td{display:block;width:100%}
 thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
 tr{margin-bottom:1rem}th{background:#edf2f6}
 td{padding:.5rem .25rem .5rem 40%;position:relative;min-height:3rem}
 td::before{content:attr(data-label);position:absolute;left:.25rem;top:.5rem;width:37%;font-size:.85em;color:#445769}
}
@media print{
 body{font-size:10pt;margin:0;padding:0}table{font-size:9pt}nav,fieldset{display:none}
 figure img{aspect-ratio:auto!important;object-fit:contain!important}
 tr,img,aside{break-inside:avoid}h2{break-after:avoid}
}
"""


def _advice(report):
    tips = []
    mismatch = [s for s in report["series"] if s["mismatches"]]
    if mismatch:
        names = ", ".join(_e(s["name"]) for s in mismatch[:3])
        if len(mismatch) > 3:
            names += " …"
        tips.append(f"<b>{names}</b> · Match the legend to the plotted series."
                    " / 请把图例样式改为与数据一致。")
    if any(s.get("short_dash") or s.get("legend_short_dash") for s in report["series"]):
        tips.append("Lengthen the short line or shorten the dash to show a gap."
                    " / 请加长短线或缩短虚线段，让间隔可见。")
    close = [p for p in report["pairs"] if p["warning"]]
    if close:
        first = close[0]
        names = f"<b>{_e(first['a'])} ↔ {_e(first['b'])}</b>"
        if all(s["kind"] == "bar" for s in report["series"]):
            advice = "Label bars directly or vary their gray levels. / 请在柱旁直接标注系列名，或拉开灰度差。"
        else:
            advice = ("Add direct labels or use different line styles in both chart and key."
                      " / 请直接标注系列名，或在图中和图例中同步使用不同线型。")
        tips.append(f"{names} · {advice}")
    return "<aside>" + "".join(f"<p>{t}</p>" for t in tips) + "</aside>" if tips else ""


def render(report, color_svg, gray_svg):
    """Return standalone SVG and HTML strings. Charts must already be validated."""
    svg, height = _comparison(color_svg, gray_svg)
    uri = b64encode(svg.encode("utf-8")).decode("ascii")
    count = report["warning_count"]
    status = "alert" if count else ""
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>{_e(report['source'])} · Grayscale check / 灰度核对</title>
<style>{_STYLE}</style></head><body>
<header><h1>Grayscale check / 灰度核对</h1>
<strong class="{status}">Warnings / 警示 · {_e(count)}</strong></header>
<code>{_e(report['source'])}</code>
<nav aria-label="Report sections / 报告章节">
<a href="#chart">Chart / 对照</a><a href="#pairs">Pairs / 组合</a><a href="#keys">Legend / 图例</a></nav>
{_advice(report)}
<main>
<figure id="chart" tabindex="-1" style="--half:600 / {height}">
<fieldset><legend>Chart view / 查看方式</legend>
<label><input type="radio" name="view" id="both" checked><span>Both / 并排</span></label>
<label><input type="radio" name="view" id="color"><span>Color / 彩色</span></label>
<label><input type="radio" name="view" id="gray"><span>Gray / 灰度</span></label></fieldset>
<img src="data:image/svg+xml;base64,{uri}" alt="Color and estimated grayscale / 彩色与估算灰度对照">
</figure>
<section aria-labelledby="pairs"><h2 id="pairs" tabindex="-1">Selected pairs / 指定组合</h2>
<p>Gray runs from 0 (black) to 255 (white). A gap ≤ {_e(report['threshold'])} in the chart or key counts as close.
<br>灰度从 0（黑）到 255（白）。图中或图例中的差值 ≤ {_e(report['threshold'])} 视为接近。</p>
<table aria-labelledby="pairs"><thead><tr><th scope="col">Pair / 组合</th><th scope="col">Chart gap / 图中差值</th>
<th scope="col">Key gap / 图例差值</th><th scope="col">Finding / 结果</th></tr></thead>
<tbody>{''.join(map(_pair, report['pairs']))}</tbody></table></section>
<section aria-labelledby="keys"><h2 id="keys" tabindex="-1">Series and keys / 系列与图例</h2>
<table aria-labelledby="keys"><thead><tr><th scope="col">Series / 系列</th><th scope="col">Chart / 图中</th>
<th scope="col">Key / 图例</th><th scope="col">Label / 直接标注</th><th scope="col">Key check / 图例核对</th></tr></thead>
<tbody>{''.join(map(_series, report['series']))}</tbody></table></section>
</main>
<footer><p>Pairs follow the map. Check adjacency, label placement and cue visibility by eye.
<br>组合取自映射文件。请目测系列是否相邻、标签位置是否正确、辅助区分是否清晰。</p>
<p>This estimate does not simulate a printer, assess color vision or test WCAG compliance.
<br>灰度估算无法预测实际打印效果，也不评估色觉或 WCAG 合规性。</p></footer>
</body></html>"""
    return svg, html
