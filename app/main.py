from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from . import i18n, ptouch
from .i18n import t

PRINTER_HOST = os.environ.get("PRINTER_HOST", "").strip()
PRINTER_PORT = int(os.environ.get("PRINTER_PORT", "9100"))
MARGIN_DOTS = int(os.environ.get("MARGIN_DOTS", "14"))
FLIP = os.environ.get("FLIP", "0") in ("1", "true", "yes")
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
STATIC = Path(__file__).parent / "static"
MAX_SAVED = 500
MAX_FONTS = 50
MAX_FONT_BYTES = 5 * 1024 * 1024

app = FastAPI(title="Labelprinter")
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
_print_lock = threading.Lock()
_store_lock = threading.Lock()
_font_lock = threading.Lock()


# ---------------------------------------------------------------- config / status

@app.get("/api/config")
def config():
    return {
        "printer": f"{PRINTER_HOST}:{PRINTER_PORT}" if PRINTER_HOST else None,
        "dpi": ptouch.DPI,
        "margin_dots": MARGIN_DOTS,
        "tapes": {str(k): v[0] for k, v in ptouch.TAPES.items()},
        "language": i18n.LANG,
    }


@app.get("/api/status")
def status():
    if not PRINTER_HOST:
        return {"connected": False, "error": t("no_printer")}
    try:
        st = ptouch.query_status(PRINTER_HOST, PRINTER_PORT)
    except OSError as e:
        return {"connected": False, "error": t("unreachable", error=e)}
    return {"connected": True, "ok": st.ok, "tape_mm": st.tape_mm, "media": i18n.status(st.media),
            "errors": _texts(st.errors)}


# ---------------------------------------------------------------- printing

class PrintJob(BaseModel):
    tape_mm: float
    labels: list[str] = Field(..., min_length=1, max_length=200)  # PNG data URLs
    copies: int = Field(1, ge=1, le=50)
    cut_each: bool = True
    half_cut: bool = False
    chain: bool = False
    dry_run: bool = False


def _decode(url: str) -> Image.Image:
    if "," in url:
        url = url.split(",", 1)[1]
    img = Image.open(io.BytesIO(base64.b64decode(url)))
    img.load()
    if img.mode in ("RGBA", "LA"):
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.getchannel("A"))
        img = bg
    return img.convert("L")


@app.post("/api/print")
def print_labels(job: PrintJob):
    try:
        tape = ptouch.normalize_tape(job.tape_mm)
        images = [_decode(u) for u in job.labels] * job.copies
        opts = ptouch.JobOptions(tape_mm=tape, cut_each=job.cut_each, half_cut=job.half_cut,
                                 chain=job.chain, margin_dots=MARGIN_DOTS, flip=FLIP)
        data = ptouch.build_job(images, opts)
    except (ValueError, OSError) as e:
        raise HTTPException(400, str(e))

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "last_job.bin").write_bytes(data)

    if job.dry_run:
        return {"printed": False, "labels": len(images), "bytes": len(data)}
    if not PRINTER_HOST:
        raise HTTPException(400, t("no_printer_print"))

    with _print_lock:
        before = ptouch.snmp_status(PRINTER_HOST)
        if before and before.blocking:
            raise HTTPException(409, t("not_printed", errors=", ".join(_texts(before.blocking))))
        if before and before.tape_mm and before.tape_mm != tape:
            raise HTTPException(409, t("wrong_tape", have=i18n.mm(before.tape_mm), want=i18n.mm(tape)))
        try:
            reply = ptouch.send_job(PRINTER_HOST, data, PRINTER_PORT)
        except OSError as e:
            raise HTTPException(502, t("unreachable", error=e))
        # The printer usually stays silent on the print port, so ask again over SNMP.
        after = ptouch.snmp_status(PRINTER_HOST)
    errors = [e for st in (reply, after) if st for e in st.blocking]
    if errors:
        raise HTTPException(409, t("sent_but", errors=", ".join(_texts(dict.fromkeys(errors)))))
    return {"printed": True, "status_known": bool(reply or after), "labels": len(images), "bytes": len(data)}


def _texts(errors) -> list[str]:
    return [i18n.status(e) for e in errors]


# ---------------------------------------------------------------- saved designs

def _store() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / "labels.json"


def _load() -> list[dict]:
    """Read the saved labels; call with _store_lock held."""
    p = _store()
    if not p.exists():
        return []
    try:
        items = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            raise ValueError("not a list")
        return items
    except ValueError:  # also covers JSONDecodeError and UnicodeDecodeError
        # Move it aside, so that the next save can't overwrite what may still be recoverable.
        aside = p.with_name(f"labels.broken-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.json")
        p.replace(aside)
        raise HTTPException(500, t("store_broken", name=aside.name))


def _save(items: list[dict]) -> None:
    p = _store()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


class Design(BaseModel):
    design: dict
    name: str = Field("", max_length=200)


@app.get("/api/labels")
def list_labels():
    with _store_lock:
        return _load()


@app.post("/api/labels")
def add_label(d: Design):
    with _store_lock:
        items = _load()
        if len(items) >= MAX_SAVED:
            raise HTTPException(409, t("store_full", max=MAX_SAVED))
        item = {"id": uuid.uuid4().hex[:10], "name": d.name, "design": d.design,
                "saved": int(time.time())}
        items.insert(0, item)
        _save(items)
    return item


@app.delete("/api/labels/{label_id}")
def delete_label(label_id: str):
    with _store_lock:
        items = [i for i in _load() if i["id"] != label_id]
        _save(items)
    return {"ok": True}


# ---------------------------------------------------------------- uploaded fonts

# first bytes -> (extension, media type)
FONT_KINDS = {
    b"\x00\x01\x00\x00": ("ttf", "font/ttf"),
    b"true": ("ttf", "font/ttf"),
    b"OTTO": ("otf", "font/otf"),
    b"wOFF": ("woff", "font/woff"),
    b"wOF2": ("woff2", "font/woff2"),
}
MEDIA_TYPES = {ext: media for ext, media in FONT_KINDS.values()}
FONT_ID = re.compile(r"[0-9a-f]{10}")


def _font_dir() -> Path:
    d = DATA_DIR / "fonts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fonts() -> list[dict]:
    """The font index; call with _font_lock held. An unreadable index counts as empty."""
    p = _font_dir() / "fonts.json"
    try:
        items = json.loads(p.read_text(encoding="utf-8"))
        return items if isinstance(items, list) else []
    except (OSError, ValueError):
        return []


def _save_fonts(items: list[dict]) -> None:
    p = _font_dir() / "fonts.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


@app.get("/api/fonts")
def list_fonts():
    with _font_lock:
        return [{"id": f["id"], "name": f["name"]} for f in _fonts()]


@app.post("/api/fonts")
async def add_font(request: Request):
    """Upload a font: the file itself is the request body, its name is in the X-Font-Name header."""
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > MAX_FONT_BYTES:
            raise HTTPException(413, t("font_too_big"))
    kind = FONT_KINDS.get(bytes(data[:4]))
    if not kind or len(data) < 100:
        raise HTTPException(400, t("font_invalid"))
    name = unquote(request.headers.get("x-font-name", "")).strip()[:60] or "Font"
    with _font_lock:
        items = _fonts()
        if len(items) >= MAX_FONTS:
            raise HTTPException(409, t("fonts_full", max=MAX_FONTS))
        font_id = uuid.uuid4().hex[:10]
        (_font_dir() / f"{font_id}.{kind[0]}").write_bytes(data)
        items.append({"id": font_id, "name": name, "file": f"{font_id}.{kind[0]}", "added": int(time.time())})
        _save_fonts(items)
    return {"id": font_id, "name": name}


def _font(font_id: str) -> dict:
    """The index entry for a font id; call with _font_lock held."""
    if not FONT_ID.fullmatch(font_id):
        raise HTTPException(404, t("font_not_found"))
    for f in _fonts():
        if f["id"] == font_id:
            return f
    raise HTTPException(404, t("font_not_found"))


@app.get("/api/fonts/{font_id}")
def get_font(font_id: str):
    with _font_lock:
        f = _font(font_id)
    path = _font_dir() / f["file"]
    if not path.is_file():
        raise HTTPException(404, t("font_not_found"))
    ext = path.suffix.lstrip(".")
    # A font id never gets other content, so browsers may keep it.
    return FileResponse(path, media_type=MEDIA_TYPES.get(ext, "application/octet-stream"),
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.delete("/api/fonts/{font_id}")
def delete_font(font_id: str):
    with _font_lock:
        f = _font(font_id)
        _save_fonts([x for x in _fonts() if x["id"] != font_id])
        (_font_dir() / f["file"]).unlink(missing_ok=True)
    return {"ok": True}


# ---------------------------------------------------------------- static

def _asset_version() -> str:
    """Changes whenever a file does that is requested with ?v=..., so browsers may cache those forever."""
    h = hashlib.sha256()
    for name in ("app.js", "i18n.js", "letratag.js", "style.css", "vendor/icons.json", "vendor/words-en.json",
                 "vendor/words-nl.json"):
        p = STATIC / name
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()[:10]


ASSET_VERSION = _asset_version()


class CachedStatic(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if scope.get("query_string", b"") == b"v=" + ASSET_VERSION.encode():
            cache = "public, max-age=31536000, immutable"
        elif Path(path).parts[:2] in (("vendor", "icons"), ("vendor", "fonts")):
            cache = "public, max-age=2592000"
        else:
            cache = "no-cache"
        response.headers["Cache-Control"] = cache
        return response


@app.get("/")
def index():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = html.replace("{{version}}", ASSET_VERSION).replace("{{lang}}", i18n.LANG)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest")
def manifest():
    return Response((STATIC / "manifest.webmanifest").read_text(),
                    media_type="application/manifest+json")


app.mount("/static", CachedStatic(directory=STATIC), name="static")
