import base64
import re
import unittest
import xml.etree.ElementTree as ET

from svg_legend_proof.render import render


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2,0,80,120"
              aria-labelledby="title desc" aria-describedby="desc">
<title id="title">A &amp; B</title><desc id="desc">Test</desc>
<defs><marker id="dot"><circle r="1"/></marker></defs>
<line id="a" x2="60" y2="70" stroke="#0078b5" marker-end="url(#dot)"/>
</svg>"""
GRAY = SVG.replace("#0078b5", "#636363")


def report():
    return {
        "source": "test.svg", "threshold": 12, "warning_count": 2,
        "series": [dict(name="A", marks=["a"], legend="@3", kind="line",
                        color="#0078b5", gray=99, dash="9 6", marker="circle",
                        label="labelA", legend_color="#0078b5", legend_gray=99,
                        legend_dash="solid", legend_marker="circle", mismatches=["dash"])],
        "pairs": [dict(a="A", b="B", delta=2, legend_delta=3, warning=True, cues=[])],
    }


class RenderTest(unittest.TestCase):
    def test_panels_scope_references_and_preserve_viewbox(self):
        svg, _ = render(report(), SVG, GRAY)
        root = ET.fromstring(svg)
        panels = root.findall(".//{*}svg")
        self.assertEqual(len(panels), 2)
        for chart, prefix, stroke in zip(panels, ["color-", "gray-"], ["#0078b5", "#636363"]):
            self.assertEqual(chart.get("viewBox"), "-2,0,80,120")
            self.assertEqual(chart.get("preserveAspectRatio"), "xMidYMid meet")
            self.assertEqual(chart.get("aria-labelledby"), prefix+"title "+prefix+"desc")
            self.assertEqual(chart.get("aria-describedby"), prefix+"desc")
            self.assertEqual(chart.find(".//{*}marker").get("id"), prefix+"dot")
            line = chart.find("{*}line")
            self.assertEqual(line.get("marker-end"), f"url(#{prefix}dot)")
            self.assertEqual(line.get("stroke"), stroke)

    def test_portable_report_and_escaped_inputs(self):
        data = report()
        attack = '"><script>alert(1)</script>'
        data["source"] = data["pairs"][0]["a"] = data["series"][0]["name"] = attack
        svg, html = render(data, SVG, GRAY)
        encoded = re.search('src="data:image/svg\\+xml;base64,([^"]+)"', html)[1]
        self.assertEqual(base64.b64decode(encoded).decode(), svg)
        self.assertNotIn("<script", html)
        self.assertIn("&lt;script&gt;", html)
        for term in ["#labelA", "@3", "9 6", "circle", "Mismatch", "Close grays", "≤ 12", "WCAG"]:
            self.assertIn(term, html)
        self.assertNotIn("#@3", html)

    def test_cues_without_warnings(self):
        data = report()
        data["warning_count"] = 0
        data["pairs"][0].update(warning=False, cues=["dash", "marker", "label"])
        data["series"][0].update(mismatches=[], legend_dash="9 6")
        _, html = render(data, SVG, GRAY)
        self.assertNotIn("<aside>", html)
        self.assertIn("direct label", html)
        self.assertIn("dash pattern", html)
