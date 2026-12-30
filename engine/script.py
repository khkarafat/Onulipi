"""Bangla or Arabic? Decided from the picture of a word, by a small network trained on this kind of print.
(Retrain with ocr_test/train_script.py.)"""
import functools
from pathlib import Path

import cv2
import numpy as np

from . import layout

MODEL = Path(__file__).resolve().parent / "script_model.npz"


def chunks(img, top, bottom, tall):
    """[x0, x1] of the word-sized pieces of one line, left to right."""
    return [[a, b] for a, b in layout.spans((img[top:bottom] < 160).any(axis=0), max(6, int(0.2 * tall)))]


def edges(tile):
    """Which way the strokes run, in each 8x8 cell of a 32x64 tile."""
    f = tile.astype(np.float32) / 255
    gx, gy = cv2.Sobel(f, cv2.CV_32F, 1, 0, ksize=1), cv2.Sobel(f, cv2.CV_32F, 0, 1, ksize=1)
    strength = np.hypot(gx, gy)
    way = ((np.arctan2(gy, gx) % np.pi) / np.pi * 8).round().astype(int) % 8
    cell = np.arange(32)[:, None] // 8 * 8 + np.arange(64)[None, :] // 8
    hist = np.bincount((cell * 8 + way).ravel(), strength.ravel(), 256).reshape(32, 8)
    return (hist / (np.linalg.norm(hist, axis=1, keepdims=True) + 0.5)).ravel()


def features(crop):
    """[one row per tile] of a word picture, or None if it is too small to tell (a dot, a mark, a comma)."""
    ys, xs = np.nonzero(crop < 160)
    if not len(ys):
        return None
    ink = crop[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = ink.shape
    if h < 12 or w < 12:
        return None
    width = max(8, round(w * 32 / h))
    small = cv2.resize(ink, (width, 32), interpolation=cv2.INTER_AREA)
    if width < 64:
        left = (64 - width) // 2
        small = cv2.copyMakeBorder(small, 0, 0, left, 64 - width - left, cv2.BORDER_CONSTANT, value=255)
        width = 64
    out = []
    for x in np.linspace(0, width - 64, max(1, round(width / 48))).astype(int):
        tile = small[:, x:x + 64]
        dots = cv2.resize(tile, (32, 16), interpolation=cv2.INTER_AREA)
        out.append(np.concatenate([edges(tile), (255 - dots).ravel() / 255, (255 - tile).mean(axis=1) / 255,
                                   [min(w / h, 8) / 8]]))
    return np.array(out, np.float32)


def forward(weights, x):
    hidden = np.maximum(0, x @ weights["w1"] + weights["b1"])
    return 1 / (1 + np.exp(-np.clip(hidden @ weights["w2"] + weights["b2"], -30, 30)))


@functools.lru_cache(maxsize=1)
def model():
    with np.load(MODEL) as f:
        return dict(f)


def arabic(crop):
    """How likely the word in the picture is Arabic (0 to 1), or None if it is too small to tell."""
    x = features(crop)
    return None if x is None else float(forward(model(), x).mean())
