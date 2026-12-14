"""Regenerate a de-identified acceptance sample in a new, disposable SQLite workspace."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from salesops.app import create_app
from salesops.db import Store

ROOT = Path(__file__).resolve().parents[1]


def save_json(path: str, data: dict):
    (ROOT / path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    if os.getenv("REDIS_URL") or os.getenv("SIMULATOR_NETWORK"):
        raise SystemExit("Run outside the networked lab")
    with TemporaryDirectory() as directory:
        app = create_app(Store("sqlite:///" + str(Path(directory) / "demo.sqlite3")), run_worker=False)
        with TestClient(app, headers={"x-salesops": "local"}) as c:
            save_json("docs/openapi.json", app.openapi())
            login = c.post("/auth/login", json={"role": "admin", "password": "admin-demo"}).json()
            c.headers.update({"x-csrf-token": login["csrf"]})
            snap = c.post("/migrations/snapshot", json={}).json()
            job = c.post(
                "/migrations/preview", json={"snapshot_id": snap["id"], "fault": "half"}
            ).json()
            base = "/migrations/" + job["id"]
            c.post(base + "/approve", json={"confirm": True}).raise_for_status()
            c.post(base + "/execute").raise_for_status()
            assert app.state.worker.tick()
            progress = c.get(base).json()
            assert progress["checkpoint"] == 494 and progress["status"] == "paused"
            c.post(base + "/execute").raise_for_status()
            assert app.state.worker.tick()
            report = c.get(base + "/reconciliation").json()
            assert report["clean"]
            missing = [i for i in c.get("/incidents").json() if i["kind"] == "missing"]
            tpl = c.get("/documents/template").json()
            doc = c.post(
                "/documents/preview",
                json={"buyer": "Студия «Горизонт»", "lead": "L-0050", "lines": tpl["lines"]},
            ).json()
            pdf = c.get("/documents/" + doc["id"] + "/file").raise_for_status().content
            (ROOT / "docs" / "example.pdf").write_bytes(pdf)
            save_json(
                "reports/evidence.json",
                {
                    "source": "synthetic · local SQLite · embedded simulators",
                    "counts": snap["counts"],
                    "matches": job["preview"]["matches"],
                    "checkpoint": progress["checkpoint"],
                    "readback": report,
                    "missing": missing,
                    "proposal": {"line_count": len(doc["lines"]), "total_kopecks": doc["total"]},
                },
            )
            print("Wrote OpenAPI, reconciliation evidence, example proposal")


if __name__ == "__main__":
    main()
