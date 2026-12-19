"""Build a reusable series map by selecting numbered SVG elements."""
import argparse
from pathlib import Path
from shutil import get_terminal_size
import sys
from unicodedata import east_asian_width

from .cli import MAP_LIMIT, _json, print_summary, write_report
from .engine import analyze_chart, describe, mark_style
from .inventory import load_chart, rows_for


PAGE_SIZE = 12
FIELDS = ("name", "marks", "legend", "label")


def _short(value, limit):
    value = value or "-"
    clean = "".join(c if c.isprintable() else "?" for c in value[:limit + 1])
    width = 0
    for i, char in enumerate(clean):
        width += 2 if east_asian_width(char) in {"W", "F"} else 1
        if width > limit:
            return clean[:i - 3] + "..."
    return clean


def _numbers(raw, field, count, tr):
    """Expand only in-bounds intervals, rejecting duplicates as we go."""
    if field == "label" and not raw:
        return []
    result = []
    seen = set()
    for token in raw.replace("，", " ").replace(",", " ").split():
        parts = token.split("-")
        if len(parts) > (2 if field == "marks" else 1):
            raise ValueError(tr("Use ranges only for data, e.g. 2-4.", "只有数据可用范围，如 2-4。"))
        bounds = []
        for item in parts:
            item = item.removeprefix("@")
            if not item.isascii() or not item.isdecimal() or len(item) > len(str(count)):
                raise ValueError(tr(f"Use numbers in range 1-{count}.", f"请输入范围 1-{count} 内的编号。"))
            bounds.append(int(item))
        if not 1 <= bounds[0] <= bounds[-1] <= count:
            raise ValueError(tr(f"Use ascending ranges within 1-{count}.",
                                f"请按从小到大的顺序输入 1-{count} 范围内的编号。"))
        for n in range(bounds[0], bounds[-1] + 1):
            if n in seen:
                raise ValueError(tr(f"Repeated @{n}.", f"编号 @{n} 重复。"))
            seen.add(n)
            result.append(n)
    if not result or (field != "marks" and len(result) > 1):
        raise ValueError(tr("Enter data numbers." if field == "marks" else "Choose one number.",
                            "请输入数据编号。" if field == "marks" else "请选择一个编号。"))
    return result


class _Guide:
    def __init__(self, chart, tr):
        self.chart = chart
        self.tr = tr
        self.width = max(44, min(80, get_terminal_size().columns))
        self.rows = dict(enumerate(rows_for(chart), 1))
        self.shapes = []
        self.text = {}
        for n, row in self.rows.items():
            if row["tag"] == "text":
                self.text.setdefault(row["text"], []).append(n)
            elif row["color"]:
                self.shapes.append(n)
        self.free = set(self.shapes)
        self.rects = {n for n in self.shapes if self.rows[n]["tag"] == "rect"}
        self.matches = self.shapes
        self.start = 0
        # Answers are appended in FIELDS order. Only the last series can be incomplete.
        self.entries = []

    def show(self, numbers):
        print(self.tr("  No. Shape    Color   Position   ID / text",
                      " 编号 元素     颜色    位置       ID / 文字"))
        for n in numbers:
            row = self.rows[n]
            detail = " ".join(filter(None, (row["id"], row["text"])))
            print(f"{n:>5} {row['tag']:<8} {row['color'] or '-':<7} "
                  f"{_short(row['position'], 10):<10} {_short(detail, self.width - 34)}")

    def browse(self, command, query):
        if command == "/find":
            if not query:
                print(self.tr("Try /find line or /find #0078b5.", "试试 /find line 或 /find #0078b5。"))
                return
            term = query.casefold()
            self.matches = [n for n, row in self.rows.items()
                            if any(term in (row[k] or "").casefold()
                                   for k in ("id", "tag", "color", "text"))]
            self.start = 0
        elif command == "/list":
            self.matches = self.shapes
            self.start = 0
        elif command == "/next" and self.start + PAGE_SIZE < len(self.matches):
            self.start += PAGE_SIZE
        elif command == "/prev":
            self.start = max(0, self.start - PAGE_SIZE)
        if not self.matches:
            print(self.tr("No matches. Use /list to show shapes.", "没有匹配项。输入 /list 查看图形。"))
            return
        page = self.matches[self.start:self.start + PAGE_SIZE]
        self.show(page)
        print(f"{self.start + 1}-{self.start + len(page)} / {len(self.matches)}   /prev  /next  /list")

    def review(self, entry):
        def numbers(field):
            return _short(" ".join(map(str, entry.get(field, []))), 30)

        print(_short(entry["name"], 30), self.tr("data", "数据"), numbers("marks"),
              self.tr("key", "图例"), numbers("legend"), self.tr("label", "标注"), numbers("label"))

    def back(self):
        if not self.entries:
            print(self.tr("Already at the first name.", "已在第一个名称，无法继续返回。"))
            return
        field, value = self.entries[-1].popitem()
        if field == "name":
            self.entries.pop()
        elif field in {"marks", "legend"}:
            self.free.update(value)
            self.rects.update(n for n in value if self.rows[n]["tag"] == "rect")
        print(self.tr("Back one answer.", "已返回上一项。"))
        if self.entries:
            self.review(self.entries[-1])

    def command(self, raw):
        cmd, _, query = raw.partition(" ")
        if cmd == "/quit":
            raise EOFError
        if cmd == "/back":
            self.back()
        elif cmd == "/review":
            if not self.entries:
                print(self.tr("No answers yet.", "尚未输入。"))
            for entry in self.entries:
                self.review(entry)
        elif cmd in {"/next", "/prev", "/find", "/list"}:
            self.browse(cmd, query.strip())
        else:
            print(self.tr("/find TERM searches IDs, colors, shapes and text. /list resets.\n"
                          "/prev /next change pages. /review shows answers. /back undoes one.\n"
                          "/quit cancels. Start a name with // for a literal slash.",
                          "/find 关键词 可查 ID、颜色、形状和文字。/list 恢复图形列表。\n"
                          "/prev 上一页，/next 下一页，/review 查看选择，/back 返回上一项。\n"
                          "/quit 取消。名称以斜杠开头时，请输入两个斜杠。"))

    def mapped(self, entry, use_ids=True):
        def ref(n):
            row = self.rows[n]
            return row["id"] if use_ids and row["id"] else row["ref"]

        item = {"name": entry["name"], "marks": [ref(n) for n in entry["marks"]],
                "legend": ref(entry["legend"][0])}
        if entry.get("label"):
            item["label"] = ref(entry["label"][0])
        return item

    def validate(self, entry, field, numbers):
        tr = self.tr
        if field == "label":
            if numbers:
                n = numbers[0]
                # The engine checks exact text and all nested text styles.
                try:
                    describe(self.chart, self.mapped(dict(entry, label=numbers)), set())
                except ValueError as exc:
                    raise ValueError(tr(f"@{n}: choose visible matching text or press Enter.",
                                        f"@{n} 请选择与系列同名的可见文字，或回车跳过。")) from exc
            return
        if field == "legend" and self.rows[entry["marks"][0]]["tag"] == "rect":
            if numbers[0] not in self.rects:
                raise ValueError(tr("Bars need an unused rectangular key.", "柱子需要未用的矩形图例。"))
        first = None
        for n in numbers:
            if n not in self.free:
                raise ValueError(tr(f"@{n}: choose an unused line or filled rectangle.",
                                    f"@{n} 请选择尚未使用的线或填色矩形。"))
            try:
                style = mark_style(self.chart, self.chart.refs[f"@{n}"])
            except ValueError as exc:
                raise ValueError(tr(f"@{n}: choose another shape. {exc}",
                                    f"@{n} 形状无效，请另选。{exc}")) from exc
            if first and first != style:
                raise ValueError(tr(f"@{n}: match the first shape's type, color, dash and marker.",
                                    f"@{n} 与第一个图形的类型、颜色、虚线或标记不同，请重选。"))
            first = style
        if field == "marks":
            remaining = len(self.free) - len(numbers)
            if (remaining < (3 if len(self.entries) == 1 else 1)
                    or (first[0] == "bar" and len(self.rects) == len(numbers))):
                raise ValueError(tr("Leave a legend sample for each of at least two series.",
                                    "至少需要两个系列，请为每个系列留出图例样本。"))

    def collect(self):
        tr = self.tr
        if len(self.free) < 4:
            raise ValueError(tr("Need two data shapes and two legend samples.",
                                "至少需要两个数据图形和两个图例样本。"))
        self.browse("/list", "")
        print(tr("Enter neighboring series in order.\n"
                 "After two, leave the next name blank to finish.\n"
                 "/find TERM  /back undo  /review  /help  /quit",
                 "按顺序输入相邻系列，至少两个。\n"
                 "在下一个名称处回车结束。\n"
                 "/find 关键词  /back 返回  /review  /help  /quit"))
        prompts = {
            "name": tr("Series name", "系列名称"),
            "marks": tr("Data numbers (e.g. 2 5 or 7-9)", "数据编号（如 2 5 或 7-9）"),
            "legend": tr("Legend sample (one line or swatch)", "图例样本编号（一条线或一个色块）"),
            "label": tr("Text by data, outside legend (no. or Enter)",
                        "数据旁同名文字编号（图例除外，无则回车）"),
        }
        while True:
            entry = self.entries[-1] if self.entries and len(self.entries[-1]) < len(FIELDS) else {}
            if not entry and (len(self.free) < 2 or len(self.entries) >= 200):
                break
            field = FIELDS[len(entry)]
            raw = input(prompts[field] + " > ").strip()
            if raw.startswith("/") and not raw.startswith("//"):
                self.command(raw)
                continue
            if field == "name":
                name = " ".join(raw.removeprefix("/").split())
                if not name and len(self.entries) >= 2:
                    break
                if not name or any(s["name"] == name for s in self.entries):
                    print(tr("Enter a new name. At least two series are required.",
                             "请输入不同的名称。至少需要两个系列。"))
                elif len(name) > 200 or not name.isprintable():
                    print(tr("Use up to 200 printable characters.", "名称最多 200 个可打印字符。"))
                else:
                    self.entries.append({"name": name})
                continue
            try:
                numbers = _numbers(raw, field, len(self.rows), tr)
                self.validate(entry, field, numbers)
            except ValueError as exc:
                print(exc)
                continue
            entry[field] = numbers
            if field in {"marks", "legend"}:
                self.free.difference_update(numbers)
                self.rects.difference_update(numbers)
            if field == "legend":
                self.review(entry)
                labels = self.text.get(entry["name"], [])
                if labels:
                    self.show(labels[:PAGE_SIZE])
                    if len(labels) > PAGE_SIZE:
                        print(tr("More matches? Use /find and /next.", "用 /find 和 /next 查看更多匹配。"))
        mapping = {"series": [self.mapped(entry) for entry in self.entries]}
        if len(_json(mapping).encode("utf-8")) > MAP_LIMIT:
            print(tr("Long IDs. Saving @numbers instead. Recheck them after editing the SVG.",
                     "ID 过长，已改用 @编号。编辑 SVG 后请重新核对编号。"))
            mapping = {"series": [self.mapped(entry, use_ids=False) for entry in self.entries]}
        return mapping


def run(chart_path, output, lang):
    def tr(en, zh):
        return zh if lang == "zh" else en

    try:
        if output.exists() or output.is_symlink():
            raise ValueError(tr("Choose a new output folder.", "请指定尚不存在的输出目录。"))
        chart = load_chart(chart_path)
        mapping = _Guide(chart, tr).collect()
        report, color, gray = analyze_chart(chart, chart_path.name, mapping)
        write_report(output, report, color, gray, mapping=mapping)
    except (EOFError, KeyboardInterrupt):
        print(tr("\nCancelled.", "\n已取消。"), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(tr("Error", "错误"), exc, file=sys.stderr)
        return 2
    print_summary(report, output, lang)
    print(tr("Reusable map", "可复用的映射"), output / "map.json")
    return int(report["warning_count"] > 0)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python3 -m svg_legend_proof.guide",
        description=__doc__ + " 按编号选择图形，生成可复用的系列映射。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Practice · 练习（中文向导请在末尾加 --lang zh）\n"
               "  %(prog)s examples/lines.svg -o proof-lines",
    )
    parser.add_argument("chart", type=Path, help="plain SVG chart / 普通 SVG 图表")
    parser.add_argument("-o", "--output", required=True, type=Path, help="new output folder / 新输出目录")
    parser.add_argument("--lang", choices=["en", "zh"], default="en", help="guide language / 向导语言")
    args = parser.parse_args(argv)
    return run(args.chart, args.output, args.lang)


if __name__ == "__main__":
    from .cli import prepare_terminal

    prepare_terminal()
    sys.exit(main())
