"""Exercise the terminal guide and replay its saved map through the normal CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHART = """<svg xmlns="http://www.w3.org/2000/svg" width="240" height="200" viewBox="0 0 240 200">
  <rect id="oak" x="10" y="60" width="30" height="90" fill="#0078b5"/>
  <rect x="90" y="80" width="30" height="70" fill="#0078b5"/>
  <rect id="oak-key" x="10" y="10" width="12" height="12" fill="#0078b5"/>
  <text x="10" y="170">Oak</text>
  <rect id="elm" x="50" y="90" width="30" height="60" fill="#e54716"/>
  <rect id="elm-key" x="120" y="10" width="12" height="12" fill="#e54716"/>
  <text x="50" y="170">Elm</text>
</svg>"""


class GuideTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.chart = Path(folder.name) / "two trees.svg"
        self.chart.write_text(CHART, encoding="utf-8")
        self.out = self.chart.parent / "proof"

    def invoke(self, *args, answers="", module="svg_legend_proof.guide"):
        result = subprocess.run(
            [sys.executable, "-m", module, self.chart, *args],
            input=answers, encoding="utf-8", cwd=ROOT, capture_output=True, timeout=15,
        )
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_grouped_bars_direct_labels_and_replay(self):
        result = self.invoke("-o", self.out, "--lang", "zh",
                             answers="Oak\n1,2\n3\n4\nElm\n5\n6\n7\n\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("图例", result.stdout)
        saved = self.out / "map.json"
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8")), {"series": [
            {"name": "Oak", "marks": ["oak", "@2"], "legend": "oak-key", "label": "@4"},
            {"name": "Elm", "marks": ["elm"], "legend": "elm-key", "label": "@7"},
        ]})
        replay = self.invoke(saved, "-o", self.out.parent / "again", module="svg_legend_proof")
        self.assertEqual(replay.returncode, result.returncode, replay)

    def test_retries_and_warning_exit(self):
        # Early finish, bad numbers, text as mark, duplicate, wrong label and reused name.
        answers = "\nOak\nx\n99\n4\n1 1\n1 2\n1\n3\n7\n\nOak\nElm\n2\n5\n6\n\n\n"
        result = self.invoke("-o", self.out, answers=answers)
        self.assertEqual(result.returncode, 1, result)
        series = json.loads((self.out / "map.json").read_text(encoding="utf-8"))["series"]
        self.assertEqual([s["name"] for s in series], ["Oak", "Elm"])
        self.assertFalse(any("label" in s for s in series))

    def test_cancel_missing_input_and_existing_destination(self):
        self.assertEqual(self.invoke("-o", self.out, answers="Oak\n1\n").returncode, 2)
        self.assertFalse(self.out.exists())
        self.out.mkdir()
        existing = self.out / "map.json"
        existing.write_text("keep", encoding="utf-8")
        result = self.invoke("-o", self.out, answers="Oak\n1\n3\n\nElm\n5\n6\n\n\n")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(existing.read_text(encoding="utf-8"), "keep")
        self.chart.unlink()
        missing = self.out.parent / "missing"
        self.assertEqual(self.invoke("-o", missing).returncode, 2)
        self.assertFalse(missing.exists())
