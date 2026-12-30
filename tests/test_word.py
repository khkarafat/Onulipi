import tempfile
import unittest
from pathlib import Path

from engine.word import Preset, Writer, lost_text, runs_of


def line(text, y, role="text", rtl=False):
    return {"role": role, "tbl": None, "rtl": rtl, "box": [100, y, 1400, y + 50], "text": text,
            "doubts": [], "segments": []}


class WordTest(unittest.TestCase):
    def test_runs_keep_every_character(self):
        text = "আরবী (كِتَابٌ) বই র‍্য"
        self.assertEqual("".join(p for _, p in runs_of(text)), text)

    def test_nothing_lost_and_footnote_is_real(self):
        pages = {1: [line("প্রিয় ছাত্রকে১ আরবী", 100), line("১। একটি টীকা", 900, "footnote")],
                 2: [line("هذا كِتابٌ", 100, rtl=True)], 3: None}
        def data(lines):
            info = {"layout": [{"type": "note" if l["role"] == "footnote" else "para", "lines": [i], "align": "start",
                                "indent": 0, "space": 0, "rtl": l["rtl"], "shade": None, "heading": 0}
                               for i, l in enumerate(lines)]}
            return {"lines": lines, "info": info, "text_page": False}

        pages = {n: l and data(l) for n, l in pages.items()}
        writer = Writer(Preset())
        for page in pages.values():
            writer.add_page(page)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.docx"
            writer.save(path)
            self.assertEqual(lost_text(pages, path, Preset()), [])
            self.assertEqual(len(writer.notes), 1)
            pages[2]["lines"][0]["text"] += " قلم"
            self.assertEqual(lost_text(pages, path, Preset()), [2])


if __name__ == "__main__":
    unittest.main()
