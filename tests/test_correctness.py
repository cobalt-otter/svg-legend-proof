"""Regression checks for evidence that a selected SVG mark actually supplies."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from svg_legend_proof import engine


ROOT = Path(__file__).resolve().parents[1]
MAP = {"series": [{"name": n.upper(), "marks": [n], "legend": "k" + n} for n in "ab"]}


def chart(mark='<line x2="80"/>', key='<line x2="20"/>', style="", markers=None):
    defs = ""
    second = ""
    if markers:
        defs = "".join(f'<marker id="m{i}">{shape}</marker>' for i, shape in enumerate(markers))
        style = 'marker-end="url(#m0)"'
        second = 'marker-end="url(#m1)"'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 70">
      <defs>{defs}</defs>
      <g stroke="red" {style}>
        {mark.replace('/>', ' id="a"/>')}
        {key.replace('/>', ' id="ka"/>')}
      </g>
      <g stroke="#004c00" {second}>
        <line x2="80" y1="20" y2="20" id="b"/>
        <line x2="20" y1="30" y2="30" id="kb"/>
      </g></svg>"""


class SelectedGeometryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "chart.svg"

    def check(self, **kwargs):
        self.path.write_text(chart(**kwargs), encoding="utf-8")
        return engine.analyze(self.path, MAP)[0]

    def test_analyze_snapshot_returns_trees_and_file_api_returns_xml(self):
        self.path.write_text(chart(), encoding="utf-8")
        original = engine.load_chart(self.path)
        xml = engine.analyze(self.path, MAP)
        self.path.unlink()
        report, color, gray = engine.analyze_chart(original, self.path.name, MAP)
        self.assertIs(color, original.root)
        self.assertEqual((report, ET.tostring(color, encoding="unicode"),
                          ET.tostring(gray, encoding="unicode")), xml)

    def test_reject_incomplete_or_empty_paths(self):
        for d in ("M10 20 L80", "M10 20 M80 20", "M10 20 L10 20", "M10 20 L80 20 40",
                  "M10 20 C10 20 10 20 10 20", "M10 20 A10 10 0 0 1 10 20",
                  "M10 20 A10 10 0 2 1 20 20", "M0 0 C0 0 1 2", "M0,0 L,10,0",
                  "M1e300 20 L30 40", "m1 2h0v0z", "M2 3l0 0 0 0z", "M0 1L2 3,",
                  "M0 1L2 3z1 2", "M1 2L3 4M0", "M1 2 Q1 2 1 2T1 2"):
            with self.subTest(d=d), self.assertRaisesRegex(ValueError, "A, 'a': .*path"):
                self.check(mark=f'<path d="{d}"/>')

    def test_compact_repeated_and_curved_paths(self):
        for d in ("M0 0 1 0 1 1z", "m1-2h3v2H5V7Z", "M0 0m1 2 3 0", "M1 2Zl1 2",
                  "M10 20 C5 2,5 30,10 20", "M2 3s1 0 0 0", "M10 20Q1 2 10 20t3 4",
                  "m0.1.2L4.-1.2e+1a2 2 0 014 4z", "M10,20A5 6 45 01-2.5.2"):
            with self.subTest(d=d):
                self.assertEqual(self.check(mark=f'<path d="{d}"/>')["warning_count"], 1)

    def test_bad_legend_path_cli_names_key_without_writing(self):
        self.path.write_text(chart(key='<path d="M0 0 L3"/>'), encoding="utf-8")
        mapping = self.path.with_suffix(".json")
        mapping.write_text(json.dumps(MAP), encoding="utf-8")
        output = self.path.parent / "proof"
        result = subprocess.run(
            [sys.executable, "-m", "svg_legend_proof", self.path, mapping, "-o", output],
            cwd=ROOT, capture_output=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 2, result)
        self.assertIn("A, 'ka'", result.stderr)
        self.assertIn("path", result.stderr)
        self.assertFalse(output.exists())

    def test_validate_both_line_coordinates(self):
        with self.assertRaisesRegex(ValueError, "A, 'a'"):
            self.check(mark='<line x2="80" y2="oops"/>')

    def test_redundant_vertices_and_rounded_square_do_not_distinguish_markers(self):
        triangle = '<polygon points="0,0 3,0 1,3"/>'
        circle = '<circle cx="1" cy="1" r="1"/>'
        for shapes in (('<polygon points="0,0 3,0 3,0 1,3"/>', triangle),
                       ('<polygon points="0,0 1,0 3,0 1,3"/>', triangle),
                       ('<polygon points="1,0 3,0 1,3 0,0 1,0"/>', triangle),
                       ('<rect width="2" height="2" rx="1"/>', circle),
                       ('<rect width="2" height="2" ry="8"/>', circle)):
            with self.subTest(shapes=shapes):
                self.assertEqual(self.check(markers=shapes)["warning_count"], 1)
        for shape in (triangle, '<rect width="2" height="2" rx=".5"/>'):
            self.assertEqual(self.check(markers=(shape, circle))["pairs"][0]["cues"], ["marker"])

    def test_reuse_marker_classification_per_chart(self):
        shapes = ('<polygon points="0,0 3,0 1,3"/>', '<circle r="1"/>')
        with patch.object(engine, "vertices", wraps=engine.vertices) as parse:
            self.check(markers=shapes)
            self.assertEqual(parse.call_count, 1)
        self.assertEqual(self.check(markers=(shapes[1], shapes[1]))["warning_count"], 1)

    def test_short_key_retains_declared_pattern_but_loses_dash_credit(self):
        # The declared first dash is 9 even though normalization rotates the cycle.
        style = 'stroke-dasharray="9 6 2 1" stroke-dashoffset="0px"'
        for key in ('<line x2="6"/>', '<line x2="9px"/>', '<line x1="3" y2="4"/>'):
            with self.subTest(key=key):
                report = self.check(key=key, style=style)
                a = report["series"][0]
                self.assertTrue(a.get("legend_short_dash"))
                self.assertEqual(a["legend_dash"], a["dash"])
                self.assertEqual(a["mismatches"], ["dash"])
                self.assertEqual(report["pairs"][0]["cues"], [])
                self.assertEqual(report["warning_count"], 2)
        report = self.check(style=style)
        self.assertEqual(report["pairs"][0]["cues"], ["dash"])

    def test_polyline_dash_uses_total_length_including_bends(self):
        key = '<polyline points="0,0 3,4 3,8"/>'
        report = self.check(key=key, style='stroke-dasharray="9 6"')
        self.assertEqual(report["warning_count"], 2)
        self.assertTrue(report["series"][0]["legend_short_dash"])
        report = self.check(key=key, style='stroke-dasharray="8 6"')
        self.assertEqual(report["pairs"][0]["cues"], ["dash"])

    def test_short_data_and_key_are_both_effectively_solid(self):
        report = self.check(mark='<line x2="5"/>', key='<line x2="8"/>', style='stroke-dasharray="9"')
        a = report["series"][0]
        self.assertTrue(a.get("short_dash") and a.get("legend_short_dash"))
        self.assertEqual(a["mismatches"], [])
        self.assertEqual(report["warning_count"], 1)
