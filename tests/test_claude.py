import subprocess
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from app import claude


def echo(changed):
    """A stand-in for Claude: answers every line sent to it."""
    def ask(content, system, schema, cwd, options):
        ids = [c["text"].split()[1] for c in content if c["type"] == "text"]
        assert options[-2:] == ["--tools", ""]  # check mode gets no tools
        return {"lines": [{"id": i, "text": changed, "reason": "x"} for i in ids]}, {"input": 5, "output": 2}
    return ask


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        s = claude.store(self.data)
        self.job = s.job("a" * 64, "x.pdf", 1)
        (self.data / ("a" * 16) / "pages").mkdir(parents=True)
        cv2.imwrite(str(self.data / ("a" * 16) / "pages" / "p0001.png"), np.full((900, 300, 3), 255, np.uint8))
        lines = [{"role": "text", "table": None, "rtl": False, "box": [5, 30 * i, 200, 30 * i + 20], "text": f"l{i}",
                  "doubts": ["low_confidence"], "segments": []} for i in range(20)]
        s.save_page(self.job, 1, "ocr", 1, {}, lines)

    def test_limit_cache_and_accepting(self):
        self.assertEqual(claude.summary(claude.plan(self.data, self.job))["lines"], 2)  # 10% of 20
        claude.check(self.data, self.job, ask=echo("new"))
        s = claude.store(self.data)
        self.assertEqual(s.fixes(self.job), {})  # nothing changes by itself
        self.assertEqual(len(claude.open_checks(s, self.job)), 2)
        self.assertEqual(claude.summary(claude.plan(self.data, self.job))["lines"], 0)  # limit reached
        claude.decide(s, self.job, 1, 0, "new")
        claude.decide(s, self.job, 1, 1)
        self.assertEqual(s.fixes(self.job), {(1, 0): "new"})
        claude.set_limit(s, self.job, 25)
        self.assertEqual(claude.summary(claude.plan(self.data, self.job))["lines"], 3)


class FixTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        for d in ("app", "tests"):
            (self.root / d).mkdir()
            (self.root / d / "__init__.py").write_text("")
        (self.root / ".gitignore").write_text("__pycache__/\n")
        (self.root / "app" / "a.py").write_text("WORD = 'wrnog'\n")
        (self.root / "tests" / "test_a.py").write_text(
            "import unittest\nfrom app.a import WORD\nclass T(unittest.TestCase):\n"
            "    def test_it(self):\n        self.assertTrue(WORD)\n")
        for args in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@t"],
                     ["add", "-A"], ["commit", "-qm", "start"]):
            subprocess.run(["git", "-C", str(self.root), *args], check=True)

    def proposal(self, new):
        return {"problem": "typo", "edits": [{"file": "app/a.py", "old": "'wrnog'", "new": new}]}

    def test_fix_is_tested_kept_and_can_be_undone(self):
        a = self.root / "app" / "a.py"
        self.assertFalse(claude.apply_fix(self.root, self.proposal("''"))["applied"])  # tests fail: put back
        self.assertEqual(a.read_text(), "WORD = 'wrnog'\n")
        self.assertTrue(claude.apply_fix(self.root, self.proposal("'wrong'"))["applied"])
        self.assertEqual(a.read_text(), "WORD = 'wrong'\n")
        claude.undo_fix(self.root)
        self.assertEqual(a.read_text(), "WORD = 'wrnog'\n")
        self.assertIsNone(claude.last_fix(self.root))

    def test_only_the_app_s_own_files(self):
        for name in ("../x", "data/x", "Start.command"):
            with self.assertRaises(claude.ClaudeError):
                claude.changes(self.root, [{"file": name, "old": "", "new": "x"}])


if __name__ == "__main__":
    unittest.main()
