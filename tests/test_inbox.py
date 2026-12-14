from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from salesops.fixtures import DEFAULT_RULES
from salesops.models import CRMRow
from salesops.ops import deadline


def event(key, source="webhook", **extras):
    return {"external_id": key, "title": "Обучение", "source": source, "consent": True, **extras}


def test_a4_all_five_recoveries_are_explicit(client):
    items = client.get("/incidents").json()
    missing = [i["ref"] for i in items if i["kind"] == "missing"]
    assert missing == ["L-0004", "L-0011", "L-0029", "L-0038", "L-0047"]
    for key in missing:
        url = "/incidents/" + key + "/recover"
        assert client.post(url, json={}).status_code == 422
        assert client.post(url, json={"confirm": True}).json()["created"]
        assert not client.post(url, json={"confirm": True}).json()["created"]
    assert client.get("/analytics").json()["incidents"] == {"lag": 1}
    assert len(client.get("/inbox").json()) == 50


def test_repeated_id_in_crm_is_detected(client, store):
    with store.write() as db:
        db.add(
            CRMRow(
                crm="bitrix",
                kind="leads",
                uid="duplicate",
                body={"external_id": "L-0001"},
                origin="fixture",
            )
        )
    assert any(
        i["kind"] == "duplicate" and i["ref"] == "L-0001" for i in client.get("/incidents").json()
    )


def test_a5_parallel_delivery_and_consent(client):
    url = "/inbox/events"
    payload = event("evt-1")
    with ThreadPoolExecutor(max_workers=5) as pool:
        replies = list(pool.map(lambda _: client.post(url, json=payload).json(), range(10)))
    assert sum(r["created"] for r in replies) == 1
    assert len(client.get("/inbox").json()) == 51
    assert client.post(url, json=event("evt-1", title="Другая заявка")).status_code == 409
    assert client.post(url, json=event("evt-2", consent=False)).status_code == 422
    assert client.post(url, json=event("evt-3", "telegram")).status_code == 422
    assert client.post(url, json=event("evt-3", "telegram", telegram_start=True)).status_code == 200
    body = {
        "update_id": 77,
        "message": {"text": "/start", "chat": {"type": "private"}},
        "consent": True,
    }
    assert client.post("/inbox/telegram", json=body).json()["created"]
    assert not client.post("/inbox/telegram", json=body).json()["created"]
    body["message"]["text"] = "Spam"
    assert client.post("/inbox/telegram", json=body).status_code == 422


def test_assignment_available_only_and_rotation(client):
    rule = {**DEFAULT_RULES, "available": ["u3", "u5"], "routes": {"telegram": ["u2", "u5"]}}
    assert client.put("/rules", json=rule).status_code == 200
    ids = []
    for i, s in enumerate(["site", "phone", "webhook", "telegram", "telegram"]):
        ids.append(
            client.post("/inbox/events", json=event("oid-" + str(i), s, telegram_start=True)).json()[
                "manager"
            ]
        )
    assert ids == ["u3", "u5", "u3", "u5", "u5"]
    assert client.put("/rules", json={**rule, "available": []}).status_code == 200
    assert client.post("/inbox/events", json=event("empty")).json()["manager"] is None
    assert client.get("/analytics").json()["sla"]["unassigned"] == 1
    for invalid in (
        {"days": []},
        {"start": 21, "end": 12},
        {"available": ["u99"]},
        {"routes": {"spam": ["u2"]}},
    ):
        assert client.put("/rules", json={**rule, **invalid}).status_code == 422


def test_a5_weekend_closing_and_holiday():
    # Friday 17:50 in Moscow: 10 minutes today and 35 on Monday.
    start = datetime(2026, 12, 11, 14, 50, tzinfo=UTC)
    expected = datetime(2026, 12, 14, 6, 35, tzinfo=UTC)
    assert deadline(start, DEFAULT_RULES) == expected
    assert deadline(start, {**DEFAULT_RULES, "holidays": ["2026-12-14"]}) == expected + timedelta(
        days=1
    )
    assert deadline(start, {**DEFAULT_RULES, "minutes": 10}) == start + timedelta(minutes=10)
    assert deadline(start + timedelta(minutes=10), DEFAULT_RULES) == expected + timedelta(minutes=10)


def test_clock_and_response_all_local(client):
    client.post("/inbox/events", json=event("clock"))

    def row():
        return next(row for row in client.get("/inbox").json() if row["id"] == "clock")

    assert not row()["breached"] and not row()["task"]
    assert client.post("/demo/advance", json={"minutes": 60}).status_code == 200
    assert row()["breached"] and row()["task"] and row()["reminder"]
    assert client.post("/inbox/clock/respond").json()["delivered"] is False
    assert row()["replied"] and row()["breached"] and not row()["task"]


def test_cohorts_export_and_kanban(client):
    report = client.get("/analytics").json()
    assert report["deals"] == 300 and report["won"] == 60 and report["booked"] == 3990000
    assert sum(report["losses"].values()) == 40
    assert [s["reached"] for s in report["stages"][:4]] == [300, 230, 130, 60]
    assert (
        sum(client.get("/analytics", params={"cohort": m}).json()["deals"] for m in report["cohorts"])
        == 300
    )
    assert client.get("/analytics?pipeline=p1").json()["deals"] == 100
    assert client.patch("/deals/d001", json={"stage": "lost"}).status_code == 422
    assert client.patch("/deals/d001", json={"stage": "won"}).json()["history"][-1] == "p1-won"
    assert client.get("/export/analytics?format=json").json()["won"] == 61
    assert "Успех" in client.get("/export/analytics").content.decode("utf-8-sig")
