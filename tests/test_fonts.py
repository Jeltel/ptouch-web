from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main

# A real font that the build puts in the app; fall back to a minimal fake WOFF2 when it isn't built.
VENDOR_FONT = Path(main.STATIC) / "vendor" / "fonts" / "inter-latin-700-normal.woff2"
FONT = VENDOR_FONT.read_bytes() if VENDOR_FONT.exists() else b"wOF2" + bytes(200)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    return TestClient(main.app)


def upload(client, data=FONT, name="My%20Font"):
    return client.post("/api/fonts", content=data, headers={"X-Font-Name": name})


def test_upload_list_get_delete(client, tmp_path):
    r = upload(client)
    assert r.status_code == 200
    font = r.json()
    assert font["name"] == "My Font"
    assert client.get("/api/fonts").json() == [font]

    r = client.get(f"/api/fonts/{font['id']}")
    assert r.status_code == 200 and r.content == FONT
    assert r.headers["content-type"] == "font/woff2"
    assert "immutable" in r.headers["cache-control"]

    assert client.delete(f"/api/fonts/{font['id']}").status_code == 200
    assert client.get("/api/fonts").json() == []
    assert client.get(f"/api/fonts/{font['id']}").status_code == 404
    assert not list((tmp_path / "fonts").glob("*.woff2"))


def test_ttf_and_otf_are_accepted(client):
    assert upload(client, b"\x00\x01\x00\x00" + bytes(200)).status_code == 200
    assert upload(client, b"OTTO" + bytes(200)).status_code == 200


def test_not_a_font_is_refused(client):
    r = upload(client, b"<html>" + bytes(200))
    assert r.status_code == 400
    assert client.get("/api/fonts").json() == []


def test_too_big_is_refused(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_FONT_BYTES", 1000)
    assert upload(client, b"wOF2" + bytes(2000)).status_code == 413


def test_limit_on_number_of_fonts(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_FONTS", 2)
    assert upload(client).status_code == 200
    assert upload(client).status_code == 200
    assert upload(client).status_code == 409


def test_ids_cannot_leave_the_font_folder(client, tmp_path):
    (tmp_path / "secret.txt").write_text("no")
    for bad in ["..%2Fsecret.txt", "../secret.txt", "fonts.json", "ABCDEF0123"]:
        assert client.get(f"/api/fonts/{bad}").status_code == 404
        assert client.delete(f"/api/fonts/{bad}").status_code in (404, 405)


def test_name_defaults_and_is_shortened(client):
    assert upload(client, name="").json()["name"] == "Font"
    assert len(upload(client, name="x" * 200).json()["name"]) == 60
