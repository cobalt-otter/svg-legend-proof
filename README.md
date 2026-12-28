# SVG Legend Proof

[中文快速开始](README.zh-CN.md) · [Related tools and evidence](docs/related-tools.md) · [MITNC-1.0](LICENSE)

**Can a student still match each line or bar to its key on a grayscale handout?** Select neighboring series in a simple SVG. Get a local comparison, the gray values of the actual data marks and legend samples, and a warning when grays are close and the selected cues give no way to tell the series apart.

![A dashed West line still has a solid key in this synthetic classroom example.](docs/mismatch.svg)

In this example East and West are blue and orange. Their estimated gray levels are **99 and 101**. West is dashed in the plot, but both legend samples are solid. The checker flags the close pair and the inconsistent West key separately. Change the West key to the same dash pattern and check again.

## Quick start

Unzip the project and open a terminal in the folder containing this README. Run with Python 3.9 or newer. Everything runs locally with the standard library. On Windows, substitute `py -3` for `python3` if needed.

```sh
python3 -m svg_legend_proof examples/mismatch.svg examples/mismatch.json -o proof
python3 -m svg_legend_proof examples/dashes.svg examples/dashes.json -o proof-fixed
```

The first command **intentionally exits 1** after writing two warnings. The second exits 0. Open `proof/report.html` and `proof-fixed/report.html` side by side. Each folder also has a standalone `comparison.svg` and a machine-readable `report.json`. Use a fresh output folder for each run. The source stays unchanged.

## Use your own chart

```sh
python3 -m svg_legend_proof --guide chart.svg -o proof-mine
```

The guide shows 12 shapes at a time. Type `/find East` to search IDs and text or `/find #0078b5` to search colors. Use `/next`, `/prev` and `/list` to browse or reset. Numbers stay the same. At any prompt, `/back` undoes one answer, `/review` shows your choices and `/quit` cancels.

1. Find your data and legend shapes in the numbered list. Enter a series name, the number of its line or all its bar numbers separated by spaces (or a consecutive range such as `7-12`), and the number of its matching legend sample. Pick the short line or color swatch in the legend.
2. If the chart also prints that name **next to the data**, select the text number. Otherwise press Enter. Leave this blank for text found only in the legend.
3. Enter at least two series in the order you want compared. Leave the next name blank to finish. The guide saves a reusable `map.json` with the results. It reads the chart once at startup. Restart if you re-export while choosing. Very long IDs can trigger a fallback to numbered references.

To practice with the included chart, use the original standalone guide. It takes the chart path and a new output folder.

```sh
python3 -m svg_legend_proof.guide examples/lines.svg -o proof-lines
```

Enter `East`, `23`, `21`, Enter for no label, then `West`, `26`, `24`, Enter for no label and Enter again to finish. These numbers refer to this example only. Expect **one warning and exit 1**. The guide saves `proof-lines/map.json`. Replay it without answering the prompts again.

```sh
python3 -m svg_legend_proof examples/lines.svg proof-lines/map.json -o proof-lines-again
```

For your own chart, list the elements or replay the map you saved in `proof-mine`.

```sh
python3 -m svg_legend_proof chart.svg --list
python3 -m svg_legend_proof chart.svg proof-mine/map.json -o proof-again
```

You can also write the map yourself. Use SVG IDs without a leading `#`, or the `@N` references in the list. Recheck numbered references after every export because inserting shapes can change their order.

```json
{
  "series": [
    {"name": "East", "marks": ["east"], "legend": "key-east"},
    {"name": "West", "marks": ["west"], "legend": "key-west"}
  ],
  "pairs": [["East", "West"]],
  "threshold": 12
}
```

- **You choose adjacency.** Omit `pairs` to compare consecutive entries. For crossing lines or more complex arrangements, list exactly the pairs you need. The checker never assumes that drawing order implies proximity.
- Each series uses one or more identically styled marks and one actual legend sample. Optional `label` references a text element spelling the series name. See [grouped bars with direct labels](examples/bars.json). Check the placement, coverage and readability of the labels by eye.
- The report compares the series and its key separately for color, dash pattern and marker shape. An inconsistency counts as one warning per series. A close pair without a distinguishing cue adds one warning per selected pair.
- Exit codes are **0** for no warnings on the selected checks, **1** for warnings with reports, and **2** for invalid input or an output error.

## What a warning means

Each solid fill or stroke is converted to an 8-bit gray level by rounding `0.2126 R + 0.7152 G + 0.0722 B` on RGB byte values. The same conversion drives the picture and the numbers. If the absolute difference in **either** the chart or its keys is at most `threshold` (an integer from 0 to 255, default 12), the pair needs a second cue. This is an adjustable screening rule. It has no calibrated perceptual or printer cutoff.

A distinct dash pattern or marker shape must carry through to the matching keys. For `line` and `polyline` elements with zero dash offset, a first dash that covers the entire line gives no usable gap. Different names on two assigned direct labels also count. A matching color alone, two identical dashes, or two different IDs for the same marker shape do not establish a second cue. Always inspect the chart at final size. Tiny symbols, short dashes, overlaps, paper and toner can change the result. Even a report with zero warnings cannot guarantee readability or print quality.

## Scope and tests

Use **plain, static SVG** with solid-color strokes on `line`, `polyline` or `path`, or solid fills on `rect` bars. Prefer explicit hex colors, a `viewBox` and simple SVG presentation attributes. Export with inline styles and keep labels as text. A drawing with CSS stylesheets, gradients, opacity effects, external resources, scripts or reusable `use` elements needs a simpler export. See [supported inputs and test coverage](docs/verification.md).

This is a limited check for grayscale handouts. It makes no assessment of color vision or WCAG conformance. Only use charts you can share when distributing a report. The comparison contains the whole chart, including unselected elements.

```sh
python3 -m unittest discover -s tests -v
```

本分支中本项目有权授权的原创材料使用 [MITNC-1.0](LICENSE)。已发布的旧版、第三方组件和单独标注许可的快照，均保留各自的原许可。

### Machine-readable stdout (`--json`, v0.2.0)

`python3 -m svg_legend_proof examples/mismatch.svg examples/mismatch.json -o proof-json --json` writes the report files first, then prints JSON to stdout and nothing else. It contains every `report.json` field at the top level plus `tool_version` and `mapping_summary` (`series_count`, sorted `series_names`, `mismatch_series_count`, sorted `mismatch_series_names`, `pair_count`, `warning_pair_count`). The saved `report.json` schema is unchanged. Exit codes remain 0 (no warnings), 1 (warnings, report written) and 2 (input, output or conflict error); failed report writes leave stdout empty. `--json` cannot be combined with `--list` or `--guide`.

Inputs are parsed with a strict element and attribute allowlist; DTDs, entities, processing instructions, event handlers, scripts, stylesheets and external URLs are rejected. The offline HTML report embeds only a base64 SVG image and a restrictive Content-Security-Policy.
