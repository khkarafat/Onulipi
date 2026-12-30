"""The local Arabic model: its own llama-server on 127.0.0.1 with a per-run key, and a cache by image hash."""
import base64
import hashlib
import secrets
import socket
import subprocess
import time
from pathlib import Path

import cv2
import requests

ROOT = Path(__file__).resolve().parent.parent
SERVER = "/opt/homebrew/bin/llama-server"
MODEL = ROOT / "models" / "nuqta-ocr-0.8b-Q8_0.gguf"
MMPROJ = ROOT / "models" / "nuqta-ocr-0.8b-mmproj-f16.gguf"
PROMPT = ("Transcribe the Arabic text in this image exactly as written. "
          "Include only the diacritics (tashkeel) that are visible in the image.")


class Nuqta:
    def __init__(self, cache_dir, log_path):
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.log_path = log_path
        self.proc = None
        self.cancelled = False

    def cancel(self):
        """Give up at once: the running request breaks off and no new server is started."""
        self.cancelled = True
        self.stop()

    def start(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        key = secrets.token_hex(16)
        self.url = f"http://127.0.0.1:{port}"
        self.headers = {"Authorization": f"Bearer {key}"}
        self.log = open(self.log_path, "w")
        self.proc = subprocess.Popen(
            [SERVER, "-m", str(MODEL), "--mmproj", str(MMPROJ), "-c", "8192", "--image-max-tokens", "4096",
             "--host", "127.0.0.1", "--port", str(port), "--temp", "0", "--jinja", "--reasoning-budget", "0",
             "--parallel", "1"],
            stdout=self.log, stderr=subprocess.STDOUT, env={"LLAMA_API_KEY": key, "PATH": "/usr/bin:/bin"})
        for _ in range(180):
            if self.proc.poll() is not None:
                break
            try:
                if requests.get(self.url + "/health", timeout=2).ok:
                    return
            except requests.RequestException:
                pass
            time.sleep(1)
        self.stop()
        raise RuntimeError(f"আরবী মডেল চালু হলো না। দেখুন: {self.log_path}")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None
            self.log.close()

    def read(self, img):
        """Returns (text, finished_normally)."""
        png = cv2.imencode(".png", img)[1].tobytes()
        cached = self.cache / (hashlib.sha256(PROMPT.encode() + png).hexdigest() + ".txt")
        if cached.exists():
            done, text = cached.read_text().split("\n", 1)
            return text, done == "stop"
        if self.cancelled:
            raise RuntimeError("reading cancelled")
        if self.proc and self.proc.poll() is not None:  # it died: start a new one
            self.stop()
        if not self.proc:
            self.start()
        r = requests.post(self.url + "/v1/chat/completions", headers=self.headers, timeout=600, json={
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}},
                {"type": "text", "text": PROMPT}]}],
            "temperature": 0, "top_k": 1, "repeat_penalty": 1.0, "max_tokens": 4096,
            "chat_template_kwargs": {"enable_thinking": False}})
        r.raise_for_status()
        choice = r.json()["choices"][0]
        text = choice["message"]["content"].replace("<think>", "").replace("</think>", "").strip()
        tmp = cached.with_suffix(".tmp")
        tmp.write_text(f"{choice['finish_reason']}\n{text}")
        tmp.replace(cached)
        return text, choice["finish_reason"] == "stop"
