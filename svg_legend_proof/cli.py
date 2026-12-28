"""Command line entry and shared output writer."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .inventory import inventory, load_chart, read_file
from .engine import analyze_chart
from . import __version__

MAP_LIMIT = 1024 * 1024


def prepare_terminal():
    """A redirected legacy stream must not turn a completed check into an error."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")


def _unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON field {key!r}")
        obj[key] = value
    return obj


def _read_map(path):
    text = read_file(path, MAP_LIMIT)
    try:
        return json.loads(text, object_pairs_hook=_unique_fields)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name}: check JSON at line {exc.lineno}, "
                         f"column {exc.colno} ({exc.msg})") from exc
    except RecursionError as exc:
        raise ValueError(f"{path.name}: JSON nested too deeply") from exc
    except ValueError as exc:
        raise ValueError(f"{path.name}: {exc}") from exc


def _json(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _publish_existing(stage, output, names):
    """Accept existing folders without replacing a file or requiring hard links."""
    created = []
    try:
        for name in names:
            dest = output / name
            with dest.open("xb") as stream:
                created.append(dest)
                stream.write((stage / name).read_bytes())
    except (OSError, KeyboardInterrupt):
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise


def write_report(output, report, color_svg, gray_svg, mapping=None):
    """Prepare a complete result on the destination volume before publishing."""
    from .render import render

    names = ["report.json", "comparison.svg"]
    if mapping is not None:
        names.append("map.json")
    names.append("report.html")  # Last file published in an existing directory.
    existing = output.exists()
    if existing and not output.is_dir():
        raise ValueError(f"{output} is a file. Choose a new output folder.")
    for name in names:
        dest = output / name
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"{dest} already exists. Choose a new output folder with -o.")

    comparison, html = render(report, color_svg, gray_svg)
    parent = output if existing else output.parent
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".svg-proof-", dir=parent) as tmp:
        stage = Path(tmp)
        (stage / "report.json").write_bytes(_json(report).encode("utf-8"))
        (stage / "comparison.svg").write_bytes(comparison.encode("utf-8"))
        if mapping is not None:
            (stage / "map.json").write_bytes(_json(mapping).encode("utf-8"))
        (stage / "report.html").write_bytes(html.encode("utf-8"))
        if existing:
            _publish_existing(stage, output, names)
        else:
            stage.rename(output)


def print_summary(report, output, lang="en"):
    """Show the first few findings without flooding batch logs."""
    zh = lang == "zh"
    fields = ({"color": "颜色", "dash": "线型", "marker": "标记"} if zh else
              {"color": "color", "dash": "dash pattern", "marker": "marker"})
    findings = []
    for s in report["series"]:
        if s["mismatches"]:
            what = ("、" if zh else ", ").join(fields[f] for f in s["mismatches"])
            findings.append(f"{s['name']} 的图例与数据不符（{what}）。请同步修改图例。" if zh else
                            f"{s['name']} — update the legend to match the series ({what}).")
    for pair in report["pairs"]:
        if pair["warning"]:
            names = f"{pair['a']} / {pair['b']}"
            plot, key = pair["delta"], pair["legend_delta"]
            findings.append(f"{names} 的灰度差为 {plot}（图中）、{key}（图例）。可在数据旁直接标注系列名。" if zh else
                            f"{names} — gray gaps {plot} in plot, {key} in key. Try direct labels.")
    count = report["warning_count"]
    print(f"警示数量 {count}" if zh else f"{count} warning{'s' if count != 1 else ''}")
    for finding in findings[:5]:
        print("  " + finding)
    if len(findings) > 5:
        print("  其余警示请看完整报告。" if zh else "  See the report for the remaining findings.")
    print("打开报告" if zh else "Open", output / "report.html")


_EXAMPLES = """First run · 首次使用
  python3 -m svg_legend_proof --guide chart.svg -o proof
  python3 -m svg_legend_proof --guide chart.svg -o proof --lang zh
  python3 -m svg_legend_proof examples/mismatch.svg examples/mismatch.json -o demo

Exit codes · 退出码
  0  No warnings / 未触发警示
  1  Report written with warnings / 报告已生成，请核对警示
  2  Input, output or cancellation / 输入输出错误或已取消"""


def _machine_report(report):
    """Stdout-only report plus traceability metadata; report.json stays unchanged."""
    series = report["series"]
    mismatched = sorted(s["name"] for s in series if s["mismatches"])
    return {
        **report,
        "tool_version": __version__,
        "mapping_summary": {
            "series_count": len(series),
            "series_names": sorted(s["name"] for s in series),
            "mismatch_series_count": len(mismatched),
            "mismatch_series_names": mismatched,
            "pair_count": len(report["pairs"]),
            "warning_pair_count": sum(bool(p["warning"]) for p in report["pairs"]),
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python3 -m svg_legend_proof", allow_abbrev=False,
        description="Compare the grayscale of selected SVG lines or bars and their legend keys.",
        epilog=_EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("svg", type=Path, nargs="?", help="plain SVG chart")
    parser.add_argument("mapping", nargs="?", type=Path, help="series map JSON saved by the guide")
    parser.add_argument("-o", "--output", type=Path, help="output folder (never overwrites files)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--guide", action="store_true", help="select marks and keys by number / 交互向导")
    mode.add_argument("--list", action="store_true", help="list SVG references, colors and text")
    parser.add_argument("--lang", choices=["en", "zh"], default="en", help="prompts and summary")
    parser.add_argument("--json", action="store_true",
                        help="print report JSON and trace metadata to stdout / 向标准输出打印 JSON")
    args = parser.parse_args(argv)
    zh = args.lang == "zh"
    if args.json and (args.list or args.guide):
        parser.error("--json cannot be combined with --list or --guide")
    if args.svg is None:
        parser.print_help(sys.stderr)
        return 2
    if args.list and (args.mapping or args.output):
        parser.error("--list takes only the SVG file")
    if args.guide and args.mapping:
        parser.error("--guide creates a map. To replay one, omit --guide.")
    if not (args.list or args.guide or args.mapping):
        parser.error(("没有映射文件？使用向导 / " if zh else "No map yet? Start the guide with ") +
                     "python3 -m svg_legend_proof --guide chart.svg -o proof" +
                     (" --lang zh" if zh else ""))
    if not args.list and not args.output:
        parser.error("请用 -o proof 指定输出文件夹" if zh else "choose an output folder with -o proof")
    if args.guide:
        from .guide import run
        return run(args.svg, args.output, args.lang)
    try:
        if args.list:
            rows = inventory(args.svg)
            print("ref\tid\ttag\tcolor\tposition\ttext")
            for row in rows:
                print(*(row[k] or "-" for k in ("ref", "id", "tag", "color", "position", "text")), sep="\t")
            return 0
        mapping = _read_map(args.mapping)
        report, color_svg, gray_svg = analyze_chart(load_chart(args.svg), args.svg.name, mapping)
        write_report(args.output, report, color_svg, gray_svg)
        if args.json:
            # Pure ASCII stays valid JSON on legacy terminal encodings.
            print(json.dumps(_machine_report(report), ensure_ascii=True, indent=2))
        else:
            print_summary(report, args.output, args.lang)
        return int(bool(report["warning_count"]))
    except (OSError, ValueError, RecursionError) as exc:
        print("错误" if zh else "error:", exc, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("已取消。" if zh else "Cancelled.", file=sys.stderr)
        return 2
