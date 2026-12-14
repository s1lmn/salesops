from collections import Counter
from datetime import UTC, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import audit, utcnow
from .fixtures import DEMO_NOW, MANAGERS, STAGE_KEYS, STAGES
from .models import SLA, Connection, CRMRow, Incident, Lead, Payload, Rule

MSK = timezone(timedelta(hours=3))


def deadline(start: datetime, config: Payload) -> datetime:
    """Accrue only open time. Holidays and closing boundaries are local to Moscow."""
    cursor = start.astimezone(MSK)
    left = timedelta(minutes=config["minutes"])
    for _ in range(370):
        anchor = cursor.replace(minute=0, second=0, microsecond=0)
        close = anchor.replace(hour=config["end"])
        if cursor.weekday() in config["days"] and cursor.date().isoformat() not in config["holidays"]:
            cursor = max(cursor, anchor.replace(hour=config["start"]))
            if cursor < close:
                if cursor + left <= close:
                    return (cursor + left).astimezone(UTC)
                left -= close - cursor
        cursor = (anchor + timedelta(days=1)).replace(hour=0)
    raise ValueError("No available work day")


def assign(rule: Rule, source: str) -> str | None:
    config = rule.config
    active = config["available"]
    eligible = [u for u in config["routes"].get(source, []) if u in active]
    key = source if eligible else "*"
    pool = eligible or active
    if not pool:
        return None
    index = rule.cursors.get(key, 0)
    rule.cursors = {**rule.cursors, key: index + 1}
    return pool[index % len(pool)]


def sync_lead(db: Session, lead: Lead, why: str) -> None:
    """The intake lab owns only the leads table of the source simulator."""
    if not db.get(CRMRow, ("bitrix", "leads", lead.external_id)):
        db.add(
            CRMRow(
                crm="bitrix",
                kind="leads",
                uid=lead.external_id,
                body={
                    "id": lead.external_id,
                    "external_id": lead.external_id,
                    "source": lead.source,
                    "owner": lead.manager,
                },
                origin=why,
            )
        )


def intake(
    db: Session,
    external_id: str,
    title: str,
    source: str,
    consent: bool,
    actor: str,
    now: datetime = DEMO_NOW,
) -> Payload:
    old = db.get(Lead, external_id)
    if old:
        if (old.title, old.source, old.consent) != (title, source, consent):
            raise HTTPException(409, "Этот external_id уже использован для другого события")
        return {"id": external_id, "created": False, "manager": old.manager}
    if not consent:
        raise HTTPException(422, "Требуется согласие. Событие не сохранено")
    rule = db.get(Rule, 1)
    assert rule
    lead = Lead(
        external_id=external_id,
        title=title,
        source=source,
        consent=consent,
        manager=assign(rule, source),
        arrived=now.isoformat(),
        received=now.isoformat(),
        replied=None,
    )
    db.add(lead)
    db.add(
        SLA(
            external_id=external_id,
            deadline=deadline(now, rule.config).isoformat(),
            reminder=None,
            task=None,
        )
    )
    sync_lead(db, lead, "intake")
    audit(db, actor, "inbox." + source)
    return {"id": external_id, "created": True, "manager": lead.manager}


def check_sla(db: Session, now: datetime = DEMO_NOW) -> None:
    for _lead, clock in db.execute(
        select(Lead, SLA).join(SLA, Lead.external_id == SLA.external_id).where(Lead.replied.is_(None))
    ):
        due = datetime.fromisoformat(clock.deadline)
        if now >= due - timedelta(minutes=10) and not clock.reminder:
            clock.reminder = now.isoformat()
            audit(db, "clock", "sla.reminder")
        if now > due and not clock.task:
            clock.task = "Связаться с заявителем"
            audit(db, "clock", "sla.overdue")


def inbox(db: Session, now: datetime = DEMO_NOW) -> list[Payload]:
    result = []
    rows = db.execute(
        select(Lead, SLA)
        .join(SLA, Lead.external_id == SLA.external_id)
        .order_by(Lead.arrived.desc(), Lead.external_id.desc())
    )
    for lead, clock in rows:
        replied = datetime.fromisoformat(lead.replied) if lead.replied else None
        due = datetime.fromisoformat(clock.deadline)
        result.append(
            {
                "id": lead.external_id,
                "title": lead.title,
                "source": lead.source,
                "consent": lead.consent,
                "manager": lead.manager,
                "arrived": lead.arrived,
                "received": lead.received,
                "replied": lead.replied,
                "deadline": clock.deadline,
                "breached": (replied or now) > due,
                "task": clock.task if not replied else None,
                "reminder": clock.reminder,
            }
        )
    return result


def scan(db: Session) -> list[Payload]:
    leads = db.scalars(select(Lead).order_by(Lead.external_id)).all()
    seen = Counter(
        r.body.get("external_id")
        for r in db.scalars(select(CRMRow).filter_by(crm="bitrix", kind="leads"))
    )
    current: list[tuple[str, str, str]] = []
    for lead in leads:
        key = lead.external_id
        if not seen[key]:
            current.append(("missing", key, "Нет записи в источнике"))
        if seen[key] > 1:
            current.append(("duplicate", key, f"Записей с этим external_id: {seen[key]}"))
        lag = int(
            (
                datetime.fromisoformat(lead.arrived) - datetime.fromisoformat(lead.received)
            ).total_seconds()
        )
        if lag > 300:
            current.append(("lag", key, f"Задержка webhook: {lag} с"))
    for connection in db.scalars(select(Connection)):
        if connection.state == "expired":
            current.append(("token", connection.id, "Повторите авторизацию"))
    active = {f"{kind}:{ref}": (kind, ref, desc) for kind, ref, desc in current}
    existing = {x.key: x for x in db.scalars(select(Incident))}
    for key, item in existing.items():
        if key not in active and not item.resolved:
            item.resolved = utcnow()
    for key, (kind, ref, desc) in active.items():
        if key not in existing:
            db.add(Incident(key=key, kind=kind, reference=ref, description=desc))
        elif existing[key].resolved:
            existing[key].resolved = None
    return [{"key": key, "kind": v[0], "ref": v[1], "description": v[2]} for key, v in active.items()]


def recover(db: Session, key: str, actor: str) -> Payload:
    lead = db.get(Lead, key)
    if not lead or not lead.consent:
        raise HTTPException(404, "Нет разрешённой заявки")
    if not any(i["kind"] == "missing" and i["ref"] == key for i in scan(db)):
        return {"id": key, "created": False}
    sync_lead(db, lead, "recovery")
    db.flush()
    scan(db)
    audit(db, actor, "lead.restored")
    return {"id": key, "created": True}


def deals(db: Session) -> list[Payload]:
    return [
        r.body
        for r in db.scalars(select(CRMRow).filter_by(crm="bitrix", kind="deals").order_by(CRMRow.uid))
    ]


def analytics(
    db: Session, cohort: str = "all", pipeline: str = "all", now: datetime = DEMO_NOW
) -> Payload:
    all_deals = deals(db)
    items = [
        r
        for r in all_deals
        if (cohort == "all" or r["created"].startswith(cohort))
        and (pipeline == "all" or r["pipeline"] == pipeline)
    ]
    stages = []
    last = len(items)
    for i, key in enumerate(STAGE_KEYS):
        reached = sum(any(step.endswith("-" + key) for step in d["history"]) for d in items)
        current = [d for d in items if d["stage"].endswith("-" + key)]
        stages.append(
            {
                "id": key,
                "name": STAGES[i],
                "count": len(current),
                "reached": reached,
                "value": sum(x["amount"] for x in current),
                "conversion": round(100 * reached / last, 1) if i in (1, 2, 3) and last else None,
            }
        )
        last = reached
    leads = inbox(db, now)
    complete = [lead for lead in leads if lead["replied"]]
    return {
        "cohorts": sorted({r["created"][:7] for r in all_deals}, reverse=True),
        "deals": len(items),
        "booked": stages[3]["value"],
        "won": stages[3]["count"],
        "stages": stages,
        "losses": dict(Counter(d["loss"] for d in items if d["loss"])),
        "sla": {
            "total": len(leads),
            "open": len(leads) - len(complete),
            "late": sum(lead["breached"] and not lead["replied"] for lead in leads),
            "answered": len(complete),
            "within": sum(not lead["breached"] for lead in complete),
            "unassigned": sum(not lead["manager"] for lead in leads),
        },
        "time": now.isoformat(),
        "users": MANAGERS,
    }


def lab_now(db: Session) -> datetime:
    from .models import LabClock

    clock = db.get(LabClock, 1)
    assert clock
    return datetime.fromisoformat(clock.now)


def advance(db: Session, minutes: int, actor: str) -> Payload:
    from .models import LabClock

    clock = db.get(LabClock, 1)
    assert clock
    now = lab_now(db) + timedelta(minutes=minutes)
    clock.now = now.isoformat()
    check_sla(db, now)
    audit(db, actor, "clock.advanced", str(minutes))
    return {"time": clock.now}
