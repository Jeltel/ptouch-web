import random
import socket
import threading

from PIL import Image, ImageDraw

from app import ptouch


def test_packbits_roundtrip():
    rnd = random.Random(1)
    for _ in range(500):
        n = rnd.randint(0, 300)
        data = bytes(rnd.choice([0, 0, 0xFF, rnd.randint(0, 255)]) for _ in range(n))
        assert ptouch.unpackbits(ptouch.packbits(data)) == data


def test_lines_map_to_centered_pins():
    img = Image.new("1", (3, 70), 1)  # 12 mm tape
    img.putpixel((0, 0), 0)    # top row -> first printable pin (29)
    img.putpixel((2, 69), 0)   # bottom row -> last printable pin (98)
    lines = ptouch.image_to_lines(img, 12)
    assert len(lines) == 3
    assert lines[0][29 // 8] == 0x80 >> (29 % 8)
    assert lines[2][98 // 8] == 0x80 >> (98 % 8)
    assert not any(lines[1])


def test_wrong_height_rejected():
    try:
        ptouch.image_to_lines(Image.new("1", (10, 64), 1), 24)
    except ValueError:
        return
    raise AssertionError("should fail")


def test_job_roundtrip_two_pages():
    imgs = []
    for t in ("A", "BB"):
        im = Image.new("L", (120, 128), 255)
        ImageDraw.Draw(im).rectangle([10, 10, 100, 110], outline=0, width=3)
        imgs.append(im)
    job = ptouch.build_job(imgs, ptouch.JobOptions(tape_mm=24))
    assert job.startswith(b"\x00" * 100 + b"\x1b@\x1bia\x01")
    assert job.endswith(b"\x1a")
    pages = ptouch.decode_job(job)
    assert len(pages) == 2
    assert pages[0] == ptouch.image_to_lines(imgs[0], 24)


def test_parse_status():
    data = bytearray(32)
    data[0] = 0x80
    data[10] = 18
    data[11] = 0x01
    st = ptouch.parse_status(bytes(data))
    assert st.ok and st.tape_mm == 18.0 and st.media == "gelamineerde tape"
    data[9] = 0x10
    st = ptouch.parse_status(bytes(data))
    assert not st.ok and "klep open" in st.errors


def test_status_over_tcp():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def fake_printer():
        conn, _ = srv.accept()
        req = b""
        while not req.endswith(b"\x1biS"):
            req += conn.recv(256)
        resp = bytearray(32)
        resp[0] = 0x80
        resp[10] = 24
        resp[11] = 1
        conn.sendall(bytes(resp))
        conn.close()

    threading.Thread(target=fake_printer, daemon=True).start()
    st = ptouch.query_status("127.0.0.1", port)
    assert st.ok and st.tape_mm == 24.0
    srv.close()


def test_status_over_snmp():
    # Real reply from a PT-P750W with 9 mm laminated tape.
    reply = bytes.fromhex(
        "304c02010004067075626c6963a23f02010102010002010030343032060e2b0601040193030303090106010004"
        "208020423068300400000009010000000000000000000000000108000000000000")
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind(("127.0.0.1", 0))

    def fake_snmp():
        _, addr = srv.recvfrom(2048)
        srv.sendto(reply, addr)

    threading.Thread(target=fake_snmp, daemon=True).start()
    st = ptouch.query_status("127.0.0.1", port=1, snmp_port=srv.getsockname()[1])
    assert st.ok and st.tape_mm == 9.0 and st.media == "gelamineerde tape"
    srv.close()
