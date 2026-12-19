# Scope and verification · 范围与验收

## Classroom examples · 课堂示例

All data, artwork and maps in `examples/` are synthetic. The warning count includes one per mismatched series and one per ambiguous selected pair. In each example the closest pair has gray values 99 and 101. The default threshold is 12.

以下全是合成数据，颜色、图形和配置都可在 `examples/` 里查看。每个图例不符的系列算一条，每对缺少有效区分线索的相近灰度再算一条。最接近的一对灰度值均为 99 和 101，默认差值阈值为 12。

| SVG and matching JSON | Evidence · 观察 | Warnings · 警示 | Exit · 退出码 |
| --- | --- | ---: | ---: |
| `lines` | Two solid lines and keys · 图中和图例均为实线 | 1 | 1 |
| `mismatch` | West dashed only in the plot · West 只在图中改为虚线 | 2 | 1 |
| `dashes` | West dashed in plot and key · West 图例同步改为虚线 | 0 | 0 |
| `bars` | Oak and Elm named below the bars · 各柱下直接写了系列名 | 0 | 0 |

Try removing the two `label` fields from a copy of `bars.json`. The count changes to 1 because the checker counts only labels explicitly assigned to data. It never guesses the role of nearby text. Look at the comparison to verify each label yourself.

从 `bars.json` 的副本去掉两项 `label`，警示数会变成 1。工具只采用明确指定的直接标注。请在对照图上自行核对文字位置和覆盖范围，尤其要避免把图例中的名称当作数据旁的标注。

## Input contract · 输入约定

| Area | Accepted subset and limits |
| --- | --- |
| Source | UTF-8 SVG up to 4 MiB, maximum 15,000 elements and nesting depth 48. Supply a positive `viewBox` or numeric or pixel dimensions. The preview fits the viewBox into each panel. |
| References | IDs use ASCII letters, digits, underscore and, after the first character, dot, colon or hyphen. `@N` counts candidate lines, polylines, paths, rectangles and text in document order from 1, including axes and backgrounds, excluding definitions. The inventory reports local coordinates before group transforms. |
| Map | UTF-8 JSON up to 1 MiB, 2–200 series, 1–2,000 unordered pairs. Use unique names of 1–200 printable characters. Each data mark, legend sample and optional direct label can be used only once. Direct text is matched with whitespace collapsed. |
| Color | Prefer `#rgb`, `#rrggbb` or integer `rgb(r,g,b)`. A small set of named colors is also supported. Inherited presentation attributes and simple inline styles are read. Lines use stroke and bars use fill. Rectangular keys use fill even when they have outlines. |
| Legends | Lines can have a line sample or a rectangular swatch. A swatch carries no dash or marker evidence. Bars require a rectangular sample. The map associates each sample with its name. The program does not infer the association from key text. |
| Dashes | Positive numeric or px lengths. Odd lists, repeated cycles and phase-equivalent cycles are normalized. A pattern with no gaps counts as solid. Mixed zero lengths with positive gaps are outside the subset. Dash offset and line thickness do not distinguish a pair. |
| Markers | Local `marker-start` or `marker-end` and `marker-mid` on polylines with interior vertices. Use a single filled circle, rectangle or polygon per marker. Comparison groups shapes as circle, rectangle including quadrilaterals, triangle or other polygon. Marker IDs, sizes, orientation and point-by-point placement are not compared. |
| Outside the subset | Complex CSS, gradients, hatching, clipping, partial transparency, hidden elements, linked assets, scripts, animation, DTDs and `use` references are rejected. Separate dots drawn next to lines are not inferred as markers. Mapped paths are checked for command groups and nonzero drawing. Full SVG validation, clipping, proximity, collision and visibility analysis are outside the checks. |

仅支持静态 SVG 子集。优先用明确的十六进制色值、简单行内样式、数字或 px 尺寸。折线图例可选短线或矩形色块，柱图图例选矩形。矩形只读填色，无法传递虚线或点标记。虚线会合并重复周期，标记按形状类别比较。单独画在折线旁的点不自动视作标记。元素清单使用变换前坐标，`@N` 从 1 开始，轴线和背景也会编号。复杂 CSS、渐变、透明效果、裁剪、外链和脚本等不在支持范围内。工具不完整校验路径，也不自动判断遮挡、间距、文字归属或标记是否足够大。

## Local verification · 本地验收

Compared with local commit `60b742f6173b6632d1fdd54b5b47d98a91757d5f` on macOS 27.2.1 arm64. The original suite passed 23 tests on CPython 3.9.6. The updated checkout passed all **54 tests** on CPython 3.9.6 and 3.12.16 using `python3 -B -m unittest discover -s tests -v`. Synthetic inputs only. All four examples above were rerun from the command line and their HTML images matched the standalone SVGs.

| Same input or operation, CPython 3.9.6 | Original | Updated |
| --- | --- | --- |
| 11 malformed or empty mapped paths | 11 reports generated | 11 input errors, no reports |
| Three equivalent marker shapes with different geometry descriptions | No warnings | One warning each |
| Six-unit legend line, nine-unit first dash, zero offset | Distinction credited | Pair and key both flagged |
| Undo wrong data and key choices, then correct them | Exit 2, no result | Exit 0, two series saved |
| 5,000 lines, 100 series, lines of output through first prompt | 5,004 | 18 |
| 48-column terminal, 200-character ID, maximum first-page line length | 236 | At most 48 |
| Long IDs, 1,050 additional marks | Map exceeded 1 MiB | Numbered map replayed with identical JSON result |
| Interrupt during staging of comparison | First file already visible, empty directory left on cancel | No final files, fresh path reusable |

For 12 series of 100 bars each, alternating old and new module runs after a warm-up gave three-run median guide times of **1,188 → 884 ms** and stdout of **54,085 → 4,514 bytes** with identical piped answers. The mapped CLI measured **852 → 891 ms**. On 100 series of 100 bars each, contiguous ranges reduced the input from 50,092 to 1,966 bytes, including line breaks. The checks compared the series, gray levels, pair findings and embedded images. Host load varied. Separate five-run measurements on the 5,000-line chart took 0.401 → 1.795 s. These observations do not establish a general speedup.

The short-dash test covers `line` and `polyline` elements with default or zero offset. It sets `short_dash` or `legend_short_dash` when applicable. Curves, nonzero offsets, cap effects and actual ink coverage still require inspection. The guide uses a single chart snapshot. Cancellation checks covered keyboard input and a simulated interrupted write, without power-loss testing. New output directories are staged and renamed. Existing folders use exclusive file creation with rollback on ordinary write errors.

The updated HTML received structural checks only. No browser acceptance run was completed for the updated keyboard controls or narrow layout. No Windows, Linux, physical printer, photocopier, real student data, specific chart-export application or reader study was tested.

本次仅用合成样例，在 macOS arm64 的 Python 3.9.6 和 3.12.16 上各通过 54 项测试。11 个损坏或空路径现在都拒绝出报告。5,000 条线的向导首屏从 5,004 行缩到 18 行，48 列终端和误选回退已用命令行实测。1,200 根柱的向导耗时中位数从 1,188 毫秒降到 884 毫秒，映射命令从 852 毫秒升到 891 毫秒。不同负载下另有变慢的样例，不能据此推断全面提速。短虚线判断仅覆盖零偏移的直线和折线。新版 HTML 仅做结构检查，未在浏览器复测键盘和窄屏。未验证其他操作系统、断电、实际打印或读者辨认效果。
