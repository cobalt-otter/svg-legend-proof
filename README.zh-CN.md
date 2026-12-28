# SVG Legend Proof · 讲义灰度核对

[English quick start](README.md) · [现有工具与缺口](docs/related-tools.md) · [MITNC-1.0 许可证](LICENSE)

**把彩色讲义换成灰度，学生还能把线和柱对应到图例吗？** 选出需要比较的相邻系列，工具会分别核对图中标记和图例样本，生成本地对照图、灰度数值和改图建议。

![课堂合成示例。West 数据线已改成虚线，图例仍是实线。](docs/mismatch.svg)

这张示例图里，East 的蓝色和 West 的橙色转成灰度后分别为 **99 和 101**。West 在图中已经是虚线，图例却仍画成实线。此时出现两条警示，一条提醒两个系列的灰度接近、缺少能对应图例的区分线索，另一条指出 West 图例的线型不符。

## 快速开始

解压后，在本文件所在的文件夹打开终端。需要 Python 3.9 或更高版本，无需安装额外依赖，全程可断网运行。Windows 可按本机配置把 `python3` 换成 `py -3`。

```sh
python3 -m svg_legend_proof examples/mismatch.svg examples/mismatch.json -o proof
python3 -m svg_legend_proof examples/dashes.svg examples/dashes.json -o proof-fixed
```

第一条命令会写入两条警示，**预期退出码为 1**。第二张图同步改了图例，退出码为 0。分别打开 `proof/report.html` 和 `proof-fixed/report.html` 即可对照。每份结果还含独立的 `comparison.svg` 对照图和供程序读取的 `report.json`。每次请用新的输出文件夹，原图保持不变。

## 核对自己的图

把 `chart.svg` 换成文件名或路径。中文向导按编号选择元素，不用改 SVG 或手写配置。部分输入错误的详细原因会以英文显示。

```sh
python3 -m svg_legend_proof --guide chart.svg -o proof-mine --lang zh
```

每页显示 12 个图形。输入 `/find East` 查 ID 或文字，输入 `/find #0078b5` 查颜色。`/next` 和 `/prev` 翻页，`/list` 恢复列表，原编号不变。任何提示下均可用 `/back` 撤销上一个回答，`/review` 核对选择，`/quit` 取消。

1. 看编号、颜色、坐标和文字找到目标系列。输入系列名、数据线编号或同组各柱的编号（用空格隔开，连续编号可写成 `7-12`），再输入图例中对应的短线或色块编号。
2. 如果系列名还**直接写在数据旁边**，选那段文字的编号。只有图例中有名称时，留空回车。
3. 按希望比较的相邻顺序输入至少两个系列。在下一次询问系列名时直接回车结束。向导会同时保存可复用的 `map.json`。向导只在启动时读取一次图表。若中途重新导出，请重启向导。ID 过长时会自动改用编号。

用随附图表练习时，可以使用原来的独立向导入口。请同时指定图表和新的输出文件夹。

```sh
python3 -m svg_legend_proof.guide examples/lines.svg -o proof-lines --lang zh
```

逐行输入 `East`、`23`、`21`，空行跳过直接标注，再输入 `West`、`26`、`24`，用两个空行分别跳过标注和结束。编号只适用于这张示例图。预期生成 **1 条警示，退出码为 1**。向导会保存 `proof-lines/map.json`，可用以下命令直接复查。

```sh
python3 -m svg_legend_proof examples/lines.svg proof-lines/map.json -o proof-lines-again --lang zh
```

换回自己的图表后，可列出元素，或使用之前保存在 `proof-mine` 的映射复查。

```sh
python3 -m svg_legend_proof chart.svg --list
python3 -m svg_legend_proof chart.svg proof-mine/map.json -o proof-again
```

也可以手写映射。引用用 SVG 的 ID（省略 `#`）或列表中的 `@编号`。重新导出 SVG 后，元素顺序可能改变，请重新核对编号。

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

- **相邻关系由你指定。** 省略 `pairs` 时只比较列表中前后相邻的两个系列。遇到交叉折线等情况，用 `pairs` 逐对列出要检查的组合。程序不从图形位置推断相邻关系。
- `marks` 列出同系列、样式一致的数据图形，`legend` 指向图例样本。可选的 `label` 指向直接标注系列名的文字。可参考[分组柱图的标注](examples/bars.json)。请目测标注是否贴近相应数据、覆盖了需要区分的各组且读得清。
- 图例与数据的颜色、虚线或标记不符，每个系列记一条警示。灰度接近且没有匹配区分线索，每对再记一条。
- 退出码 **0** 表示指定检查未触发警示，**1** 表示已写入含警示的报告，**2** 表示输入或输出出错。

## 判断依据与限制

对 RGB 各通道 0 到 255 的数值计算 `0.2126 R + 0.7152 G + 0.0722 B`，取最接近的整数，作为图中和报告中的灰度值。只要数据或图例任一处的灰度绝对差不超过 `threshold`（可选整数 0 到 255，默认 12），就核对是否还有区分线索。12 是方便筛查的可调参数，没有经过印刷或视觉阈值校准。

能区分两组的虚线或标记形状也要在各自图例里对应得上。对偏移为零的直线 `line` 和折线 `polyline`，如果第一段虚线覆盖整条线，看不到间隔，就不能用来区分。两组各有与系列名相符的直接标注，也会计为区分线索。相同虚线、同形标记换了 ID，或只有图例中的文字，均不能单独解除警示。小标记、过短的线段、遮挡、纸张和墨粉都会影响实际结果。即使没有警示，也请按目标尺寸打样核对。

适用于**普通静态 SVG**，折线用实色描边的 `line`、`polyline` 或 `path`，柱子用实色填充的 `rect`。建议保留 `viewBox`，使用十六进制色值和行内样式，保留文字元素。含 CSS 样式表、渐变、透明效果、外部资源、脚本或 `use` 引用的图，请先简化导出。详见[输入范围与实测记录](docs/verification.md)。

这里只核对灰度讲义，不模拟色觉，也不判断 WCAG 合规性。对照图包含未选中的内容，请在分享前核对整张图。

```sh
python3 -m unittest discover -s tests -v
```

### 机器可读标准输出（`--json`）

在输出目录后加 `--json`：工具照常写好报告文件，再只向标准输出打印 JSON（包含 `report.json` 全部字段及 `tool_version`、`mapping_summary` 汇总元数据），磁盘上的 `report.json` 不变。退出码仍为 0（无警示）、1（有警示）或 2（输入/输出/参数冲突错误，此时标准输出为空）。`--json` 不能与 `--list` 或 `--guide` 同用。
