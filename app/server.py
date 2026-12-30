"""The local web app. Listens on 127.0.0.1 only; every request needs this run's token.

  .venv/bin/python -m app.server [--data data] [--no-browser]
"""
import argparse
import hashlib
import json
import logging
import logging.handlers
import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

import cv2
import pymupdf
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

from engine.nuqta import Nuqta
from engine.read import page_list, read_one
from engine.store import Store
from engine.word import Preset, export, font_files, styled

from . import claude, notify
from .version import VERSION

STATIC = Path(__file__).resolve().parent / "static"
log = logging.getLogger("app")


def bn(number):
    return str(number).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


class Worker:
    """One background thread: reads the chosen pages of one book at a time."""

    def __init__(self, data, tell):
        self.data, self.tell = data, tell
        self.lock = threading.Lock()
        self.pause = threading.Event()
        self.thread = None
        self.nuqta = None
        self.state = {"job": None, "page": None, "error": None, "started": None}

    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, job):
        with self.lock:
            if self.busy():
                raise HTTPException(409, "আরেকটা পড়া চলছে। আগে সেটা থামান।")
            self.pause.clear()
            self.state = {"job": job, "page": None, "error": None, "started": None}
            self.thread = threading.Thread(target=self.run, args=(job,), daemon=True)
            self.thread.start()

    def run(self, job):
        awake = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])  # no sleep while reading
        try:
            store = Store(self.data / "books.sqlite")
            sha = store.db.execute("SELECT sha FROM jobs WHERE id=?", (job,)).fetchone()[0]
            folder = self.data / sha[:16]
            (folder / "pages").mkdir(parents=True, exist_ok=True)
            wanted = store.db.execute("SELECT wanted FROM books WHERE job=?", (job,)).fetchone()[0]
            self.nuqta = Nuqta(folder / "nuqta", folder / "llama.log")
            with pymupdf.open(folder / "book.pdf") as doc:
                failed, streak = [], 0
                for n in page_list(wanted, len(doc)):
                    if self.pause.is_set():
                        break
                    if n in store.done(job):
                        continue
                    self.state.update(page=n, started=time.time())
                    try:
                        read_one(doc, n, folder, self.nuqta, store, job)
                    except Exception:  # one bad page must not stop a whole book
                        if self.pause.is_set():
                            break
                        log.exception("job %s page %s failed", job, n)
                        failed.append(n)
                        streak += 1
                        if streak == 3:  # something is broken, not just this page
                            raise
                        self.nuqta.stop()
                        continue
                    streak = 0
                    log.info("job %s page %s read", job, n)
                if failed:
                    self.state["error"] = (f"এই পাতাগুলো পড়া যায়নি: {', '.join(map(str, failed))}। "
                                           "“বাকিটা পড়ুন” চাপলে আবার চেষ্টা হবে।")
        except Exception as e:
            log.exception("reading failed")
            if not self.pause.is_set():
                self.state["error"] = f"{type(e).__name__}: {e}"
        finally:
            if self.nuqta:
                self.nuqta.stop()
            self.state.update(page=None, started=None)
            awake.terminate()
            if not self.pause.is_set():  # he stopped it himself: nothing to announce
                self.announce(job)

    def announce(self, job):
        try:
            if self.state["error"]:
                self.tell(job, "পড়া আটকে গেছে", "অ্যাপ খুলে দেখুন।")
                return
            s = Store(self.data / "books.sqlite")
            fixed = s.fixes(job)
            left = sum((r["page"], r["idx"]) not in fixed for r in
                       s.db.execute("SELECT page, idx FROM lines WHERE job=? AND doubts!='[]'", (job,)))
            self.tell(job, "পড়া শেষ",
                      f"{bn(left)} টি লাইনে সন্দেহ আছে, দেখে ঠিক করুন।" if left else "কোনো সন্দেহের লাইন নেই।")
        except Exception:
            log.exception("could not announce")

    def abandon(self, job):
        """Stop reading this book now, without finishing the page in hand."""
        if not (self.busy() and self.state["job"] == job):
            return
        self.pause.set()
        if self.nuqta:
            self.nuqta.cancel()
        self.thread.join(180)
        if self.busy():
            raise HTTPException(409, "পড়াটা থামছে না। অ্যাপের জানালা বন্ধ করে আবার চালান।")

    def shutdown(self):
        self.pause.set()
        if self.nuqta:
            self.nuqta.stop()


def create_app(data, token, port, root=None, send=None):
    data = Path(data).resolve()
    data.mkdir(parents=True, exist_ok=True)
    root = Path(root or Path(__file__).resolve().parent.parent)
    checking, fixing = {}, {"running": False}
    exports, notice = {}, {}

    def tell(job, title, text):
        """Show it in the app, and on the Mac, with the book's name."""
        row = Store(data / "books.sqlite").db.execute("SELECT name FROM books WHERE job=?", (job,)).fetchone()
        if not row:
            return
        text = f"{row[0]}: {text}"
        notice.update(at=time.time(), job=job, title=title, text=text)
        if send:
            send(title, text)

    worker = Worker(data, tell)
    hosts = {f"127.0.0.1:{port}"}

    @asynccontextmanager
    async def lifespan(_):
        yield
        worker.shutdown()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    cookie = f"token{port}"

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.headers.get("host") not in hosts:
            return JSONResponse({"detail": "forbidden host"}, 403)
        if request.url.path == "/" and request.query_params.get("t") == token:
            response = RedirectResponse("/")
            response.set_cookie(cookie, token, httponly=True, samesite="strict")
            return response
        if not secrets.compare_digest(request.cookies.get(cookie, "").encode(), token.encode()):
            return JSONResponse({"detail": "অ্যাপটা Start.command দিয়ে খুলুন।"}, 403)
        origin = request.headers.get("origin")
        if request.method != "GET" and origin not in {f"http://{h}" for h in hosts}:
            return JSONResponse({"detail": "forbidden origin"}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"  # a deleted book must not linger in the browser
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'"
        return response

    def store():
        return Store(data / "books.sqlite")

    def book(s, job):
        row = s.db.execute("SELECT * FROM jobs JOIN books ON books.job=jobs.id WHERE id=?", (job,)).fetchone()
        if not row:
            raise HTTPException(404, "বইটা পাওয়া যায়নি")
        return row

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/static/{name}")
    def static(name: str):
        if name not in ("app.js", "style.css"):
            raise HTTPException(404)
        return FileResponse(STATIC / name)

    @app.get("/api/books")
    def books():
        s = store()
        out = []
        for r in s.db.execute("SELECT * FROM jobs JOIN books ON books.job=jobs.id ORDER BY id DESC").fetchall():
            wanted = page_list(r["wanted"], r["pages"])
            done = s.done(r["id"])
            out.append({"id": r["id"], "name": r["name"], "pages": r["pages"], "wanted": r["wanted"] or "",
                        "wanted_count": len(wanted), "read": sorted(done),
                        "done_count": len(done.intersection(wanted)), "edits": len(s.fixes(r["id"]))})
        state = dict(worker.state, running=worker.busy(), pausing=worker.busy() and worker.pause.is_set())
        if state["started"]:
            state["seconds"] = int(time.time() - state["started"])
        return {"books": out, "worker": state, "exports": exports, "notice": notice or None,
                "version": VERSION,
                "api_key_warning": bool(os.environ.get("ANTHROPIC_API_KEY"))}

    @app.post("/api/books")
    async def upload(request: Request, name: str):
        content = await request.body()
        if not content.startswith(b"%PDF"):
            raise HTTPException(400, "এটা PDF ফাইল নয়")
        sha = hashlib.sha256(content).hexdigest()
        folder = data / sha[:16]
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "book.pdf"  # a copy: the user's own file is never touched
        if not target.exists():
            tmp = folder / "book.tmp"
            tmp.write_bytes(content)
            tmp.replace(target)
        try:
            with pymupdf.open(target) as d:
                count = len(d)
        except Exception:
            raise HTTPException(400, "PDF-টা খোলা যাচ্ছে না")
        s = store()
        job = s.job(sha, str(target), count)
        with s.db:
            s.db.execute("INSERT OR IGNORE INTO books VALUES(?,?,?,?)",
                         (job, Path(name).name, "", json.dumps(asdict(Preset()))))
        return {"id": job, "pages": count}

    @app.post("/api/books/{job}/read")
    async def read(job: int, request: Request):
        body = await request.json()
        s = store()
        row = book(s, job)
        wanted = str(body.get("pages", "")).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")).replace(" ", "")
        try:
            if not page_list(wanted, row["pages"]):
                raise ValueError
        except ValueError:
            raise HTTPException(400, "পাতার নম্বর এভাবে লিখুন: 1-20, 25")
        with s.db:
            s.db.execute("UPDATE books SET wanted=? WHERE job=?", (wanted, job))
        worker.start(job)
        return {}

    @app.post("/api/pause")
    def pause():
        worker.pause.set()
        return {}

    def let_go(job):
        """Before a book's data is removed: nothing may be working on it."""
        if exports.get(job, {}).get("running") or checking.get(job, {}).get("running"):
            raise HTTPException(409, "এই বইয়ের Word বানানো বা যাচাই চলছে। শেষ হলে চেষ্টা করুন।")
        worker.abandon(job)
        exports.pop(job, None)
        checking.pop(job, None)
        if notice.get("job") == job:
            notice.clear()
        if worker.state["job"] == job:
            worker.state["error"] = None

    @app.post("/api/books/{job}/restart")
    def restart(job: int):
        """Read the chosen pages again from the first one. The PDF and the settings stay."""
        s = claude.store(data)
        row = book(s, job)
        if worker.busy() and worker.state["job"] != job:
            raise HTTPException(409, "আরেকটা বই পড়া চলছে। আগে সেটা থামান।")
        let_go(job)
        s.clear_reading(job)
        (data / row["sha"][:16] / "out.docx").unlink(missing_ok=True)
        worker.start(job)
        return {}

    @app.post("/api/books/{job}/delete")
    def delete(job: int):
        """Remove everything the app keeps about one book. The user's own PDF is not touched."""
        s = claude.store(data)
        row = book(s, job)
        let_go(job)
        folder = data / row["sha"][:16]
        if folder.exists():
            shutil.rmtree(folder)
        s.forget(job)
        return {}

    def page_lines(s, job, page):
        fixes = s.fixes(job)
        out = []
        for r in s.lines(job, page):
            segments = json.loads(r["segments"])
            fixed = (page, r["idx"]) in fixes
            marks = []
            if not fixed:
                for seg in segments:
                    whole = bool({"low_confidence", "unreadable", "repeated"} & set(seg["doubts"]))
                    for i in range(len(seg["text"].split())):
                        marks.append(whole or str(i) in seg.get("doubt_words", {}))
            text = fixes.get((page, r["idx"]), r["text"])
            style = [[t, st and {k: st[k] for k in ("size", "bold", "italic", "mono", "color")}]
                     for t, st in styled({"text": text, "segments": segments})]
            out.append({"idx": r["idx"], "rtl": bool(r["rtl"]), "box": json.loads(r["box"]), "parts": style,
                        "text": text, "marks": marks, "reviewed": fixed,
                        "doubtful": not fixed and bool(json.loads(r["doubts"]))})
        return out

    @app.get("/api/books/{job}/page/{page}")
    def get_page(job: int, page: int):
        s = store()
        book(s, job)
        row = s.db.execute("SELECT info FROM pages WHERE job=? AND page=?", (job, page)).fetchone()
        info = json.loads(row[0]) if row else {}
        return {"read": row is not None, "lines": page_lines(s, job, page), "layout": info.get("layout"),
                "size": info.get("size"), "bounds": info.get("bounds")}

    @app.get("/api/image/{job}/{page}")
    def image(job: int, page: int):
        s = store()
        path = data / book(s, job)["sha"][:16] / "pages" / f"p{page:04d}.png"
        if not path.exists():
            raise HTTPException(404)
        return FileResponse(path)

    @app.get("/api/figure/{job}/{page}/{number}")
    def figure(job: int, page: int, number: int):
        """One picture of a page, cut out of the page image."""
        s = store()
        path = data / book(s, job)["sha"][:16] / "pages" / f"p{page:04d}.png"
        row = s.db.execute("SELECT info FROM pages WHERE job=? AND page=?", (job, page)).fetchone()
        blocks = json.loads(row[0]).get("layout", []) if row else []
        if not (path.exists() and 0 <= number < len(blocks) and blocks[number]["type"] == "figure"):
            raise HTTPException(404)
        x0, y0, x1, y1 = blocks[number]["box"]
        crop = cv2.imread(str(path))[max(0, y0):y1, max(0, x0):x1]
        return Response(cv2.imencode(".png", crop)[1].tobytes(), media_type="image/png")

    @app.post("/api/books/{job}/fix")
    async def fix(job: int, request: Request):
        b = await request.json()
        s = store()
        book(s, job)
        page, idx = int(b["page"]), int(b["idx"])
        if not s.db.execute("SELECT 1 FROM lines WHERE job=? AND page=? AND idx=?", (job, page, idx)).fetchone():
            raise HTTPException(404, "লাইনটা নেই")
        if b.get("restore"):
            with s.db:
                s.db.execute("DELETE FROM corrections WHERE job=? AND page=? AND idx=?", (job, page, idx))
        else:
            s.fix(job, page, idx, str(b["text"]))
        return {"line": next(l for l in page_lines(s, job, page) if l["idx"] == idx)}

    @app.get("/api/books/{job}/doubt")
    def next_doubt(job: int, page: int, idx: int = -1):
        """The next doubtful, not yet reviewed line after (page, idx), wrapping round to the start."""
        s = store()
        fixes = s.fixes(job)
        found = [(r["page"], r["idx"]) for r in s.db.execute(
            "SELECT page, idx FROM lines WHERE job=? AND doubts!='[]' ORDER BY page, idx", (job,))]
        found = [f for f in found if f not in fixes]
        after = [f for f in found if f > (page, idx)]
        nxt = (after or found or [None])[0]
        return {"next": nxt and {"page": nxt[0], "idx": nxt[1]}, "left": len(found)}

    def matches(s, job, find):
        fixes = s.fixes(job)
        out = []
        for r in s.db.execute("SELECT page, idx, text FROM lines WHERE job=? ORDER BY page, idx", (job,)):
            text = fixes.get((r["page"], r["idx"]), r["text"])
            if find in text:
                out.append({"page": r["page"], "idx": r["idx"], "text": text, "count": text.count(find)})
        return out

    @app.post("/api/books/{job}/replace")
    async def replace(job: int, request: Request):
        b = await request.json()
        s = store()
        book(s, job)
        find, repl = str(b.get("find", "")), str(b.get("replace", ""))
        if not find:
            raise HTTPException(400, "কী খুঁজবেন সেটা লিখুন")
        found = matches(s, job, find)
        if not b.get("apply"):
            return {"matches": found}
        batch = uuid.uuid4().hex
        for m in found:
            s.fix(job, m["page"], m["idx"], m["text"].replace(find, repl), batch)
        return {"changed": len(found), "batch": batch}

    @app.post("/api/books/{job}/undo-replace")
    async def undo_replace(job: int, request: Request):
        b = await request.json()
        s = store()
        with s.db:
            n = s.db.execute("DELETE FROM corrections WHERE job=? AND batch=?", (job, str(b["batch"]))).rowcount
        return {"restored": n}

    @app.get("/api/books/{job}/preset")
    def get_preset(job: int):
        saved = data / "presets.json"
        return {"preset": json.loads(book(store(), job)["preset"]), "fonts": sorted(f for f in font_files() if f),
                "saved": json.loads(saved.read_text()) if saved.exists() else {}}

    def clean_preset(raw):
        base = asdict(Preset())
        for key, value in raw.items():
            if key in base:
                base[key] = type(base[key])(value)
        if not (3 <= base["width"] <= 12 and 4 <= base["height"] <= 17 and 0 <= base["margin"] <= 2
                and 10 <= base["bangla_size"] <= 40 and 10 <= base["arabic_size"] <= 40
                and base["width"] - 2 * base["margin"] >= 2):
            raise HTTPException(400, "মাপগুলো ঠিক নেই (অক্ষর অন্তত ১০)")
        return base

    @app.post("/api/books/{job}/preset")
    async def set_preset(job: int, request: Request):
        b = await request.json()
        preset = clean_preset(b["preset"])
        s = store()
        book(s, job)
        with s.db:
            s.db.execute("UPDATE books SET preset=? WHERE job=?", (json.dumps(preset), job))
        if b.get("save_as"):
            saved = data / "presets.json"
            all_ = json.loads(saved.read_text()) if saved.exists() else {}
            all_[str(b["save_as"])[:40]] = preset
            saved.write_text(json.dumps(all_, ensure_ascii=False))
        return {}

    @app.post("/api/books/{job}/export")
    def start_export(job: int):
        s = store()
        row = book(s, job)
        if any(e["running"] for e in exports.values()):
            raise HTTPException(409, "আরেকটা Word ফাইল তৈরি হচ্ছে")
        numbers = page_list(row["wanted"], row["pages"])
        preset = Preset(**json.loads(row["preset"]))
        out = data / row["sha"][:16] / "out.docx"
        exports[job] = {"running": True}

        def work():
            try:
                report = export(Store(data / "books.sqlite"), job, numbers, out, preset)
                exports[job] = {"running": False, **report}
                tell(job, "Word তৈরি", "কিছু পাতা দেখে নিতে হবে।" if report.get("overflow") or report.get("lost")
                     else "অ্যাপ থেকে নামিয়ে নিন।")
            except Exception as e:
                log.exception("export failed")
                exports[job] = {"running": False, "error": f"{type(e).__name__}: {e}"}
                tell(job, "Word বানানো যায়নি", "অ্যাপ খুলে দেখুন।")

        threading.Thread(target=work, daemon=True).start()
        return {}

    @app.get("/api/books/{job}/download")
    def download(job: int):
        row = book(store(), job)
        path = data / row["sha"][:16] / "out.docx"
        if not path.exists():
            raise HTTPException(404, "আগে Word বানান")
        return FileResponse(path, filename=Path(row["name"]).stem + ".docx")

    # ---------- Claude: check mode ----------
    def in_background(state, work):
        def run():
            try:
                work()
            except claude.ClaudeError as e:
                state["error"] = str(e)
            except Exception as e:
                log.exception("Claude task failed")
                state["error"] = f"{type(e).__name__}: {e}"
            finally:
                state["running"] = False
        state.update(running=True, error=None)
        threading.Thread(target=run, daemon=True).start()

    def wanted_page(value):
        return int(value) if value else None

    @app.get("/api/books/{job}/check")
    def check_state(job: int):
        s = claude.store(data)
        book(s, job)
        sent, limit, percent = claude.budget(s, job)
        total = s.db.execute("SELECT COALESCE(SUM(input), 0), COALESCE(SUM(output), 0) FROM claude_usage WHERE job=?",
                             (job,)).fetchone()
        return {"state": checking.get(job, {"running": False}), "suggestions": claude.open_checks(s, job),
                "sent": sent, "limit": limit, "percent": percent, "tokens": {"input": total[0], "output": total[1]}}

    @app.post("/api/books/{job}/check/plan")
    async def check_plan(job: int, request: Request):
        b = await request.json()
        book(store(), job)
        return claude.summary(claude.plan(data, job, wanted_page(b.get("page"))))

    @app.post("/api/books/{job}/check/start")
    async def check_start(job: int, request: Request):
        b = await request.json()
        book(store(), job)
        if any(c["running"] for c in checking.values()):
            raise HTTPException(409, "আরেকটা যাচাই চলছে")
        state = checking[job] = {"running": True, "done": 0, "total": 0, "tokens": None}
        page = wanted_page(b.get("page"))

        def progress(done, total, tokens):
            state.update(done=done, total=total, tokens=dict(tokens))

        def work():
            claude.check(data, job, page, progress)
            found = len(claude.open_checks(claude.store(data), job))
            if found:
                tell(job, "যাচাই শেষ", f"{bn(found)} টি প্রস্তাব দেখে ঠিক করুন।")

        in_background(state, work)
        return {}

    @app.post("/api/books/{job}/check/decide")
    async def check_decide(job: int, request: Request):
        b = await request.json()
        s = claude.store(data)
        book(s, job)
        try:
            claude.decide(s, job, int(b["page"]), int(b["idx"]), str(b["text"]) if b.get("accept") else None)
        except claude.ClaudeError as e:
            raise HTTPException(409, str(e))
        return {}

    @app.post("/api/books/{job}/check/limit")
    async def check_limit(job: int, request: Request):
        b = await request.json()
        s = claude.store(data)
        book(s, job)
        claude.set_limit(s, job, float(b["percent"]))
        return {}

    @app.get("/api/books/{job}/crop/{page}/{idx}")
    def line_crop(job: int, page: int, idx: int):
        s = claude.store(data)
        book(s, job)
        row = s.db.execute("SELECT box FROM lines WHERE job=? AND page=? AND idx=?", (job, page, idx)).fetchone()
        if not row:
            raise HTTPException(404)
        return Response(claude.crop(data, s, job, page, json.loads(row[0])), media_type="image/png")

    @app.get("/api/books/{job}/report")
    def report(job: int):
        """Counted on this Mac; nothing is sent anywhere."""
        s = claude.store(data)
        row = book(s, job)
        done = s.done(job)
        fixes = s.fixes(job)
        doubtful = [(r[0], r[1]) for r in s.db.execute("SELECT page, idx FROM lines WHERE job=? AND doubts!='[]'",
                                                       (job,))]
        left = [d for d in doubtful if d not in fixes]
        last = exports.get(job, {})
        return {"read": len(done), "pages": row["pages"],
                "unread": [n for n in page_list(row["wanted"], row["pages"]) if n not in done],
                "doubtful_lines": len(left), "doubtful_pages": sorted({p for p, _ in left}),
                "overflow": last.get("overflow"), "lost": last.get("lost")}

    # ---------- Claude: fix mode ----------
    def recent_log():
        path = data / "app.log"
        return path.read_text(errors="replace").splitlines()[-100:] if path.exists() else []

    @app.get("/api/fix")
    def fix_state():
        last = claude.last_fix(root)
        shown = {k: v for k, v in fixing.items() if k != "plan"}
        plan = fixing.get("plan")
        if plan:
            shown["plan"] = {k: plan[k] for k in ("explanation", "diff", "tokens")}
        return {**shown, "undo": last and last["title"]}

    def idle():
        if fixing["running"]:
            raise HTTPException(409, "একটা মেরামতের কাজ চলছে")

    @app.post("/api/fix/plan")
    async def fix_plan(request: Request):
        b = await request.json()
        idle()
        error = worker.state["error"] or next((e["error"] for e in exports.values() if e.get("error")), None)
        fixing.clear()

        def work():
            fixing["plan"] = claude.propose(root, str(b.get("problem", ""))[:2000], error, recent_log())

        in_background(fixing, work)
        return {}

    @app.post("/api/fix/apply")
    def fix_apply():
        idle()
        plan = fixing.get("plan")
        if not plan:
            raise HTTPException(409, "আগে প্রস্তাব দেখুন")
        if worker.busy() or any(e["running"] for e in exports.values()):
            raise HTTPException(409, "পড়া বা Word বানানো চলছে। শেষ হলে মেরামত করুন।")
        fixing.pop("plan")

        def work():
            fixing["result"] = claude.apply_fix(root, plan)

        in_background(fixing, work)
        return {}

    @app.post("/api/fix/cancel")
    def fix_cancel():
        idle()
        fixing.clear()
        fixing["running"] = False
        return {}

    @app.post("/api/fix/undo")
    def fix_undo():
        idle()
        try:
            undone = claude.undo_fix(root)
        except claude.ClaudeError as e:
            raise HTTPException(409, str(e))
        fixing.clear()
        fixing.update(running=False, undone=True)
        return undone

    app.state.worker = worker
    return app


def running_url(url_file):
    """The address of an app that is already running, if any."""
    try:
        url = url_file.read_text().strip()
        port = int(url.split(":")[2].split("/")[0])
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return url
    except (OSError, ValueError, IndexError):
        return None


def open_chrome(url):
    if subprocess.run(["open", "-a", "Google Chrome", url]).returncode:
        subprocess.run(["open", url])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(Path(__file__).resolve().parent.parent / "data"))
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    data = Path(args.data)
    data.mkdir(parents=True, exist_ok=True)
    url_file = data / "app.url"
    old = running_url(url_file)
    if old:
        print("অ্যাপ আগে থেকেই চলছে। Chrome-এ খুলে দিচ্ছি।")
        open_chrome(old)
        return
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.handlers.RotatingFileHandler(data / "app.log", maxBytes=1_000_000,
                                                                       backupCount=1)])
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    token = secrets.token_urlsafe(24)
    url = f"http://127.0.0.1:{port}/?t={token}"
    url_file.touch(mode=0o600)
    url_file.write_text(url)
    server = uvicorn.Server(uvicorn.Config(create_app(data, token, port, send=None if args.no_browser else notify.send),
                                          log_config=None, access_log=False))
    print(f"ভার্সন {VERSION}")
    print("অ্যাপ চালু হয়েছে। কাজ করার সময় এই জানালাটা বন্ধ করবেন না।")
    print("বন্ধ করতে: এই জানালায় Control + C চাপুন।")
    if not args.no_browser:
        threading.Timer(1.0, open_chrome, [url]).start()
    try:
        server.run(sockets=[sock])
    finally:
        url_file.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
