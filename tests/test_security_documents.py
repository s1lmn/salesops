from email import policy
from email.parser import BytesParser
from io import BytesIO
from zipfile import ZipFile

import pytest
from conftest import login
from pypdf import PdfReader
from sqlalchemy import select, text

from salesops.db import Store
from salesops.models import Account, Lead, Revision


def test_a6_viewer(anonymous):
    c = anonymous
    assert c.get("/inbox").status_code == 401
    result = login(c, "viewer")
    assert (
        "HttpOnly" in result.headers["set-cookie"] and "SameSite=strict" in result.headers["set-cookie"]
    )
    assert c.get("/analytics").status_code == 200
    assert "users" not in c.get("/analytics").json()
    assert "users" not in c.get("/export/analytics?format=json").json()
    assert c.get("/duplicates/open").status_code == 403
    for path in (
        "/audit",
        "/deals",
        "/inbox",
        "/connections",
        "/incidents",
        "/rules",
        "/export/contacts",
        "/migrations",
    ):
        assert c.get(path).status_code == 403
    assert c.post("/migrations/snapshot", json={}).status_code == 403
    assert c.post("/migrations/any/execute").status_code == 403
    assert c.put("/rules", json={}).status_code == 403
    assert c.get("/analytics", headers={"x-workspace": "other"}).status_code == 403
    assert c.get("/analytics?workspace=other").status_code == 403
    c.post("/auth/logout")
    assert c.get("/analytics").status_code == 401


def test_roles_and_csrf(anonymous, store):
    c = anonymous
    login(c, "operator")
    assert c.get("/rules").status_code == 403
    assert c.get("/inbox").status_code == 200
    assert c.post("/inbox/L-0044/respond", headers={"x-csrf-token": "invalid"}).status_code == 403
    assert (
        c.post("/inbox/L-0044/respond", headers={"origin": "https://other.example"}).status_code == 403
    )
    login(c, "manager")
    assert c.get("/rules").status_code == 200
    assert c.post("/migrations/snapshot", json={}).status_code == 403
    with store.sessions() as db:
        assert all(r.password_hash.startswith("$argon2id$") for r in db.scalars(select(Account)))


def test_login_limiter_and_size_limit(anonymous):
    c = anonymous
    assert c.post("/auth/login", content=b"x" * 512001).status_code == 413
    for _ in range(15):
        assert c.post("/auth/login", json={"role": "admin", "password": "wrong"}).status_code == 401
    assert c.post("/auth/login", json={"role": "admin", "password": "wrong"}).status_code == 429


def test_a7_documents_cyrillic_roundtrip(client):
    template = client.get("/documents/template").json()
    result = client.post(
        "/documents/preview",
        json={"lead": "L-0001", "buyer": "Школа «Ветер»", "lines": template["lines"]},
    )
    assert result.status_code == 200
    data = result.json()
    assert len(data["lines"]) == 10 and data["total"] == 6500000 == sum(
        row["qty"] * row["price"] for row in data["lines"]
    )
    url = "/documents/" + data["id"]
    pdf = PdfReader(BytesIO(client.get(url + "/file").content))
    assert len(pdf.pages) == 1
    content = pdf.pages[0].extract_text()
    assert "Школа «Ветер»" in content and "65 000,00 ₽" in content
    for line in template["lines"]:
        assert line["title"] in content
    docx = ZipFile(BytesIO(client.get(url + "/file?format=docx").content))
    xml = docx.read("word/document.xml").decode()
    assert "65 000,00 ₽" in xml and "Сопровождение" in xml
    for body in (
        {"confirm": 1},
        {},
        {"confirm": False},
        {"confirm": True, "recipient": "outside@example.invalid"},
    ):
        assert client.post(url + "/send", json=body).status_code == 422
    assert "simulation-only" not in client.get("/audit").text
    send = client.post(url + "/send", json={"confirm": True}).json()
    assert send["simulated"] and send["created"] and not send["delivered"]
    assert not client.post(url + "/send", json={"confirm": True}).json()["created"]
    assert client.get("/audit").text.count("proposal.simulation-only") == 1
    assert "Ветер" not in client.get("/audit").text


def test_reject_document_overflow(client):
    lines = client.get("/documents/template").json()["lines"]
    for bad in (
        lines + [lines[0]],
        [],
        [{"title": "A", "qty": -1, "price": 90}],
        [{"title": "A", "qty": 1, "price": 1.9}],
    ):
        assert (
            client.post(
                "/documents/preview", json={"lead": "L-0001", "buyer": "Тест", "lines": bad}
            ).status_code
            == 422
        )


def test_reset_only_demo_and_migration(store, tmp_path):
    store.bootstrap()
    store.bootstrap()
    with store.write() as db:
        row = db.scalar(select(Revision))
        assert row.version == 3
        row.version = 1
        db.execute(text("DROP TABLE demo_clock"))
    store.bootstrap()
    with store.sessions() as db:
        assert db.scalar(select(Revision)).version == 3
    with store.write() as db:
        db.scalar(select(Revision)).version = 2
        db.execute(text("DROP TABLE destination_receipt"))
    store.bootstrap()
    with store.sessions() as db:
        assert db.scalar(select(Revision)).version == 3
        assert db.execute(text("SELECT count(*) FROM destination_receipt")).scalar() == 0
    with pytest.raises(ValueError):
        store.reset_demo("yes")
    store.reset_demo("RESET aurora-demo")
    other = Store("sqlite:///" + str(tmp_path / "other.db"))
    with other.engine.begin() as conn:
        conn.execute(text("CREATE TABLE unrelated (id INTEGER)"))
    with pytest.raises(RuntimeError):
        other.bootstrap()


def test_local_draft_round_trip_and_consent(client, store):
    doc = client.post(
        "/documents/preview",
        json={
            "lead": "L-0001",
            "buyer": "Школа «Ветер»",
            "lines": [
                {"title": "Сопровождение", "qty": 3, "price": 12501},
                {"title": "Доставка", "qty": 1, "price": 98},
            ],
        },
    ).json()
    path = "/documents/" + doc["id"] + "/file?format=eml"
    response = client.get(path)
    assert response.status_code == 200 and response.headers["content-type"] == "message/rfc822"
    assert response.headers["content-disposition"].endswith(doc["id"] + '.eml"')
    msg = BytesParser(policy=policy.default).parsebytes(response.content)
    assert not msg.defects and msg["X-Unsent"] == "1"
    assert "Демо" in msg["Subject"]
    assert not any(name in msg for name in ("To", "Cc", "Bcc", "From", "Reply-To"))
    text = msg.get_body().get_content()
    assert "Школа «Ветер»" in text and "376,01 ₽" in text
    (attachment,) = msg.iter_attachments()
    assert attachment.get_content_type() == "application/pdf"
    assert attachment.get_filename() == "salesops-" + doc["id"] + ".pdf"
    content = PdfReader(BytesIO(attachment.get_content())).pages[0].extract_text()
    assert "376,01 ₽" in content and "Сопровождение" in content and "Школа «Ветер»" in content
    log = client.get("/audit").text
    assert "proposal.eml" in log and "Ветер" not in log and "simulation-only" not in log
    with store.write() as db:
        db.get(Lead, "L-0001").consent = False
    assert client.get(path).status_code == 409
    assert client.get(path.replace("eml", "pdf")).status_code == 200
    assert client.get("/audit").text.count("proposal.eml") == 1
    login(client, "viewer")
    assert client.get(path).status_code == 403
