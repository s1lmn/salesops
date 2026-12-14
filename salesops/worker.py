"""Redis is a wake-up channel, not the source of truth. One active writer per lab."""

import os
import random
from collections.abc import Callable
from threading import Event, Thread
from time import monotonic, sleep, time

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select

from .db import Store, audit
from .migration import find_job, reconcile
from .models import Connection, CRMRow, Duplicate, IDMap, Job, MigrationItem
from .simulator import Batch, Failure, Gateway, Operation, fingerprint

CHANNEL = "salesops:v1:jobs"
LEASE = 90
TIMEOUT = 120
MAX_RETRIES = 3


def redis_client() -> Redis | None:
    url = os.getenv("REDIS_URL")
    return Redis.from_url(url, socket_timeout=3, socket_connect_timeout=2) if url else None


def notify() -> None:
    client = redis_client()
    if client:
        try:
            client.lpush(CHANNEL, "wake")
            client.ltrim(CHANNEL, 0, 24)
        except RedisError:
            pass  # DB sweep recovers a lost signal.


class Worker:
    def __init__(
        self, store: Store, gateway: Gateway | None = None, delay: Callable[[float], None] = sleep
    ):
        self.store = store
        self.gateway = gateway or Gateway(store)
        self.delay = delay
        self.stop = Event()
        self.thread = Thread(target=self.serve, daemon=True)

    def claim(self) -> tuple[str, int] | None:
        with self.store.write() as db:
            active = db.scalar(select(Job).where(Job.status.in_(("running", "retrying"))))
            if active and time() - active.updated < LEASE:
                return None
            job = active or db.scalar(select(Job).filter_by(status="queued").order_by(Job.updated))
            if not job:
                return None
            job.status = "running"
            job.attempt += 1
            job.updated = time()
            job.last_error = None
            audit(db, "worker", "migration.claimed", job.id)
            return job.id, job.attempt

    def mark(self, uid: str, attempt: int, status: str, error: str | None = None):
        with self.store.write() as db:
            job = find_job(db, uid)
            if job.attempt != attempt:
                return
            job.status = status
            job.updated = time()
            job.last_error = error
            if error == "401 authorization-expired":
                conn = db.get(Connection, "amo")
                assert conn
                conn.state = "expired"
            audit(db, "worker", "migration." + status + (":" + error if error else ""), uid)

    def batch(self, uid: str, attempt: int) -> bool:
        with self.store.sessions() as db:
            job = find_job(db, uid)
            if job.attempt != attempt:
                return False
            if job.cancel:
                self.mark(uid, attempt, "cancelled")
                return False
            start = job.checkpoint
            limit = min(job.total, start + 40)
            midpoint = (job.total + 1) // 2
            fault = job.fault if not job.fault_seen else "none"
            if fault == "half" and start < midpoint:
                limit = min(limit, midpoint)
            items = db.scalars(
                select(MigrationItem)
                .where(MigrationItem.job == uid, MigrationItem.seq > start, MigrationItem.seq <= limit)
                .order_by(MigrationItem.seq)
            ).all()
            decisions = {
                d.left: d.decision
                for d in db.scalars(select(Duplicate).filter_by(job=uid, reason="target"))
            }
        if fault != "none" and (fault != "half" or start == midpoint):
            with self.store.write() as db:
                current = find_job(db, uid)
                if current.attempt != attempt or current.fault_seen:
                    return False
                current.fault_seen = True
                if fault == "edit":
                    # Deliberately separate transaction, scoped to a synthetic deal only.
                    key = "bitrix:deals:d001"
                    deal = db.get(CRMRow, ("amo", "deals", key))
                    if deal and current.preview["_before"].get(key) == fingerprint(deal.body):
                        old = deal.body.get("segment")
                        changed = "VIP" if old != "VIP" else "VIP+"
                        deal.body = {**deal.body, "segment": changed}
                audit(db, "worker", "simulator." + fault, uid)
            if fault == "half":
                self.mark(uid, attempt, "paused", "checkpoint-50%")
                return False
            if fault == "401":
                raise Failure(401, "authorization-expired")
            if fault == "429":
                raise Failure(429, "retry-after", 1)
        if not items:
            remote = self.gateway.read("amo")
            with self.store.write() as db:
                job = find_job(db, uid)
                if job.attempt != attempt:
                    return False
                report = reconcile(db, job, remote)
                job.report = report
                job.status = "completed" if report["clean"] else "review"
                job.updated = time()
                job.last_error = None
                audit(db, "worker", "migration." + job.status, uid)
            return False

        def mode(item: MigrationItem):
            decision = decisions.get(item.expected["id"])
            if decision == "keep_target":
                return "skip"
            if decision == "update_segment":
                return "update"
            return job.policy

        before = job.preview.get("_before")
        operations = [
            Operation(
                kind=item.kind,
                record=item.expected,
                mode=mode(item),
                before=before.get(item.expected["id"]) if before is not None else "unknown",
            )
            for item in items
        ]
        if fault == "partial":
            # Simulate a dropped reply after durable writes to part of a batch.
            self.gateway.send(Batch(job=uid, operations=operations[: max(1, len(items) // 2)]))
            raise Failure(503, "partial-write-reconcile")
        outcomes = self.gateway.send(Batch(job=uid, operations=operations))
        if len(outcomes) != len(items):
            raise Failure(503, "partial-reply")
        with self.store.write() as db:
            job = find_job(db, uid)
            if job.attempt != attempt or job.checkpoint != start:
                return False
            for item, outcome in zip(items, outcomes, strict=True):
                item.status = outcome
                db.add(item)
                db.add(
                    IDMap(
                        job=uid,
                        kind=item.kind,
                        source_id=item.source_id,
                        target_id=item.expected["id"],
                        outcome=outcome,
                    )
                )
            job.checkpoint = limit
            job.updated = time()
            job.status = "running"
        return True

    def tick(self) -> bool:
        claimed = self.claim()
        if not claimed:
            return False
        uid, attempt = claimed
        started = monotonic()
        failures = 0
        while not self.stop.is_set():
            try:
                if monotonic() - started >= TIMEOUT:
                    self.mark(uid, attempt, "failed", "time-limit")
                    break
                if not self.batch(uid, attempt):
                    break
                failures = 0
            except Failure as exc:
                error = f"{exc.code} {exc.detail}"
                if (
                    exc.code not in (429, 502, 503, 504)
                    or failures >= MAX_RETRIES
                    or exc.retry_after > 30
                ):
                    self.mark(uid, attempt, "failed", error)
                    break
                self.mark(uid, attempt, "retrying", error)
                self.delay(max(exc.retry_after, 0.2 * 2**failures) + random.uniform(0, 0.15))
                failures += 1
            except Exception as exc:
                # Type only: external messages can contain contact records or tokens.
                self.mark(uid, attempt, "failed", "internal:" + type(exc).__name__)
                break
        else:
            self.mark(uid, attempt, "paused", "worker-stopping")
        return True

    def serve(self):
        client = redis_client()
        while not self.stop.is_set():
            if self.tick():
                continue
            if client:
                try:
                    client.brpop(CHANNEL, timeout=1)
                    continue
                except RedisError:
                    pass
            self.stop.wait(0.3)


if __name__ == "__main__":
    store = Store()
    store.bootstrap()
    Worker(store).serve()
