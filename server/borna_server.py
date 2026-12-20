#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
برنا — راه‌انداز و سرور محلی بانک داده
Borna local companion server (stdlib only, no dependencies).

این اسکریپت اپ تک‌فایلی برنا را روی http://127.0.0.1:8765 سرو می‌کند و
بانک داده نسخه‌دار (BORNA-HTML-1) را روی دیسک همین رایانه نگه می‌دارد.
با اجرای این راه‌انداز، اپ به حالت «ذخیره خودکار روی رایانه» می‌رود.

Endpoints the app itself calls:
  GET  /borna-store      -> {"ok":true,"revision":N,"data":{...}|null}
  POST /borna-store      -> ذخیره با کنترل نسخه؛ {"ok":true,"revision":N+1}
  GET  /madar-api/probe  -> وضعیت پل هوش مصنوعی (در این نسخه آفلاین)
  GET  /                 -> خود اپ برنا (index.html)

Usage:
  python3 server/borna_server.py [--host 127.0.0.1] [--port 8765] [--verbose]
"""

import argparse
import json
import os
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent      # repo root
APP_FILE = BASE_DIR / "index.html"
DATA_DIR = BASE_DIR / "data"
BANK_FILE = DATA_DIR / "Borna_Data.json"               # raw BORNA-HTML-1 document
REV_FILE = DATA_DIR / "Borna_Data.rev"                 # tiny text file: integer revision
BACKUP_DIR = DATA_DIR / "backups"

MAX_BODY = 512 * 1024 * 1024                            # 512MB safety cap for attachments
KEEP_BACKUPS = 10

_lock = threading.RLock()


class Conflict(Exception):
    pass


# ---------------------------------------------------------------- bank helpers
def valid(x):
    """Mirror of the client-side structural check for BORNA-HTML-1 documents."""
    if not isinstance(x, dict) or x.get("format") != "BORNA-HTML-1":
        return False
    if not isinstance(x.get("records"), list) or not isinstance(x.get("plugins"), list):
        return False
    if not isinstance(x.get("links"), list):
        return False
    if not isinstance(x.get("files"), dict) or not isinstance(x.get("experts"), dict):
        return False
    rev = x.get("rev")
    if not isinstance(rev, dict):
        return False
    for k in ("state", "hub", "records"):
        v = rev.get(k)
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            return False
    for arr in (x["records"], x["plugins"]):
        if not all(isinstance(r, dict) and isinstance(r.get("id"), str) for r in arr):
            return False
    if not all(isinstance(l, dict) and isinstance(l.get("a"), str) and isinstance(l.get("b"), str)
               for l in x["links"]):
        return False
    st = x.get("state")
    if st is not None and not isinstance(st, dict):
        return False
    if isinstance(st, dict) and st.get("tasks") is not None and not isinstance(st.get("tasks"), list):
        return False
    return True


def _atomic_write(path: Path, payload: bytes):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(payload)
    os.replace(tmp, path)


def read_revision() -> int:
    try:
        return int(REV_FILE.read_text(encoding="ascii").strip() or "0")
    except Exception:
        return 0


def bank_get():
    """Return (revision, data-or-None)."""
    with _lock:
        rev = read_revision()
        if not BANK_FILE.exists():
            return 0, None
        try:
            data = json.loads(BANK_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            raise RuntimeError("فایل بانک قابل خواندن نیست: " + str(e))
        if not valid(data):
            raise RuntimeError("ساختار فایل بانک معتبر نیست (BORNA-HTML-1).")
        return rev, data


def bank_put(revision: int, data) -> int:
    """Save with optimistic concurrency; returns the new revision."""
    with _lock:
        current = read_revision()
        if revision != current:
            raise Conflict("نسخه بانک روی رایانه تغییر کرده است؛ صفحه را بازخوانی کنید.")
        if not valid(data):
            raise ValueError("ساختار داده ارسالی معتبر نیست (BORNA-HTML-1).")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if BANK_FILE.exists() and current > 0:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(BANK_FILE, BACKUP_DIR / f"Borna_Data_v{current}.json")
            olds = sorted(BACKUP_DIR.glob("Borna_Data_v*.json"),
                          key=lambda p: int(p.stem.rsplit("_v", 1)[1]))
            for old in olds[:-KEEP_BACKUPS]:
                try:
                    old.unlink()
                except OSError:
                    pass
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        _atomic_write(BANK_FILE, payload)
        new_rev = current + 1
        _atomic_write(REV_FILE, str(new_rev).encode("ascii"))
        return new_rev


# ---------------------------------------------------------------- HTTP server
class Handler(BaseHTTPRequestHandler):
    server_version = "BornaBank/1.0"
    verbose = False

    # ---- helpers
    def _send_json(self, status, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_file(self, path: Path, mime):
        try:
            body = path.read_bytes()
        except OSError:
            self._send_json(500, {"ok": False, "error": "خواندن فایل ناموفق بود."})
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, fmt, *args):  # quiet by default
        if self.verbose:
            sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    # ---- routes
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send_file(APP_FILE, "text/html; charset=utf-8")
        elif path == "/borna-store":
            try:
                rev, data = bank_get()
                self._send_json(200, {"ok": True, "revision": rev, "data": data})
            except RuntimeError as e:
                self._send_json(500, {"ok": False, "revision": 0, "error": str(e)})
        elif path == "/madar-api/probe":
            self._send_json(200, {
                "ok": True, "model": "—", "mode": "offline", "ready": False,
                "detail": "سرویس مدل هوش مصنوعی روی این رایانه فعال نیست؛ انتقال دستی به چت در دسترس است.",
            })
        elif path.startswith("/madar-api/"):
            self._send_json(503, {"ok": False,
                                  "error": "رابط مدل در این نسخه فعال نیست؛ از انتقال دستی به چت استفاده کنید."})
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self._send_json(404, {"ok": False, "error": "مسیر یافت نشد."})

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path != "/borna-store":
            self._send_json(404, {"ok": False, "error": "مسیر یافت نشد."})
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length > MAX_BODY:
            self._send_json(413, {"ok": False, "error": "حجم داده بیش از حد مجاز است."})
            return
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            self._send_json(400, {"ok": False, "error": "بدنه درخواست JSON معتبر نیست."})
            return
        revision = payload.get("revision")
        data = payload.get("data")
        if not isinstance(revision, int) or isinstance(revision, bool):
            self._send_json(400, {"ok": False, "error": "شماره نسخه نامعتبر است."})
            return
        try:
            new_rev = bank_put(revision, data)
        except Conflict as e:
            self._send_json(409, {"ok": False, "error": str(e)})
        except ValueError as e:
            self._send_json(400, {"ok": False, "error": str(e)})
        else:
            self._send_json(200, {"ok": True, "revision": new_rev})


def main():
    ap = argparse.ArgumentParser(description="Borna local companion server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    Handler.verbose = args.verbose

    if not APP_FILE.exists():
        sys.exit("فایل اپ یافت نشد: " + str(APP_FILE))
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    banner = [
        "",
        "  Borna  |  راه‌انداز بانک داده محلی",
        "  --------------------------------------------------",
        f"  آدرس اپ      :  http://{args.host}:{args.port}",
        f"  بانک داده    :  {BANK_FILE}",
        f"  نسخه فعلی    :  {read_revision()}",
        "  ذخیره خودکار :  فعال (نسخه‌دار + پشتیبان)",
        "  --------------------------------------------------",
        "",
    ]
    print("\n".join(banner))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nراه‌انداز متوقف شد.")
        httpd.server_close()


if __name__ == "__main__":
    main()
