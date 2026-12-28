"""v0.2.0 security hardening and --json machine-output regression tests."""

from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from svg_legend_proof import __version__, cli
from svg_legend_proof.engine import analyze, analyze_chart
from svg_legend_proof.inventory import load_chart
from svg_legend_proof.render import render
from svg_legend_proof.svg import LOCAL, Chart


ROOT = Path(__file__).resolve().parents[1]
CORE_KEYS = {"source", "threshold", "series", "pairs", "warning_count"}

# Adapted from the minimal two-series SVG helper in tests/test_correctness.py.
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 90">
<defs><marker id="dot" markerWidth="4" markerHeight="4"><circle cx="2" cy="2" r="1.5"/></marker></defs>
<g stroke="#123456">
  <line id="a" x1="5" x2="90" y1="20" y2="20"/>
  <line id="ka" x1="5" x2="30" y1="35" y2="35"/>
</g>
<g stroke="#abcdef">
  <line id="b" x1="5" x2="90" y1="55" y2="55"/>
  <line id="kb" x1="5" x2="30" y1="70" y2="70"/>
</g>
</svg>"""
SVG_WARNING = SVG.replace("#abcdef", "#123457")  # Both grays round to 47.


def make_mapping(name_a="Alpha", name_b="Beta"):
    return {"series": [{"name": name_a, "marks": ["a"], "legend": "ka"},
                       {"name": name_b, "marks": ["b"], "legend": "kb"}]}


def assert_safe_svg(testcase, svg_text):
    root = ET.fromstring(svg_text)
    banned = {"script", "foreignObject", "image", "use", "style", "a", "link"}
    for el in root.iter():
        local = el.tag.rsplit("}", 1)[-1]
        testcase.assertNotIn(local, banned)
        for key, value in el.attrib.items():
            attr = key.rsplit("}", 1)[-1].lower()
            testcase.assertFalse(attr.startswith("on"), (key, value))
            testcase.assertNotIn("srcdoc", attr)
            testcase.assertFalse(attr.endswith("href"), (key, value))
            if "url(" in value.lower():
                testcase.assertTrue(LOCAL.fullmatch(value), (key, value))


class HtmlAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.attrs = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(attrs)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


class V11Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.svg = self.base / "chart.svg"
        self.svg.write_text(SVG, encoding="utf-8")
        self.map_path = self.base / "map.json"
        self.map_path.write_text(json.dumps(make_mapping()), encoding="utf-8")
        self.out = self.base / "proof"

    def invoke(self, *args, env=None):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "svg_legend_proof", *map(str, args)],
            cwd=ROOT, capture_output=True, encoding="utf-8", timeout=20, env=env)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_version_bumped(self):
        self.assertEqual(__version__, "0.2.0")
        self.assertEqual(cli.__version__, "0.2.0")

    def test_doctype_entities_and_processing_instructions_rejected(self):
        bad_prefixes = [
            '<!DOCTYPE svg [<!ENTITY x "boom">]>',
            '<!DOCTYPE svg SYSTEM "https://evil.example/dtd">',
            '<!DOCTYPE svg SYSTEM "file:///etc/passwd">',
            '<!ENTITY x "boom">',
            '<?xml-stylesheet type="text/css" href="https://evil.example/a.css"?>',
            '<?pi data?>',
        ]
        for i, prefix in enumerate(bad_prefixes):
            with self.subTest(prefix=prefix):
                path = self.base / f"bad-{i}.svg"
                path.write_text(prefix + SVG, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_chart(path)
        out = self.base / "xxe-out"
        r = self.invoke(self.svg, self.map_path, "-o", out)  # baseline sanity
        self.assertEqual(r.returncode, 0, r.stderr)
        self.svg.write_text(bad_prefixes[0] + SVG, encoding="utf-8")
        bad_out = self.base / "xxe-rejected"
        r = self.invoke(self.svg, self.map_path, "-o", bad_out, "--json")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertFalse(bad_out.exists())

    def test_active_elements_and_event_attributes_rejected(self):
        fragments = [
            '<script>alert(1)</script>',
            '<foreignObject><div>html</div></foreignObject>',
            '<image href="https://evil.example/a.png"/>',
            '<use href="https://evil.example/s.svg#x"/>',
            '<use href="#a"/>',
            '<style>line{stroke:red}</style>',
            '<g onload="alert(1)"/>',
            '<line x2="10" onclick="alert(1)"/>',
            '<svg><a href="https://evil.example"><text>x</text></a></svg>',
        ]
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                fragment = fragment.replace("<svg>", "").replace("</svg>", "") \
                    if fragment.startswith("<svg><a") else fragment
                with self.assertRaises(ValueError):
                    Chart(SVG.replace("</svg>", fragment + "</svg>"))

    def test_external_urls_styles_and_unsupported_gradients_rejected(self):
        fragments = [
            '<g fill="url(https://evil.example/g.svg#x)"/>',
            '<line x2="10" stroke="url(http://evil.example/p)"/>',
            '<line x2="10" marker-end="url(https://evil.example/m.svg#m)"/>',
            '<g style="fill:url(https://evil.example/x)"/>',
            '<g style="background:url(https://evil.example/x)"/>',
            '<g style="clip-path:url(#c)"/>',
            '<linearGradient id="grad"/>',
            '<g fill="url(#grad)"/>',
            '<line x2="10" clip-path="url(#c)"/>',
        ]
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                with self.assertRaises(ValueError):
                    Chart(SVG.replace("</svg>", fragment + "</svg>"))

    def test_nesting_depth_limit_enforced(self):
        wrapped = SVG.replace("</svg>", "<g>" * 50 + "</g>" * 50 + "</svg>")
        with self.assertRaisesRegex(ValueError, "48 levels"):
            Chart(wrapped)

    def test_normal_local_marker_and_aria_refs_preserved(self):
        svg = SVG.replace('viewBox="0 0 200 90"',
                          'viewBox="0 0 200 90" aria-labelledby="title"').replace(
            '<defs>', '<title id="title">A &amp; B</title><defs>', 1).replace(
            '<g stroke="#123456">', '<g stroke="#123456" marker-end="url(#dot)">')
        self.svg.write_text(svg, encoding="utf-8")
        report, color_svg, gray_svg = analyze(self.svg, make_mapping())
        self.assertEqual(report["warning_count"], 0)
        comparison, html = render(report, color_svg, gray_svg)
        assert_safe_svg(self, comparison)
        root = ET.fromstring(comparison)
        panels = root.findall(".//{*}svg")
        self.assertEqual([p.get("aria-labelledby") for p in panels],
                         ["color-title", "gray-title"])
        marker_refs = [g.get("marker-end") for g in root.iter()
                       if g.get("marker-end")]
        self.assertEqual(marker_refs, ["url(#color-dot)", "url(#gray-dot)"])
        self.assertIn("data:image/svg+xml;base64,", html)

    def test_render_direct_untrusted_svg_is_screened(self):
        report, color, gray = analyze(self.svg, make_mapping())
        attacks = [
            SVG.replace("</svg>", "<script>alert(1)</script></svg>"),
            SVG.replace("<svg ", '<svg onload="alert(1)" '),
            SVG.replace("</svg>", '<image href="https://evil.example/a.png"/></svg>'),
            SVG.replace("</svg>", '<use href="#a"/></svg>'),
            SVG.replace("</svg>", '<foreignObject/></svg>'),
            SVG.replace("</svg>", '<g fill="url(https://evil.example/x)"/></svg>'),
            '<!DOCTYPE svg [<!ENTITY x "boom">]>' + SVG,
        ]
        for bad in attacks:
            with self.subTest(bad=bad[:60]):
                with self.assertRaises(ValueError):
                    render(report, bad, gray)
        # Normal in-memory elements and local marker references still work unchanged.
        good = SVG.replace('<g stroke="#123456">',
                           '<g stroke="#123456" marker-end="url(#dot)">')
        r, c, g = analyze_chart(Chart(good), "good.svg",
                                make_mapping())
        svg_out, html_out = render(r, c, g)
        assert_safe_svg(self, svg_out)
        self.assertIn("url(#color-dot)", svg_out)
        self.assertIn("Content-Security-Policy", html_out)

    def test_malicious_series_names_escaped_and_csp_present(self):
        name_a = '"><img src=x onerror=alert(1)>'
        name_b = 'B & "Q" <script>alert(2)</script>'
        mapping = make_mapping(name_a, name_b)
        self.svg.write_text(SVG_WARNING, encoding="utf-8")
        self.map_path.write_text(json.dumps(mapping), encoding="utf-8")
        r = self.invoke(self.svg, self.map_path, "-o", self.out, "--json")
        self.assertEqual(r.returncode, 1, r.stderr)
        payload = json.loads(r.stdout)
        self.assertEqual([s["name"] for s in payload["series"]], [name_a, name_b])
        html = (self.out / "report.html").read_text(encoding="utf-8")
        self.assertIn("&lt;img", html)
        self.assertIn("&quot;", html)
        self.assertIn("&amp;", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn(name_a, html)
        self.assertNotIn(name_b, html)
        self.assertIn('content="default-src \'none\'; img-src data:; '
                      'style-src \'unsafe-inline\'"', html)
        assert_safe_svg(self, (self.out / "comparison.svg").read_text(encoding="utf-8"))
        pairs = []

        class Audit(HTMLParser):
            def handle_starttag(self, tag, attrs):
                pairs.append((tag, attrs))

            def handle_startendtag(self, tag, attrs):
                pairs.append((tag, attrs))

        Audit().feed(html)
        self.assertNotIn("script", [tag for tag, _ in pairs])
        imgs = 0
        for tag, attrs in pairs:
            d = dict(attrs)
            if tag == "img":
                imgs += 1
                self.assertTrue(d.get("src", "").startswith("data:image/svg+xml;base64,"))
            for key, _ in attrs:
                self.assertFalse(key.lower().startswith("on"), (tag, key))
        self.assertEqual(imgs, 1)


    def test_report_html_has_no_active_tags_or_remote_urls(self):
        report, color, gray = analyze(self.svg, make_mapping())
        _, html = render(report, color, gray)
        pairs = []

        class Audit(HTMLParser):
            def handle_starttag(self, tag, attrs):
                pairs.append((tag, attrs))

            def handle_startendtag(self, tag, attrs):
                pairs.append((tag, attrs))

        Audit().feed(html)
        csp = []
        img_count = 0
        for tag, attrs in pairs:
            self.assertNotIn(tag, {"script", "iframe", "object", "embed",
                                  "foreignobject", "link", "image", "use"})
            attr_dict = dict(attrs)
            if tag == "meta" and attr_dict.get("http-equiv") == "Content-Security-Policy":
                csp.append(attr_dict.get("content", ""))
            for key, value in attrs:
                key = key.lower()
                self.assertFalse(key.startswith("on"), (tag, key))
                self.assertNotEqual(key, "srcdoc")
                if key == "src":
                    self.assertTrue(value.startswith("data:image/svg+xml;base64,"))
                    img_count += 1
                if key == "href":
                    self.assertTrue(value.startswith("#"), value)
        self.assertEqual(len(csp), 1)
        self.assertIn("default-src 'none'", csp[0])
        self.assertIn("img-src data:", csp[0])
        self.assertEqual(img_count, 1)

    def test_json_stdout_zero_warnings_and_clean_report_keys(self):
        r = self.invoke(self.svg, self.map_path, "-o", self.out, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        data = json.loads(r.stdout)
        saved = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(set(saved), CORE_KEYS)
        self.assertEqual(set(data), CORE_KEYS | {"tool_version", "mapping_summary"})
        for key in CORE_KEYS:
            self.assertEqual(data[key], saved[key])
        self.assertEqual(data["tool_version"], "0.2.0")
        self.assertNotIn("report.html", r.stdout)
        self.assertFalse((self.out / "map.json").exists())
        self.assertEqual({p.name for p in self.out.iterdir()},
                         {"report.json", "comparison.svg", "report.html"})

    def test_json_stdout_warning_exit_and_core_parity(self):
        self.svg.write_text(SVG_WARNING, encoding="utf-8")
        r = self.invoke(self.svg, self.map_path, "-o", self.out, "--json")
        self.assertEqual(r.returncode, 1, r.stderr)
        data = json.loads(r.stdout)
        saved = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(data["warning_count"], 1)
        self.assertEqual({k: data[k] for k in CORE_KEYS}, saved)

    def test_json_summary_metadata_sorted_and_consistent(self):
        example = ROOT / "examples/mismatch.svg"
        mapping = json.loads(example.with_suffix(".json").read_text(encoding="utf-8"))
        mapping["series"] = list(reversed(mapping["series"]))
        self.map_path.write_text(json.dumps(mapping), encoding="utf-8")
        r = self.invoke(example, self.map_path, "-o", self.out, "--json")
        self.assertEqual(r.returncode, 1, r.stderr)
        data = json.loads(r.stdout)
        meta = data["mapping_summary"]
        expected_names = sorted(s["name"] for s in mapping["series"])
        self.assertEqual(meta["series_count"], len(mapping["series"]))
        self.assertEqual(meta["series_names"], expected_names)
        self.assertEqual(meta["series_names"], sorted(meta["series_names"]))
        mismatched = sorted(s["name"] for s in data["series"] if s["mismatches"])
        self.assertEqual(meta["mismatch_series_names"], mismatched)
        self.assertEqual(meta["mismatch_series_count"], len(mismatched))
        self.assertEqual(meta["pair_count"], len(data["pairs"]))
        self.assertEqual(meta["warning_pair_count"],
                         sum(bool(p["warning"]) for p in data["pairs"]))
        self.assertEqual(meta["mismatch_series_count"] + meta["warning_pair_count"],
                         data["warning_count"])

    def test_json_write_failure_stdout_empty(self):
        self.out.mkdir()
        sentinel = self.out / "report.json"
        sentinel.write_text("keep me", encoding="utf-8")
        r = self.invoke(self.svg, self.map_path, "-o", self.out, "--json")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep me")
        self.assertEqual(list(self.out.iterdir()), [sentinel])

    def test_json_write_oserror_direct_stdout_empty(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(cli, "write_report", side_effect=OSError("disk full")), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            code = cli.main([str(self.svg), str(self.map_path), "-o", str(self.out), "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("disk full", stderr.getvalue())

    def test_json_bad_input_and_missing_output_stdout_empty(self):
        broken = self.base / "broken.json"
        broken.write_text('{"series": [', encoding="utf-8")
        for args in ((self.svg, broken, "-o", self.out, "--json"),
                     (self.svg, self.map_path, "--json")):
            with self.subTest(args=args):
                r = self.invoke(*args)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
                self.assertFalse(self.out.exists())

    def test_json_mutually_exclusive_with_list_and_guide(self):
        out = self.base / "guide-out"
        for args in ((self.svg, "--json", "--list"),
                     (self.svg, "--guide", "--json", "-o", out),
                     ("--guide", self.svg, self.map_path, "--json", "-o", out)):
            with self.subTest(args=args):
                r = self.invoke(*args)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
                self.assertIn("--json", r.stderr)
        self.assertFalse(out.exists())

    def test_json_unicode_names_under_ascii_stdout_encoding(self):
        names = ("苹果🍎", "梨🍐")
        mapping = make_mapping(*names)
        self.map_path.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="ascii:strict")
        r = self.invoke(self.svg, self.map_path, "-o", self.out, "--json", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.isascii())
        data = json.loads(r.stdout)
        self.assertEqual([s["name"] for s in data["series"]], list(names))
        self.assertEqual(data["mapping_summary"]["series_names"], sorted(names))

    def test_default_summary_unchanged_en_and_zh(self):
        for lang, expected in (
            ("en", lambda p: f"0 warnings\nOpen {p / 'report.html'}\n"),
            ("zh", lambda p: f"警示数量 0\n打开报告 {p / 'report.html'}\n"),
        ):
            out = self.base / f"summary-{lang}"
            with self.subTest(lang=lang):
                r = self.invoke(self.svg, self.map_path, "-o", out, "--lang", lang)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, expected(out))

    def test_json_with_zh_lang_is_still_json_only(self):
        r = self.invoke(self.svg, self.map_path, "-o", self.out, "--json", "--lang", "zh")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["warning_count"], 0)
        self.assertNotIn("打开报告", r.stdout)


if __name__ == "__main__":
    unittest.main()
