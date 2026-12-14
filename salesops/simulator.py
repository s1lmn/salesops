"""Two lab services. Same contract in-process and over the isolated Compose network.

One shared schema keeps the demo repeatable. Source and destination rows are namespaced.
The destination commits *before* the caller saves a checkpoint; operation IDs survive replays.
"""

import hashlib
import json
import os
import re
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Store
from .fixtures import KINDS
from .models import CRMRow, DestinationReceipt, Payload


class Failure(Exception):
    def __init__(self, code: int, detail: str, retry_after: float = 0):
        self.code = code
        self.detail = detail
        self.retry_after = retry_after
        super().__init__(detail)


def fingerprint(body: Payload) -> str:
    """Compare field values independently of JSON key order or local formatting."""
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class Operation(BaseModel):
    kind: str
    record: Payload
    mode: Literal["skip", "update", "manual"] = "skip"
    # None means explicitly absent during preview; old jobs carry "unknown".
    before: str | None = "unknown"


class Batch(BaseModel):
    job: str = Field(pattern=r"^[a-f0-9]{12}$")
    operations: list[Operation] = Field(min_length=1, max_length=50)


def records(db: Session, crm: str) -> Payload:
    data: Payload = {kind: [] for kind in KINDS}
    for row in db.scalars(
        select(CRMRow).where(CRMRow.crm == crm, CRMRow.kind.in_(KINDS)).order_by(CRMRow.uid)
    ):
        data[row.kind].append(row.body)
    return data


def apply(db: Session, batch: Batch) -> list[str]:
    outcomes = []
    for operation in batch.operations:
        uid = operation.record["id"]
        if operation.kind not in KINDS or not re.fullmatch(r"[a-zA-Z0-9._:-]{1,100}", uid):
            raise Failure(422, "invalid-record")
        existing = db.get(CRMRow, ("amo", operation.kind, uid))
        receipt = db.get(DestinationReceipt, (batch.job, operation.kind, uid))
        if receipt is not None:
            if receipt.request_hash != fingerprint(operation.model_dump()):
                raise Failure(409, "operation-content-mismatch")
            # A write committed but the reply may have been lost. Read proof
            # even if a human has since edited or deleted the destination row.
            if existing is None or fingerprint(existing.body) != receipt.result_hash:
                outcomes.append("drift")
            else:
                outcomes.append(receipt.outcome)
            continue
        # Compare inside the same write transaction as the mutation, not at
        # the worker: a manager might edit the record while a batch is in flight.
        if existing is None and operation.before is not None:
            outcomes.append("drift")
        elif existing is None:
            db.add(
                CRMRow(crm="amo", kind=operation.kind, uid=uid, body=operation.record, origin=batch.job)
            )
            outcomes.append("created")
        elif existing.origin == batch.job:
            # Never overwrite a later human edit. Reconciliation checks current values.
            outcomes.append("created")
        elif existing.body == operation.record:
            outcomes.append("reused")
        elif operation.before is None or operation.before != fingerprint(existing.body):
            outcomes.append("drift")
        elif operation.mode == "update":
            # Only the segment is authorised. No names, relationships or history.
            if operation.kind == "deals" and "segment" in operation.record:
                existing.body = {**existing.body, "segment": operation.record["segment"]}
                outcomes.append("updated")
            else:
                outcomes.append("skipped")
        elif operation.mode == "manual":
            raise Failure(409, "destination-changed-after-preview")
        else:
            outcomes.append("skipped")
        # A no-op is a durable decision, too. Otherwise replaying "reused"
        # after a human deletion could create a row nobody authorised.
        result = existing.body if existing else operation.record if outcomes[-1] == "created" else None
        db.add(
            DestinationReceipt(
                job=batch.job,
                kind=operation.kind,
                uid=uid,
                request_hash=fingerprint(operation.model_dump()),
                result_hash=fingerprint(result) if result is not None else "absent",
                outcome=outcomes[-1],
            )
        )
    return outcomes


class Gateway:
    def __init__(self, store: Store, remote: bool | None = None):
        self.store = store
        enabled = (
            os.getenv("SIMULATOR_NETWORK", "embedded")
            if remote is None
            else "compose"
            if remote
            else "embedded"
        )
        self.urls = {
            "compose": {"bitrix": "http://bitrix:8000", "amo": "http://amo:8000"},
            "loopback": {"bitrix": "http://127.0.0.1:8723", "amo": "http://127.0.0.1:8724"},
            "embedded": {},
        }[enabled]

    def request(self, crm: str, route: str, payload: Payload | None = None):
        try:
            response = httpx.request(
                "GET" if payload is None else "POST",
                self.urls[crm] + route,
                json=payload,
                timeout=5,
                trust_env=False,
            )
            if response.status_code >= 400:
                raise Failure(response.status_code, "simulator-error")
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise Failure(503, "uncertain-transport") from exc

    def read(self, crm: str) -> Payload:
        if self.urls:
            return self.request(crm, "/snapshot")
        with self.store.sessions() as db:
            return records(db, crm)

    def send(self, batch: Batch) -> list[str]:
        if self.urls:
            return self.request("amo", "/batch", batch.model_dump())
        with self.store.write() as db:
            return apply(db, batch)


def make_simulator() -> FastAPI:
    role = os.environ["CRM_SIM"]
    if role not in {"bitrix", "amo"}:
        raise RuntimeError("Unknown CRM simulator")
    app = FastAPI(title=f"{role} | Simulator")
    store = Store()

    @app.get("/snapshot")
    def snapshot() -> Payload:
        with store.sessions() as db:
            return records(db, role)

    if role == "amo":

        @app.post("/batch")
        def receive(batch: Batch) -> list[str]:
            try:
                with store.write() as db:
                    return apply(db, batch)
            except Failure as exc:
                raise HTTPException(exc.code, exc.detail) from exc

    return app
