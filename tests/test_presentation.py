"""Portable report controls, compact evidence and fast in-memory panels."""
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from svg_legend_proof.engine import analyze
from svg_legend_proof.render import render


class PresentationTests(unittest.TestCase):
    def setUp(self):
        chart = Path(__file__).resolve().parents[1] / 'examples/mismatch.svg'
        self.report, self.color, self.gray = analyze(chart, json.loads(chart.with_suffix('.json').read_bytes()))

    def test_keyboard_and_narrow_layout(self):
        _, html = render(self.report, self.color, self.gray)
        self.assertIn('href="#pairs"', html)
        self.assertIn('href="#keys"', html)
        self.assertEqual(html.count('type="radio"'), 3)
        self.assertIn(':focus-visible', html)
        self.assertNotIn('min-width:630px', html)
        self.assertIn('data-label="Chart gap / 图中差值"', html)
        self.assertEqual(html.count('data:image/svg+xml;base64,'), 1)

    def test_short_dash_and_large_mark_list(self):
        row = self.report['series'][1]
        row.update(legend_short_dash=True, legend_dash='9 6', marks=[f'id{i}' for i in range(100)])
        _, html = render(self.report, self.color, self.gray)
        self.assertIn('no visible gap', html)
        self.assertIn('看不到间隔', html)
        self.assertIn('<details>', html)
        self.assertIn('#id99', html)
        self.assertIn('West', html)

    def test_parsed_and_text_inputs_produce_same_report_without_mutation(self):
        expected = render(self.report, self.color, self.gray)
        color, gray = ET.fromstring(self.color), ET.fromstring(self.gray)
        pristine = [ET.tostring(c) for c in (color, gray)]
        with patch.object(ET, 'fromstring', side_effect=AssertionError('unexpected reparse')):
            self.assertEqual(render(self.report, color, gray), expected)
        self.assertEqual([ET.tostring(c) for c in (color, gray)], pristine)

    def test_bar_advice_does_not_recommend_line_styles(self):
        chart = Path(__file__).resolve().parents[1] / 'examples/bars.svg'
        mapping = json.loads(chart.with_suffix('.json').read_bytes())
        for row in mapping['series']:
            del row['label']
        _, html = render(*analyze(chart, mapping))
        self.assertIn('Oak', html)
        self.assertIn('Elm', html)
        self.assertIn('柱', html)
        self.assertNotIn('vary line patterns', html)
