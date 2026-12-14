"""Generate a small, reproducible report from a fresh synthetic SQLite workspace."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from salesops.app import create_app
from salesops.db import Store
from salesops.simulator import Gateway


def run() -> dict:
    if os.getenv("REDIS_URL") or os.getenv("SIMULATOR_NETWORK"):
        raise SystemExit("Run outside the networked lab")
    with TemporaryDirectory() as temp:
        store = Store("sqlite:///" + str(Path(temp) / "lab.sqlite3"))
        app = create_app(store, run_worker=False)
        with TestClient(app, headers={"x-salesops": "local"}) as client:
            signed = client.post("/auth/login", json={"role": "admin", "password": "admin-demo"})
            client.headers.update({"x-csrf-token": signed.raise_for_status().json()["csrf"]})
            results = {}
            for fault in ("none", "edit"):
                snap = client.post("/migrations/snapshot", json={}).raise_for_status().json()
                job = (
                    client.post(
                        "/migrations/preview",
                        json={"snapshot_id": snap["id"], "policy": "update", "fault": fault},
                    )
                    .raise_for_status()
                    .json()
                )
                route = "/migrations/" + job["id"]
                client.post(route + "/approve", json={"confirm": True}).raise_for_status()
                client.post(route + "/execute").raise_for_status()
                assert app.state.worker.tick()
                report = client.get(route + "/reconciliation").raise_for_status().json()
                deals = Gateway(store).read("amo")["deals"]
                deal = next(row for row in deals if row["id"] == "bitrix:deals:d001")
                results[fault] = {
                    "preview_conflicts": job["preview"]["conflicts"],
                    "totals": report["totals"],
                    "deals_verified": report["kinds"]["deals"]["verified"],
                    "links": report["links"],
                    "issues": report["issues"],
                    "d001_segment_read_from_destination": deal["segment"],
                }
            assert results["none"]["deals_verified"] == 300
            assert results["edit"]["deals_verified"] == 299
            assert results["edit"]["d001_segment_read_from_destination"] == "VIP"
            assert results["edit"]["issues"] == [
                {"kind": "deals", "id": "d001", "reason": "destination-changed"}
            ]
            return {"source": "synthetic, isolated SQLite, embedded simulators", "runs": results}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
