"""Read one page image into ordered lines with doubt flags."""
import re

import cv2
import numpy as np

from . import bangla, figures, layout, script, tesseract
from .text import ARABIC, BANGLA, LATIN, UNREADABLE, bare, cut_loop, merge_readings, nfc

LOW_CONF = 60
BANGLA_DIGITS = re.compile(r"^[\u09E6-\u09EF().,:\-]*[\u09E6-\u09EF]+[\u09E6-\u09EF().,:\-]*$")


def pad(img):
    return cv2.copyMakeBorder(img, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)


def share(word, a, b):
    """How much of the word lies between a and b."""
    x0, _, x1, _ = word["box"]
    return max(0, min(b, x1) - max(a, x0)) / max(1, x1 - x0)


def runs(clean, top, bottom, tall, words):
    """The line cut into stretches of one script: [[arabic?, x0, x1], ...], left to right."""
    pieces = []
    for a, b in script.chunks(clean, top, bottom, tall):
        covering = [w for w in words if min(b, w["box"][2]) - max(a, w["box"][0]) > 0.6 * min(b - a, w["box"][2] - w["box"][0])]
        p = script.arabic(clean[top:bottom, a:b])
        if p is not None:
            if any(w["conf"] >= 75 and len(LATIN.findall(w["text"])) >= 2 for w in covering) and p < 0.95:
                p = 0.0  # English is read together with the Bangla
            elif p < 0.9 and any(w["conf"] >= 80 and BANGLA_DIGITS.match(w["text"]) for w in covering):
                p = 0.0  # Bangla numbers are too short to judge by shape
            elif any(w["conf"] >= 92 and len(BANGLA.findall(w["text"])) >= 2 for w in covering):
                p *= 0.3
        pieces.append([None if p is None else p > 0.5, a, b])
    for i, piece in enumerate(pieces):  # dots and commas go with their nearest neighbour
        if piece[0] is None:
            near = sorted((abs(q[1] + q[2] - piece[1] - piece[2]), j) for j, q in enumerate(pieces) if q[0] is not None)
            piece.append(pieces[near[0][1]][0] if near else True)
    out = []
    for piece in pieces:
        kind, a, b = piece[-1] if piece[0] is None else piece[0], piece[1], piece[2]
        if out and out[-1][0] == kind:
            out[-1][2] = b
        else:
            out.append([kind, a, b])
    return out


def bangla_segments(clean, top, bottom, a, b, words):
    """Bangla and English words of one stretch: from the page reading, or read again if that missed them."""
    mine = sorted((w for w in words if share(w, a, b) > 0.6), key=lambda w: w["box"][0])
    ink = (clean[top:bottom, a:b] < 160).any(axis=0)
    seen = np.zeros(b - a, bool)
    for w in mine:
        seen[max(0, w["box"][0] - a - 4):max(0, w["box"][2] - a + 4)] = True
    good = mine and not any(ARABIC.search(w["text"]) for w in mine) and sum(w["conf"] for w in mine) / len(mine) >= 60
    if not good or (ink & seen).sum() < 0.85 * ink.sum():
        crop = clean[max(0, top - 4):bottom + 4, max(0, a - 6):b + 6]
        again = tesseract.words(pad(crop), "ben+eng", 7)
        confidence = lambda found: sum(w["conf"] * len(w["text"]) for w in found) / max(1, sum(len(w["text"]) for w in found))
        covered = (ink & seen).sum() / max(1, ink.sum())
        if again and (covered < 0.85 or confidence(again) > confidence(mine)):
            mine = [{**w, "box": [max(a, w["box"][0] + a - 18), top, min(b, w["box"][2] + a - 18), bottom]} for w in again]
    return [{"script": "bn" if BANGLA.search(w["text"]) else "en" if LATIN.search(w["text"]) else "punct",
             "text": nfc(tesseract.tidy(w["text"])), "box": w["box"],
             "doubts": {"low_confidence"} if w["conf"] < LOW_CONF or w.get("unsure") or bangla.doubtful(w["text"])
             else set()} for w in mine]


def arabic_segment(clean, top, bottom, a, b, nuqta):
    crop = clean[max(0, top - 6):bottom + 6, max(0, a - 8):b + 8]
    text, finished = nuqta.read(pad(crop))
    text, looped = cut_loop(nfc(" ".join(text.split())))
    doubts = set()
    if looped or not finished:
        doubts.add("repeated")
    if not text:
        text, doubts = UNREADABLE, {"unreadable"}
    return {"script": "ar" if ARABIC.search(text) else "punct", "text": text, "box": [a, top, b, bottom],
            "doubts": doubts}


def reading_order(segs, rtl):
    """Right-to-left lines run from the right, but neighbouring Bangla or English words stay left-to-right."""
    if not rtl:
        return segs
    groups = []
    for s in segs:
        if groups and s["script"] in ("bn", "en") and groups[-1][-1]["script"] in ("bn", "en"):
            groups[-1].append(s)
        else:
            groups.append([s])
    return [s for g in reversed(groups) for s in g]


def read_page(img, nuqta):
    """Returns (lines, info). Each line: role, table, rtl, box, text, segments, doubts."""
    clean, tables, footnote_y = layout.rules(img)
    pictures = figures.find(clean, tables)
    for x0, y0, x1, y1 in pictures:  # keep drawings out of the text reading
        clean[y0:y1, x0:x1] = 255
    clean = layout.erase_slants(clean)
    found = tesseract.voted(clean)
    rows, tall = layout.bands(clean)

    lines, masked = [], clean.copy()
    for top, bottom in rows:
        cols = layout.spans((clean[top:bottom] < 160).any(axis=0), 10)
        if not cols or cols[-1][1] - cols[0][0] < 15:
            continue
        words = [w for w in found if top <= (w["box"][1] + w["box"][3]) / 2 < bottom]
        segs = []
        for is_arabic, a, b in runs(clean, top, bottom, tall, words):
            if is_arabic:
                if b - a >= 0.2 * tall:
                    segs.append(arabic_segment(clean, top, bottom, a, b, nuqta))
            else:
                segs += bangla_segments(clean, top, bottom, a, b, words)
                masked[max(0, top - 3):bottom + 3, max(0, a - 3):b + 3] = 255
        x0, x1 = max(0, cols[0][0] - 4), min(img.shape[1], cols[-1][1] + 4)
        if not segs:
            segs = [{"script": "punct", "text": UNREADABLE, "box": [x0, top, x1, bottom], "doubts": {"unreadable"}}]
        lines.append({"segs": segs, "box": [x0, top, x1, bottom]})

    # second Arabic reading: the whole page with the Bangla and English blanked out
    extra = 0
    arabic = [s for l in lines for s in reversed(l["segs"]) if s["script"] == "ar"]
    if arabic:
        f = (2.4e6 / masked.size) ** 0.5
        page_text, _ = nuqta.read(cv2.resize(masked, None, fx=f, fy=f, interpolation=cv2.INTER_AREA))
        page_text, looped = cut_loop(page_text)
        for s in arabic:
            s["line_only"] = s["text"]
        merged, doubts, extra = merge_readings([s["text"].split() for s in arabic], page_text)
        for s, ws, d in zip(arabic, merged, doubts):
            s["text"] = " ".join(ws)
            s["doubts"] |= set(d.values())
            s["doubt_words"] = d

    out = []
    for line in lines:
        segs, box = line["segs"], line["box"]
        letters = {k: sum(len(bare(s["text"]) if k == "ar" else BANGLA.findall(s["text"]))
                          for s in segs if s["script"] == k) for k in ("ar", "bn")}
        worded = [s for s in segs if s["script"] != "punct"]
        rtl = bool(worded) and worded[-1]["script"] == "ar" and letters["ar"] >= letters["bn"]
        ordered = reading_order(segs, rtl)
        table = next((i for i, t in enumerate(tables) if t[1] <= (box[1] + box[3]) / 2 <= t[3]), None)
        if footnote_y is not None and box[1] >= footnote_y - 5:
            role = "footnote"
        elif table is not None:
            role = "table"
        elif box[3] - box[1] > 1.9 * tall:
            role = "heading"
        else:
            role = "text"
        doubts = set().union(*(s["doubts"] for s in segs))
        if role == "heading" and any(s["script"] == "ar" for s in segs):
            doubts.add("calligraphy")
        out.append({"role": role, "table": table, "rtl": rtl, "box": box,
                    "text": " ".join(s["text"] for s in ordered), "doubts": sorted(doubts),
                    "segments": [{**s, "doubts": sorted(s["doubts"])} for s in ordered]})
    return out, {"tables": tables, "footnote_y": footnote_y, "page_only_words": extra, "figures": pictures}
