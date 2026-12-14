"""Immutable previews, stable relation remapping and actual destination read-back."""

from collections import Counter
from time import time

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import audit, short_id, utcnow
from .fixtures import KINDS
from .imports import matches, parse_csv, phone
from .models import Connection, Duplicate, IDMap, Job, MigrationItem, Payload, Snapshot
from .schemas import Capture, Preview
from .simulator import Gateway, fingerprint

RELATIONS = {
    "pipeline": "pipelines",
    "stage": "stages",
    "owner": "users",
    "company": "companies",
    "contact": "contacts",
    "deal": "deals",
}


def capture(db: Session, gateway: Gateway, req: Capture) -> Payload:
    if req.source == "csv":
        rows, errors = parse_csv(req.csv)
    else:
        rows, errors = gateway.read(req.source), []
    snap = Snapshot(
        id=short_id(),
        created=utcnow(),
        source=req.source,
        destination=req.destination,
        body=rows,
        errors=errors,
    )
    db.add(snap)
    audit(db, "admin", "snapshot.created", snap.id)
    return {
        "id": snap.id,
        "source": req.source,
        "destination": req.destination,
        "counts": {k: len(v) for k, v in rows.items()},
        "errors": errors,
        "users": rows["users"],
        "stages": rows["stages"],
    }


def transform(kind: str, row: Payload, snap: Snapshot, req: Preview) -> Payload:
    def target(k: str, key: str) -> str:
        return f"{snap.source}:{k}:{key}"

    item = {**row, "id": target(kind, row["id"])}
    for field, ref_kind in RELATIONS.items():
        if field in row:
            ref = row[field]
            if field == "stage":
                ref = req.stage_mapping.get(ref, ref)
            if field == "owner":
                ref = req.user_mapping.get(ref, ref)
            item[field] = target(ref_kind, ref)
    if kind == "contacts":
        item["email"] = item["email"].strip().casefold()
        if item.get("phone"):
            number = phone(item["phone"], item.get("country") or None)
            if not number:
                item["raw_phone"] = item.pop("phone")
            else:
                item["phone"] = number
    if kind == "deals":
        item.pop("legacy_file", None)
        item.pop("uf_segment", None)
        if req.field_mapping.get("uf_segment") == "segment":
            item["segment"] = row["uf_segment"]
        item["history"] = [target("stages", req.stage_mapping.get(k, k)) for k in row["history"]]
    return item


def prepare(db: Session, gateway: Gateway, req: Preview) -> Payload:
    snap = db.get(Snapshot, req.snapshot_id)
    if not snap:
        raise HTTPException(404, "Снимок не найден")
    if req.field_mapping not in ({}, {"uf_segment": "segment"}):
        raise HTTPException(422, "Неподдерживаемое соответствие поля")
    for key, mapping in (("users", req.user_mapping), ("stages", req.stage_mapping)):
        keys = {r["id"] for r in snap.body[key]}
        if not set(mapping) <= keys or not set(mapping.values()) <= keys:
            raise HTTPException(422, "Неизвестный пользователь или этап")
        if key == "stages" and any(k.split("-")[0] != v.split("-")[0] for k, v in mapping.items()):
            raise HTTPException(422, "Этап другой воронки")
    if not any(snap.body.values()):
        raise HTTPException(422, "Нет валидных строк")
    before = gateway.read(snap.destination)
    target = {(kind, row["id"]): row for kind in KINDS for row in before[kind]}
    if req.fault == "edit" and (
        snap.source != "bitrix"
        or req.policy != "update"
        or not req.field_mapping
        or ("deals", "bitrix:deals:d001") not in target
    ):
        raise HTTPException(422, "Сначала перенесите сделки. Затем выберите обновление сегмента.")
    job_id = short_id()
    candidates = matches(snap.body["contacts"])
    planned: list[MigrationItem] = []
    unchanged = conflicts = unknown = 0
    before_hashes: dict[str, str] = {}
    for kind in KINDS:
        for row in snap.body[kind]:
            mapped = transform(kind, row, snap, req)
            expected = target.get((kind, mapped["id"]))
            if expected is not None:
                before_hashes[mapped["id"]] = fingerprint(expected)
                if expected != mapped:
                    conflicts += 1
                    if req.policy == "manual":
                        candidates.append(
                            {"left": mapped["id"], "right": row["id"], "reason": "target"}
                        )
                else:
                    unchanged += 1
            if mapped.get("raw_phone"):
                unknown += 1
            planned.append(
                MigrationItem(
                    job=job_id, seq=len(planned) + 1, kind=kind, source_id=row["id"], expected=mapped
                )
            )
    unsupported = {"legacy_file": sum(bool(d.get("legacy_file")) for d in snap.body["deals"])}
    if not req.field_mapping:
        unsupported["uf_segment"] = len(snap.body["deals"])
    preview = {
        "_before": before_hashes,
        "counts": {k: len(v) for k, v in snap.body.items()},
        "invalid": snap.errors,
        "unchanged": unchanged,
        "conflicts": conflicts,
        "new": len(planned) - conflicts - unchanged,
        "unsupported": unsupported,
        "unknown_phones": unknown,
        "matches": dict(Counter(pair["reason"] for pair in candidates)),
        "source": snap.source,
        "destination": snap.destination,
        "sample": [
            {
                "kind": kind,
                "from": snap.body[kind][0],
                "to": transform(kind, snap.body[kind][0], snap, req),
            }
            for kind in ("contacts", "deals", "tasks")
            if snap.body[kind]
        ],
    }
    for pair in candidates:
        db.add(Duplicate(job=job_id, id=short_id(), **pair))
    db.add_all(planned)
    job = Job(
        id=job_id,
        snapshot_id=snap.id,
        created=utcnow(),
        status="preview",
        field_mapping=req.field_mapping,
        stage_mapping=req.stage_mapping,
        user_mapping=req.user_mapping,
        policy=req.policy,
        fault=req.fault,
        preview=preview,
        total=len(planned),
        updated=time(),
    )
    db.add(job)
    audit(db, "admin", "migration.preview", job_id)
    db.flush()
    return describe(job)


def find_job(db: Session, job_id: str) -> Job:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Миграция не найдена")
    return job


def describe(job: Job) -> Payload:
    return {
        "id": job.id,
        "status": job.status,
        "created": job.created,
        "checkpoint": job.checkpoint,
        "total": job.total,
        "preview": {key: value for key, value in job.preview.items() if key != "_before"},
        "attempt": job.attempt,
        "error": job.last_error,
        "fault": job.fault,
        "policy": job.policy,
        "report": job.report,
        "cancel": job.cancel,
    }


def approve(db: Session, job_id: str) -> Payload:
    job = find_job(db, job_id)
    if job.status != "preview":
        raise HTTPException(409, "Нужен новый preview")
    if db.scalar(select(Duplicate).filter_by(job=job_id, reason="target", decision=None)):
        raise HTTPException(409, "Сначала разрешите конфликты с целевой CRM")
    job.status = "approved"
    audit(db, "admin", "migration.approved", job_id)
    return describe(job)


def queue(db: Session, job_id: str) -> Payload:
    job = find_job(db, job_id)
    if job.status == "preview":
        raise HTTPException(409, "Сначала подтвердите предпросмотр")
    if job.status in {"running", "queued", "retrying", "completed", "review"}:
        return describe(job)
    if job.status not in {"approved", "paused", "failed", "cancelled"}:
        raise HTTPException(409, "Недопустимый переход")
    conn = db.get(Connection, "amo")
    if conn and conn.state == "expired":
        raise HTTPException(409, "Сначала проверьте подключение amoCRM")
    job.status = "queued"
    job.cancel = False
    job.updated = time()
    audit(db, "admin", "migration.queued", job.id)
    return describe(job)


def cancel(db: Session, job_id: str) -> Payload:
    job = find_job(db, job_id)
    if job.status == "queued":
        job.status = "cancelled"
    elif job.status in {"running", "retrying"}:
        job.cancel = True
    else:
        raise HTTPException(409, "Задание уже остановлено")
    audit(db, "admin", "migration.cancel", job.id)
    return describe(job)


def decide(db: Session, uid: str, action: str, actor: str) -> Payload:
    pair = db.get(Duplicate, uid)
    if not pair:
        raise HTTPException(404, "Запись не найдена")
    if pair.decision and pair.decision != action:
        raise HTTPException(409, "Решение уже зафиксировано")
    if pair.reason == "target":
        if actor != "admin":
            raise HTTPException(403, "Только администратор")
        if (
            action not in {"keep_target", "update_segment"}
            or (action == "update_segment" and ":deals:" not in pair.left)
        ) or find_job(db, pair.job).status != "preview":
            raise HTTPException(409, "Нельзя менять согласованное задание")
    elif action != "separate":
        raise HTTPException(422, "Истории контактов нельзя сливать")
    pair.decision = action
    audit(db, actor, "duplicate." + action, uid)
    return {"id": uid, "decision": action}


def reconcile(db: Session, job: Job, remote: Payload) -> Payload:
    ids = {(m.kind, m.source_id): m for m in db.scalars(select(IDMap).filter_by(job=job.id))}
    actual = {(k, r["id"]): r for k, rows in remote.items() for r in rows}
    rows: Payload = {
        k: {
            "source": 0,
            "destination": 0,
            "missing": 0,
            "mismatched": 0,
            "skipped": 0,
            "verified": 0,
            "broken_links": 0,
        }
        for k in KINDS
    }
    errors = []
    links = 0
    for item in db.scalars(select(MigrationItem).filter_by(job=job.id).order_by(MigrationItem.seq)):
        row = rows[item.kind]
        row["source"] += 1
        ref = ids.get((item.kind, item.source_id))
        got = actual.get((item.kind, ref.target_id)) if ref else None
        reason = None
        if not got or not ref:
            row["missing"] += 1
            reason = "missing" if ref else "not-committed"
            if ref and ref.outcome == "drift":
                reason = "destination-deleted"
        else:
            row["destination"] += 1
            broken = 0
            for field, k in RELATIONS.items():
                if field in item.expected:
                    links += 1
                    if (k, got.get(field)) not in actual or got.get(field) != item.expected[field]:
                        broken += 1
            row["broken_links"] += broken
            if ref.outcome == "drift":
                row["mismatched"] += 1
                reason = "destination-changed"
            elif ref.outcome == "skipped":
                row["skipped"] += 1
                reason = "skipped"
            elif got != item.expected or broken:
                row["mismatched"] += 1
                reason = "mismatch"
            else:
                row["verified"] += 1
        if reason:
            errors.append({"kind": item.kind, "id": item.source_id, "reason": reason})
    totals = {key: sum(row[key] for row in rows.values()) for key in rows["deals"]}
    return {
        "job": job.id,
        "checked": utcnow(),
        "kinds": rows,
        "totals": totals,
        "links": links,
        "explained": sum(totals[k] for k in ("verified", "skipped", "missing", "mismatched")),
        "invalid": job.preview["invalid"],
        "issues": errors,
        "clean": not errors,
        "scope": "mapped rows, not all CRM records",
    }
