import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from engine import diagram
from engine.word import Preset, Writer, lost_text


def sample():
    img = np.full((400, 900, 3), 255, np.uint8)
    for x in (60, 600):
        cv2.rectangle(img, (x, 100), (x + 220, 260), (180, 190, 190), 3)
    cv2.line(img, (282, 180), (598, 180), (180, 190, 190), 3)
    words = [{"text": t, "conf": 100, "box": b} for t, b in (
        ("শুরু", [130, 165, 210, 195]), ("শেষ", [670, 165, 750, 195]), ("push", [410, 140, 470, 165]))]
    return img, words


class DiagramTest(unittest.TestCase):
    def test_boxes_lines_and_text_become_parts(self):
        found = diagram.convert(*sample())
        kinds = [s["kind"] for s in found["shapes"]]
        self.assertEqual(kinds.count("rect"), 2)
        self.assertIn("path", kinds)  # the straight line between the boxes
        self.assertEqual(sorted(t["text"] for t in found["texts"]), sorted(["শুরু", "শেষ", "push"]))

    def test_word_file_has_the_labels_as_text(self):
        img, words = sample()
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "p.png"
            cv2.imwrite(str(png), img)
            lines = []
            layout = diagram.apply(png, lines, [{"type": "figure", "box": [0, 0, 900, 400], "words": words,
                                                 "indent": 0, "space": 0}])
            self.assertEqual(layout[0]["type"], "diagram")
            data = {"lines": lines, "info": {"layout": layout}, "text_page": False}
            writer = Writer(Preset())
            writer.add_page(data, png)
            out = Path(tmp) / "a.docx"
            writer.save(out)
            self.assertEqual(lost_text({1: data}, out, Preset()), [])


if __name__ == "__main__":
    unittest.main()
