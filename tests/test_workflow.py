"""Exercise keyboard navigation and recovery through the real guide entry."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHART = """<svg viewBox="0 0 300 200">
  <line id="east" x2="200" y1="30" y2="60" stroke="#123"/>
  <line id="key-east" x2="25" stroke="#123"/>
  <line id="west" x2="200" y1="90" y2="75" stroke="#abc"/>
  <line id="key-west" x2="25" y1="10" y2="10" stroke="#abc"/>
  <line x2="160" y1="160" y2="120" stroke="#abc" stroke-dasharray="3 2"/>
  <text x="220" y="60">East</text>
  <text x="220" y="75">West</text>
</svg>"""


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.chart = Path(folder.name) / "课堂 chart.svg"
        self.out = self.chart.parent / "out"

    def guide(self, answers, *args, svg=CHART, expected=0):
        self.chart.write_text(svg, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-B", "-m", "svg_legend_proof.guide",
             self.chart, "-o", self.out, *args],
            input=answers, cwd=ROOT, capture_output=True, encoding="utf-8", timeout=15)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, expected, result)
        if expected == 2:
            self.assertFalse(self.out.exists())
        return result.stdout

    def series(self):
        return json.loads((self.out / "map.json").read_text(encoding="utf-8"))["series"]

    def test_back_from_wrong_mark_and_key(self):
        out = self.guide("East\n3\n/back\n1\n4\n/review\n/back\n2\n\nWest\n3\n4\n\n")
        self.assertIn("/back", out)
        self.assertIn("East", out)
        self.assertEqual(self.series(), [
            {"name": "East", "marks": ["east"], "legend": "key-east"},
            {"name": "West", "marks": ["west"], "legend": "key-west"}])

    def test_back_across_series_releases_label_and_name(self):
        answers = ("/back\nEast\n1\n2\n6\nWrong\n/back\n/back\n/review\n6\n"
                   "West\n3\n4\n7\n")
        out = self.guide(answers, "--lang", "zh")
        self.assertIn("返回", out)
        self.assertEqual([s["label"] for s in self.series()], ["@6", "@7"])

    def test_recover_mixed_dash_without_reentering_first_series(self):
        out = self.guide("East\n1\n2\n\nWest\n3 5\n3\n4\n\n")
        self.assertIn("dash", out.lower())
        self.assertEqual([s["marks"] for s in self.series()], [["east"], ["west"]])

    def test_retry_bad_geometry_and_invisible_direct_label(self):
        svg = CHART.replace('</svg>', '<rect width="0" height="20"/>'
                           '<text font-size="0">West</text></svg>')
        out = self.guide("East\n8\n1\n8\n2\n6\nWest\n3\n4\n9\n7\n\n", svg=svg)
        self.assertIn("@8", out)
        self.assertIn("@9", out)
        self.assertEqual([s["label"] for s in self.series()], ["@6", "@7"])

    def test_data_ranges_are_bounded_disjoint_and_checked(self):
        svg = CHART.replace('</svg>', '<rect width="10" height="5" fill="#123"/>'
                            '<rect width="5" height="5" fill="#123"/>'
                            '<rect width="5" height="5" fill="#123"/></svg>')
        answers = ("East\n8-9999999999999999999\n9-8\n8-9 9\n8-10\n8-9\n10\n6\n"
                   "West\n3\n4\n7\n\n")
        out = self.guide(answers, svg=svg)
        self.assertIn("range", out.lower())
        self.assertEqual(self.series()[0], {"name": "East", "marks": ["@8", "@9"],
                                            "legend": "@10", "label": "@6"})

    def test_page_search_and_reset_keep_original_numbers(self):
        rows = ''.join(f'<line id="tick-{i}" x2="10" y1="{i}" stroke="#444"/>'
                       f'<text>tick label {i}</text>' for i in range(200))
        svg = CHART.replace('  <line id="east"', rows + '  <line id="east"')
        out = self.guide("/next\n/prev\n/find KEY-west\n/list\nEast\n@401\n402\n"
                         "406\nWest\n403\n404\n407\n\n", svg=svg)
        first = out.split(" > ", 1)[0]
        self.assertLessEqual(len(first.splitlines()), 24)
        self.assertNotIn("tick label", first)
        self.assertNotIn("key-west", first)
        self.assertIn("key-west", out)
        self.assertGreaterEqual(out.count("tick-0"), 3)
        self.assertEqual([s["label"] for s in self.series()], ["@406", "@407"])

    def test_commands_and_explicit_cancel_write_nothing(self):
        out = self.guide("East\n1\n/help\n/find nonexistent\n/quit\n",
                         "--lang", "zh", expected=2)
        self.assertIn("/find", out)
        self.assertIn("没有", out)

    def test_very_long_ids_still_generate_a_replayable_map(self):
        long_id = "x" * 1000
        extra = ''.join(f'<line id="{long_id}{i}" x2="10" y1="{i}" stroke="#123"/>'
                        for i in range(1050))
        svg = CHART.replace('</svg>', extra + '</svg>')
        numbers = " ".join(map(str, range(8, 1058)))
        self.guide(f"East\n1 {numbers}\n2\n\nWest\n3\n4\n\n", svg=svg)
        saved = self.out / "map.json"
        self.assertLessEqual(saved.stat().st_size, 1024 * 1024)
        replay = subprocess.run(
            [sys.executable, "-B", "-m", "svg_legend_proof",
             self.chart, saved, "-o", self.chart.parent / "replay"],
            capture_output=True, cwd=ROOT, timeout=15)
        self.assertEqual(replay.returncode, 0, replay.stderr)
        self.assertEqual((self.out / "report.json").read_bytes(),
                         (self.chart.parent / "replay" / "report.json").read_bytes())

    def test_first_page_fits_48_columns_with_long_ids(self):
        self.chart.write_text(CHART.replace('id="east"', 'id="' + 'e' * 200 + '"'), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-B", "-m", "svg_legend_proof.guide", self.chart, "-o", self.out],
            env=dict(os.environ, COLUMNS="48"), cwd=ROOT, input="/quit\n",
            capture_output=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 2)
        self.assertIn("eee", result.stdout)
        self.assertLessEqual(max(map(len, result.stdout.splitlines())), 48)
        self.assertFalse(self.out.exists())

    def test_source_changes_after_inventory_do_not_change_report(self):
        self.chart.write_text(CHART, encoding="utf-8")
        with subprocess.Popen(
            [sys.executable, "-B", "-m", "svg_legend_proof.guide", self.chart, "-o", self.out],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8",
        ) as process:
            # Once the inventory appears, simulate an editor re-exporting the chart.
            self.assertIn("No.", process.stdout.readline())
            self.chart.write_text(CHART.replace("#123", "#abc"), encoding="utf-8")
            _, err = process.communicate("East\n1\n2\n\nWest\n3\n4\n\n", timeout=15)
        self.assertEqual(process.returncode, 0, err)
        report = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["series"][0]["color"], "#112233")
        self.assertNotIn("#123", self.chart.read_text(encoding="utf-8"))

    def test_leading_slash_and_nonprinting_names(self):
        self.guide("Bad\x01\n//back\n1\n2\n\nWest\n3\n4\n\n")
        self.assertEqual([s["name"] for s in self.series()], ["/back", "West"])


if __name__ == "__main__":
    unittest.main()
