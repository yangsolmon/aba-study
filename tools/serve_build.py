"""Local build server for the encrypted ABA study app.

Runs only on 127.0.0.1. The password is typed in the browser and never reaches this server:
the browser encrypts the content and every figure with WebCrypto (PBKDF2-SHA256 -> AES-256-GCM)
and posts only ciphertext, which is written to docs/core.json and docs/fig/<id>.bin.

The plaintext comes from ../aba-study-private (made by tools/export.py); that folder is never published.

Usage:  python -I tools/serve_build.py        (from the aba-study folder)
Then open http://127.0.0.1:8803/build
"""
import base64
import os
import secrets
import threading
import time
import gzip
import json
import mimetypes
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # aba-study
PRIV = ROOT.parent / "aba-study-private"                # plaintext, local only
DOCS = ROOT / "docs"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8803
# optional test mode: encrypted output goes to (and is served from) another folder, app files still come from docs/
OUTDIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else DOCS
FIG = OUTDIR / "fig"
# recordings are too big for one GitHub Pages site (1 GB), so they live in repositories of their own, next to this one
AUDIO = {"q": ROOT.parent / "aba-audio-1", "w": ROOT.parent / "aba-audio-1", "b": ROOT.parent / "aba-audio-2"}


def bin_path(i):
    """where the encrypted file of a figure or recording goes"""
    return (AUDIO[i[0]] if i[0] in AUDIO and OUTDIR == DOCS else FIG) / (i + ".bin")


ID_RE = re.compile(r"^[a-z][0-9a-f]{14}$")


LOCK = threading.Lock()
BUILD = {"token": None, "seen": 0.0, "built_src": None}


def atomic_write(path, data):
    """write to a temp file, then move it into place (retrying while Windows holds the target open)"""
    tmp = path.with_name(path.name + f".{secrets.token_hex(4)}.tmp")
    tmp.write_bytes(data)
    for k in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (k + 1))
    tmp.unlink(missing_ok=True)
    raise PermissionError(f"could not replace {path.name}")


def src_version():
    """short hash of the plaintext content, so the build page can tell when it changed"""
    import hashlib
    return hashlib.sha256((PRIV / "content.json").read_bytes()).hexdigest()[:16]


def fig_ids():
    return sorted(json.loads((PRIV / "content.json").read_text(encoding="utf-8"))["figs"])


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if getattr(self, "_src", None):
            self.send_header("X-Src", self._src)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/build"):
            return self._send(200, (ROOT / "tools" / "build.html").read_text(encoding="utf-8"), "text/html; charset=utf-8")
        if p == "/plain/core":                      # gzip of content.json, encrypted by the browser
            raw = (PRIV / "content.json").read_bytes()
            import hashlib
            self._src = hashlib.sha256(raw).hexdigest()[:16]
            return self._send(200, gzip.compress(raw, 9), "application/octet-stream")
        if p == "/plain/version":                   # auto mode polls this: rebuild when src != built
            return self._send(200, json.dumps({"src": src_version(), "built": BUILD["built_src"]}), "application/json")
        if p == "/plain/figmissing":                # auto mode: only figures without an encrypted file yet
            return self._send(200, json.dumps([i for i in fig_ids() if not bin_path(i).is_file()]), "application/json")
        if p == "/plain/figlist":
            return self._send(200, json.dumps(fig_ids()), "application/json")
        m = re.fullmatch(r"/plain/fig/([a-z0-9]+)", p)
        if m and ID_RE.match(m.group(1)):
            for ext, mime in ((".png", "image/png"), (".jpg", "image/jpeg"), (".mp3", "audio/mpeg"), (".json", "application/json")):   # .jpg = textbook pages
                f = PRIV / "figs" / (m.group(1) + ext)
                if f.is_file():
                    return self._send(200, f.read_bytes(), mime)
        if p == "/docs":
            self.send_response(301); self.send_header("Location", "/docs/"); self.end_headers(); return
        if p.startswith("/docs/"):
            rel = p[len("/docs/"):] or "index.html"
            base = OUTDIR if (rel == "core.json" or rel.startswith("fig/")) else DOCS
            f = (base / rel).resolve()
            if (f == base or base in f.parents) and f.is_file():
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                if f.suffix == ".webmanifest":
                    ctype = "application/manifest+json"
                return self._send(200, f.read_bytes(), ctype)
        self._send(404, "not found", "text/plain")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        if n <= 0 or n > 40_000_000:
            return self._send(400, "bad size", "text/plain")
        body = self.rfile.read(n)
        # one build at a time: /save/begin hands out a token; every save must carry it
        if self.path == "/save/begin":
            with LOCK:
                now = time.time()
                if BUILD["token"] and now - BUILD["seen"] < 120:
                    return self._send(409, "다른 창에서 이미 암호화하고 있습니다. 그 창이 끝날 때까지 기다리거나, 그 창을 닫고 2분 뒤에 다시 하세요.", "text/plain; charset=utf-8")
                BUILD["token"], BUILD["seen"] = secrets.token_hex(8), now
                return self._send(200, BUILD["token"], "text/plain")
        if self.path == "/save/abort":             # the page reports its failure and releases the lock
            with LOCK:                               # only the window that owns the build may release it
                if BUILD["token"] and self.headers.get("X-Build") == BUILD["token"]:
                    BUILD["token"] = None
            sys.stderr.write("[build] CLIENT FAILED: " + body.decode("utf-8", "replace") + "\n")
            return self._send(200, "ok", "text/plain")
        if self.path.startswith("/save/"):
            with LOCK:
                if self.headers.get("X-Build") != BUILD["token"] or not BUILD["token"]:
                    return self._send(409, "이 창의 암호화는 취소되었습니다(다른 창에서 새로 시작됨). 페이지를 새로 고쳐 다시 하세요.", "text/plain; charset=utf-8")
                BUILD["seen"] = time.time()
        try:
            return self._save(body, n)
        except Exception as e:                       # never drop the connection: report the problem
            sys.stderr.write(f"[build] ERROR {self.path}: {e!r}\n")
            return self._send(500, f"server error: {e}", "text/plain; charset=utf-8")

    def _save(self, body, n):
        if self.path == "/save/core":
            try:
                obj = json.loads(body)
                assert set(obj) == {"v", "kdf", "iter", "salt", "iv", "ct"}
                assert obj["kdf"] == "PBKDF2-SHA256" and int(obj["iter"]) >= 300_000
                for k in ("salt", "iv", "ct"):
                    base64.b64decode(obj[k], validate=True)
            except Exception:
                return self._send(400, "invalid payload", "text/plain")
            OUTDIR.mkdir(parents=True, exist_ok=True)
            atomic_write(OUTDIR / "core.json", json.dumps(obj).encode("utf-8"))
            with LOCK:
                BUILD["token"] = None                # the core file is written last: build finished
                src = self.headers.get("X-Src", "")
                BUILD["built_src"] = src if re.fullmatch(r"[0-9a-f]{16}", src) else None
            return self._send(200, json.dumps({"ok": True, "bytes": n}), "application/json")
        m = re.fullmatch(r"/save/fig/([a-z0-9]+)", self.path)
        if m and ID_RE.match(m.group(1)):
            if len(body) < 12 + 16:                  # iv + GCM tag at least
                return self._send(400, "too short", "text/plain")
            out = bin_path(m.group(1))
            out.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(out, body)
            return self._send(200, "ok", "text/plain")
        if self.path == "/save/prune":              # remove figures no longer in the content
            keep = set(fig_ids())
            gone = [f.name for f in FIG.glob("*.bin") if f.stem not in keep]
            for name in gone:
                (FIG / name).unlink()
            return self._send(200, json.dumps({"removed": len(gone)}), "application/json")
        self._send(404, "not found", "text/plain")

    def log_message(self, fmt, *args):
        first = str(args[0]) if args else ""
        if ("/plain/fig/" in first or "/save/fig/" in first) and len(args) > 1 and str(args[1]) == "200":
            return
        sys.stderr.write("[build] " + (fmt % args) + "\n")


if __name__ == "__main__":
    print(f"Build server: http://127.0.0.1:{PORT}/build   (app preview: /docs/)")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
