"""Saved page data to an editable Word file.

  .venv/bin/python -m engine.word BOOK.pdf --pages 1-30 --out output/book.docx [--mark-doubt] [--honorific]
"""
import argparse
import collections
import difflib
import functools
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from xml.sax.saxutils import escape

import cv2
import docx
import pymupdf
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_LINE_SPACING
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor
from fontTools.ttLib import TTFont
from lxml import etree

from . import drawing
from .read import page_list
from .store import Store

SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
ARABIC_CHAR = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
OTHER_CHAR = re.compile(r"[\u0980-\u09FFA-Za-z]")
HONORIFIC = re.compile(r"সাল্লাল্লাহু\s+[‘'’]?আলাইহি\s+ওয়া\s?সাল্লাম")
NOTE = re.compile(r"^\s*([০-৯0-9]{1,2})\s*[।.]\s*")
UNREAD_PAGE = "[এই পাতা এখনো পড়া হয়নি]"


@dataclass
class Preset:
    width: float = 5.5      # inches
    height: float = 8.5
    margin: float = 0.5
    bangla_font: str = "Kalpurush"
    arabic_font: str = "KacstOne"
    bangla_size: float = 11
    arabic_size: float = 14
    honorific: bool = False
    mark_doubt: bool = False
    original: bool = True   # for PDFs with their own text: same page size and letter sizes as the PDF


# tighter spacing first, then smaller type; never below 10 pt: (size change, line spacing)
FIT = [(0, 1.0), (0, 0.92), (-0.5, 0.9), (-1, 0.88), (-1, 0.82)]


def load_pages(store, job, numbers):
    """{page: {lines, info}} with the user's latest corrections applied; None for unread pages."""
    done = store.done(job)
    fixes = store.fixes(job)
    out = {}
    for n in numbers:
        if n not in done:
            out[n] = None
            continue
        source, info = store.db.execute("SELECT source, info FROM pages WHERE job=? AND page=?", (job, n)).fetchone()
        info = json.loads(info)
        lines = []
        for r in store.lines(job, n):
            line = {"role": r["role"], "rtl": bool(r["rtl"]), "box": json.loads(r["box"]), "text": r["text"],
                    "doubts": json.loads(r["doubts"]), "segments": json.loads(r["segments"])}
            if (n, r["idx"]) in fixes:
                line.update(text=" ".join(fixes[n, r["idx"]].split()), doubts=[], fixed=True)
            lines.append(line)
        if "layout" not in info:  # saved by an older version: one paragraph per line
            info["layout"] = [{"type": "para", "lines": [i], "align": "start", "indent": 0, "space": 0,
                               "rtl": l["rtl"], "shade": None, "heading": 0} for i, l in enumerate(lines)]
        out[n] = {"lines": lines, "info": info, "text_page": source == "text"}
    return out


def doubtful_words(line):
    found = set()
    if line.get("fixed"):
        return found
    for s in line["segments"]:
        words = s["text"].split()
        if {"low_confidence", "unreadable", "repeated"} & set(s["doubts"]):
            found.update(words)
        found.update(words[int(i)] for i in s.get("doubt_words", {}) if int(i) < len(words))
    return found


def styled(line):
    """[(text, style or None)]: a PDF line keeps its styles, also after a correction."""
    text, segments = line["text"], line["segments"]
    if not segments or "size" not in segments[0]:
        return [(text, None)]
    old = "".join(s["text"] for s in segments)
    styles = [s for s in segments for _ in s["text"]]
    if old != text:
        new = [None] * len(text)
        for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, old, text, autojunk=False).get_opcodes():
            for k in range(b2 - b1):
                new[b1 + k] = styles[min(a1 + min(k, max(a2 - a1 - 1, 0)), len(styles) - 1)]
        styles = new
    out = []
    for char, style in zip(text, styles):
        if out and out[-1][1] is style:
            out[-1][0] += char
        else:
            out.append([char, style])
    return [(t, st) for t, st in out]


def split_footnotes(body_text, notes):
    """Real footnotes only where the printed mark is found in the body text."""
    grouped = []
    for line in notes:
        m = NOTE.match(line["text"])
        if m:
            grouped.append({"mark": m.group(1), "text": line["text"]})
        elif grouped:
            grouped[-1]["text"] += " " + line["text"]
        else:
            return []
    for note in grouped:
        if not any(note_mark(note).search(t) for t in body_text):
            return []
    return grouped


def note_mark(note):
    return re.compile(r"(?<=[^\s০-৯0-9])" + note["mark"] + r"(?![০-৯0-9])")


def child(parent, tag, **attrs):
    el = OxmlElement(tag)
    for k, v in attrs.items():
        el.set(qn("w:" + k), str(v))
    parent.append(el)
    return el


def runs_of(text):
    """[(is_arabic, text)]: neutral characters stay with the run before them."""
    out = []
    for token in re.findall(r"\s+|[^\s]+", text):
        for piece in re.findall(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+|[^\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+", token):
            arabic = bool(ARABIC_CHAR.search(piece))
            neutral = not arabic and not OTHER_CHAR.search(piece)
            if out and (neutral or out[-1][0] == arabic):
                out[-1][1] += piece
            else:
                out.append([arabic, piece])
    return out


ALIGN = {"center": WD_ALIGN_PARAGRAPH.CENTER, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
         "right": WD_ALIGN_PARAGRAPH.RIGHT}


def page_geometry(pages, preset):
    """(width, height, left, right, top, bottom) in points."""
    own = [d["info"] for d in pages.values() if d and d["text_page"] and "bounds" in d["info"]]
    if preset.original and own:
        width, height = own[0]["size"]
        left = max(18, min(i["bounds"][0] for i in own))
        right = max(18, width - max(i["bounds"][2] for i in own))
        top = max(18, min(i["bounds"][1] for i in own) - 4)
        return width, height, left - 2, right - 6, top, 18
    m = preset.margin * 72
    return preset.width * 72, preset.height * 72, m, m, m, m


class Writer:
    def __init__(self, preset, geometry=None):
        self.p = preset
        self.doc = docx.Document()
        sec = self.doc.sections[0]
        width, height, left, right, top, bottom = geometry or page_geometry({}, preset)
        sec.page_width, sec.page_height = Pt(width), Pt(height)
        sec.left_margin, sec.right_margin = Pt(left), Pt(right)
        sec.top_margin, sec.bottom_margin = Pt(top), Pt(bottom)
        self.text_width = width - left - right
        self.scale = 1
        normal = self.doc.styles["Normal"]
        normal.paragraph_format.space_after = Pt(0)
        normal.paragraph_format.space_before = Pt(0)
        self.style_fonts(normal.element.get_or_add_rPr(), preset.bangla_font, preset.bangla_size)
        for level in (1, 2):
            style = self.doc.styles[f"Heading {level}"]
            rpr = style.element.get_or_add_rPr()
            for old in rpr.findall(qn("w:rFonts")):
                rpr.remove(old)
            self.style_fonts(rpr, preset.bangla_font, preset.bangla_size + 4 - level)
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.paragraph_format.space_before = Pt(0)
            style.paragraph_format.space_after = Pt(4)
        self.notes = []
        self.diagrams = 0
        self.fit = (0, 1.0)
        self.first = True

    def style_fonts(self, rpr, font, size):
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            rpr.insert(0, fonts)
        for key in list(fonts.attrib):
            del fonts.attrib[key]
        for key in ("ascii", "hAnsi", "cs", "eastAsia"):
            fonts.set(qn("w:" + key), font)
        for tag in ("w:sz", "w:szCs"):
            for old in rpr.findall(qn(tag)):
                rpr.remove(old)
            child(rpr, tag, val=int(size * 2))

    def run(self, paragraph, text, arabic, heading=0, mark=False, small=False, style=None):
        r = paragraph.add_run(text)
        base = self.p.arabic_size if arabic else self.p.bangla_size
        size = base + (4 - heading if heading else 0) - (2 if small else 0) + self.fit[0]
        size = max(10, round(size * 2) / 2)
        font = self.p.arabic_font if arabic else self.p.bangla_font
        if style and self.p.original:  # the PDF's own sizes may be under 10 pt: keep them
            size = round(max(min(style["size"], 10), style["size"] + self.fit[0]) * 2) / 2
        if style and style["mono"] and not arabic and text.isascii():
            font = "Courier New"
        rpr = r._r.get_or_add_rPr()
        fonts = rpr.get_or_add_rFonts()
        for key in ("ascii", "hAnsi", "cs", "eastAsia"):
            fonts.set(qn("w:" + key), font)
        r.font.size = Pt(size)
        r.font.cs_bold = bool(heading) or None
        r.font.rtl = arabic or None
        rpr.get_or_add_sz()
        for old in rpr.findall(qn("w:szCs")):
            rpr.remove(old)
        cs = OxmlElement("w:szCs")
        cs.set(qn("w:val"), str(int(size * 2)))
        rpr.find(qn("w:sz")).addnext(cs)
        if style:
            r.font.bold = style["bold"] or None
            r.font.cs_bold = style["bold"] or None
            r.font.italic = style["italic"] or None
            if style["color"] != "000000":
                r.font.color.rgb = RGBColor.from_string(style["color"].upper())
        if mark:
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        return r

    def text(self, paragraph, text, doubts=(), heading=0, small=False, style=None):
        if self.p.honorific:
            text = HONORIFIC.sub("ﷺ", text)
        for arabic, piece in runs_of(text):
            if not (self.p.mark_doubt and doubts):
                self.run(paragraph, piece, arabic, heading, small=small, style=style)
                continue
            for token in re.findall(r"\s+|[^\s]+", piece):
                self.run(paragraph, token, arabic, heading, mark=token in doubts, small=small, style=style)

    def paragraph(self, holder, rtl, align=None, heading=0, existing=None):
        para = existing or holder.add_paragraph(style=f"Heading {heading}" if heading else None)
        para.paragraph_format.line_spacing = self.fit[1]
        if rtl:
            para._p.get_or_add_pPr().insert_element_before(
                OxmlElement("w:bidi"), "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:jc", "w:rPr",
                "w:sectPr", "w:pPrChange")
        # in a bidi paragraph "left" means the start side, which is the right
        para.alignment = align
        return para

    def shade(self, element, colour):
        shd = OxmlElement("w:shd")
        for key, value in (("val", "clear"), ("color", "auto"), ("fill", colour.upper())):
            shd.set(qn("w:" + key), value)
        if element.tag == qn("w:tcPr"):
            element.insert_element_before(shd, "w:noWrap", "w:tcMar", "w:textDirection", "w:vAlign", "w:hideMark")
        else:
            element.insert_element_before(shd, "w:tabs", "w:bidi", "w:spacing", "w:ind", "w:jc", "w:rPr", "w:sectPr")

    def gap(self, points):
        """Vertical room before a table or picture."""
        if points >= 2:
            para = self.doc.add_paragraph()
            para.paragraph_format.line_spacing = Pt(max(1, points * self.fit[1]))
            para.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY

    def fill(self, para, lines, block, waiting=()):
        """Write the lines of one paragraph or cell, joined by spaces."""
        heading = block.get("heading", 0)
        for k, line in enumerate(lines):
            doubts = doubtful_words(line)
            parts = styled(line)
            if k:
                self.text(para, " ", style=parts[0][1] if parts else None)
            for text, style in parts:
                for note in list(waiting):
                    m = note_mark(note).search(text)
                    if m:
                        self.text(para, text[:m.start()], doubts, heading, style=style)
                        self.footnote(para, note)
                        text = text[m.end():]
                        waiting.remove(note)
                self.text(para, text, doubts, heading, style=style)

    def add_para(self, block, lines, waiting):
        heading = block["heading"]
        para = self.paragraph(self.doc, block["rtl"], ALIGN.get(block["align"]), heading)
        fmt = para.paragraph_format
        fmt.space_before = Pt(block["space"] * self.scale * self.fit[1])
        if block["indent"] >= 3:
            fmt.left_indent = Pt(block["indent"] * self.scale)
        if block["shade"]:
            self.shade(para._p.get_or_add_pPr(), block["shade"])
        self.fill(para, [lines[i] for i in block["lines"]], block, waiting)

    def add_table(self, block, lines, waiting):
        self.gap(block["space"] * self.scale)
        widths = [w * self.scale for w in block["widths"]]
        table = self.doc.add_table(rows=len(block["rows"]), cols=len(widths))
        table.autofit = False
        props = table._tbl.tblPr
        if block["ruled"]:
            borders = OxmlElement("w:tblBorders")
            for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
                child(borders, "w:" + side, val="single", sz=4, space=0, color="BFBFBF" if self.scale == 1 else "000000")
            props.insert_element_before(borders, "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook")
        if block["rtl"]:  # the first cell is the one on the right of the page
            props.insert_element_before(OxmlElement("w:bidiVisual"), "w:tblStyleRowBandSize", "w:tblStyleColBandSize",
                                        "w:tblW", "w:jc", "w:tblLook")
        for column, width in zip(table.columns, widths):
            column.width = Pt(width)
        for r, row in enumerate(block["rows"]):
            for k, width in enumerate(widths):
                table.cell(r, k).width = Pt(width)
            for cell in row:
                target = table.cell(r, cell["col"])
                if cell["span"] > 1:
                    target = target.merge(table.cell(r, min(len(widths), cell["col"] + cell["span"]) - 1))
                if cell["shade"]:
                    self.shade(target._tc.get_or_add_tcPr(), cell["shade"])
                para = target.paragraphs[0]
                if not cell["lines"]:
                    continue
                mine = [lines[i] for i in cell["lines"]]
                text = " ".join(l["text"] for l in mine)
                rtl = len(ARABIC_CHAR.findall(text)) > len(OTHER_CHAR.findall(text))
                self.paragraph(None, rtl, existing=para)
                self.fill(para, mine, {}, waiting)

    def add_figure(self, block, image):
        self.gap(block["space"] * self.scale)
        x0, y0, x1, y1 = block["box"]
        crop = cv2.imread(str(image))[max(0, y0):y1, max(0, x0):x1]
        width = min((x1 - x0) * 0.24 * self.scale, self.text_width)
        para = self.doc.add_paragraph()
        para.add_run().add_picture(io.BytesIO(cv2.imencode(".png", crop)[1].tobytes()), width=Pt(width))
        if block["indent"] >= 3:
            para.paragraph_format.left_indent = Pt(min(block["indent"] * self.scale, self.text_width - width))

    def add_diagram(self, block, lines):
        self.gap(block["space"] * self.scale)
        x0, y0, x1, y1 = block["box"]
        width, height = x1 - x0, y1 - y0
        points = min(width * 0.24 * self.scale, self.text_width)
        factor = points / (width * 0.24)
        boxes = []
        for i in block["lines"]:
            a, b, c, d = lines[i]["box"]
            a, b, c, d = a - x0, b - y0, c - x0, d - y0
            wide, tall = (c - a) * 1.35 + 12, (d - b) * 2.2  # the Word font may be wider than the printed one
            if a < 0.04 * width:  # a label at the left edge stays where it starts
                boxes.append(([a, (b + d - tall) / 2, a + wide, (b + d + tall) / 2], WD_ALIGN_PARAGRAPH.LEFT))
            else:
                left = max(0, min((a + c - wide) / 2, width - wide))
                boxes.append(([left, (b + d - tall) / 2, left + wide, (b + d + tall) / 2], WD_ALIGN_PARAGRAPH.CENTER))
        self.diagrams += 1
        element, holders = drawing.group(self.diagrams, block["shapes"], boxes, (width, height),
                                         points * 12700 / width)
        for holder, i, (_, align) in zip(holders, block["lines"], boxes):
            p = OxmlElement("w:p")
            holder.append(p)
            para = docx.text.paragraph.Paragraph(p, self.doc._body)
            para.paragraph_format.space_before = para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.line_spacing = 1.0
            para.alignment = align
            line = lines[i]
            doubts = doubtful_words(line)
            for text, style in styled(line):
                self.text(para, text, doubts, style=style)
            for run in para.runs:  # small labels stay small, or they would not fit the drawing
                size = max(4, round(line["segments"][0]["size"] * factor * 2) / 2)
                run.font.size = Pt(size)
                run._r.rPr.find(qn("w:szCs")).set(qn("w:val"), str(int(size * 2)))
        holder_para = self.doc.add_paragraph()
        holder_para.add_run()._r.append(element)
        if block["indent"] >= 3:
            holder_para.paragraph_format.left_indent = Pt(max(0, min(block["indent"] * self.scale, self.text_width - points)))

    def add_page(self, data, image=None):
        start = len(self.doc.element.body) - 1  # before the final section properties
        lines = data["lines"] if data else []
        layout = data["info"]["layout"] if data else []
        if data:
            bounds = data["info"].get("bounds")
            wide = bounds[2] - bounds[0] if bounds else self.text_width
            self.scale = 1 if data["text_page"] and self.p.original else min(1.5, self.text_width / max(wide, 1))
        notes = [lines[i] for b in layout if b["type"] == "note" for i in b["lines"]]
        real = split_footnotes([l["text"] for b in layout if b["type"] == "para" for l in (lines[i] for i in b["lines"])],
                               notes)
        waiting = list(real)
        if data is None:
            self.text(self.paragraph(self.doc, False, WD_ALIGN_PARAGRAPH.CENTER), UNREAD_PAGE)
        for block in layout:
            if block["type"] == "para":
                self.add_para(block, lines, waiting)
            elif block["type"] == "table":
                self.add_table(block, lines, waiting)
            elif block["type"] == "diagram":
                self.add_diagram(block, lines)
            elif block["type"] == "figure" and image and Path(image).exists():
                self.add_figure(block, image)
            elif block["type"] == "note" and not real:  # word lists and unmatched notes: at the foot, under a rule
                for k, line in enumerate(notes):
                    para = self.paragraph(self.doc, line["rtl"])
                    if k == 0:
                        border = OxmlElement("w:pBdr")
                        child(border, "w:top", val="single", sz=4, space=2)
                        para._p.get_or_add_pPr().insert_element_before(
                            border, "w:shd", "w:tabs", "w:bidi", "w:spacing", "w:ind", "w:jc", "w:rPr")
                    self.text(para, line["text"], doubtful_words(line), small=True)
        if len(self.doc.element.body) - 1 == start:
            self.doc.add_paragraph()
        if not self.first:
            element = self.doc.element.body[start]
            if element.tag == qn("w:tbl"):
                new = self.doc.add_paragraph()
                new.paragraph_format.line_spacing = Pt(1)
                element.addprevious(new._p)
                element = new._p
            element.get_or_add_pPr()
            docx.text.paragraph.Paragraph(element, self.doc._body).paragraph_format.page_break_before = True
        self.first = False

    def footnote(self, paragraph, note):
        number = len(self.notes) + 1
        run = self.run(paragraph, "", False)
        run.font.superscript = True
        child(run._r, "w:footnoteReference", id=number, customMarkFollows=1)
        child(run._r, "w:t").text = note["mark"]
        self.notes.append(note)

    def save(self, path):
        if self.notes:
            self.add_footnote_part()
        self.doc.save(str(path))

    def add_footnote_part(self):
        font = escape(self.p.bangla_font, {'"': "&quot;"})
        out = [f'<w:footnotes {nsdecls("w")}>']
        for i, kind in ((-1, "separator"), (0, "continuationSeparator")):
            out.append(f'<w:footnote w:type="{kind}" w:id="{i}"><w:p><w:r><w:{kind}/></w:r></w:p></w:footnote>')
        size = int(max(10, self.p.bangla_size - 1) * 2)
        rpr = (f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}" w:eastAsia="{font}"/>'
               f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
        for number, note in enumerate(self.notes, 1):
            # the printed mark is written at the reference and repeated here as plain text
            out.append(f'<w:footnote w:id="{number}"><w:p><w:r><w:rPr>{rpr}</w:rPr>'
                       f'<w:t xml:space="preserve">{escape(note["text"])}</w:t></w:r></w:p></w:footnote>')
        out.append("</w:footnotes>")
        part = Part(PackURI("/word/footnotes.xml"),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
                    "".join(out).encode(), self.doc.part.package)
        self.doc.part.relate_to(part, RT.FOOTNOTES)


def copy_fonts(profile, preset):
    """Headless LibreOffice does not see the user's fonts, so hand them to its profile."""
    target = Path(profile) / "user" / "fonts"
    target.mkdir(parents=True)
    for family in (preset.bangla_font, preset.arabic_font):
        found = font_files().get(family)
        if not found:
            raise RuntimeError(f"ফন্ট পাওয়া যায়নি: {family}")
        for f in found:
            shutil.copy(f, target / f.name)


@functools.lru_cache(maxsize=1)
def font_files():
    """{family name: [files]} of the fonts installed by the user or the machine."""
    found = collections.defaultdict(list)
    for folder in (Path.home() / "Library" / "Fonts", Path("/Library/Fonts")):
        for f in sorted(folder.glob("*")):
            if f.suffix.lower() not in (".ttf", ".otf"):
                continue
            try:
                family = TTFont(f, lazy=True)["name"].getDebugName(1)
            except Exception:
                continue
            found[family].append(f)
    return dict(found)


def to_pdf(files, out_dir, preset, seconds=None):
    """LibreOffice with its own profile and a time limit, so a hang cannot block the export."""
    with tempfile.TemporaryDirectory() as profile:
        copy_fonts(profile, preset)
        try:
            subprocess.run([SOFFICE, f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "pdf",
                            "--outdir", str(out_dir), *map(str, files)],
                           capture_output=True, timeout=seconds or 60 + 10 * len(files))
        except subprocess.TimeoutExpired:
            pass  # the caller sees which files are missing


def page_count(pdf):
    with pymupdf.open(pdf) as d:
        return len(d)


def fit_pages(pages, preset, geometry, images):
    """{page: index into FIT}, the pages that do not fit even at the tightest step, and those
    LibreOffice could not render at all (it can hang on some paragraphs)."""
    chosen, left, unchecked = {}, [n for n, data in pages.items() if data], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for step, fit in enumerate(FIT):
            files = []
            for n in left:
                w = Writer(preset, geometry)
                w.fit = fit
                w.add_page(pages[n], images.get(n))
                files.append(tmp / f"s{step}-p{n}.docx")
                w.save(files[-1])
            if not files:
                break
            for k in range(0, len(files), 25):
                to_pdf(files[k:k + 25], tmp, preset)
            for f in files:  # one hanging page takes its whole group with it: try the rest one by one
                if not f.with_suffix(".pdf").exists():
                    to_pdf([f], tmp, preset, seconds=60)
            stuck = [n for n, f in zip(left, files) if not f.with_suffix(".pdf").exists()]
            unchecked += stuck
            files = [f for n, f in zip(left, files) if n not in stuck]
            left = [n for n in left if n not in stuck]
            fits = [n for n, f in zip(left, files) if page_count(f.with_suffix(".pdf")) == 1]
            chosen.update((n, step) for n in fits)
            left = [n for n in left if n not in fits]
    chosen.update((n, len(FIT) - 1) for n in left)
    return chosen, left, unchecked


def docx_text(path):
    """All text in the body, tables and footnotes, page by page (footnotes are returned separately)."""
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as z:
        body = etree.fromstring(z.read("word/document.xml")).find(w + "body")
        notes = etree.fromstring(z.read("word/footnotes.xml")) if "word/footnotes.xml" in z.namelist() else None
    pages = [[]]
    for i, el in enumerate(body):
        if i and el.find(f".//{w}pageBreakBefore") is not None:
            pages.append([])
        for para in el.iter(w + "p"):
            own = (t for t in para.iter(w + "t", w + "tab")  # not the text of a text box inside this paragraph
                   if next(t.iterancestors(w + "p")) is para)
            text = "".join(t.text or "" if t.tag == w + "t" else " " for t in own)
            pages[-1].append(text)
            refs = para.findall(f".//{w}footnoteReference")
            for ref in refs:
                note = notes.find(f"{w}footnote[@{w}id='{ref.get(w + 'id')}']")
                pages[-1].append("\x00" + "".join(t.text for t in note.iter(w + "t")))
    return pages


def lost_text(pages, path, preset):
    """Pages where the letters in the Word file differ from the saved data."""
    bad = []
    written = docx_text(path)
    if len(written) != len(pages):
        return [f"page count {len(written)} != {len(pages)}"]
    for (n, data), got in zip(pages.items(), written):
        want = " ".join(l["text"] for l in data["lines"]) if data else UNREAD_PAGE
        if preset.honorific:
            want = HONORIFIC.sub("ﷺ", want)
        have = " ".join(t.lstrip("\x00") for t in got)
        if collections.Counter("".join(want.split())) != collections.Counter("".join(have.split())):
            bad.append(n)
    return bad


def export(store, job, numbers, out, preset):
    pages = load_pages(store, job, numbers)
    sha = store.db.execute("SELECT sha FROM jobs WHERE id=?", (job,)).fetchone()[0]
    folder = Path(store.path).parent / sha[:16] / "pages"
    images = {n: folder / f"p{n:04d}.png" for n in pages}
    geometry = page_geometry(pages, preset)
    steps, overflow, unchecked = fit_pages(pages, preset, geometry, images)
    writer = Writer(preset, geometry)
    for n, data in pages.items():
        writer.fit = FIT[steps.get(n, 0)]
        writer.add_page(data, images[n])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    writer.save(out)
    with tempfile.TemporaryDirectory() as tmp:
        to_pdf([out], tmp, preset, seconds=120 + 3 * len(pages))
        rendered = Path(tmp) / (Path(out).stem + ".pdf")
        total = page_count(rendered) if rendered.exists() else None
    return {"pages": len(pages), "rendered_pages": total, "lost": lost_text(pages, out, preset),
            "overflow": overflow, "unchecked": unchecked, "tightened": sorted(n for n, s in steps.items() if s),
            "unread": [n for n, d in pages.items() if d is None], "footnotes": len(writer.notes)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--pages")
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", default="data")
    ap.add_argument("--preset", help="JSON file with Preset fields")
    ap.add_argument("--mark-doubt", action="store_true")
    ap.add_argument("--honorific", action="store_true")
    args = ap.parse_args(argv)
    preset = Preset(**json.loads(Path(args.preset).read_text())) if args.preset else Preset()
    preset = replace(preset, mark_doubt=args.mark_doubt or preset.mark_doubt,
                     honorific=args.honorific or preset.honorific)
    pdf, data = Path(args.pdf), Path(args.data)
    store = Store(data / "books.sqlite")
    with pymupdf.open(pdf) as d:
        count = len(d)
    job = store.job(hashlib.sha256(pdf.read_bytes()).hexdigest(), str(pdf.resolve()), count)
    report = export(store, job, page_list(args.pages, count), args.out, preset)
    print(json.dumps(report, ensure_ascii=False))
    sys.exit(1 if report["lost"] else 0)


if __name__ == "__main__":
    main()
