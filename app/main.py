from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from . import ptouch

PRINTER_HOST = os.environ.get("PRINTER_HOST", "").strip()
PRINTER_PORT = int(os.environ.get("PRINTER_PORT", "9100"))
MARGIN_DOTS = int(os.environ.get("MARGIN_DOTS", "14"))
FLIP = os.environ.get("FLIP", "0") in ("1", "true", "yes")
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
STATIC = Path(__file__).parent / "static"
MAX_SAVED = 500

app = FastAPI(title="Labelprinter")
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
_print_lock = threading.Lock()
_store_lock = threading.Lock()


# ---------------------------------------------------------------- config / status

@app.get("/api/config")
def config():
    return {
        "printer": f"{PRINTER_HOST}:{PRINTER_PORT}" if PRINTER_HOST else None,
        "dpi": ptouch.DPI,
        "margin_dots": MARGIN_DOTS,
        "tapes": {str(k): v[0] for k, v in ptouch.TAPES.items()},
    }


@app.get("/api/status")
def status():
    if not PRINTER_HOST:
        return {"connected": False, "error": "Geen printer ingesteld (PRINTER_HOST)"}
    try:
        st = ptouch.query_status(PRINTER_HOST, PRINTER_PORT)
    except OSError as e:
        return {"connected": False, "error": f"Printer niet bereikbaar: {e}"}
    return {"connected": True, "ok": st.ok, "tape_mm": st.tape_mm, "media": st.media,
            "errors": st.errors}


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
        raise HTTPException(400, "Geen printer ingesteld. Zet PRINTER_HOST in docker-compose.yaml.")

    with _print_lock:
        before = ptouch.snmp_status(PRINTER_HOST)
        if before and before.blocking:
            raise HTTPException(409, "Niet geprint. Printer meldt: " + ", ".join(before.blocking))
        if before and before.tape_mm and before.tape_mm != tape:
            raise HTTPException(409, f"Niet geprint. In de printer zit {_mm(before.tape_mm)} mm tape, "
                                     f"maar het label is voor {_mm(tape)} mm")
        try:
            reply = ptouch.send_job(PRINTER_HOST, data, PRINTER_PORT)
        except OSError as e:
            raise HTTPException(502, f"Printer niet bereikbaar: {e}")
        # The printer usually stays silent on the print port, so ask again over SNMP.
        after = ptouch.snmp_status(PRINTER_HOST)
    errors = [e for st in (reply, after) if st for e in st.blocking]
    if errors:
        raise HTTPException(409, "Wel verstuurd, maar de printer meldt: " + ", ".join(dict.fromkeys(errors)))
    return {"printed": True, "status_known": bool(reply or after), "labels": len(images), "bytes": len(data)}


def _mm(tape: float) -> str:
    return f"{tape:g}".replace(".", ",")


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
            raise ValueError("geen lijst")
        return items
    except ValueError:  # also covers JSONDecodeError and UnicodeDecodeError
        # Move it aside, so that the next save can't overwrite what may still be recoverable.
        aside = p.with_name(f"labels.kapot-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.json")
        p.replace(aside)
        raise HTTPException(500, f"De bewaarde labels waren onleesbaar. Het bestand is apart gezet als {aside.name}")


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
            raise HTTPException(409, f"Er zijn al {MAX_SAVED} labels bewaard. Verwijder er eerst een.")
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


# ---------------------------------------------------------------- static

def _asset_version() -> str:
    """Changes whenever a file does that is requested with ?v=..., so browsers may cache those forever."""
    h = hashlib.sha256()
    for name in ("app.js", "style.css", "vendor/icons.json", "vendor/nl.json"):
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
    html = (STATIC / "index.html").read_text(encoding="utf-8").replace("{{version}}", ASSET_VERSION)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest")
def manifest():
    return Response((STATIC / "manifest.webmanifest").read_text(),
                    media_type="application/manifest+json")


app.mount("/static", CachedStatic(directory=STATIC), name="static")
