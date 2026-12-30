import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import pymupdf
from fastapi.testclient import TestClient

from app import server
from app.server import create_app
from engine.store import Store
from engine import model
from engine.word import styled

ORIGIN = {"origin": "http://127.0.0.1:5000"}


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        app = create_app(self.tmp.name, "secret", 5000)
        self.c = TestClient(app, base_url="http://127.0.0.1:5000")

    def test_tells_when_reading_is_done(self):
        told = []
        app = create_app(self.tmp.name, "secret", 5000, send=lambda *news: told.append(news))
        c = TestClient(app, base_url="http://127.0.0.1:5000")
        c.get("/?t=secret")
        doc = pymupdf.open()
        doc.new_page()
        job = c.post("/api/books?name=a.pdf", content=doc.tobytes(), headers=ORIGIN).json()["id"]
        c.post(f"/api/books/{job}/read", json={"pages": "1"}, headers=ORIGIN)
        for _ in range(600):
            if told:
                break
            time.sleep(0.1)
        self.assertEqual(told[0][0], "পড়া শেষ")
        self.assertEqual(c.get("/api/books").json()["notice"]["job"], job)
        c.post(f"/api/books/{job}/delete", headers=ORIGIN)
        self.assertIsNone(c.get("/api/books").json()["notice"])

    def test_without_token_or_from_elsewhere_nothing_works(self):
        self.assertEqual(self.c.get("/api/books").status_code, 403)
        self.c.get("/?t=secret")
        self.assertEqual(self.c.get("/api/books").status_code, 200)
        self.assertEqual(self.c.post("/api/pause", headers={"origin": "http://evil.example"}).status_code, 403)
        self.assertEqual(self.c.get("/api/books", headers={"host": "evil.example"}).status_code, 403)

    def test_upload_correct_replace_and_undo(self):
        self.c.get("/?t=secret")
        doc = pymupdf.open()
        doc.new_page()
        job = self.c.post("/api/books?name=a.pdf", content=doc.tobytes(), headers=ORIGIN).json()["id"]
        line = {"role": "text", "table": None, "rtl": False, "box": [0, 0, 9, 9], "text": "বই কলম",
                "doubts": ["low_confidence"], "segments": []}
        Store(f"{self.tmp.name}/books.sqlite").save_page(job, 1, "ocr", 1, {}, [line])
        url = f"/api/books/{job}"
        self.assertEqual(self.c.get(url + "/doubt?page=0").json()["left"], 1)
        r = self.c.post(url + "/replace", json={"find": "কলম", "replace": "খাতা", "apply": True}, headers=ORIGIN).json()
        self.assertEqual(self.c.get(url + "/page/1").json()["lines"][0]["text"], "বই খাতা")
        self.assertEqual(self.c.get(url + "/doubt?page=0").json()["left"], 0)
        self.c.post(url + "/undo-replace", json={"batch": r["batch"]}, headers=ORIGIN)
        self.assertEqual(self.c.get(url + "/page/1").json()["lines"][0]["text"], "বই কলম")

    def test_pause_stops_after_the_current_page_and_resumes(self):
        self.c.get("/?t=secret")
        doc = pymupdf.open()
        for _ in range(3):
            doc.new_page()
        job = self.c.post("/api/books?name=a.pdf", content=doc.tobytes(), headers=ORIGIN).json()["id"]
        worker = self.c.app.state.worker
        seen = []

        def fake(doc, n, folder, nuqta, store, job):
            seen.append(n)
            if n == 1:
                worker.pause.set()
            store.save_page(job, n, "ocr", 0, {}, [])

        with mock.patch.object(server, "read_one", fake):
            for _ in range(2):
                self.c.post(f"/api/books/{job}/read", json={"pages": "১-৩"}, headers=ORIGIN)
                worker.thread.join(10)
        self.assertEqual(seen, [1, 2, 3])
        self.assertIsNone(worker.state["error"])

    def test_one_bad_page_does_not_stop_the_book(self):
        self.c.get("/?t=secret")
        doc = pymupdf.open()
        for _ in range(3):
            doc.new_page()
        job = self.c.post("/api/books?name=a.pdf", content=doc.tobytes(), headers=ORIGIN).json()["id"]

        def fake(doc, n, folder, nuqta, store, job):
            if n == 2:
                raise ValueError("bad page")
            store.save_page(job, n, "ocr", 0, {}, [])

        with mock.patch.object(server, "read_one", fake):
            self.c.post(f"/api/books/{job}/read", json={"pages": "1-3"}, headers=ORIGIN)
            worker = self.c.app.state.worker
            worker.thread.join(10)
        self.assertEqual(Store(f"{self.tmp.name}/books.sqlite").done(job), {1, 3})
        self.assertIn("2", worker.state["error"])

    def test_restart_reads_again_and_delete_leaves_nothing(self):
        self.c.get("/?t=secret")
        doc = pymupdf.open()
        doc.new_page()
        job = self.c.post("/api/books?name=a.pdf", content=doc.tobytes(), headers=ORIGIN).json()["id"]
        line = {"role": "text", "table": None, "rtl": False, "box": [0, 0, 9, 9], "text": "গোপনকথা",
                "doubts": [], "segments": []}

        def fake(doc, n, folder, nuqta, store, job):
            store.save_page(job, n, "ocr", 0, {}, [line])

        worker = self.c.app.state.worker
        with mock.patch.object(server, "read_one", fake):
            self.c.post(f"/api/books/{job}/read", json={"pages": "1"}, headers=ORIGIN)
            worker.thread.join(10)
            self.c.post(f"/api/books/{job}/fix", json={"page": 1, "idx": 0, "text": "গোপনবদল"}, headers=ORIGIN)
            self.assertEqual(self.c.post(f"/api/books/{job}/restart", headers=ORIGIN).status_code, 200)
            worker.thread.join(10)
        self.assertEqual(self.c.get(f"/api/books/{job}/page/1").json()["lines"][0]["text"], "গোপনকথা")

        self.assertEqual(self.c.post(f"/api/books/{job}/delete", headers=ORIGIN).status_code, 200)
        self.assertEqual(self.c.get("/api/books").json()["books"], [])
        left = [p for p in Path(self.tmp.name).rglob("*") if p.is_file()]
        self.assertFalse([p for p in left if p.suffix in (".pdf", ".png", ".docx")])
        for p in left:
            self.assertNotIn("গোপন".encode(), p.read_bytes(), p.name)

    def test_table_and_styles_survive_reading_and_correction(self):
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((60, 60), "Heading", fontsize=20)
        for y in (100, 130):
            for x in (60, 180):
                page.draw_rect((x, y, x + 120, y + 30))
        for text, at in (("one", (66, 118)), ("two", (186, 118)), ("three", (66, 148)), ("four", (186, 148))):
            page.insert_text(at, text)
        lines, info = model.text_page(page)
        table = next(b for b in info["layout"] if b["type"] == "table")
        self.assertEqual([[lines[c["lines"][0]]["text"] for c in r] for r in table["rows"]],
                         [["one", "two"], ["three", "four"]])
        head = styled({**lines[0], "text": "Heading two", "fixed": True})
        self.assertEqual("".join(t for t, _ in head), "Heading two")
        self.assertEqual(head[0][1]["size"], 20)


if __name__ == "__main__":
    unittest.main()
