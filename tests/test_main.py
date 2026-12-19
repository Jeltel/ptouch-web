import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import i18n, main, ptouch

OK = ptouch.Status(ok=True, tape_mm=12.0)


def broken(*errors):
    return ptouch.Status(ok=False, tape_mm=12.0, errors=list(errors))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "PRINTER_HOST", "printer.test")
    return TestClient(main.app)


@pytest.fixture
def printer(monkeypatch):
    """Fake printer: fill `statuses` with the SNMP answers, look in `jobs` for what was sent."""
    class Printer:
        statuses, jobs = [], []
    p = Printer()
    p.statuses, p.jobs = [], []
    monkeypatch.setattr(ptouch, "snmp_status", lambda host: p.statuses.pop(0))
    monkeypatch.setattr(ptouch, "send_job", lambda host, data, port: p.jobs.append(data))
    return p


def print_label(client):
    buf = io.BytesIO()
    Image.new("L", (40, 70), 255).save(buf, "PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    return client.post("/api/print", json={"tape_mm": 12, "labels": [url]})


def test_print_ok(client, printer):
    printer.statuses = [OK, OK]
    r = print_label(client)
    assert r.status_code == 200 and r.json()["status_known"] is True
    assert len(printer.jobs) == 1


def test_open_cover_stops_the_job(client, printer):
    printer.statuses = [broken("cover open")]
    r = print_label(client)
    assert r.status_code == 409 and "cover open" in r.json()["detail"]
    assert not printer.jobs


def test_wrong_tape_stops_the_job(client, printer):
    printer.statuses = [ptouch.Status(ok=True, tape_mm=3.5)]
    r = print_label(client)
    assert r.status_code == 409 and "3.5 mm" in r.json()["detail"]
    assert not printer.jobs


def test_error_after_sending_is_reported(client, printer):
    printer.statuses = [OK, broken("tape ran out")]
    r = print_label(client)
    assert r.status_code == 409 and "Sent, but" in r.json()["detail"]


def test_low_battery_does_not_block(client, printer):
    printer.statuses = [broken("battery low"), broken("printer busy")]
    assert print_label(client).status_code == 200


def test_silent_printer_is_not_reported_as_known(client, printer):
    printer.statuses = [None, None]
    r = print_label(client)
    assert r.status_code == 200 and r.json()["status_known"] is False


def test_save_list_delete(client):
    item = client.post("/api/labels", json={"name": "Crème", "design": {"text": "Crème"}}).json()
    assert client.get("/api/labels").json() == [item]
    client.delete(f"/api/labels/{item['id']}")
    assert client.get("/api/labels").json() == []


@pytest.mark.parametrize("content", [b'[{"id": "a"', b"\xff\xfe", b"{}"])
def test_broken_file_is_kept(client, tmp_path, content):
    (tmp_path / "labels.json").write_bytes(content)
    r = client.post("/api/labels", json={"name": "x", "design": {}})
    assert r.status_code == 500
    aside = list(tmp_path.glob("labels.broken-*.json"))
    assert len(aside) == 1 and aside[0].read_bytes() == content
    assert client.post("/api/labels", json={"name": "x", "design": {}}).status_code == 200


def test_full_store_refuses_instead_of_dropping(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_SAVED", 1)
    first = client.post("/api/labels", json={"name": "1", "design": {}}).json()
    assert client.post("/api/labels", json={"name": "2", "design": {}}).status_code == 409
    assert client.get("/api/labels").json() == [first]


def test_caching_and_compression(client):
    page = client.get("/")
    url = f"/static/app.js?v={main.ASSET_VERSION}"
    assert url in page.text and "{{version}}" not in page.text
    r = client.get(url)
    assert "immutable" in r.headers["cache-control"] and r.headers["content-encoding"] == "gzip"
    assert client.get("/static/app.js").headers["cache-control"] == "no-cache"
    assert client.get("/static/app.js?v=old").headers["cache-control"] == "no-cache"


def test_dutch_messages(client, printer, monkeypatch):
    monkeypatch.setattr(i18n, "LANG", "nl")
    printer.statuses = [broken("cover open")]
    assert "Printer meldt: klep open" in print_label(client).json()["detail"]
    printer.statuses = [ptouch.Status(ok=True, tape_mm=3.5)]
    assert "3,5 mm" in print_label(client).json()["detail"]
    assert 'lang="nl"' in client.get("/").text


def test_english_messages(client, monkeypatch):
    monkeypatch.setattr(i18n, "LANG", "en")
    assert client.get("/api/config").json()["language"] == "en"
    assert 'lang="en"' in client.get("/").text
