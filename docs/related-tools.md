# Where this check helps · 为什么检查图例

Brandeis University’s [grayscale exercise](https://www.brandeis.edu/web-accessibility/creating-content/color.html) asks readers to distinguish the parts of a graphic **and match them to its legend**. [George Washington University](https://accessibility.gwu.edu/standards-and-best-practices?expand=1&scroll=color-contrast) gives grayscale examples using line styles, point symbols and direct labels. For a handout, changing one line to dashes without updating its legend can leave the reader guessing which line is which.

把讲义中的一条折线改成虚线后，图例如果仍是两条实线，学生看得出有两条线，却可能说不出哪一条代表哪一组。上面的教学指南把灰度下区分图形、对应图例、使用线型或直接标注列为具体检查项。

## Tools to use first · 已有工具

| First-party source | Documented use | What still needs checking for this task |
| --- | --- | --- |
| [Research Figure, Grayscale Print Preview](https://researchfigure.com/tools/grayscale-print-preview) | Compares original and grayscale raster images, clusters pixel colors, warns on close pairs and exports a PNG. | Check this first for a PNG or JPG. Series, legend samples, marker shapes and direct labels are not inputs to its pixel-pair test. |
| [XpertScientific, Scientific Figure Checker](https://xpertscientific.com/en/figure-checker/) | Accepts SVG, previews grayscale and checks publication requirements such as reproduction width and line width. | The published form takes a figure and publication settings. It has no field for pairing a particular mark with its key or selecting neighbors. |
| [VisuaLint, authors’ paper, Fig. 4 and §4.1](https://aspen-hopkins.com/assets/visualint.pdf#page=5) | Inspects Vega-Lite and its rendered SVG for issues including similar colors in CIELAB and missing legends. | A present but uninformative legend after conversion to gray is a different case from a missing legend or similar source colors. |
| [SVG Semantic Layout Auditor, project README](https://github.com/edilec/svg-semantic-layout-auditor#what-it-checks) | Checks SVG structure, accessibility names, references, active content and estimated text overflow. | A well-formed, labelled SVG can still have indistinguishable series keys. The published checks cover structure and layout. |

For the specific workflow here, map each series to its sample, choose which pairs are adjacent, then compare the evidence on both sides under the same grayscale conversion. These findings cover the cited documentation only. A printed copy at the intended size and a reader’s judgment remain important.

位图灰度预览和主色碰撞可以直接用 Research Figure。SVG 的出版尺寸和灰度预览可用 XpertScientific。VisuaLint 论文讨论了颜色相近和缺失图例，SVG Semantic Layout Auditor 可查结构、引用和文字布局。这些公开说明中没有找到把指定系列逐一配对到图例、只核对指定相邻关系并比较辅助线索的完整流程。这里记录的是文档范围，不能据此推断其他工具都不具备这些能力。实际打印仍需按目标尺寸打样，请读者核对。
