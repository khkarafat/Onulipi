import tempfile
import unittest
from pathlib import Path

from engine.page import reading_order
from engine.read import page_list
from engine.store import Store
from engine.text import cut_loop, merge_readings


class EngineTest(unittest.TestCase):
    def test_page_list(self):
        self.assertEqual(page_list("3,1-2,99", 10), [1, 2, 3])

    def test_loop_is_cut_but_blank_dots_stay(self):
        self.assertTrue(cut_loop("اب تث " * 9)[1])
        self.assertEqual(cut_loop("... " * 9), ("... " * 9, False))

    def test_letters_stuck_in_a_loop_are_cut(self):
        self.assertEqual(cut_loop("زهر لي" + "سل" * 40), ("زهر ليسلسل", True))

    def test_merge_takes_page_harakat_and_marks_the_word(self):
        merged, doubts, extra = merge_readings([["كتاب.", "قلم"]], "كِتَابٌ")
        self.assertEqual(merged, [["كِتَابٌ.", "قلم"]])
        self.assertEqual(doubts, [{0: "harakat", 1: "letters"}])
        self.assertEqual(extra, 0)

    def test_rtl_keeps_bangla_words_in_their_own_order(self):
        segs = [{"script": s, "text": t} for s, t in (("bn", "রাশেদের"), ("bn", "বই"), ("ar", "كتاب"))]
        self.assertEqual([s["text"] for s in reading_order(segs, True)], ["كتاب", "রাশেদের", "বই"])

    def test_saved_pages_survive_reopening(self):
        line = {"role": "text", "table": None, "rtl": False, "box": [0, 0, 1, 1], "text": "ক\u200dখ",
                "doubts": [], "segments": []}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "b.sqlite"
            store = Store(path)
            job = store.job("abc", "x.pdf", 3)
            store.save_page(job, 2, "ocr", 1.0, {}, [line])
            again = Store(path)
            self.assertEqual(again.done(again.job("abc", "x.pdf", 3)), {2})
            self.assertEqual(again.lines(job, 2)[0]["text"], "ক\u200dখ")


if __name__ == "__main__":
    unittest.main()
