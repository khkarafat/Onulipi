"""PDF in, saved page data out, resumable.

  .venv/bin/python -m engine.read BOOK.pdf [--pages 1-30,45] [--data data] [--redo]
"""
import argparse
import hashlib
import signal
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from . import diagram, model, textlayer
from .image import render
from .nuqta import Nuqta
from .page import read_page
from .store import Store


def page_list(spec, count):
    if not spec:
        return list(range(1, count + 1))
    out = set()
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out.update(range(int(a), int(b or a) + 1))
    return sorted(n for n in out if 1 <= n <= count)


def read_one(doc, n, folder, nuqta, store, job):
    """Read page n and save it. Returns (number of lines, doubtful lines, seconds)."""
    start = time.time()
    page = doc[n - 1]
    target = str(folder / "pages" / f"p{n:04d}.png")
    kind, _ = textlayer.check(page)
    if kind == "text":  # the page as it is, in colour: it is not skewed
        page.get_pixmap(dpi=300).save(target)
        lines, info = model.text_page(page)
    else:
        img = render(page)
        cv2.imwrite(target, img)
        found, info = read_page(img, nuqta)
        lines, info = model.scan_page(found, info, (img.shape[1], img.shape[0]), info["figures"])
        if kind == "bijoy":
            info["bijoy_font"] = True
    info["layout"] = diagram.apply(target, lines, info["layout"])
    seconds = round(time.time() - start, 1)
    store.save_page(job, n, "text" if kind == "text" else "ocr", seconds, info, lines)
    return len(lines), sum(bool(l["doubts"]) for l in lines), seconds


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--pages")
    ap.add_argument("--data", default="data")
    ap.add_argument("--redo", action="store_true")
    args = ap.parse_args(argv)
    pdf, data = Path(args.pdf), Path(args.data)
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    folder = data / sha[:16]
    (folder / "pages").mkdir(parents=True, exist_ok=True)
    store = Store(data / "books.sqlite")
    nuqta = Nuqta(folder / "nuqta", folder / "llama.log")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so that the model server is stopped too
    with pymupdf.open(pdf) as doc:
        job = store.job(sha, str(pdf.resolve()), len(doc))
        done = set() if args.redo else store.done(job)
        todo = [n for n in page_list(args.pages, len(doc)) if n not in done]
        print(f"job {job}: {len(todo)} pages to read, {len(done)} already saved", flush=True)
        try:
            for n in todo:
                total, doubtful, seconds = read_one(doc, n, folder, nuqta, store, job)
                print(f"page {n}: {total} lines, {doubtful} doubtful, {seconds}s", flush=True)
        except KeyboardInterrupt:
            print("থামানো হলো। আবার চালালে এখান থেকেই শুরু হবে।")
        finally:
            nuqta.stop()


if __name__ == "__main__":
    main()
