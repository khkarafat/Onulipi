"""PDF page to a 300 dpi, grayscale, deskewed image."""
import cv2
import numpy as np
import pymupdf


def deskew(gray):
    """Rotate by the small angle that makes text rows sharpest."""
    small = cv2.resize(gray, None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA)

    def rotate(img, angle):
        h, w = img.shape
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
        return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR)

    ink = 255 - small
    best = max(np.arange(-2.0, 2.01, 0.1), key=lambda a: np.var(rotate(ink, a).sum(axis=1, dtype=np.float64)))
    return gray if abs(best) < 0.15 else 255 - rotate(255 - gray, best)


def render(page):
    pix = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
    return deskew(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width))
