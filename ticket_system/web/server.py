# -*- coding: utf-8 -*-
"""سرور وب ساده (فقط کتابخانه‌ی استاندارد). اجرا:  python -m ticket_system.web"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

from ..cli import seed_demo
from ..services import BookingService
from .api import AuthService, TicketApi

STATIC = os.path.join(os.path.dirname(__file__), "static", "index.html")
DEMO_EMAIL, DEMO_PASSWORD = "test@example.com", "Test12345!"
MAX_BODY = 100_000


def build_api():
    service = BookingService()
    seed_demo(service)
    auth = AuthService()
    auth.add_user(DEMO_EMAIL, DEMO_PASSWORD)
    return TicketApi(service, auth)


def make_handler(api):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, payload, ctype="application/json; charset=utf-8"):
            data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _token(self):
            h = self.headers.get("Authorization", "")
            return h[7:] if h.startswith("Bearer ") else None

        def _dispatch(self, method):
            url = urlsplit(self.path)
            if method == "GET" and url.path == "/":
                with open(STATIC, "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if not url.path.startswith("/api/"):
                return self._send(404, {"error": "آدرس پیدا نشد."})
            body = {}
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    return self._send(413, {"error": "درخواست خیلی بزرگ است."})
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    return self._send(400, {"error": "JSON نامعتبر است."})
                if not isinstance(body, dict):
                    return self._send(400, {"error": "JSON نامعتبر است."})
            status, payload = api.handle(method, url.path, dict(parse_qsl(url.query)), body, self._token())
            self._send(status, payload)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def log_message(self, *args):
            pass
    return Handler


def serve(port=8000, host="127.0.0.1"):
    httpd = ThreadingHTTPServer((host, port), make_handler(build_api()))
    print("باز کن: http://%s:%d   (کاربر آزمایشی: %s / %s)" % (host, port, DEMO_EMAIL, DEMO_PASSWORD))
    httpd.serve_forever()


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
