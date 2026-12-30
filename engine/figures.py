"""Pictures and ornaments on a scanned page: ink blobs far bigger than any letter."""
import cv2
import numpy as np

from . import tesseract


def is_text(crop):
    """A stray pen stroke can join a few letters into one big blob. Such a box has no single drawing
    filling it, and plenty of readable words: it is writing, and must be read as writing."""
    _, _, stats, _ = cv2.connectedComponentsWithStats(cv2.dilate((crop < 160).astype(np.uint8), np.ones((3, 3), np.uint8)))
    areas = stats[1:, 4]
    if not len(areas) or areas.max() >= 0.6 * areas.sum():
        return False
    return sum(w["conf"] >= 70 and len(w["text"]) > 1 for w in tesseract.words(crop, "ben+eng", 3, 1.5)) >= 4


def find(img, tables, tall=60):
    """Returns boxes [x0, y0, x1, y1]; tall is the height of a text line."""
    ink = (img < 160).astype(np.uint8)
    for x0, y0, x1, y1 in tables:
        ink[max(0, y0 - 5):y1 + 5, max(0, x0 - 5):x1 + 5] = 0
    joined = cv2.dilate(ink, np.ones((3, 3), np.uint8))
    count, _, stats, _ = cv2.connectedComponentsWithStats(joined)
    boxes = [[int(x), int(y), int(x + w), int(y + h)] for x, y, w, h, _ in stats[1:count]
             if h > 3.2 * tall and w > 2.5 * tall]
    out = []
    for b in sorted(boxes, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):
        if not any(o[0] <= (b[0] + b[2]) / 2 <= o[2] and o[1] <= (b[1] + b[3]) / 2 <= o[3] for o in out):
            out.append(b)
    return [b for b in out if not is_text(img[b[1]:b[3], b[0]:b[2]])]
