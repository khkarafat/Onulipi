"""Use the PDF's own text when it is real Unicode. Scans and old Bijoy fonts go to OCR."""
from .text import ARABIC, BANGLA, LATIN, nfc


def check(page):
    """Returns (kind, lines). kind: 'text' (usable), 'bijoy', or 'scan'."""
    fonts = " ".join(f[3] for f in page.get_fonts()).lower()
    if "sutonny" in fonts or "bijoy" in fonts or "mj" in [f[3].lower()[-2:] for f in page.get_fonts()]:
        return "bijoy", []
    area = page.rect.width * page.rect.height
    for info in page.get_image_info():
        x0, y0, x1, y1 = info["bbox"]
        if (x1 - x0) * (y1 - y0) > 0.7 * area:
            return "scan", []  # any text over a page-sized picture is someone's earlier OCR
    lines = [{"text": nfc("".join(s["text"] for s in line["spans"])).strip()}
             for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])]
    lines = [l for l in lines if l["text"]]
    joined = "".join(l["text"] for l in lines)
    letters = sum(c.isalpha() for c in joined)
    good = len(BANGLA.findall(joined)) + len(ARABIC.findall(joined)) + len(LATIN.findall(joined))
    if letters < 20 or "\ufffd" in joined or good < 0.9 * letters:
        return "scan", []
    return "text", lines
