"""All values are invented. Telephone examples use the NANP 555-0100..0199 block."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from .db import AUTH, audit
from .models import SLA, Account, Connection, CRMRow, Lead, Payload, Rule, Template

DEMO_NOW = datetime(2026, 12, 14, 9, 30, tzinfo=UTC)
ROLES = ("admin", "manager", "operator", "viewer")
NAMES = ("Лев", "София", "Олег", "Ирина", "Лилия", "Михаил", "Данияр", "Илья", "Даша", "Роман")
PIPELINES = ("Внедрение", "Консалтинг", "Поддержка")
STAGES = ("Запрос", "Анализ", "Предложение", "Успех", "Отказ")
SOURCES = ("site", "webhook", "telegram", "phone")
PRODUCTS = (
    "Аудит процессов",
    "Запуск отдела продаж",
    "Аналитика заявок",
    "Настройка CRM",
    "Обучение команды",
    "Сопровождение",
)
LINES = (
    "Диагностика процесса",
    "Схема данных",
    "Настройка ролей",
    "Импорт данных",
    "Настройка воронки",
    "Дашборд",
    "Сверка записей",
    "Обучение",
    "Инструкция",
    "Сопровождение",
)
STAGE_KEYS = ("new", "review", "offer", "won", "lost")
MANAGERS = {f"u{i + 1}": name for i, name in enumerate(NAMES)}
DEFAULT_RULES: Payload = {
    "minutes": 45,
    "start": 9,
    "end": 18,
    "days": [0, 1, 2, 3, 4],
    "holidays": ["2027-01-01"],
    "available": list(MANAGERS)[:8],
    "routes": {"telegram": ["u2", "u5"]},
}
KINDS = ("users", "pipelines", "stages", "companies", "contacts", "deals", "tasks")


def fixture() -> Payload:
    data: Payload = {kind: [] for kind in KINDS}
    for key, name in MANAGERS.items():
        data["users"].append({"id": key, "name": name})
    for i, title in enumerate(PIPELINES, 1):
        data["pipelines"].append({"id": f"p{i}", "title": title})
        for j, key in enumerate(STAGE_KEYS):
            data["stages"].append(
                {"id": f"p{i}-{key}", "title": STAGES[j], "pipeline": f"p{i}", "code": key}
            )
    for i in range(1, 61):
        data["companies"].append({"id": f"org{i}", "title": f"Студия {i:02}"})
    for i in range(1, 501):
        person = i if i <= 480 else i - 480
        region = (202, 212, 312, 415, 617)[(person - 1) // 100]
        number = 100 + (person + 9) % 100
        if i == 400:
            number = 108  # two distinct people share one phone
        data["contacts"].append(
            {
                "id": f"c{i:03}",
                "name": f"{NAMES[person % 10]} · {person:03}",
                "email": f"person{person}@example.invalid"
                if i <= 480
                else f" PERSON{person}@EXAMPLE.INVALID ",
                "phone": f"+1 ({region}) 555-0{number:03}",
                "company": f"org{1 + person % 60}",
                "history": [f"note-{i}"],
            }
        )
    for i in range(1, 301):
        p = f"p{(i - 1) % 3 + 1}"
        rank = (i * 11 + i // 3) % 20
        phase = 0 if rank < 4 else 1 if rank < 9 else 2 if rank < 13 else 3 if rank < 17 else 4
        step = STAGE_KEYS[phase]
        previous = phase if phase < 4 else i % 3
        history = [f"{p}-{s}" for s in STAGE_KEYS[: min(previous + 1, 4)]]
        if phase == 4:
            history.append(f"{p}-lost")
        contact = 1 + (i * 47) % 500
        data["deals"].append(
            {
                "id": f"d{i:03}",
                "title": f"{PRODUCTS[i % 6]} · {i:03}",
                "amount": (10 + (i * 7) % 120) * 1000,
                "owner": f"u{i % 10 + 1}",
                "stage": f"{p}-{step}",
                "pipeline": p,
                "contact": f"c{contact:03}",
                "company": f"org{1 + ((contact - 1) % 480 + 1) % 60}",
                "created": (DEMO_NOW - timedelta(days=i % 89)).isoformat(),
                "history": history,
                "loss": ("Цена", "Нет ответа", "Сроки", "Выбран другой")[(i // 3) % 4]
                if phase == 4
                else None,
                "uf_segment": "B2B" if i % 2 else "SMB",
                "legacy_file": f"legacy-{i}.zip" if i % 10 == 0 else None,
            }
        )
    for i in range(1, 101):
        data["tasks"].append(
            {
                "id": f"t{i}",
                "title": f"Контрольный звонок · {i:03}",
                "deal": f"d{i * 3:03}",
                "owner": f"u{i % 10 + 1}",
            }
        )
    return data


def seed(db: Session) -> None:
    from .ops import deadline

    for role in ROLES:
        db.add(Account(role=role, password_hash=AUTH.hash(f"{role}-demo")))
    for key, label in (("bitrix", "Битрикс24"), ("amo", "amoCRM"), ("csv", "CSV · контакты")):
        db.add(Connection(id=key, label=label))
    for kind, records in fixture().items():
        db.add_all(
            CRMRow(crm="bitrix", kind=kind, uid=row["id"], body=row, origin="fixture")
            for row in records
        )
    db.add(Rule(id=1, config=DEFAULT_RULES, cursors={}))
    db.add(
        Template(
            key="main",
            seller="Студия «Север»",
            details="ИНН 0000000000 · demo@example.invalid · Демо-реквизиты",
            heading="Коммерческое предложение",
            footer="Для {{ buyer }} · Срок действия 14 дней · Без НДС · Демо, не для оплаты",
        )
    )
    for i in range(1, 51):
        key = f"L-{i:04}"
        arrived = DEMO_NOW - timedelta(minutes=(50 - i) * 14)
        received = arrived - timedelta(seconds=870 if i == 23 else 3)
        answered = i <= 40
        reply = arrived + timedelta(minutes=8 + i % 50) if answered else None
        lead = Lead(
            external_id=key,
            title=f"{PRODUCTS[(i - 1) % 6]} · {i:02}",
            source=SOURCES[i % 4],
            consent=True,
            manager=f"u{i % 8 + 1}",
            received=received.isoformat(),
            arrived=arrived.isoformat(),
            replied=reply.isoformat() if reply else None,
        )
        db.add(lead)
        db.add(
            SLA(
                external_id=key,
                deadline=deadline(arrived, DEFAULT_RULES).isoformat(),
                reminder=None,
                task=None,
            )
        )
        if i not in {4, 11, 29, 38, 47}:
            db.add(
                CRMRow(
                    crm="bitrix",
                    kind="leads",
                    uid=key,
                    body={"id": key, "external_id": key, "source": lead.source, "owner": lead.manager},
                    origin="fixture",
                )
            )
    audit(db, "system", "demo.initialized")
