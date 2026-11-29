"""Local build server for the encrypted ABA study app.

Runs only on 127.0.0.1. The password is typed in the browser and never reaches this server:
the browser encrypts the content and every figure with WebCrypto (PBKDF2-SHA256 -> AES-256-GCM)
and posts only ciphertext, which is written to docs/core.json and docs/fig/<id>.bin.

The plaintext comes from ../aba-study-private (made by tools/export.py); that folder is never published.

Usage:  python -I tools/serve_build.py        (from the aba-study folder)
Then open http://127.0.0.1:8803/build
"""
import base64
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
ID_RE = re.compile(r"^[a-z][0-9a-f]{14}$")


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
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/build"):
            return self._send(200, (ROOT / "tools" / "build.html").read_text(encoding="utf-8"), "text/html; charset=utf-8")
        if p == "/plain/core":                      # gzip of content.json, encrypted by the browser
            return self._send(200, gzip.compress((PRIV / "content.json").read_bytes(), 9), "application/octet-stream")
        if p == "/plain/figlist":
            return self._send(200, json.dumps(fig_ids()), "application/json")
        m = re.fullmatch(r"/plain/fig/([a-z0-9]+)", p)
        if m and ID_RE.match(m.group(1)):
            f = PRIV / "figs" / (m.group(1) + ".png")
            if f.is_file():
                return self._send(200, f.read_bytes(), "image/png")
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
            (OUTDIR / "core.json").write_text(json.dumps(obj), encoding="utf-8")
            return self._send(200, json.dumps({"ok": True, "bytes": n}), "application/json")
        m = re.fullmatch(r"/save/fig/([a-z0-9]+)", self.path)
        if m and ID_RE.match(m.group(1)):
            if len(body) < 12 + 16:                  # iv + GCM tag at least
                return self._send(400, "too short", "text/plain")
            FIG.mkdir(parents=True, exist_ok=True)
            (FIG / (m.group(1) + ".bin")).write_bytes(body)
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
        if "/plain/fig/" in first or "/save/fig/" in first:
            return
        sys.stderr.write("[build] " + (fmt % args) + "\n")


if __name__ == "__main__":
    print(f"Build server: http://127.0.0.1:{PORT}/build   (app preview: /docs/)")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
