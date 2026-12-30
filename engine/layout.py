"""Find ruled lines, tables, the footnote rule, text lines and cells on a grayscale page."""
import cv2
import numpy as np


def rules(img):
    """Returns (page without printed rules, list of table boxes, footnote rule y or None)."""
    ink = (img < 160).astype(np.uint8) * 255
    h, w = img.shape
    horiz = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, w // 7), np.uint8))
    vert = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((90, 1), np.uint8))
    # a long Bangla headline looks like a rule, but has letters hanging right under it
    count, labels, stats, _ = cv2.connectedComponentsWithStats(horiz)
    for i, (x, y, bw, bh, _) in enumerate(stats[1:count], 1):
        under = ink[y + bh + 3:y + bh + 9, x:x + bw]
        if under.size and (under > 0).any(axis=0).mean() > 0.25 and not vert[y:y + bh + 90, x:x + bw].any():
            horiz[labels == i] = 0
    both = cv2.dilate(horiz | vert, np.ones((5, 5), np.uint8))
    clean = img.copy()
    clean[both > 0] = 255
    tables, footnote = [], None
    count, _, stats, _ = cv2.connectedComponentsWithStats(both)
    for x, y, bw, bh, _ in stats[1:count]:
        if bw > 0.3 * w and bh > 60 and vert[y:y + bh, x:x + bw].any():
            tables.append([int(x), int(y), int(x + bw), int(y + bh)])
        elif bw > 0.15 * w and bh < 30 and y > 0.55 * h:
            footnote = int(y) if footnote is None else max(footnote, int(y))
    return clean, sorted(tables, key=lambda t: t[1]), footnote


def bands(img):
    """Text lines as [top, bottom], split by blank rows; loose dots and harakat join their line."""
    rows = (img < 160).sum(axis=1) > 2
    found, y = [], 0
    while y < len(rows):
        if rows[y]:
            end = y
            while end < len(rows) and rows[end]:
                end += 1
            found.append([y, end])
            y = end
        y += 1
    if not found:
        return [], 40
    tall = float(np.median([b - a for a, b in found if b - a > 20] or [40]))
    i = 0
    while i < len(found) and len(found) > 1:
        a, b = found[i]
        if b - a < 0.55 * tall:
            up = a - found[i - 1][1] if i else 10 ** 9
            down = found[i + 1][0] - b if i + 1 < len(found) else 10 ** 9
            if min(up, down) < 0.5 * tall:
                j = i - 1 if up <= down else i
                found[j:j + 2] = [[found[j][0], found[j + 1][1]]]
                i = max(j, 0)
                continue
        i += 1
    ink = img < 160
    out = []
    for a, b in found:
        out += split_touching(ink, a, b, tall)
    return [[a, b] for a, b in out if ink[a:b].sum() >= 150], tall


def split_touching(ink, a, b, tall):
    """Two lines joined by a few harakat or descenders: cut at the emptiest row between them."""
    lo, hi = a + int(0.7 * tall), b - int(0.7 * tall)
    if b - a <= 1.6 * tall or hi <= lo:
        return [[a, b]]
    sums = ink[lo:hi].sum(axis=1)
    cut = lo + int(np.argmin(sums))
    if sums.min() > 12:  # solid shapes such as calligraphy stay whole
        return [[a, b]]
    return split_touching(ink, a, cut, tall) + split_touching(ink, cut, b, tall)


def spans(flags, gap):
    """[start, end) runs of True, joining runs closer than `gap`."""
    idx = np.flatnonzero(flags)
    if not len(idx):
        return []
    cut = np.flatnonzero(np.diff(idx) > gap)
    starts = np.r_[idx[0], idx[cut + 1]]
    ends = np.r_[idx[cut], idx[-1]] + 1
    return [[int(s), int(e)] for s, e in zip(starts, ends)]


def has_headline(img):
    """Bangla words carry a long straight stroke (matra) in their upper part."""
    ink = img < 160
    ys, xs = np.nonzero(ink)
    if len(ys) == 0:
        return False
    ink = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = ink.shape
    if w < 20 or h < 20:
        return False
    return bool(ink[int(h * 0.05):int(h * 0.45)].sum(axis=1).max() > 0.6 * w)


def erase_slants(img):
    """Long straight slanting strokes (joining lines of an exercise, pen marks) glue rows together.
    No letter has one, so they are painted out before the text is read."""
    out = img.copy()
    found = cv2.HoughLinesP((img < 160).astype(np.uint8) * 255, 1, np.pi / 360, 120, minLineLength=180, maxLineGap=4)
    for x0, y0, x1, y1 in ([] if found is None else found.reshape(-1, 4)):
        angle = abs(np.degrees(np.arctan2(y1 - y0, x1 - x0))) % 180
        if 12 < min(angle, 180 - angle) < 78:
            cv2.line(out, (int(x0), int(y0)), (int(x1), int(y1)), 255, 11)
    # blanks to write on: thin lines standing by themselves (a stretched letter is joined to its word)
    _, labels, stats, _ = cv2.connectedComponentsWithStats((out < 160).astype(np.uint8))
    rules_ = [i for i in range(1, len(stats)) if stats[i][2] >= 90 and stats[i][3] <= 10]
    out[np.isin(labels, rules_)] = 255
    return out
