"""A pretend PT-P750W for testing without hardware.

Listens on TCP 9100, answers status requests, and writes every received job
as a PNG (how the label would come out) into ./fake-prints/.

    python -m tools.fake_printer [tape_mm]
"""

import socket
import sys
import time
from pathlib import Path

from PIL import Image

from app import ptouch


def status_bytes(tape_mm: float) -> bytes:
    b = bytearray(32)
    b[0] = 0x80
    b[10] = 4 if tape_mm == 3.5 else int(tape_mm)
    b[11] = 0x01
    return bytes(b)


def job_to_png(job: bytes, out: Path) -> list[Path]:
    paths = []
    for n, lines in enumerate(ptouch.decode_job(job)):
        img = Image.new("1", (len(lines), ptouch.HEAD_PINS), 1)
        for x, line in enumerate(lines):
            for p in range(ptouch.HEAD_PINS):
                if line[p >> 3] & (0x80 >> (p & 7)):
                    img.putpixel((x, p), 0)
        path = out / f"{time.strftime('%H%M%S')}-{n + 1}.png"
        img.save(path)
        paths.append(path)
    return paths


def main(tape_mm: float = 12, port: int = 9100) -> None:
    out = Path("fake-prints")
    out.mkdir(exist_ok=True)
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(4)
    print(f"Fake printer listening on :{port} with {tape_mm} mm tape")
    while True:
        conn, _ = srv.accept()
        conn.settimeout(0.6)
        data = b""
        try:
            while True:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                data += chunk
                if data.endswith(b"\x1biS"):
                    conn.sendall(status_bytes(tape_mm))
                    break
                if data.endswith(b"\x1a"):
                    conn.sendall(status_bytes(tape_mm))
                    break
        except socket.timeout:
            pass
        conn.close()
        if b"\x1biz" in data:
            for p in job_to_png(data, out):
                print("label received ->", p)


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 12)
