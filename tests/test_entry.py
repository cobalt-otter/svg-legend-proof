"""Real module entry points, keyboard flow, and interrupted report export."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from svg_legend_proof import cli
from svg_legend_proof.engine import analyze
from svg_legend_proof.inventory import inventory


ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / 'examples/mismatch.svg'
MAP = CHART.with_suffix('.json')


class EntryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.out = self.base / 'new result'

    def call(self, *args, code=2, answers=''):
        p = subprocess.run([sys.executable, '-m', 'svg_legend_proof', *args],
                           cwd=ROOT, capture_output=True, encoding='utf-8', input=answers,
                           timeout=10)
        self.assertEqual(p.returncode, code, p)
        self.assertNotIn('Traceback', p.stderr)
        return p.stdout + p.stderr

    def test_help_and_incomplete_invocations_point_to_guide(self):
        for args, code in [(('--help',), 0), ((), 2), ((CHART,), 2)]:
            with self.subTest(args=args):
                text = self.call(*args, code=code)
                self.assertIn('python3 -m svg_legend_proof', text)
                self.assertIn('--guide', text)
                self.assertNotIn('__main__.py', text)
        self.assertIn('向导', self.call(CHART, '--lang', 'zh'))

    def test_standalone_guide_names_the_module_and_shows_a_runnable_example(self):
        command = [sys.executable, '-B', '-m', 'svg_legend_proof.guide']
        for args, code in [((), 2), (('--help',), 0)]:
            with self.subTest(args=args):
                result = subprocess.run([*command, *args], cwd=ROOT, capture_output=True,
                                        encoding='utf-8', timeout=10)
                self.assertEqual(result.returncode, code)
                self.assertIn('python3 -m svg_legend_proof.guide', result.stdout + result.stderr)
                if args:
                    self.assertIn('examples/lines.svg -o proof-lines', result.stdout)

    def test_standalone_guide_readme_practice(self):
        for name, flags in [('README.md', []), ('README.zh-CN.md', ['--lang', 'zh'])]:
            with self.subTest(name=name):
                args = ['-m', 'svg_legend_proof.guide', 'examples/lines.svg', '-o', 'proof-lines']
                example = ' '.join(['python3', *args, *flags])
                self.assertIn(example, (ROOT / name).read_text(encoding='utf-8').splitlines())
                output = self.base / name / 'proof-lines'
                output.parent.mkdir()
                args[-1] = output
                result = subprocess.run([sys.executable, '-B', *args, *flags], cwd=ROOT,
                                        input='East\n23\n21\n\nWest\n26\n24\n\n\n',
                                        capture_output=True, encoding='utf-8', timeout=10)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertTrue((output / 'map.json').is_file())
                self.assertEqual(json.loads((output / 'report.json').read_bytes())['warning_count'], 1)

    def test_integrated_guide_and_replay(self):
        text = self.call('--guide', CHART, '--lang', 'zh', '-o', self.out,
                         answers='East\n23\n21\n\nWest\n26\n24\n\n\n', code=1)
        self.assertIn('图例', text)
        replay = self.base / 'replay'
        text = self.call(CHART, self.out/'map.json', '-o', replay, '--lang', 'zh', code=1)
        self.assertIn('West', text)
        self.assertIn('线型', text)
        self.assertIn('East', text)
        self.assertIn('灰度', text)
        self.assertEqual((replay/'report.json').read_bytes(), (self.out/'report.json').read_bytes())

    def test_explain_warnings_and_success(self):
        message = self.call(CHART, MAP, '-o', self.out, code=1)
        for phrase in ('East', 'West', 'dash', 'report.html', '2 warning'):
            self.assertIn(phrase, message)
        message = self.call('examples/dashes.svg', 'examples/dashes.json',
                            '-o', self.base/'fixed', code=0)
        self.assertIn('0 warning', message)
        self.assertIn('report.html', message)

    def test_errors_name_input_and_recovery(self):
        cfg = self.base/'broken file.json'
        cfg.write_bytes(b'{"series": [\n')
        text = self.call(CHART, cfg, '-o', self.out)
        self.assertIn(cfg.name, text)
        self.assertIn('line 2', text)
        cfg.write_bytes(b'\xff')
        text = self.call(CHART, cfg, '-o', self.out)
        self.assertIn('UTF-8', text)
        self.assertIn(cfg.name, text)
        self.assertFalse(self.out.exists())
        cfg.write_text(MAP.read_text(encoding='utf-8'), encoding='utf-8')
        self.call(CHART, cfg, '-o', self.out, code=1)
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        self.assertIn('new output', self.call(CHART, cfg, '-o', self.out))
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.out.iterdir()})

    def test_guide_refuses_incompatible_options(self):
        for args in [('--list', '--guide', CHART), ('--guide', CHART, MAP, '-o', self.out)]:
            self.call(*args)
        self.assertFalse(self.out.exists())

    def test_cancelled_write_is_retryable_and_keeps_old_outputs(self):
        mapping = json.loads(MAP.read_bytes())
        chart = analyze(CHART, mapping)
        original = Path.open
        for existing in (False, True):
            target = self.base / ('existing' if existing else 'fresh')
            if existing:
                target.mkdir()
                (target/'notes').write_bytes(b'keep me')
            seen = []

            def interrupt(path, *args, **kwargs):
                if path.name == 'comparison.svg':
                    seen.append((target/'report.json').exists())
                    raise KeyboardInterrupt
                return original(path, *args, **kwargs)

            with patch.object(Path, 'open', interrupt), self.assertRaises(KeyboardInterrupt):
                cli.write_report(target, *chart, mapping=mapping)
            self.assertEqual(seen, [False], 'visible file before complete export')
            if existing:
                self.assertEqual(list(target.iterdir()), [target/'notes'])
                self.assertEqual((target/'notes').read_bytes(), b'keep me')
            else:
                self.assertFalse(target.exists())
            cli.write_report(target, *chart, mapping=mapping)
            self.assertTrue((target/'map.json').is_file())

    def test_inventory_matches_single_loaded_chart(self):
        from svg_legend_proof.inventory import rows_for, load_chart
        self.assertEqual(inventory(CHART), rows_for(load_chart(CHART)))
