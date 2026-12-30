"""A rebuilt diagram as a Word drawing: a group of real shapes and text boxes."""
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

GROUP = "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup"
SPACES = ('xmlns:wpg="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup" '
          'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"')


def fill(colour):
    return f'<a:solidFill><a:srgbClr val="{colour.upper()}"/></a:solidFill>' if colour else "<a:noFill/>"


def shape(number, x, y, w, h, geometry, style, text=False):
    body = '<wps:txbx><w:txbxContent/></wps:txbx>' if text else ""
    return (f'<wps:wsp><wps:cNvPr id="{number}" name="Shape {number}"/><wps:cNvSpPr/>'
            f'<wps:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{max(w, 1)}" cy="{max(h, 1)}"/></a:xfrm>'
            f'{geometry}{style}</wps:spPr>{body}'
            f'<wps:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"><a:noAutofit/></wps:bodyPr>'
            f'</wps:wsp>')


def preset(name, adjust=""):
    return f'<a:prstGeom prst="{name}"><a:avLst>{adjust}</a:avLst></a:prstGeom>'


def outlines(paths, x0, y0, w, h, unit):
    out = []
    for points in paths:
        steps = [f'<a:pt x="{int((px - x0) * unit)}" y="{int((py - y0) * unit)}"/>' for px, py in points]
        out.append(f"<a:moveTo>{steps[0]}</a:moveTo>" + "".join(f"<a:lnTo>{p}</a:lnTo>" for p in steps[1:])
                   + "<a:close/>")
    return (f'<a:custGeom><a:avLst/><a:rect l="0" t="0" r="0" b="0"/><a:pathLst><a:path w="{w}" h="{h}">'
            f'{"".join(out)}</a:path></a:pathLst></a:custGeom>')


def group(number, shapes, texts, size, unit):
    """texts: [(box in picture pixels, alignment)]. unit: EMU for one picture pixel.
    Returns (the w:drawing element, the empty w:txbxContent of every text, in order)."""
    width, height = int(size[0] * unit), int(size[1] * unit)
    out, n = [], number * 1000
    for s in shapes:
        n += 1
        if s["kind"] == "path":
            xs = [p[0] for path in s["paths"] for p in path]
            ys = [p[1] for path in s["paths"] for p in path]
            x0, y0 = min(xs), min(ys)
            w, h = max(1, int((max(xs) - x0) * unit)), max(1, int((max(ys) - y0) * unit))
            out.append(shape(n, int(x0 * unit), int(y0 * unit), w, h, outlines(s["paths"], x0, y0, w, h, unit),
                             fill(s["fill"]) + "<a:ln><a:noFill/></a:ln>"))
            continue
        x0, y0, x1, y1 = s["box"]
        weight = s["weight"] if s["line"] else 0
        half = weight / 2  # Word draws the border centred on the edge
        if s["kind"] == "rect":
            radius = min(14, (x1 - x0) / 4, (y1 - y0) / 4)
            geometry = preset("roundRect", f'<a:gd name="adj" fmla="val {int(100000 * radius / min(x1 - x0, y1 - y0))}"/>')
        else:
            geometry = preset("ellipse")
        border = f'<a:ln w="{int(weight * unit)}">{fill(s["line"])}</a:ln>' if s["line"] else "<a:ln><a:noFill/></a:ln>"
        out.append(shape(n, int((x0 + half) * unit), int((y0 + half) * unit), int((x1 - x0 - weight) * unit),
                         int((y1 - y0 - weight) * unit), geometry, fill(s["fill"]) + border))
    for (x0, y0, x1, y1), _ in texts:
        n += 1
        out.append(shape(n, int(x0 * unit), int(y0 * unit), int((x1 - x0) * unit), int((y1 - y0) * unit),
                         preset("rect"), "<a:noFill/><a:ln><a:noFill/></a:ln>", text=True))
    xml = (f'<w:drawing {nsdecls("w", "wp", "a")} {SPACES}>'
           f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{width}" cy="{height}"/>'
           f'<wp:docPr id="{number * 1000}" name="Diagram {number}"/><wp:cNvGraphicFramePr/>'
           f'<a:graphic><a:graphicData uri="{GROUP}"><wpg:wgp><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm>'
           f'<a:off x="0" y="0"/><a:ext cx="{width}" cy="{height}"/><a:chOff x="0" y="0"/>'
           f'<a:chExt cx="{width}" cy="{height}"/></a:xfrm></wpg:grpSpPr>{"".join(out)}</wpg:wgp>'
           f'</a:graphicData></a:graphic></wp:inline></w:drawing>')
    drawing = parse_xml(xml)
    return drawing, list(drawing.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}txbxContent"))
