"""Rebuild a diagram picture as editable parts: boxes, circles, traced lines and real text.

All coordinates are pixels of the diagram picture. Photos and drawings without flat colours or
without words are left as pictures (returns None).
"""
import cv2
import numpy as np

from . import tesseract
from .text import BANGLA, LATIN, nfc


def hexcolour(bgr):
    b, g, r = (int(round(float(v))) for v in bgr)
    return f"{r:02x}{g:02x}{b:02x}"


def is_flat(img):
    """Diagrams use few colours: nearly all pixels fall in a handful of shades."""
    small = (img // 16).reshape(-1, 3)
    _, counts = np.unique(small, axis=0, return_counts=True)
    return np.sort(counts)[-8:].sum() > 0.9 * len(small)


def background(img, box):
    """The colour around a box."""
    x0, y0, x1, y1 = box
    ring = img[max(0, y0 - 4):y1 + 4, max(0, x0 - 4):x1 + 4]
    pixels = ring.reshape(-1, 3)
    shades, counts = np.unique(pixels // 8, axis=0, return_counts=True)
    common = shades[counts.argmax()]
    return np.median(pixels[(pixels // 8 == common).all(axis=1)], axis=0)


def read_words(img):
    scale = max(1.0, min(3.0, 2600 / img.shape[1]))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    found = tesseract.words(gray, "ben+eng", 11, scale)
    out = []
    for w in found:
        if not BANGLA.search(w["text"]):  # short English words are read better by the English model alone
            x0, y0, x1, y1 = w["box"]
            crop = cv2.copyMakeBorder(gray[max(0, y0 - 4):y1 + 4, max(0, x0 - 4):x1 + 4], 12, 12, 12, 12,
                                      cv2.BORDER_REPLICATE)
            again = tesseract.words(crop, "eng", 7, 3)
            if again and LATIN.search(again[0]["text"]) and min(a["conf"] for a in again) >= 60:
                w = {**w, "text": " ".join(a["text"] for a in again), "conf": min(a["conf"] for a in again)}
        if (BANGLA.search(w["text"]) or LATIN.search(w["text"]) or w["text"].isdigit()) and (
                w["conf"] >= (80 if len(w["text"]) == 1 else 50) or (w["conf"] >= 25 and len(w["text"]) > 3)):
            out.append(w)
    return out


def text_lines(words):
    """Words that sit side by side become one line of text."""
    rows = []  # first the rows, then each row is cut where the words stand far apart
    for w in sorted(words, key=lambda w: w["box"][3] - w["box"][1], reverse=True):
        y0, y1 = w["box"][1], w["box"][3]
        for row in rows:
            if min(y1, row[1]) - max(y0, row[0]) > 0.5 * min(y1 - y0, row[1] - row[0]):
                row[2].append(w)
                break
        else:
            rows.append([y0, y1, [w]])
    out = []
    for top, bottom, row in rows:
        line = None
        for w in sorted(row, key=lambda w: w["box"][0]):
            x0, y0, x1, y1 = w["box"]
            if line and x0 - line["box"][2] < 1.2 * (bottom - top):
                a, b, c, d = line["box"]
                line["words"].append(w)
                line["box"] = [a, min(b, y0), max(c, x1), max(d, y1)]
            else:
                line = {"box": list(w["box"]), "words": [w]}
                out.append(line)
    return sorted(out, key=lambda l: (l["box"][1], l["box"][0]))


def ink_of(img, box):
    """(colour of the letters, stroke width in pixels) inside a text box."""
    x0, y0, x1, y1 = box
    crop = img[y0:y1, x0:x1]
    far = np.abs(crop.astype(int) - background(img, box).astype(int)).sum(axis=2)
    mask = (far > max(60, 0.5 * far.max())).astype(np.uint8)
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return "000000", 0.0
    core = (far > max(60, 0.6 * far.max())) & (mask > 0)
    return hexcolour(np.median(crop[core], axis=0)), 2 * float(mask.sum()) / sum(len(c) for c in contours)


def find_boxes(img):
    """Rectangles and circles, biggest first."""
    edges = np.zeros(img.shape[:2], np.uint8)
    for channel in cv2.split(img):
        edges |= cv2.Canny(channel, 8, 24)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for c in sorted(contours, key=cv2.contourArea, reverse=True):
        x, y, w, h = cv2.boundingRect(c)
        hull = cv2.convexHull(c)
        area, round_ = cv2.contourArea(hull), cv2.arcLength(hull, True)
        if min(w, h) < 12 or not area:
            continue
        circle = 4 * np.pi * area / round_ ** 2 > 0.87 and 0.85 < w / h < 1.18 and w < 0.15 * img.shape[1]
        if not circle and not (area > 0.93 * w * h and w > 40 and h > 30):
            continue
        box = [x, y, x + w, y + h]
        if any(all(abs(a - b) <= 7 for a, b in zip(box, o["box"])) for o in found):
            continue
        found.append({"kind": "ellipse" if circle else "rect", "box": box})
    return found


def ring(img, shape):
    """A circle's full size and stroke width, measured along the diagonals (away from joining lines)."""
    x0, y0, x1, y1 = shape["box"]
    cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0 + y1 - y0) / 4
    centre = img[int(cy), int(cx)].astype(float)
    ground = background(img, [int(cx - 2 * r), int(cy - 2 * r), int(cx + 2 * r), int(cy + 2 * r)])
    spans = []
    for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        stroke = []
        for d in np.arange(r * 0.5, r * 1.6, 0.5):
            x, y = int(round(cx + dx * d * 0.7071)), int(round(cy + dy * d * 0.7071))
            if not (0 <= x < img.shape[1] and 0 <= y < img.shape[0]):
                break
            pixel = img[y, x].astype(float)
            if np.abs(pixel - centre).sum() > 40 and np.abs(pixel - ground).sum() > 40:
                stroke.append((d, pixel))
            elif stroke:
                break
        if stroke:
            spans.append((stroke[0][0], stroke[-1][0] + 0.5, np.median([p for _, p in stroke], axis=0)))
    if len(spans) < 3:
        return paint(img, shape)
    inner, outer = (float(np.median([s[k] for s in spans])) for k in (0, 1))
    shape["box"] = [int(round(cx - outer)), int(round(cy - outer)), int(round(cx + outer)), int(round(cy + outer))]
    shape["fill"], shape["weight"] = hexcolour(centre), int(round(outer - inner))
    shape["line"] = hexcolour(np.median([s[2] for s in spans], axis=0))
    return shape


def paint(img, shape):
    """Fill colour, border colour and border width of a box, read from the picture."""
    x0, y0, x1, y1 = shape["box"]
    mx, my = (x0 + x1) // 2, (y0 + y1) // 2
    inset = max(9, min(x1 - x0, y1 - y0) // 10)
    inner = img[y0 + inset:y1 - inset, x0 + inset:x1 - inset].reshape(-1, 3)
    if not len(inner):
        inner = img[my:my + 1, mx:mx + 1].reshape(-1, 3)
    shades, counts = np.unique(inner // 4, axis=0, return_counts=True)
    fill = np.median(inner[(inner // 4 == shades[counts.argmax()]).all(axis=1)], axis=0)
    outside = background(img, [x0 - 4, y0 - 4, x1 + 4, y1 + 4])
    # walk across the middle of each side: pixels unlike both the inside and the outside are the border
    strips = [img[max(0, y0 - 4):y0 + 7, mx], img[y1 - 7:y1 + 4, mx], img[my, max(0, x0 - 4):x0 + 7],
              img[my, x1 - 7:x1 + 4]]
    border, widths = [], []
    for strip in strips:
        far = np.array([min(np.abs(p - fill).sum(), np.abs(p - outside).sum()) for p in strip.astype(float)])
        if len(far) and far.max() > 14:
            border.append(strip[int(far.argmax())])
            widths.append(int((far > 0.5 * far.max()).sum()))
    shape["fill"] = hexcolour(fill)
    shape["line"] = hexcolour(np.median(border, axis=0)) if len(border) >= 3 else None
    shape["weight"] = int(np.median(widths)) if widths else 0
    return shape


def real_box(img, shape, ground):
    """A box must be visible on all four sides, by its border or its fill."""
    x0, y0, x1, y1 = shape["box"]
    w, h = img.shape[1], img.shape[0]
    mx, my = x1 - x0, y1 - y0
    sides = [img[max(0, y0 - 2):y0 + 4, x0 + mx // 8:x1 - mx // 8], img[y1 - 4:min(h, y1 + 2), x0 + mx // 8:x1 - mx // 8],
             img[y0 + my // 8:y1 - my // 8, max(0, x0 - 2):x0 + 4], img[y0 + my // 8:y1 - my // 8, x1 - 4:min(w, x1 + 2)]]
    for k, side in enumerate(sides):
        seen = np.abs(side.astype(int) - np.array(ground, int)).sum(axis=2) > 10
        if not seen.size or seen.any(axis=0 if k < 2 else 1).mean() < 0.8:
            return False
    return True


def outline(box, radius=14):
    """A rounded rectangle as points."""
    x0, y0, x1, y1 = box
    r = min(radius, (x1 - x0) // 4, (y1 - y0) // 4)
    points = []
    for cx, cy, start in ((x1 - r, y0 + r, 270), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        points += list(cv2.ellipse2Poly((int(cx), int(cy)), (int(r), int(r)), 0, start, start + 90, 10))
    return np.array(points, np.int32)


def bgr(colour):
    return int(colour[4:6], 16), int(colour[2:4], 16), int(colour[0:2], 16)


def draw(shape_list, size, ground):
    """Render the shapes, to see what of the picture is still unexplained (and to check the result)."""
    canvas = np.full((size[1], size[0], 3), ground, np.uint8)
    for s in shape_list:
        if s["kind"] == "path":
            cv2.fillPoly(canvas, [np.array(p, np.int32) for p in s["paths"]], bgr(s["fill"]))
            continue
        x0, y0, x1, y1 = s["box"]
        weight = max(1, s.get("weight", 2))
        if s["kind"] == "rect":
            cv2.fillPoly(canvas, [outline(s["box"])], bgr(s["fill"]))
            if s["line"]:
                cv2.polylines(canvas, [outline(s["box"])], True, bgr(s["line"]), weight)
        else:
            centre, axes = ((x0 + x1) // 2, (y0 + y1) // 2), ((x1 - x0) // 2, (y1 - y0) // 2)
            cv2.ellipse(canvas, centre, axes, 0, 0, 360, bgr(s["fill"]), -1)
            if s["line"]:
                half = weight // 2
                cv2.ellipse(canvas, centre, (axes[0] - half, axes[1] - half), 0, 0, 360, bgr(s["line"]), weight)
    return canvas


def trace(clean, boxes, ground):
    """Everything that is not a box or a circle (lines, arrows, curves) as filled outlines, colour by colour."""
    ground_ = np.array(ground, int)
    rest = np.abs(clean.astype(int) - draw(boxes, clean.shape[1::-1], ground).astype(int)).sum(axis=2) > 30
    rest &= np.abs(clean.astype(int) - ground_).sum(axis=2) > 30
    rest = rest.astype(np.uint8)
    for s in boxes:  # soft edges of the boxes themselves
        x0, y0, x1, y1 = s["box"]
        margin = s.get("weight", 2) + 5
        if s["kind"] == "rect":
            cv2.polylines(rest, [outline(s["box"])], True, 0, margin)
        else:
            cv2.ellipse(rest, ((x0 + x1) // 2, (y0 + y1) // 2), ((x1 - x0) // 2, (y1 - y0) // 2),
                        0, 0, 360, 0, -1)
    pixels = clean[rest > 0].astype(int)
    if not len(pixels):
        return []
    shades, inverse, counts = np.unique(pixels // 16, axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.ravel()
    colours = []  # the few real colours; soft edge pixels join the nearest one
    for i in np.argsort(-counts):
        colour = np.median(pixels[inverse == i], axis=0)
        if counts[i] > min(0.03 * len(pixels), 120) and all(np.abs(colour - c).sum() > 70 for c in colours):
            colours.append(colour)
    nearest = np.argmin([np.abs(clean.astype(int) - c).sum(axis=2) for c in colours], axis=0)
    out = []
    for k, colour in enumerate(colours):
        count, labels, stats, _ = cv2.connectedComponentsWithStats((rest & (nearest == k)).astype(np.uint8))
        for i in range(1, count):
            x, y, w, h, area = stats[i]
            if area < 25 or max(w, h) < 9:
                continue
            mask = (labels[y:y + h, x:x + w] == i).astype(np.uint8)
            if cv2.distanceTransform(np.pad(mask, 1), cv2.DIST_L2, 3).max() < 1.5:
                continue  # a sliver left by a soft edge, not a drawn line
            big = cv2.resize(mask * 255, None, fx=4, fy=4, interpolation=cv2.INTER_LINEAR)
            contours, _ = cv2.findContours((big > 110).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
            paths = [[[round(float(px) / 4 + x, 1), round(float(py) / 4 + y, 1)]
                      for px, py in cv2.approxPolyDP(c, 2.2, True)[:, 0]] for c in contours if len(c) > 2]
            paths = [p for p in paths if len(p) > 2]
            if paths:
                out.append({"kind": "path", "paths": paths, "line": None, "fill": hexcolour(colour)})
    return out


def readable(words):
    """Enough surely-read words to call the picture one with writing in it."""
    return sum(w["conf"] >= 70 and len(w["text"]) > 1 for w in words) >= 3


def texts_of(img, words):
    out = []
    for line in text_lines(words):
        x0, y0, x1, y1 = line["box"]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(img.shape[1], x1), min(img.shape[0], y1)
        colour, stroke = ink_of(img, [x0, y0, x1, y1])
        out.append({"text": nfc(" ".join(x["text"] for x in line["words"])), "box": [x0, y0, x1, y1],
                    "colour": colour, "stroke": stroke, "conf": min(x["conf"] for x in line["words"])})
    thin = np.percentile([t["stroke"] for t in out], 25) if out else 0  # bold is thick next to ordinary text
    for t in out:
        t["bold"] = bool(t.pop("stroke") > 1.3 * thin)
    return out


def convert(img, words=None):
    """img: BGR picture. words: exact words from the PDF if it has them, else they are read by OCR.
    Returns {texts: [{text, box, colour, bold, conf}], shapes, width, height} or None if nothing is written
    in it. shapes is None when the picture cannot be redrawn (a photo): it then stays, with the text too."""
    exact = bool(words)
    words = words or read_words(img)
    if not (words if exact else readable(words)):
        return None
    texts = texts_of(img, words)
    if not is_flat(img):
        return {"texts": texts, "shapes": None, "width": img.shape[1], "height": img.shape[0]}
    h, w = img.shape[:2]
    ground = [int(v) for v in background(img, [4, 4, w - 4, h - 4])]
    clean = img.copy()
    for t in texts:
        x0, y0, x1, y1 = t["box"]
        pad = max(3, (y1 - y0) // 6)
        clean[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad] = background(img, t["box"])
    boxes = []
    for s in find_boxes(clean):
        if s["kind"] == "rect" and not real_box(clean, s, ground):
            continue
        s = ring(clean, s) if s["kind"] == "ellipse" else paint(clean, s)
        if not any(all(abs(a - b) <= 7 for a, b in zip(s["box"], o["box"])) for o in boxes):
            boxes.append(s)
    shapes = boxes + trace(clean, boxes, ground)
    return {"shapes": shapes, "texts": texts, "width": w, "height": h}


def line_of(text, box):
    """A line of the page, for one line of text found in a picture."""
    doubts = ["low_confidence"] if text["conf"] < 70 else []
    size = round((box[3] - box[1]) * 0.228 * 2) / 2  # the letters' height, in points (300 dpi)
    segment = {"text": text["text"], "size": max(4, size), "bold": text["bold"], "italic": False, "mono": False,
               "color": text["colour"], "doubts": doubts}
    return {"role": "diagram", "table": None, "rtl": False, "box": box, "text": text["text"], "doubts": doubts,
            "segments": [segment]}


def even_sizes(found):
    """Labels that look alike get one size: the letters' height varies with the word, the font does not."""
    groups = {}
    for line in found:
        s = line["segments"][0]
        groups.setdefault((s["bold"], s["color"][0::2]), []).append(s)
    for left in groups.values():
        while left:
            middle = sorted(s["size"] for s in left)[len(left) // 2]
            for s in [s for s in left if 0.72 * middle <= s["size"] <= 1.25 * middle]:
                s["size"] = middle
                left.remove(s)


def apply(image_path, lines, layout):
    """Every picture with writing in it becomes editable: a redrawn diagram, or the picture and its text."""
    page = cv2.imread(str(image_path))
    out = []
    for block in layout:
        if block["type"] != "figure":
            out.append(block)
            continue
        words = block.pop("words", None)
        x0, y0, x1, y1 = block["box"]
        x0, y0 = max(0, x0), max(0, y0)
        found = convert(page[y0:y1, x0:x1], words)
        if not found:
            out.append(block)
            continue
        ids = []
        for t in found["texts"]:
            a, b, c, d = t["box"]
            ids.append(len(lines))
            lines.append(line_of(t, [a + x0, b + y0, c + x0, d + y0]))
        even_sizes([lines[i] for i in ids])
        if found["shapes"] is None:
            out.append(block)
            out.append({"type": "para", "lines": ids, "align": "start", "indent": block["indent"], "space": 2,
                        "rtl": False, "shade": None, "heading": 0})
        else:
            out.append({"type": "diagram", "box": [x0, y0, x0 + found["width"], y0 + found["height"]],
                        "shapes": found["shapes"], "lines": ids, "indent": block["indent"], "space": block["space"]})
    return out
