"""Interactive review UI (stage 4): python review/serve.py [--port 8790] [--host 127.0.0.1]

Local web server (127.0.0.1 by default). Shows the blurred images per class, lets a
person confirm or correct class, view, colour and blur, and saves the record's
`review` key on every action. The raw (unblurred) image is served for the
side-by-side check only, and only to this machine.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import reviewlib as rl
from reviewlib import common

from PIL import Image, ImageOps

HOST = "127.0.0.1"
STATIC = Path(__file__).resolve().parent / "static"
THUMBS = common.REVIEW / "thumbs"
THUMB_SIZE = (560, 420)
STATIC_FILES = {"index.html", "app.js", "style.css"}

# One key per Austrian colour code (QWERTZ-safe: no y/z), shown as a legend in the UI.
COLOUR_KEYS = {"w": "WEI", "e": "GEL", "o": "ORA", "t": "ROT", "v": "VIO", "l": "BLA",
               "n": "GRU", "g": "GRA", "u": "BRA", "s": "SCH", "m": "BUN"}
assert sorted(COLOUR_KEYS.values()) == sorted(common.COLOURS), "every colour needs a key"

store = rl.ManifestStore()
_size_cache: dict[tuple, tuple[int, int]] = {}
_thumb_lock = threading.Lock()
_warming: set[str] = set()


def image_size(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    key = (str(path), st.st_mtime_ns)
    if key not in _size_cache:
        with Image.open(path) as im:
            _size_cache[key] = ImageOps.exif_transpose(im).size if _has_rotation(im) else im.size
    return _size_cache[key]


def _has_rotation(im: Image.Image) -> bool:
    return im.getexif().get(0x0112, 1) not in (1, None)


def _under(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def blurred_path(rec: dict) -> Path | None:
    rel = (rec.get("blur") or {}).get("path")
    if not rel:
        return None
    path = common.data_path(rel)
    return path if _under(path, common.BLURRED) and path.is_file() else None


def raw_path(rec: dict) -> Path | None:
    rel = (rec.get("raw") or {}).get("path")
    if not rel:
        return None
    path = common.data_path(rel)
    return path if _under(path, common.RAW) and path.is_file() else None


def thumb_for(rec_id: str, src: Path) -> Path:
    """JPEG thumbnail of the blurred image, cached under data/review/thumbs/."""
    dst = THUMBS / f"{rec_id}.jpg"
    if dst.exists() and dst.stat().st_mtime_ns >= src.stat().st_mtime_ns:
        return dst
    THUMBS.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail(THUMB_SIZE, Image.LANCZOS)
        tmp = dst.with_name(f".{dst.name}.{threading.get_ident()}.tmp")
        im.save(tmp, "JPEG", quality=82)
    os.replace(tmp, dst)
    return dst


def warm_thumbs(class_id: str) -> None:
    """Build missing thumbnails for a class in the background."""
    with _thumb_lock:
        if class_id in _warming:
            return
        _warming.add(class_id)

    def run() -> None:
        try:
            for rec in list(store.get().values()):
                if rl.current(rec)["class_id"] == class_id:
                    src = blurred_path(rec)
                    if src:
                        try:
                            thumb_for(rec["id"], src)
                        except OSError as exc:
                            print(f"thumbnail {rec['id']}: {exc}", file=sys.stderr)
        finally:
            with _thumb_lock:
                _warming.discard(class_id)

    threading.Thread(target=run, daemon=True).start()


def card(rec: dict) -> dict:
    labels = rec.get("labels") or {}
    blur = rec.get("blur") or {}
    raw = rec.get("raw") or {}
    source = rec.get("source") or {}
    review = rl.current(rec)
    bpath = blurred_path(rec)
    # Boxes are in raw-image pixels; the UI scales them by the raw size.
    size = (raw.get("width"), raw.get("height"))
    if not all(size) and bpath:
        size = image_size(bpath) or (None, None)
    return {
        "id": rec["id"],
        "class_id": review["class_id"],
        "orig_class_id": rec.get("class_id"),
        "review": review,
        "reviewed": "review" in rec,
        "proposed": {
            "view": labels.get("view"), "view_conf": labels.get("view_conf"),
            "colour": labels.get("colour"), "colour_conf": labels.get("colour_conf"),
            "colour_alternatives": labels.get("colour_alternatives") or [],
            "class_outlier": labels.get("class_outlier"),
            "usable": labels.get("usable"), "usable_score": labels.get("usable_score"),
            "reject_reason": labels.get("reject_reason"),
            "azimuth_deg": labels.get("azimuth_deg"),
        },
        "flags": rl.flags(rec),
        "w": size[0], "h": size[1],
        "plates": blur.get("plates") or [],
        "faces": blur.get("faces") or [],
        "car_box": labels.get("car_box"),
        "blur_check": blur.get("check"), "blur_notes": blur.get("check_notes") or "",
        "has_blurred": bpath is not None,
        "has_raw": raw_path(rec) is not None,
        "source": {k: source.get(k) for k in ("title", "page_url", "author", "license")},
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "car-catalogue-review"

    def log_message(self, fmt: str, *args) -> None:  # keep the console quiet
        if os.environ.get("REVIEW_VERBOSE"):
            super().log_message(fmt, *args)

    # -- helpers -------------------------------------------------------
    def _host_ok(self) -> bool:
        """Refuse requests whose Host is not this machine (DNS rebinding)."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, status: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, status: int = 200) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json({"error": message}, status)

    def _file(self, path: Path, cache: str = "no-cache") -> None:
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send(200, path.read_bytes(), ctype, cache)

    # -- routes --------------------------------------------------------
    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        if not self._host_ok():
            return self._error(403, "forbidden host")
        url = urlsplit(self.path)
        path = unquote(url.path)
        query = {k: v[-1] for k, v in parse_qs(url.query).items()}
        if path in ("/", "/index.html"):
            return self._file(STATIC / "index.html")
        if path.startswith("/static/"):
            name = path[len("/static/"):]
            if name in STATIC_FILES:
                return self._file(STATIC / name)
            return self._error(404, "not found")
        if path == "/api/meta":
            return self._json(meta())
        if path == "/api/progress":
            return self._json(rl.progress(store.get()))
        if path == "/api/cards":
            cid = query.get("class_id", "")
            manifest = store.get()
            recs = sorted((r for r in manifest.values() if (rl.current(r)["class_id"] or "?") == cid),
                          key=rl.sort_key)
            warm_thumbs(cid)
            return self._json({"class_id": cid, "cards": [card(r) for r in recs]})
        m = re.fullmatch(r"/(thumb|img/blurred|img/raw)/([A-Za-z0-9._-]+)", path)
        if m:
            return self._image(m.group(1), m.group(2))
        return self._error(404, "not found")

    def _image(self, kind: str, rec_id: str) -> None:
        rec = store.get().get(rec_id)
        if not rec:
            return self._error(404, "unknown id")
        if kind == "img/raw":
            src = raw_path(rec)
            if not src:
                return self._error(404, "no raw image")
            return self._file(src, cache="private, no-store")
        src = blurred_path(rec)
        if not src:
            return self._error(404, "no blurred image")
        if kind == "thumb":
            try:
                src = thumb_for(rec_id, src)
            except OSError as exc:
                return self._error(500, f"thumbnail failed: {exc}")
        return self._file(src)

    def do_POST(self) -> None:
        if not self._host_ok():
            return self._error(403, "forbidden host")
        # Cross-site forms cannot send application/json without a CORS preflight,
        # which this server never answers.
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._error(415, "send application/json")
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).hostname not in ("127.0.0.1", "localhost"):
            return self._error(403, "forbidden origin")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._error(400, "bad JSON")
        path = urlsplit(self.path).path
        try:
            if path == "/api/review":
                return self._json(set_review(body.get("id"), body.get("changes") or {}))
            if path == "/api/accept-unflagged":
                return self._json(accept_unflagged(body.get("ids") or []))
        except ValueError as exc:
            return self._error(400, str(exc))
        return self._error(404, "not found")


def years_en(years: str | None) -> str | None:
    """classes.json gives open-ended year ranges in German ("seit 2019"); the UI is English."""
    return re.sub(r"^seit\s+", "since ", years) if isinstance(years, str) else years


def meta() -> dict:
    return {
        "classes": [{**{k: c.get(k) for k in ("id", "make", "model", "generation")},
                     "years": years_en(c.get("years"))}
                    for c in rl.classes()],
        "views": common.VIEWS,
        "colours": rl.COLOUR_NAMES,  # code -> English name, in common.COLOURS order
        "colour_keys": COLOUR_KEYS,
        "data": str(common.DATA),
    }


def set_review(rec_id: str, changes: dict) -> dict:
    with store.lock:
        manifest = store.get()
        rec = manifest.get(rec_id)
        if not rec:
            raise ValueError(f"unknown id {rec_id!r}")
        rec["review"] = rl.updated(rec, changes)
        store.save()
        return {"card": card(rec), "progress": rl.progress(manifest)}


def accept_unflagged(ids: list[str]) -> dict:
    """Shift+A: accept the given cards that are pending and have no flags."""
    with store.lock:
        manifest = store.get()
        done, skipped = [], []
        for rec_id in ids:
            rec = manifest.get(rec_id)
            if not rec or rl.flags(rec) or rl.current(rec)["status"] != "pending":
                skipped.append(rec_id)
                continue
            rec["review"] = rl.updated(rec, {"status": "accepted", "blur_ok": True})
            done.append(rec)
        if done:
            store.save()
        return {"cards": [card(r) for r in done], "skipped": skipped,
                "progress": rl.progress(manifest)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=int(os.environ.get("REVIEW_PORT", 8790)))
    ap.add_argument("--host", default=os.environ.get("REVIEW_HOST", HOST),
                    help="address to listen on (default 127.0.0.1; the Docker image uses 0.0.0.0 "
                         "and publishes the port on the host's 127.0.0.1 only)")
    ap.add_argument("--open", action="store_true", help="open the browser")
    args = ap.parse_args()
    if not common.MANIFEST.exists():
        sys.exit(f"no manifest at {common.MANIFEST}")
    store.get()
    try:
        server = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as exc:
        sys.exit(f"cannot listen on {args.host}:{args.port} ({exc.strerror}); try --port {args.port + 1}")
    server.daemon_threads = True
    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}/"
    print(f"review UI on {url}  (data: {common.DATA}, Ctrl+C to stop)")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
