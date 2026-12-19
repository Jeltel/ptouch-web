"""Brother P-touch raster protocol (PT-P750W and relatives) over raw TCP (port 9100).

Based on the Brother "PT-P750W Raster Command Reference". The print head has
128 pins at 180 dpi. Every raster line runs *across* the tape; successive lines
advance along the length of the label.

An image for this module is a 1-bit picture laid out the way you read the
label: width = label length in dots, height = printable dots for the tape.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass, field

from PIL import Image

DPI = 180
HEAD_PINS = 128
LINE_BYTES = HEAD_PINS // 8

# tape width (mm) -> (printable pins, margin pins on each side)
TAPES: dict[float, tuple[int, int]] = {
    3.5: (24, 52),
    6: (32, 48),
    9: (50, 39),
    12: (70, 29),
    18: (112, 8),
    24: (128, 0),
}

# Status texts are English; app/i18n.py translates them for the web interface.
MEDIA_TYPES = {
    0x00: "no tape",
    0x01: "laminated tape",
    0x03: "non-laminated tape",
    0x11: "heat-shrink tube",
    0x17: "flexible tape",
    0xFF: "unknown",
}

ERRORS_1 = {
    0x01: "no tape",
    0x02: "tape ran out",
    0x04: "cutter jammed",
    0x08: "battery low",
    0x40: "printer busy",
    0x80: "power off / too weak",
}
ERRORS_2 = {
    0x01: "wrong tape loaded",
    0x04: "no tape found",
    0x10: "cover open",
    0x20: "print head too hot",
}

# Passing conditions: worth showing, but no reason to refuse a print job.
WARNINGS = {"battery low", "printer busy"}


def dots_for_tape(tape_mm: float) -> int:
    return TAPES[normalize_tape(tape_mm)][0]


def normalize_tape(tape_mm: float) -> float:
    for k in TAPES:
        if abs(k - float(tape_mm)) < 0.01:
            return k
    raise ValueError(f"Unknown tape width: {tape_mm} mm")


def mm_to_dots(mm: float) -> int:
    return round(mm * DPI / 25.4)


# --------------------------------------------------------------------------
# Encoding
# --------------------------------------------------------------------------

def packbits(data: bytes) -> bytes:
    """TIFF PackBits compression."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        # run of identical bytes?
        j = i + 1
        while j < n and j - i < 128 and data[j] == data[i]:
            j += 1
        if j - i >= 2:
            out += bytes([(257 - (j - i)) & 0xFF, data[i]])
            i = j
            continue
        # literal run
        j = i + 1
        while j < n and j - i < 128:
            if j + 1 < n and data[j] == data[j + 1]:
                break
            j += 1
        out.append(j - i - 1)
        out += data[i:j]
        i = j
    return bytes(out)


def unpackbits(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        h = data[i]
        i += 1
        if h < 128:
            out += data[i:i + h + 1]
            i += h + 1
        elif h > 128:
            out += bytes([data[i]]) * (257 - h)
            i += 1
    return bytes(out)


def image_to_lines(img: Image.Image, tape_mm: float, flip: bool = False) -> list[bytes]:
    """Convert a reading-orientation image to raster lines (one per column)."""
    pins, margin = TAPES[normalize_tape(tape_mm)]
    img = img.convert("L")
    if img.height != pins:
        raise ValueError(
            f"Image is {img.height} px high, but {tape_mm} mm tape needs {pins} px"
        )
    if flip:
        img = img.rotate(180)
    w, h = img.size
    px = img.load()
    lines = []
    for x in range(w):
        buf = bytearray(LINE_BYTES)
        for y in range(h):
            if px[x, y] < 128:
                p = margin + y
                buf[p >> 3] |= 0x80 >> (p & 7)
        lines.append(bytes(buf))
    return lines


@dataclass
class JobOptions:
    tape_mm: float
    cut_each: bool = True      # full cut after every label
    half_cut: bool = False     # half cut between labels (backing stays whole)
    chain: bool = False        # don't feed + cut after the last label
    margin_dots: int = 14      # feed before/after each label (14 dots ~ 2 mm)
    flip: bool = False
    media_type: int | None = None


def build_job(images: list[Image.Image], opts: JobOptions) -> bytes:
    if not images:
        raise ValueError("No labels to print")
    tape = normalize_tape(opts.tape_mm)
    out = bytearray()
    out += b"\x00" * 100            # invalidate
    out += b"\x1b@"                 # initialize
    out += b"\x1bia\x01"            # switch to raster mode

    for idx, img in enumerate(images):
        lines = image_to_lines(img, tape, opts.flip)
        n = len(lines)
        valid = 0x04 | 0x80          # width + printer recovery
        media = 0x00
        if opts.media_type is not None:
            valid |= 0x02
            media = opts.media_type
        page = 0 if idx == 0 else 1
        out += b"\x1biz" + bytes([valid, media, int(round(tape)) if tape >= 6 else 4, 0]) \
            + n.to_bytes(4, "little") + bytes([page, 0])

        out += b"\x1biM" + bytes([0x40 if opts.cut_each or opts.half_cut else 0x00])
        out += b"\x1biA\x01"         # cut every 1 label
        adv = 0
        if opts.half_cut:
            adv |= 0x04
        if not opts.chain:
            adv |= 0x08
        out += b"\x1biK" + bytes([adv])
        out += b"\x1bid" + opts.margin_dots.to_bytes(2, "little")
        out += b"M\x02"              # TIFF compression

        for line in lines:
            if not any(line):
                out += b"Z"
            else:
                packed = packbits(line)
                out += b"G" + len(packed).to_bytes(2, "little") + packed

        out += b"\x1a" if idx == len(images) - 1 else b"\x0c"
    return bytes(out)


def decode_job(job: bytes) -> list[list[bytes]]:
    """Parse a job back into raster lines per page (used for tests and previews)."""
    pages: list[list[bytes]] = []
    cur: list[bytes] = []
    i = 0
    while i < len(job) and job[i] == 0:
        i += 1
    while i < len(job):
        b = job[i]
        if job[i:i + 2] == b"\x1b@":
            i += 2
        elif job[i:i + 3] == b"\x1bia":
            i += 4
        elif job[i:i + 3] == b"\x1biz":
            i += 13
        elif job[i:i + 3] in (b"\x1biM", b"\x1biA", b"\x1biK"):
            i += 4
        elif job[i:i + 3] == b"\x1bid":
            i += 5
        elif b == ord("M"):
            i += 2
        elif b == ord("Z"):
            cur.append(bytes(LINE_BYTES))
            i += 1
        elif b == ord("G"):
            ln = int.from_bytes(job[i + 1:i + 3], "little")
            cur.append(unpackbits(job[i + 3:i + 3 + ln]))
            i += 3 + ln
        elif b in (0x0C, 0x1A):
            pages.append(cur)
            cur = []
            i += 1
        else:
            raise ValueError(f"Unexpected byte 0x{b:02x} at position {i}")
    return pages


# --------------------------------------------------------------------------
# Network
# --------------------------------------------------------------------------

@dataclass
class Status:
    ok: bool
    tape_mm: float | None = None
    media: str | None = None
    errors: list[str] = field(default_factory=list)
    raw: str = ""

    @property
    def blocking(self) -> list[str]:
        return [e for e in self.errors if e not in WARNINGS]


def parse_status(data: bytes) -> Status:
    if len(data) < 32 or data[0] != 0x80:
        return Status(ok=False, errors=["unexpected reply from printer"], raw=data.hex())
    errs = [m for bit, m in ERRORS_1.items() if data[8] & bit]
    errs += [m for bit, m in ERRORS_2.items() if data[9] & bit]
    width = data[10]
    tape = None
    if width:
        tape = 3.5 if width == 4 else float(width)
    return Status(
        ok=not errs,
        tape_mm=tape,
        media=MEDIA_TYPES.get(data[11], f"type 0x{data[11]:02x}"),
        errors=errs,
        raw=data[:32].hex(),
    )


def _recv(sock: socket.socket, n: int, timeout: float) -> bytes:
    sock.settimeout(timeout)
    buf = b""
    try:
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                break
            buf += chunk
    except (socket.timeout, TimeoutError):
        pass
    return buf


# The 32 status bytes as an SNMP value. The PT-P750W ignores ESC i S over the
# network, but serves the same status block here.
SNMP_PORT = 161
_STATUS_OID = bytes.fromhex("060e2b06010401930303030901060100")  # 1.3.6.1.4.1.2435.3.3.9.1.6.1.0


def _tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag, len(body)]) + body  # short form: body < 128 bytes


def _snmp_status(host: str, port: int = SNMP_PORT, timeout: float = 1.5, tries: int = 2) -> bytes | None:
    """Fetch the status block with an SNMPv1 GET (community "public")."""
    varbinds = _tlv(0x30, _tlv(0x30, _STATUS_OID + b"\x05\x00"))
    pdu = _tlv(0xA0, b"\x02\x01\x01" + b"\x02\x01\x00" * 2 + varbinds)
    request = _tlv(0x30, b"\x02\x01\x00" + _tlv(0x04, b"public") + pdu)
    marker = _STATUS_OID + b"\x04\x20"  # our OID, then a 32-byte octet string
    for _ in range(tries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(timeout)
                s.connect((host, port))
                s.send(request)
                reply = s.recv(2048)
        except OSError:
            continue
        pos = reply.find(marker)
        data = reply[pos + len(marker):][:32] if pos >= 0 else b""
        return data if len(data) == 32 else None
    return None


def snmp_status(host: str, port: int = SNMP_PORT) -> Status | None:
    """Status over SNMP only; None if the printer doesn't answer. Safe while a job is printing."""
    data = _snmp_status(host, port)
    return parse_status(data) if data else None


def query_status(host: str, port: int = 9100, timeout: float = 4.0, snmp_port: int = SNMP_PORT) -> Status:
    data = _snmp_status(host, snmp_port)
    if data:
        return parse_status(data)
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.sendall(b"\x00" * 100 + b"\x1b@" + b"\x1biS")
        data = _recv(s, 32, timeout)
    if not data:
        return Status(ok=False, errors=["printer returned no status"])
    return parse_status(data)


def send_job(host: str, job: bytes, port: int = 9100, timeout: float = 10.0) -> Status | None:
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.sendall(job)
        # The printer may answer with status updates; read briefly, don't insist.
        data = _recv(s, 32, 2.0)
    return parse_status(data) if len(data) >= 32 else None
