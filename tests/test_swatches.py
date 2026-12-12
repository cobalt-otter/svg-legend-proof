"""Run the checker and guide against lines with rectangular legend keys."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 110">
  <defs><marker id="dot"><circle cx="1" cy="1" r="1"/></marker></defs>
  <line id="a" x1="10" x2="100" y1="50" y2="40" stroke="#222"/>
  <line id="b" x1="10" x2="100" y1="90" y2="80" stroke="#bbb"/>
  <g fill="#222" stroke="black">
    <rect id="ka" x="10" y="10" width="30" height="10"/>
    <rect id="kb" x="85" y="10" width="30" height="10" style="fill:#bbb"/>
  </g>
  <text id="ta" x="110" y="40">A</text>
  <text id="tb" x="110" y="80">B</text>
</svg>"""


class SwatchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.chart = Path(folder.name) / "chart.svg"
        self.output = self.chart.parent / "out"
        self.series = [{"name": n.upper(), "marks": [n], "legend": "k" + n} for n in "ab"]

    def check_chart(self, svg, expected, answers=None):
        self.chart.write_text(svg, encoding="utf-8")
        module = "svg_legend_proof" if answers is None else "svg_legend_proof.guide"
        args = [sys.executable, "-m", module, self.chart]
        if answers is None:
            path = self.chart.with_suffix(".json")
            path.write_text(json.dumps({"series": self.series}), encoding="utf-8")
            args.append(path)
        result = subprocess.run([*args, "-o", self.output], cwd=ROOT, input=answers,
                                capture_output=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, expected, result)
        if expected == 2:
            self.assertFalse(self.output.exists())
            return result.stderr
        return json.loads((self.output / "report.json").read_text(encoding="utf-8"))

    def test_solid_lines_and_swatch_keys_in_guide(self):
        # After A, only one line and one rectangle remain. B needs the line as data.
        report = self.check_chart(SVG, 0, "A\n1\n3\n\nB\n4\n2\n4\n\n")
        saved = json.loads((self.output / "map.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["series"], self.series)
        self.assertEqual(report["warning_count"], 0)
        self.assertEqual([s["legend_kind"] for s in report["series"]], ["swatch"] * 2)
        html = (self.output / "report.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("Swatch 色块"), 2)
        self.assertEqual(html.count("solid 实线"), 2)

    def test_guide_accepts_three_lines_and_one_swatch(self):
        svg = SVG.replace('<rect id="ka" x="10" y="10" width="30" height="10"/>',
                          '<line id="ka" x2="30" stroke="#222"/>')
        report = self.check_chart(svg, 0, "A\n1\n3\n\nB\n2\n4\n\n\n")
        self.assertEqual([s["legend_kind"] for s in report["series"]], ["line", "swatch"])

    def test_guide_rejects_too_few_shapes_before_prompt(self):
        error = self.check_chart(SVG.replace("fill:#bbb", "fill:none"), 2, "")
        self.assertIn("two legend samples", error)

    def test_merged_keys_alone(self):
        report = self.check_chart(SVG.replace("fill:#bbb", "fill:#222"), 1)
        pair = report["pairs"][0]
        self.assertEqual((pair["delta"], pair["legend_delta"]), (153, 0))
        self.assertTrue(pair["warning"])
        self.assertEqual(report["series"][1]["legend_color"], "#222222")
        self.assertEqual(report["series"][1]["mismatches"], ["color"])

    def test_swatch_lacks_dash_and_marker(self):
        svg = SVG.replace("#bbb", "#222").replace(
            'id="b"', 'id="b" stroke-dasharray="6 2" marker-end="url(#dot)"')
        report = self.check_chart(svg, 1)
        self.assertEqual(report["series"][1]["mismatches"], ["dash", "marker"])
        self.assertEqual(report["pairs"][0]["cues"], [])
        self.assertTrue(report["pairs"][0]["warning"])

    def test_direct_labels_distinguish_equal_grays(self):
        for s in self.series:
            s["label"] = "t" + s["marks"][0]
        report = self.check_chart(SVG.replace("#bbb", "#222"), 0)
        self.assertEqual(report["pairs"][0]["cues"], ["label"])

    def test_unfilled_swatch_rejected(self):
        error = self.check_chart(SVG.replace("fill:#bbb", "fill:none"), 2)
        self.assertIn("solid fill", error)

    def test_line_key_for_bar_rejected(self):
        self.series[0].update(marks=["ka"], legend="a")
        self.assertIn("bar", self.check_chart(SVG, 2))
