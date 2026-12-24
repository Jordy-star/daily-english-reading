#!/usr/bin/env python3
"""Daily English Reading - tiny stdlib server (no framework needed)."""
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
STATIC = os.path.join(ROOT, "static")
PORT = int(os.environ.get("PORT", "8000"))


def load_lessons():
    lessons = []
    for name in sorted(os.listdir(DATA)):
        if name.startswith("lesson-") and name.endswith(".json"):
            with open(os.path.join(DATA, name), encoding="utf-8") as f:
                lessons.append(json.load(f))
    lessons.sort(key=lambda x: x["id"], reverse=True)
    return lessons


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in ("/favicon.ico", "/favicon-32.png", "/apple-touch-icon.png",
                    "/icon-192.png", "/icon-512.png", "/manifest.webmanifest", "/logo.svg"):
            self.path = path
            self.directory = STATIC
            return super().do_GET()
        if path in ("/", "/index.html"):
            self.path = "/index.html"
            self.directory = STATIC
            return super().do_GET()
        if path == "/api/lessons":
            meta = [{k: l.get(k) for k in
                     ("id", "issue", "date_label", "theme", "title_en", "title_zh", "difficulty")}
                    for l in load_lessons()]
            return self.send_json(meta)
        if path.startswith("/api/lesson/"):
            lid = path[len("/api/lesson/"):]
            for lesson in load_lessons():
                if lesson["id"] == lid:
                    return self.send_json(lesson)
            return self.send_json({"error": "not found"}, 404)
        if path.startswith("/data/"):
            self.path = path[len("/data"):]
            self.directory = DATA
            return super().do_GET()
        self.send_error(404)


if __name__ == "__main__":
    print(f"Daily English Reading on :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
