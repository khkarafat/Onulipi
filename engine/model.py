"""A page as blocks (paragraphs, tables, pictures, notes) that both the screen and Word are built from.

Lines stay the unit of editing; blocks only say where the lines sit. Lengths are in points,
boxes are pixels of the 300 dpi page image.
  para   {type, lines, align, indent, space, rtl, shade, heading}
  table  {type, widths, indent, space, rtl, ruled, rows: [[{col, span, lines, shade}]]}
  figure {type, box, indent, space}
  note   {type, lines}
"""
import re

from .text import ARABIC, BANGLA, nfc

PT = 72 / 300
LIST_MARK = re.compile(r"^\s*([•◦▪‣·*-]|[(]?[0-9০-৯٠-٩]{1,3}[.)।])\s")


def px(rect):
    return [int(v / PT) for v in rect]


# ---------------------------------------------------------------- PDFs that carry their own text

def style_of(span):
    font, flags = span["font"], span["flags"]
    return {"size": round(span["size"] * 2) / 2, "bold": bool(flags & 16) or "Bold" in font,
            "italic": bool(flags & 2), "mono": "Mono" in font, "color": f"{span['color']:06x}"}


def join_spans(spans):
    """Spans on one baseline to a line: (text, styled segments, rect)."""
    spans = sorted(spans, key=lambda s: s["bbox"][0])
    segments, last = [], None
    for s in spans:
        text = nfc(s["text"])
        if last and s["bbox"][0] - last["bbox"][2] > 0.25 * s["size"] and not (
                segments[-1]["text"].endswith(" ") or text.startswith(" ")):
            segments[-1]["text"] += " "
        style = style_of(s)
        if segments and all(segments[-1][k] == v for k, v in style.items()):
            segments[-1]["text"] += text
        else:
            segments.append({"text": text, **style, "doubts": []})
        last = s
    if segments:
        segments[0]["text"] = segments[0]["text"].lstrip()
        segments[-1]["text"] = segments[-1]["text"].rstrip()
    segments = [s for s in segments if s["text"]]
    rect = [min(s["bbox"][0] for s in spans), min(s["bbox"][1] for s in spans),
            max(s["bbox"][2] for s in spans), max(s["bbox"][3] for s in spans)]
    return "".join(s["text"] for s in segments), segments, rect


def baselines(spans):
    rows = []
    for s in sorted(spans, key=lambda s: (s["origin"][1], s["bbox"][0])):
        if rows and abs(s["origin"][1] - rows[-1][0]["origin"][1]) < 0.5 * s["size"]:
            rows[-1].append(s)
        else:
            rows.append([s])
    return [joined for joined in map(join_spans, rows) if joined[0]]


def segments_of(page):
    """Ruling lines of the page as (horizontal [(y, x0, x1)], vertical [(x, y0, y1)])."""
    across, down = [], []

    def add(x0, y0, x1, y1):
        if abs(y1 - y0) < 2 and abs(x1 - x0) > 8:
            across.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
        elif abs(x1 - x0) < 2 and abs(y1 - y0) > 8:
            down.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))

    for d in page.get_drawings():
        for item in d["items"]:
            if item[0] == "l":
                add(item[1].x, item[1].y, item[2].x, item[2].y)
            elif item[0] == "re":
                r = item[1]
                if r.height < 2 or r.width < 2:
                    add(r.x0, r.y0, r.x1, r.y1)
                elif d.get("color") is not None:
                    for edge in ((r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1),
                                 (r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1)):
                        add(*edge)
    return across, down


def clustered(values):
    out = []
    for v in sorted(values):
        if not out or v - out[-1] > 4:
            out.append(v)
    return out


def grids(page):
    """Ruled tables: [{bbox, edges, rows: [[(col, span, cell box)]]}] from the lines that cross each other."""
    across, down = segments_of(page)
    group = list(range(len(across) + len(down)))

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for i, (y, x0, x1) in enumerate(across):
        for j, (x, y0, y1) in enumerate(down):
            if x0 - 3 <= x <= x1 + 3 and y0 - 3 <= y <= y1 + 3:
                group[root(i)] = root(len(across) + j)
    out = []
    for g in {root(i) for i in range(len(group))}:
        hs = [a for i, a in enumerate(across) if root(i) == g]
        vs = [d for j, d in enumerate(down) if root(len(across) + j) == g]
        xs, ys = clustered(v[0] for v in vs), clustered(h[0] for h in hs)
        if len(xs) < 3 or len(ys) < 2:
            continue
        rows = []
        for top, bottom in zip(ys, ys[1:]):
            mid, row, col = (top + bottom) / 2, [], 0
            while col < len(xs) - 1:
                end = col + 1
                while end < len(xs) - 1 and not any(abs(x - xs[end]) <= 4 and y0 <= mid <= y1 for x, y0, y1 in vs):
                    end += 1
                row.append((col, end - col, [xs[col], top, xs[end], bottom]))
                col = end
            rows.append(row)
        out.append({"bbox": [xs[0], ys[0], xs[-1], ys[-1]], "edges": xs, "rows": rows})
    return sorted(out, key=lambda t: t["bbox"][1])


def shades(page):
    """Filled, not white rectangles: table headers and call-out boxes."""
    out = []
    for d in page.get_drawings():
        fill, r = d.get("fill"), d["rect"]
        if fill and sum(fill) < 2.95 and min(r.width, r.height) >= 8 and r.width < 0.97 * page.rect.width:
            opacity = d.get("fill_opacity")
            if sum(fill) < 0.3 and (opacity or 1) < 0.2:
                continue  # faint black shapes are borders and shadows, not backgrounds
            seen = [c * (1 if opacity is None else opacity) + (1 - (1 if opacity is None else opacity))
                    for c in fill[:3]]
            if 1.5 < sum(seen) < 2.97:  # pale backgrounds only, as they look on white
                out.append((list(r), "".join(f"{int(c * 255):02x}" for c in seen)))
    return out


def pictures(page, tables):
    found = [list(i["bbox"]) for i in page.get_image_info()]
    area = page.rect.width * page.rect.height
    curved = [d for d in page.get_drawings()
              if any(item[0] == "c" for item in d["items"]) and d.get("color") is not None]
    if curved:  # vector diagrams: outlined shapes with curves
        found += [list(r) for r in page.cluster_drawings(drawings=curved)]
    out = []
    for r in sorted(found, key=lambda r: (r[1], r[0])):
        w, h = r[2] - r[0], r[3] - r[1]
        if w < 30 or h < 20 or w * h > 0.9 * area or any(inside(r, t) for t in tables):
            continue
        if not any(inside(r, o) for o in out):
            out.append(r)
    return out


def inside(rect, box):
    x, y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def shade_at(rect, found, min_width=0):
    for box, colour in found:
        overlap = max(0, min(rect[2], box[2]) - max(rect[0], box[0])) * max(0, min(rect[3], box[3]) - max(rect[1], box[1]))
        area = (rect[2] - rect[0]) * (rect[3] - rect[1])
        if inside(rect, box) and box[2] - box[0] >= min_width and overlap > 0.6 * area:
            return colour
    return None


def group_paragraphs(rows, right):
    """rows: [(text, segments, rect)] of one region, top to bottom."""
    groups = []
    for row in rows:
        text, segments, rect = row
        if groups:
            ptext, psegs, prect = groups[-1][-1]
            size = segments[0]["size"]
            first = groups[-1][0][2]
            listed = LIST_MARK.match(groups[-1][0][0])
            joined = (rect[1] - prect[3] < 0.7 * size and psegs[0]["size"] == size and not LIST_MARK.match(text)
                      and right - prect[2] < 4.5 * size
                      and (abs(rect[0] - first[0]) < 3 or (listed and rect[0] > first[0]) or rect[0] < first[0]))
            if joined:
                groups[-1].append(row)
                continue
        groups.append([row])
    return groups


def page_spans(page):
    """Text spans, cut where fake bold begins or ends (a script font without a bold face is
    drawn a second time as an outline over the letters)."""
    outlines = [t["bbox"] for t in page.get_texttrace() if t["type"] == 1]
    out = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                pieces = []  # [bold, chars]
                for char in span["chars"]:
                    bold = any(inside(char["bbox"], o) for o in outlines)
                    if not pieces or pieces[-1][0] != bold:
                        pieces.append([bold, []])
                    pieces[-1][1].append(char)
                for bold, chars in pieces:
                    text = "".join(c["c"] for c in chars)
                    if not text.strip():
                        continue
                    box = [min(c["bbox"][0] for c in chars), span["bbox"][1],
                           max(c["bbox"][2] for c in chars), span["bbox"][3]]
                    out.append({**span, "text": text, "bbox": box, "origin": chars[0]["origin"],
                                "font": span["font"] + ("-Bold" if bold else "")})
    return out


def text_page(page):
    """Returns (lines, info) for a page whose own text is good."""
    found_tables = grids(page)
    table_boxes = [t["bbox"] for t in found_tables]
    figure_boxes = pictures(page, table_boxes)
    fills = shades(page)
    spans = page_spans(page)
    used = set()

    def take(box):
        got = [i for i, s in enumerate(spans) if i not in used and inside(s["bbox"], box)]
        used.update(got)
        return [spans[i] for i in got]

    items = []  # (top, bottom, x0, block without spacing, its lines)
    for table in found_tables:
        edges, rows, lines = table["edges"], [], []
        for row in table["rows"]:
            out = []
            for col, span, box in row:
                mine = baselines(take(box))
                out.append({"col": col, "span": span, "lines": list(range(len(lines), len(lines) + len(mine))),
                            "shade": shade_at(box, fills)})
                lines += mine
            rows.append(out)
        if lines:
            block = {"type": "table", "rtl": False, "ruled": True, "rows": rows,
                     "widths": [round(b - a, 1) for a, b in zip(edges, edges[1:])]}
            items.append((table["bbox"][1], table["bbox"][3], table["bbox"][0], block, lines))
    for box in figure_boxes:
        origin = px(box)
        words = []  # text the PDF itself draws inside the picture
        for s in take(box):
            at = px(s["bbox"])
            words.append({"text": s["text"].strip(), "conf": 100,
                          "box": [at[0] - origin[0], at[1] - origin[1], at[2] - origin[0], at[3] - origin[1]]})
        items.append((box[1], box[3], box[0],
                      {"type": "figure", "box": origin, "words": [w for w in words if w["text"]]}, []))

    free = baselines([s for i, s in enumerate(spans) if i not in used])
    right = max([r[2][2] for r in free] + [b[2] for b in table_boxes + figure_boxes], default=page.rect.width)
    for group in group_paragraphs(free, right):
        rect = [min(r[2][0] for r in group), group[0][2][1], max(r[2][2] for r in group), group[-1][2][3]]
        size = group[0][1][0]["size"]
        block = {"type": "para", "rtl": False, "heading": 0, "shade": shade_at(rect, fills, 0.7 * (right - group[0][2][0])),
                 "align": "left"}
        items.append((rect[1], rect[3], rect[0], block, group))

    left = min((i[2] for i in items), default=0)
    for top, bottom, x0, block, rows in items:
        if block["type"] == "para":
            x1 = max(r[2][2] for r in rows)
            gap_l, gap_r = x0 - left, right - x1
            if gap_l > 30 and abs(gap_l - gap_r) < 12:
                block["align"] = "center"
            elif gap_l > 0.6 * (right - left):
                block["align"] = "right"
            size = rows[0][1][0]["size"]
            block["heading"] = 1 if size >= 18 else 2 if size >= 14 else 0

    lines, layout, previous = [], [], None
    for top, bottom, x0, block, rows in sorted(items, key=lambda i: (round(i[0]), i[2])):
        base = len(lines)
        if block["type"] == "para":
            block["lines"] = list(range(base, base + len(rows)))
        elif block["type"] == "table":
            for row in block["rows"]:
                for cell in row:
                    cell["lines"] = [base + i for i in cell["lines"]]
        block["indent"] = 0 if block.get("align") in ("center", "right") else round(x0 - left, 1)
        block["space"] = 0 if previous is None else round(max(0, top - previous), 1)
        previous = bottom
        layout.append(block)
        for text, segments, rect in rows:
            lines.append({"role": "table" if block["type"] == "table" else "text", "table": None, "rtl": False,
                          "box": px(rect), "text": text, "doubts": [], "segments": segments})
    bounds = [left, min((i[0] for i in items), default=0), right, max((i[1] for i in items), default=0)]
    return lines, {"layout": layout, "size": [round(page.rect.width, 1), round(page.rect.height, 1)],
                   "bounds": [round(v, 1) for v in bounds]}


# ---------------------------------------------------------------- scanned pages

def cells(line):
    """Split an OCR line where the gap between its parts is wide. Cells are in reading order."""
    from .page import reading_order
    parts = sorted(line["segments"], key=lambda s: s["box"][0])
    if len(parts) < 2:
        return [line]
    height = line["box"][3] - line["box"][1]
    groups = [[parts[0]]]
    for s in parts[1:]:
        if s["box"][0] - max(p["box"][2] for p in groups[-1]) > min(height, 90):
            groups.append([s])
        else:
            groups[-1].append(s)
    if len(groups) == 1:
        return [line]
    out = []
    for g in groups:
        ordered = reading_order(g, line["rtl"])
        out.append({**line, "segments": ordered, "text": " ".join(s["text"] for s in ordered),
                    "doubts": sorted({d for s in g for d in s["doubts"]}),
                    "box": [g[0]["box"][0], line["box"][1], max(s["box"][2] for s in g), line["box"][3]]})
    return out[::-1] if line["rtl"] else out


def columns_of(rows):
    """Column intervals from the cells of all rows: overlapping cells of the fullest rows share a column."""
    most = max(len(r) for r in rows)
    found = []
    for x0, x1 in sorted((c["box"][0], c["box"][2]) for r in rows if len(r) == most for c in r):
        if found and x0 < found[-1][1]:
            found[-1][1] = max(found[-1][1], x1)
        else:
            found.append([x0, x1])
    return found


def scan_page(ocr_lines, info, size_px, figures=()):
    """Turn OCR lines into lines (one per table cell) and blocks."""
    body = [l for l in ocr_lines if l["role"] != "footnote"]
    notes = [l for l in ocr_lines if l["role"] == "footnote"]
    every = [l["box"] for l in ocr_lines] + list(figures)
    left = min((b[0] for b in every), default=0)
    right = max((b[2] for b in every), default=size_px[0])
    heights = sorted(l["box"][3] - l["box"][1] for l in body) or [50]
    lh = heights[len(heights) // 2]
    lines, items = [], []  # items: (top, bottom, x0, block)

    def add(line):
        lines.append(line)
        return len(lines) - 1

    i = 0
    while i < len(body):
        line = body[i]
        split = cells(line)
        if len(split) > 1 or line["table"] is not None:
            j, rows = i, []
            while j < len(body) and body[j]["table"] == line["table"] and (
                    line["table"] is not None or len(cells(body[j])) > 1):
                rows.append(cells(body[j]))
                j += 1
            if line["table"] is not None or len(rows) > 1:
                cols = columns_of(rows)
                rtl = sum(body[k]["rtl"] for k in range(i, j)) * 2 >= j - i
                if line["table"] is not None:
                    x0, x1 = info["tables"][line["table"]][0], info["tables"][line["table"]][2]
                else:
                    x0, x1 = cols[0][0], cols[-1][1]
                # text may stick out of the ruled box: no column may get a zero or negative width
                edges = [min(x0, cols[0][0])] + [(a[1] + b[0]) / 2 for a, b in zip(cols, cols[1:])] + [max(x1, cols[-1][1])]
                widths = [max(8.0, round((b - a) * PT, 1)) for a, b in zip(edges, edges[1:])]
                order = list(range(len(cols)))[::-1] if rtl else list(range(len(cols)))
                out = []
                for row in rows:
                    placed = {}
                    for cell in row:
                        mid = (cell["box"][0] + cell["box"][2]) / 2
                        k = min(range(len(cols)), key=lambda k: abs((cols[k][0] + cols[k][1]) / 2 - mid))
                        placed.setdefault(order.index(k), []).append(add(cell))
                    out.append([{"col": c, "span": 1, "lines": ids, "shade": None} for c, ids in sorted(placed.items())])
                block = {"type": "table", "rtl": rtl, "ruled": line["table"] is not None, "rows": out,
                         "widths": [widths[k] for k in order]}
                items.append((body[i]["box"][1], body[j - 1]["box"][3], x0, block))
                i = j
                continue
        x0, _, x1, _ = line["box"]
        gap_l, gap_r = x0 - left, right - x1
        centred = gap_l > 1.5 * lh and gap_r > 1.5 * lh and abs(gap_l - gap_r) < 2 * lh
        heading = (1 if line["box"][3] - line["box"][1] > 1.6 * lh else 2) if line["role"] == "heading" and centred else 0
        previous = items[-1] if items else None
        if previous and previous[3]["type"] == "para" and not heading and not centred:
            block = previous[3]
            p = lines[block["lines"][-1]]
            short = p["box"][0] - left > 1.5 * lh if line["rtl"] else right - p["box"][2] > 1.5 * lh
            indented = (gap_r if line["rtl"] else gap_l) > 0.8 * lh
            if not (block["align"] == "center" or block["heading"] or short or indented or block["rtl"] != line["rtl"]
                    or line["box"][1] - p["box"][3] > 0.9 * lh):
                block["lines"].append(add(line))
                if "..." not in line["text"]:  # long dotted blanks hang LibreOffice when justified
                    block["align"] = "justify"
                items[-1] = (previous[0], line["box"][3], min(previous[2], x0), block)
                i += 1
                continue
        block = {"type": "para", "rtl": line["rtl"], "heading": heading, "shade": None, "lines": [add(line)],
                 "align": "center" if centred else "start"}
        items.append((line["box"][1], line["box"][3], x0, block))
        i += 1
    for box in figures:
        items.append((box[1], box[3], box[0], {"type": "figure", "box": list(box)}))

    layout, previous = [], None
    for top, bottom, x0, block in sorted(items, key=lambda i: (i[0], i[2])):
        start = block.get("align") in ("start", "justify") and len(block.get("lines", ())) == 1 and not block.get("rtl")
        block["indent"] = round((x0 - left) * PT, 1) if block["type"] != "para" or start else 0
        block["space"] = 0 if previous is None else round(max(0, top - previous - 0.6 * lh) * PT, 1)
        previous = bottom
        layout.append(block)
    if notes:
        layout.append({"type": "note", "lines": [add(c) for n in notes for c in [n]]})
    bounds = [left, min((b[1] for b in every), default=0), right, max((b[3] for b in every), default=size_px[1])]
    return lines, {**info, "layout": layout, "size": [round(v * PT, 1) for v in size_px],
                   "bounds": [round(v * PT, 1) for v in bounds]}
