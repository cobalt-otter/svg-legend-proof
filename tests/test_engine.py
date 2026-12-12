"""Small synthetic charts for the evidence rules and executable entry point."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from svg_legend_proof.engine import analyze
from svg_legend_proof.svg import Chart, dash, gray


ROOT = Path(__file__).resolve().parents[1]
SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80">
<g stroke="#f00" transform="translate(2,1)">
  <path id="a" d="M0,25 L80,25" />
  <line id="ka" x2="30" />
</g>
<g style="stroke:rgb(0, 76, 0); fill:none">
  <polyline id="b" points="0,50 35,60 80,40"/>
  <line id="kb" x2="60" y2="15"/>
</g>
<text x="90" y="25" id="ta">Apple</text>
<text x="90" y="45">P<tspan>ear</tspan></text>
</svg>"""


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test chart.svg"
        self.path.write_text(SVG, encoding="utf-8")
        self.a = {"name": "Apple", "marks": ["a"], "legend": "ka"}
        self.b = {"name": "Pear", "marks": ["b"], "legend": "kb"}
        self.mapping = {"series": [self.a, self.b]}

    def check_chart(self, svg=SVG):
        self.path.write_text(svg, encoding="utf-8")
        return analyze(self.path, self.mapping)[0]

    def test_gray_rendering_and_legend(self):
        report, color_svg, gray_svg = analyze(self.path, self.mapping)
        self.assertEqual(report["warning_count"], 1)
        self.assertEqual(report["pairs"][0], {
            "a": "Apple", "b": "Pear", "delta": 0, "legend_delta": 0,
            "cues": [], "warning": True})
        self.assertEqual([s["gray"] for s in report["series"]], [54, 54])
        self.assertIn('#004c00', color_svg)
        self.assertEqual(gray_svg.count('stroke="#363636"'), 2)
        self.assertEqual(ET.fromstring(gray_svg).get("viewBox"), "0 0 200 80")
        self.assertEqual(gray("#ffffff"), 255)

    def test_threshold_and_explicit_pairs(self):
        svg = SVG.replace("rgb(0, 76, 0)", "#424242")
        self.assertEqual(self.check_chart(svg)["warning_count"], 1)
        self.mapping["threshold"] = 11
        self.assertEqual(self.check_chart(svg)["warning_count"], 0)
        self.mapping["series"].append({"name": "C", "marks": ["c"], "legend": "kc"})
        svg = svg.replace("</svg>", '<g stroke="red"><line id="c" x2="30"/>'
                          '<line id="kc" x2="10"/></g></svg>')
        report = self.check_chart(svg)
        self.assertEqual(len(report["pairs"]), 2)
        self.assertEqual(report["warning_count"], 0)
        self.mapping["pairs"] = [["C", "Apple"]]
        self.assertEqual(self.check_chart(svg)["warning_count"], 1)

    def test_only_two_explicit_matching_labels_count(self):
        self.a["label"] = "ta"
        self.assertEqual(self.check_chart()["warning_count"], 1)
        self.b["label"] = "@6"
        self.assertEqual(self.check_chart()["pairs"][0]["cues"], ["label"])
        with self.assertRaisesRegex(ValueError, "matching"):
            self.check_chart(SVG.replace("ear", "lum"))
        with self.assertRaisesRegex(ValueError, "visible"):
            self.check_chart(SVG.replace("<tspan>", '<tspan fill="none">'))

    def test_dash_disagreement_and_equivalence(self):
        self.assertEqual(dash("3"), dash("3px,3 3,3"))
        self.assertEqual(dash("4 2 3 1"), dash("3,1,4,2"))
        self.assertEqual(dash("4 0"), "solid")
        mismatch = SVG.replace('id="a"', 'id="a" stroke-dasharray="4"')
        self.assertEqual(self.check_chart(mismatch)["warning_count"], 2)
        consistent = mismatch.replace('id="ka"', 'id="ka" stroke-dasharray="4 4"')
        self.assertEqual(self.check_chart(consistent)["pairs"][0]["cues"], ["dash"])
        equivalent = consistent.replace("fill:none", "fill:none;stroke-dasharray:4 4 4 4")
        self.assertEqual(self.check_chart(equivalent)["warning_count"], 1)

    def test_distinct_marker_ids_do_not_prove_distinct_shapes(self):
        defs = ('<defs><marker id="m1"><circle r="1"/></marker>'
                '<marker id="m2"><circle r="1.25"/></marker></defs>')
        svg = SVG.replace('<g stroke', defs + '<g marker-end="url(#m1)" stroke')
        svg = svg.replace('<g style', '<g marker-end="url(#m2)" style')
        self.assertEqual(self.check_chart(svg)["warning_count"], 1)
        svg = svg.replace('<circle r="1.25"/>', '<polygon points="0,0 3,0 1,3"/>')
        self.assertEqual(self.check_chart(svg)["pairs"][0]["cues"], ["marker"])
        svg = svg.replace('id="kb"', 'id="kb" marker-end="none"')
        report = self.check_chart(svg)
        self.assertEqual(report["warning_count"], 2)
        self.assertEqual(report["series"][1]["mismatches"], ["marker"])

    def test_legend_collision_alone_is_reported(self):
        svg = SVG.replace('id="a"', 'id="a" style="stroke:blue"')
        report = self.check_chart(svg)
        self.assertGreater(report["pairs"][0]["delta"], 12)
        self.assertEqual(report["warning_count"], 2)
        self.assertEqual(report["series"][0]["mismatches"], ["color"])

    def test_reject_bad_maps(self):
        for change in ({"threshold": True}, {"threshold": -1}, {"threshold": 256},
                       {"pairs": []}, {"pairs": [["Apple", "Apple"]]},
                       {"pairs": [["Apple", "Pear"], ["Pear", "Apple"]]},
                       {"pairs": [["Apple", "Grape"]]}, {"series": []},
                       {"thresholdd": 11}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                analyze(self.path, {**self.mapping, **change})
        for change in ({"name": "Pear"}, {"legend": "@1"}, {"marks": ["a", "b"]},
                       {"label": "b"}, {"marks": []}, {"marks": ["unknown"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                analyze(self.path, {"series": [{**self.a, **change}, self.b]})

    def test_reject_unsupported_and_active_input(self):
        for fragment in ('<script/>', '<image href="https://example.org/a"/>',
                         '<line onclick="x"/>', '<style>line {stroke:red}</style>',
                         '<g opacity="0.5"/>', '<linearGradient/>', '<line stroke="url(#x)"/>',
                         '<g style="display:none"/>', '<g visibility="hidden"/>',
                         '<g id="a"/>', '<g transform="scale(0)"/>',
                         '<line marker-end="url(https://example.org)"/>',
                         '<line marker-end="url(#missing)"/>',
                         '<marker id="m"><line marker-end="url(#m)"/></marker>'):
            with self.subTest(fragment=fragment), self.assertRaises(ValueError):
                Chart(SVG.replace("</svg>", fragment + "</svg>"))
        for prefix in ('<?xml-stylesheet href="style.css"?>',
                       '<!DOCTYPE svg [<!ENTITY x "x">]>', "\x00"):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                Chart(prefix + SVG)

    def invoke(self, *args):
        result = subprocess.run([sys.executable, "-m", "svg_legend_proof", self.path, *args],
                                cwd=ROOT, capture_output=True, encoding="utf-8", timeout=15)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_cli_inventory_and_no_clobber(self):
        listing = self.invoke("--list")
        self.assertEqual(listing.returncode, 0)
        self.assertIn("@6\t-\ttext", listing.stdout)
        self.assertIn("Pear", listing.stdout)
        folder = self.path.parent / "result"
        mapping = self.path.parent / "map.json"
        mapping.write_text(json.dumps(self.mapping), encoding="utf-8")
        folder.mkdir()
        html = folder / "report.html"
        html.write_text("preserve", encoding="utf-8")
        self.assertEqual(self.invoke(mapping, "-o", folder).returncode, 2)
        self.assertEqual(html.read_text(encoding="utf-8"), "preserve")
        self.assertEqual(list(folder.iterdir()), [html])
        html.unlink()
        result = self.invoke(mapping, "-o", folder)
        self.assertEqual(result.returncode, 1, result)
        ET.parse(folder / "comparison.svg")
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["warning_count"], 1)
        mapping.write_text('{"series":[],"series":[]}', encoding="utf-8")
        error = self.invoke(mapping, "-o", folder)
        self.assertEqual(error.returncode, 2)
        self.assertIn("duplicate", error.stderr)
