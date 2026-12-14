from collections import Counter
from time import time

import pytest
from sqlalchemy import func, select

from salesops.imports import export_csv, phone
from salesops.models import CRMRow, IDMap, Job
from salesops.simulator import Gateway
from salesops.worker import Worker


def preview(client, capture=None, **kw):
    snapshot = client.post("/migrations/snapshot", json=capture or {})
    assert snapshot.status_code == 200
    result = client.post("/migrations/preview", json={"snapshot_id": snapshot.json()["id"], **kw})
    assert result.status_code == 200, result.text[:100]
    return result.json()


def execute(client, job, worker):
    path = "/migrations/" + job["id"]
    assert client.post(path + "/approve", json={"confirm": True}).status_code == 200
    assert client.post(path + "/execute").json()["status"] == "queued"
    assert worker.tick()
    return client.get(path).json()


def test_a1_a2_halfway_and_replay(client, store, worker):
    gateway = Gateway(store)
    job = preview(client, fault="half")
    assert job["total"] == 988
    assert job["preview"]["counts"] == {
        "contacts": 500,
        "deals": 300,
        "pipelines": 3,
        "stages": 15,
        "users": 10,
        "companies": 60,
        "tasks": 100,
    }
    assert job["preview"]["unsupported"] == {"legacy_file": 30}
    assert gateway.read("amo")["contacts"] == []
    path = "/migrations/" + job["id"]
    assert client.post(path + "/execute").status_code == 409
    assert client.post(path + "/approve", json={"confirm": False}).status_code == 422
    paused = execute(client, job, worker)
    assert paused["checkpoint"] == 494 and paused["status"] == "paused"
    assert sum(map(len, gateway.read("amo").values())) == 494
    assert client.post(path + "/execute").json()["status"] == "queued"
    # A different worker process can recover from durable checkpoints.
    assert Worker(store).tick()
    assert client.get(path).json()["status"] == "completed"
    report = client.get(path + "/reconciliation").json()
    assert report["totals"] == {
        "source": 988,
        "destination": 988,
        "verified": 988,
        "missing": 0,
        "skipped": 0,
        "mismatched": 0,
        "broken_links": 0,
    }
    assert report["links"] == 2215 and report["explained"] == 988 and report["clean"]
    assert report["kinds"]["deals"]["verified"] == 300
    assert client.post(path + "/execute").json()["status"] == "completed" and not worker.tick()
    assert len(gateway.read("amo")["deals"]) == 300
    with store.sessions() as db:
        assert db.scalar(select(func.count()).select_from(IDMap)) == 988
    assert len(client.get(path + "/recovery").json()["items"]) == 988


def test_reconciliation_reads_actual_destination(client, store, worker):
    complete = execute(client, preview(client), worker)
    with store.write() as db:
        row = db.get(CRMRow, ("amo", "deals", "bitrix:deals:d001"))
        row.body = {**row.body, "owner": "gone"}
    report = client.get("/migrations/" + complete["id"] + "/reconciliation").json()
    assert report["totals"]["broken_links"] == 1 and report["totals"]["mismatched"] == 1
    assert report["issues"] == [{"kind": "deals", "id": "d001", "reason": "mismatch"}]


def test_a3_dedupe_no_history_merge(client, worker, store):
    job = preview(client)
    pairs = client.get("/duplicates", params={"job": job["id"]}).json()
    assert Counter(p["reason"] for p in pairs) == {"email": 20, "phone": 1}
    shared = next(p for p in pairs if p["reason"] == "phone")
    assert shared["decision"] is None
    values = client.get("/duplicates/" + shared["id"] + "/compare").json()
    assert (
        len(values) == 2
        and values[0]["phone"] == values[1]["phone"]
        and values[0]["name"] != values[1]["name"]
    )
    assert len(client.get("/duplicates/open").json()) == 21
    path = "/duplicates/" + shared["id"] + "/resolve"
    assert client.post(path, json={"decision": "update_segment"}).status_code == 422
    assert client.post(path, json={"decision": "separate"}).status_code == 200
    assert execute(client, job, worker)["report"]["clean"]
    contacts = {c["id"]: c for c in Gateway(store).read("amo")["contacts"]}
    assert len(contacts) == 500
    assert contacts["bitrix:contacts:c001"]["history"] == ["note-1"]
    assert contacts["bitrix:contacts:c481"]["history"] == ["note-481"]
    assert contacts["bitrix:contacts:c001"]["phone"] == "+12025550110"


def test_e164_requires_country():
    assert phone("2025550110") is None
    assert phone("(202) 555-0110", "US") == "+12025550110"
    assert phone("unknown", "US") is None


def test_csv_rejected_rows_and_formula_neutralisation(client, worker, store):
    source = "id,name,email,phone\n1,Тест,test@example.invalid,12345\n1,Dup,dup@example.invalid,\n3,,unknown,\n4,=SUM(A1),a@example.invalid,"
    job = preview(client, {"source": "csv", "csv": source})
    assert [e["line"] for e in job["preview"]["invalid"]] == [3, 4]
    assert job["preview"]["unknown_phones"] == 1
    assert execute(client, job, worker)["report"]["totals"]["verified"] == 2
    rows = Gateway(store).read("amo")["contacts"]
    assert rows[0]["raw_phone"] == "12345" and "phone" not in rows[0]
    csv = export_csv(rows).decode("utf-8-sig")
    assert "'=SUM(A1)" in csv
    assert (
        client.post("/migrations/snapshot", json={"source": "csv", "csv": "bad,header"}).status_code
        == 422
    )
    assert client.post(
        "/migrations/snapshot", json={"source": "csv", "csv": "a" * 250001}
    ).status_code in (413, 422)
    assert client.get("/export/contacts").content.startswith(b"\xef\xbb\xbf")
    assert len(client.get("/export/contacts?format=json").json()) == 500


def test_mapping_and_conflicts(client, worker, store):
    first = preview(client, user_mapping={"u2": "u8"}, stage_mapping={"p1-offer": "p1-new"})
    assert execute(client, first, worker)["report"]["clean"]
    with store.write() as db:
        row = db.get(CRMRow, ("amo", "deals", "bitrix:deals:d001"))
        assert row.body["owner"] == "bitrix:users:u8" and row.body["stage"] == "bitrix:stages:p1-new"
        row.body = {**row.body, "segment": "changed"}
    job = preview(
        client, user_mapping={"u2": "u8"}, stage_mapping={"p1-offer": "p1-new"}, policy="manual"
    )
    assert job["preview"]["conflicts"] == 1 and job["preview"]["new"] == 0
    assert (
        client.post("/migrations/" + job["id"] + "/approve", json={"confirm": True}).status_code == 409
    )
    pairs = client.get("/duplicates", params={"job": job["id"]}).json()
    target = next(p for p in pairs if p["reason"] == "target")
    assert (
        client.post(
            "/duplicates/" + target["id"] + "/resolve", json={"decision": "update_segment"}
        ).status_code
        == 200
    )
    result = execute(client, job, worker)
    assert result["status"] == "completed" and result["report"]["clean"]
    with store.write() as db:
        row = db.get(CRMRow, ("amo", "deals", "bitrix:deals:d001"))
        row.body = {**row.body, "title": "Human change", "segment": "old"}
    result = execute(client, preview(client, policy="update"), worker)
    assert result["status"] == "review"
    with store.sessions() as db:
        row = db.get(CRMRow, ("amo", "deals", "bitrix:deals:d001"))
        assert row.body["title"] == "Human change" and row.body["segment"] == "B2B"


@pytest.mark.parametrize("fault", ["partial", "429", "401"])
def test_a6_destination_faults(client, worker, store, fault):
    delays = []
    worker.delay = delays.append
    job = preview(client, fault=fault)
    result = execute(client, job, worker)
    if fault == "401":
        assert result["status"] == "failed" and result["error"].startswith("401")
        assert any(i["kind"] == "token" for i in client.get("/incidents").json())
        path = "/migrations/" + job["id"]
        assert client.post(path + "/execute").status_code == 409
        assert client.post("/connections/amo/test").json()["ok"]
        assert client.post(path + "/execute").status_code == 200
        worker.tick()
        result = client.get(path).json()
    else:
        assert len(delays) == 1 and delays[0] >= (1 if fault == "429" else 0.2)
    assert result["report"]["clean"] and len(Gateway(store).read("amo")["deals"]) == 300
    assert any(e["action"] == "simulator." + fault for e in client.get("/audit").json())


def test_cancel_and_lease(client, worker, store):
    job = preview(client)
    url = "/migrations/" + job["id"]
    client.post(url + "/approve", json={"confirm": True})
    client.post(url + "/execute")
    assert client.post(url + "/cancel").json()["status"] == "cancelled"
    assert not worker.tick()
    assert client.post(url + "/execute").json()["status"] == "queued"
    assert worker.claim()
    assert not Worker(store).claim()
    with store.write() as db:
        db.get(Job, job["id"]).updated = time() - 200
    assert Worker(store).tick()
    assert client.get(url).json()["report"]["clean"]


def test_invalid_mapping_is_rejected(client):
    snap = client.post("/migrations/snapshot", json={}).json()
    for mapping in (
        {"user_mapping": {"u3": "u404"}},
        {"stage_mapping": {"p1-new": "p2-won"}},
        {"field_mapping": {"name": "segment"}},
    ):
        assert (
            client.post("/migrations/preview", json={"snapshot_id": snap["id"], **mapping}).status_code
            == 422
        )
