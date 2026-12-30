"""Bangla and English words with boxes and confidence, from Tesseract."""
import subprocess
import tempfile
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
BIN = "/opt/homebrew/bin/tesseract"
TESSDATA = ROOT / "models" / "tessdata"


def words(img, lang="ben+eng", psm=3, scale=1.5):
    """[{text, conf, box: [x0, y0, x1, y1]}] in the coordinates of `img`."""
    big = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    with tempfile.TemporaryDirectory() as tmp:
        png = str(Path(tmp) / "in.png")
        cv2.imwrite(png, big)
        out = subprocess.run([BIN, png, "stdout", "--tessdata-dir", str(TESSDATA), "-l", lang,
                              "--psm", str(psm), "--dpi", str(int(300 * scale)), "-c", "tessedit_create_tsv=1"],
                             check=True, capture_output=True, timeout=600).stdout.decode()
    found = []
    for row in out.splitlines()[1:]:
        c = row.split("\t")
        if len(c) > 11 and c[0] == "5" and c[11].strip():
            x, y, w, h = (int(v) / scale for v in c[6:10])
            found.append({"text": c[11], "conf": float(c[10]), "box": [int(x), int(y), int(x + w), int(y + h)]})
    return found


def overlap(a, b):
    """Shared area of two boxes as a part of the larger one."""
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return w * h / max(1, (a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def tidy(text):
    """A danda is often read as a currency sign or a bar."""
    return text.replace("\u09f7", "\u0964").replace("|", "\u0964")


def voted(img, lang="ben+eng", psm=3):
    """Three readings of the same picture. Where two agree they win; any disagreement is marked `unsure`."""
    readings = [words(cv2.GaussianBlur(img, (3, 3), 0.8), lang, psm, 1.5), words(img, lang, psm, 1.5),
                words(img, lang, psm, 0.75)]
    for reading in readings:
        for w in reading:
            w["text"] = tidy(w["text"])
    base, others = readings[0], readings[1:]
    for w in base:
        seen = [next((o for o in other if overlap(w["box"], o["box"]) > 0.6), None) for other in others]
        texts = [o["text"] for o in seen if o]
        if len(texts) == 2 and texts[0] == texts[1] and texts[0] != w["text"]:
            w["text"], w["conf"] = texts[0], max(o["conf"] for o in seen)
        w["unsure"] = any(o is None or o["text"] != w["text"] for o in seen)
    for o in others[0]:  # a word the first reading left out, but both others have
        if any(overlap(o["box"], w["box"]) > 0.1 for w in base):
            continue
        if any(overlap(o["box"], p["box"]) > 0.6 and p["text"] == o["text"] for p in others[1]):
            base.append({**o, "unsure": True})
    return base
