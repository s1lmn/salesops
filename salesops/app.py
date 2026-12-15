"""FastAPI application for a single, synthetic, loopback-only workspace."""

import hashlib
import json
import os
import secrets
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
from time import monotonic, time
from typing import Literal

from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select

from . import documents, migration, ops
from .db import AUTH, WORKSPACE, Store, audit, utcnow
from .fixtures import LINES, PIPELINES
from .imports import export_csv
from .models import (
    Account,
    Audit,
    Connection,
    CRMRow,
    Duplicate,
    IDMap,
    Job,
    Lead,
    Proposal,
    Rule,
    SessionKey,
    Template,
)
from .schemas import (
    Advance,
    Approval,
    Capture,
    DocInput,
    Intake,
    Move,
    Preview,
    Resolve,
    Rules,
    SignIn,
    TelegramEvent,
)
from .simulator import Failure, Gateway
from .worker import Worker, notify

COOKIE = "so_session"
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def authorized(*roles: str):
    def auth(request: Request) -> str:
        session = getattr(request.state, "session", None)
        if not session:
            raise HTTPException(401, "Войдите в рабочую область")
        if roles and session.role not in roles:
            raise HTTPException(403, "Недостаточно прав")
        return session.role

    return Depends(auth)


signed = authorized()
admin = authorized("admin")
staff = authorized("admin", "operator", "manager")
supervisor = authorized("admin", "manager")


def create_app(store: Store | None = None, run_worker: bool | None = None) -> FastAPI:
    repo = store or Store()
    gateway = Gateway(repo)
    worker = Worker(repo, gateway)
    embedded = not os.getenv("REDIS_URL") if run_worker is None else run_worker
    allowed_origins = set(
        os.getenv(
            "WEB_ORIGINS",
            "http://localhost:3722,http://127.0.0.1:3722,http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
    )
    limits: dict[tuple[str, bool], deque[float]] = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        repo.bootstrap()
        with repo.write() as db:
            ops.check_sla(db, ops.lab_now(db))
            ops.scan(db)
        if embedded:
            worker.thread.start()
        yield
        if embedded:
            worker.stop.set()
            worker.thread.join(timeout=6)
        repo.engine.dispose()

    app = FastAPI(title="SalesOps · Local lab", version="1.0.0", lifespan=lifespan)
    app.state.worker = worker

    @app.middleware("http")
    async def protect(request: Request, call_next):
        login = request.url.path == "/auth/login"
        mutating = request.method in MUTATING
        if (
            request.headers.get("x-workspace", WORKSPACE) != WORKSPACE
            or request.query_params.get("workspace", WORKSPACE) != WORKSPACE
        ):
            return JSONResponse({"detail": "Чужая рабочая область"}, 403)
        ip = request.client.host if request.client else "local"
        attempts = limits[(ip, login)]
        now = monotonic()
        while attempts and attempts[0] < now - 60:
            attempts.popleft()
        if len(attempts) >= (16 if login else 500):
            return JSONResponse(
                {"detail": "Лимит запросов. Повторите через минуту"}, 429, headers={"Retry-After": "60"}
            )
        attempts.append(now)
        if mutating:
            length = request.headers.get("content-length", "")
            if (
                not length.isdigit()
                or len(length) > 8
                or int(length) > 512000
                or request.headers.get("transfer-encoding")
            ):
                return JSONResponse({"detail": "Максимум 512 КБ; нужен Content-Length"}, 413)
            origin = request.headers.get("origin")
            if (
                (origin and origin not in allowed_origins)
                or request.headers.get("sec-fetch-site") == "cross-site"
                or request.headers.get("x-salesops") != "local"
            ):
                return JSONResponse({"detail": "Проверка источника не пройдена"}, 403)
            if int(length) > 0 and not request.headers.get("content-type", "").startswith(
                "application/json"
            ):
                return JSONResponse({"detail": "Используйте JSON"}, 415)
        raw = request.cookies.get(COOKIE)
        if raw and not login:
            with repo.sessions() as db:
                session = db.get(SessionKey, digest(raw))
                if session and session.expires > time():
                    request.state.session = session
                    if mutating and not secrets.compare_digest(
                        request.headers.get("x-csrf-token", ""), session.csrf
                    ):
                        return JSONResponse({"detail": "CSRF: обновите страницу"}, 403)
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "SAMEORIGIN",
            }
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, error: RequestValidationError):
        return JSONResponse(
            {
                "detail": "Проверьте поля: "
                + ", ".join(".".join(map(str, e["loc"])) for e in error.errors()[:6])
            },
            422,
        )

    @app.exception_handler(Failure)
    async def remote_error(request, error: Failure):
        return JSONResponse({"detail": error.detail}, error.code)

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": "synthetic", "worker": "embedded" if embedded else "redis"}

    @app.post("/auth/login")
    def sign_in(body: SignIn, response: Response, request: Request):
        with repo.sessions() as db:
            account = db.get(Account, body.role)
            try:
                if not account or not AUTH.verify(account.password_hash, body.password):
                    raise HTTPException(401, "Неверный пароль")
            except VerifyMismatchError:
                raise HTTPException(401, "Неверный пароль") from None
        raw = secrets.token_urlsafe(32)
        csrf = secrets.token_hex(24)
        with repo.write() as db:
            db.execute(
                delete(SessionKey).where(
                    (SessionKey.expires < int(time()))
                    | (SessionKey.digest == digest(request.cookies.get(COOKIE, "")))
                )
            )
            db.add(
                SessionKey(digest=digest(raw), csrf=csrf, role=body.role, expires=int(time()) + 3600)
            )
            audit(db, body.role, "auth.login")
        response.set_cookie(
            COOKIE,
            raw,
            httponly=True,
            secure=os.getenv("SECURE_COOKIES") == "1",
            samesite="strict",
            max_age=3600,
        )
        return {"role": body.role, "csrf": csrf, "workspace": WORKSPACE}

    @app.get("/auth/session")
    def current(request: Request):
        if not getattr(request.state, "session", None):
            return None
        return {
            "role": request.state.session.role,
            "csrf": request.state.session.csrf,
            "workspace": WORKSPACE,
        }

    @app.post("/auth/logout")
    def sign_out(request: Request, response: Response, role: str = signed):
        with repo.write() as db:
            db.execute(delete(SessionKey).filter_by(digest=request.state.session.digest))
            audit(db, role, "auth.logout")
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/connections")
    def connections(role: str = admin):
        with repo.sessions() as db:
            return [
                {
                    "id": c.id,
                    "name": c.label,
                    "state": c.state,
                    "checked": c.checked,
                    "mode": "Simulator" if c.id != "csv" else "Local real",
                }
                for c in db.scalars(select(Connection).order_by(Connection.id))
            ]

    @app.post("/connections/{id}/test")
    def test_connection(id: str, role: str = admin):
        if id not in {"bitrix", "amo", "csv"}:
            raise HTTPException(404, "Источник не найден")
        counts = {k: len(rows) for k, rows in gateway.read(id).items()} if id != "csv" else {}
        with repo.write() as db:
            conn = db.get(Connection, id)
            assert conn
            conn.state = "ready"
            conn.checked = utcnow()
            audit(db, role, "connection.test", id)
        return {"ok": True, "counts": counts, "checked": conn.checked}

    @app.post("/migrations/snapshot")
    def snapshot(req: Capture, role: str = admin):
        with repo.write() as db:
            return migration.capture(db, gateway, req)

    @app.post("/migrations/preview")
    def preview(req: Preview, role: str = admin):
        with repo.write() as db:
            return migration.prepare(db, gateway, req)

    @app.get("/migrations")
    def jobs(role: str = admin):
        with repo.sessions() as db:
            return [
                migration.describe(j)
                for j in db.scalars(select(Job).order_by(Job.created.desc()).limit(20))
            ]

    @app.get("/migrations/{id}")
    def job(id: str, role: str = admin):
        with repo.sessions() as db:
            return migration.describe(migration.find_job(db, id))

    @app.post("/migrations/{id}/approve")
    def approve(id: str, req: Approval, role: str = admin):
        with repo.write() as db:
            return migration.approve(db, id)

    @app.post("/migrations/{id}/execute")
    def execute(id: str, role: str = admin):
        with repo.write() as db:
            result = migration.queue(db, id)
        if not embedded and result["status"] == "queued":
            notify()
        return result

    @app.post("/migrations/{id}/cancel")
    def cancel(id: str, role: str = admin):
        with repo.write() as db:
            return migration.cancel(db, id)

    @app.get("/migrations/{id}/reconciliation")
    def reconciliation(id: str, role: str = admin):
        with repo.sessions() as db:
            return migration.reconcile(db, migration.find_job(db, id), gateway.read("amo"))

    @app.get("/migrations/{id}/recovery")
    def recovery(id: str, role: str = admin):
        with repo.sessions() as db:
            migration.find_job(db, id)
            items = [
                {"kind": m.kind, "from": m.source_id, "to": m.target_id, "outcome": m.outcome}
                for m in db.scalars(select(IDMap).filter_by(job=id))
            ]
            return {
                "read_only": True,
                "instructions": "Проверьте origin и последующие изменения вручную; автоматического удаления нет.",
                "items": items,
            }

    @app.get("/duplicates/open")
    def open_pairs(role: str = staff):
        with repo.sessions() as db:
            recent = db.scalars(
                select(Duplicate)
                .where(Duplicate.decision.is_(None), Duplicate.reason != "target")
                .order_by(Duplicate.reason.desc(), Duplicate.job, Duplicate.right)
                .limit(100)
            )
            return [
                {
                    "id": p.id,
                    "left": p.left,
                    "right": p.right,
                    "reason": p.reason,
                    "decision": None,
                    "job": p.job,
                }
                for p in recent
            ]

    @app.get("/duplicates")
    def duplicates(job: str, role: str = staff):
        with repo.sessions() as db:
            snap = migration.find_job(db, job)
            pairs = db.scalars(
                select(Duplicate)
                .filter_by(job=snap.id)
                .order_by(Duplicate.reason.desc(), Duplicate.right)
            )
            return [
                {
                    "id": d.id,
                    "left": d.left,
                    "right": d.right,
                    "reason": d.reason,
                    "decision": d.decision,
                }
                for d in pairs
            ]

    @app.get("/duplicates/{id}/compare")
    def compare(id: str, role: str = staff):
        from .models import Snapshot

        with repo.sessions() as db:
            pair = db.get(Duplicate, id)
            if not pair or pair.reason == "target":
                raise HTTPException(404, "Нет пары контактов")
            job = migration.find_job(db, pair.job)
            snap = db.get(Snapshot, job.snapshot_id)
            assert snap
            subset = [
                {k: r.get(k) for k in ("id", "name", "email", "phone", "country")}
                | {"history": len(r.get("history", []))}
                for r in snap.body["contacts"]
                if r["id"] in {pair.left, pair.right}
            ]
            return subset

    @app.post("/duplicates/{id}/resolve")
    def resolve(id: str, req: Resolve, role: str = staff):
        with repo.write() as db:
            return migration.decide(db, id, req.decision, role)

    @app.post("/demo/advance")
    def advance(req: Advance, role: str = supervisor):
        with repo.write() as db:
            return ops.advance(db, req.minutes, role)

    @app.post("/inbox/telegram")
    def telegram(req: TelegramEvent, role: str = staff):
        """Synthetic, opt-in subset of a Telegram Update. No real bot token or chat ID."""
        with repo.write() as db:
            return ops.intake(
                db,
                "tg-" + str(req.update_id),
                "Запрос из Telegram",
                "telegram",
                req.consent,
                role,
                ops.lab_now(db),
            )

    @app.get("/inbox")
    def inbox(role: str = staff):
        with repo.sessions() as db:
            return ops.inbox(db, ops.lab_now(db))

    @app.post("/inbox/events")
    def event(req: Intake, role: str = staff):
        if req.source == "telegram" and not req.telegram_start:
            raise HTTPException(422, "Сначала нужен opt-in /start")
        with repo.write() as db:
            return ops.intake(
                db, req.external_id, req.title, req.source, req.consent, role, ops.lab_now(db)
            )

    @app.post("/inbox/{id}/respond")
    def reply(id: str, role: str = staff):
        with repo.write() as db:
            lead = db.get(Lead, id)
            if not lead:
                raise HTTPException(404, "Заявка не найдена")
            if not lead.replied:
                lead.replied = ops.lab_now(db).isoformat()
                audit(db, role, "inbox.response-recorded")
            return {"id": id, "replied": lead.replied, "delivered": False}

    @app.get("/rules")
    def rules(role: str = supervisor):
        with repo.sessions() as db:
            rule = db.get(Rule, 1)
            assert rule
            return rule.config

    @app.put("/rules")
    def update_rules(req: Rules, role: str = supervisor):
        with repo.write() as db:
            rule = db.get(Rule, 1)
            assert rule
            rule.config = req.model_dump(mode="json")
            rule.cursors = {}
            audit(db, role, "rules.updated")
            return rule.config

    @app.get("/incidents")
    def incidents(role: str = staff):
        with repo.write() as db:
            return ops.scan(db)

    @app.post("/incidents/{id}/recover")
    def recover(id: str, req: Approval, role: str = staff):
        with repo.write() as db:
            return ops.recover(db, id, role)

    @app.get("/audit")
    def audit_log(role: str = staff):
        with repo.sessions() as db:
            return [
                {"action": r.event, "at": r.moment, "role": r.actor, "ref": r.reference}
                for r in db.scalars(select(Audit).order_by(Audit.id.desc()).limit(60))
            ]

    @app.get("/deals")
    def kanban(role: str = staff):
        with repo.sessions() as db:
            return ops.deals(db)

    @app.patch("/deals/{id}")
    def move(id: str, req: Move, role: str = staff):
        with repo.write() as db:
            deal = db.get(CRMRow, ("bitrix", "deals", id))
            if not deal:
                raise HTTPException(404, "Сделка не найдена")
            if req.stage == "lost" and req.loss is None:
                raise HTTPException(422, "Укажите причину потери")
            key = deal.body["pipeline"] + "-" + req.stage
            if key != deal.body["stage"]:
                deal.body = {
                    **deal.body,
                    "stage": key,
                    "loss": req.loss if req.stage == "lost" else None,
                    "history": [*deal.body["history"], key],
                }
                audit(db, role, "deal.moved", id)
            return deal.body

    @app.get("/analytics")
    def analytics(
        cohort: str = Query("all", pattern="^(all|[0-9]{4}-[0-9]{2})$"),
        pipeline: Literal["all", "p1", "p2", "p3"] = "all",
        role: str = signed,
    ):
        with repo.write() as db:
            result = ops.analytics(db, cohort, pipeline, ops.lab_now(db))
            if role == "viewer":
                result.pop("users", None)
            result["pipelines"] = PIPELINES
            result["incidents"] = dict(Counter(i["kind"] for i in ops.scan(db)))
            result["migrated"] = sum(
                1 for _ in db.scalars(select(CRMRow).filter_by(crm="amo", kind="deals"))
            )
            return result

    @app.get("/documents/template")
    def template(role: str = staff):
        with repo.sessions() as db:
            tpl = db.get(Template, "main")
            assert tpl
            return {
                "seller": tpl.seller,
                "details": tpl.details,
                "title": tpl.heading,
                "lines": [
                    {"title": t, "qty": 1, "price": (i + 2) * 100000} for i, t in enumerate(LINES)
                ],
            }

    @app.post("/documents/preview")
    def proposal(req: DocInput, role: str = staff):
        with repo.write() as db:
            return documents.prepare(db, req, role)

    @app.get("/documents/{id}/file")
    def download(id: str, format: Literal["pdf", "docx", "eml"] = "pdf", role: str = staff):
        with repo.write() as db:
            record = db.get(Proposal, id)
            tpl = db.get(Template, "main")
            if not record or not tpl:
                raise HTTPException(404, "Документ не найден")
            if format == "eml":
                lead = db.get(Lead, record.lead)
                if not lead or not lead.consent:
                    raise HTTPException(409, "Нет согласия на контакт")
            audit(db, role, "proposal." + format, id)
        if format == "eml":
            return Response(
                documents.draft(record, tpl),
                media_type="message/rfc822",
                headers={"Content-Disposition": f'attachment; filename="salesops-{id}.eml"'},
            )
        if format == "pdf":
            return Response(
                documents.pdf(record, tpl),
                media_type="application/pdf",
                headers={"Content-Disposition": f'inline; filename="salesops-{id}.pdf"'},
            )
        return Response(
            documents.docx(record, tpl),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="salesops-{id}.docx"'},
        )

    @app.post("/documents/{id}/send")
    def simulate(id: str, req: Approval, role: str = staff):
        with repo.write() as db:
            return documents.confirm(db, id, role)

    @app.get("/export/{kind}")
    def export(
        kind: Literal["deals", "contacts", "inbox", "analytics"],
        format: Literal["json", "csv"] = "csv",
        role: str = signed,
    ):
        if kind != "analytics" and role != "admin":
            raise HTTPException(403, "Экспорт записей только для администратора")
        with repo.write() as db:
            if kind == "analytics":
                stats = ops.analytics(db, now=ops.lab_now(db))
                stats.pop("users", None)
                rows = stats["stages"]
            elif kind == "inbox":
                rows = ops.inbox(db, ops.lab_now(db))
            else:
                rows = [
                    r.body
                    for r in db.scalars(
                        select(CRMRow).filter_by(crm="bitrix", kind=kind).order_by(CRMRow.uid)
                    )
                ]
            audit(db, role, "export." + kind)
        data = (
            export_csv(rows)
            if format == "csv"
            else json.dumps(stats if kind == "analytics" else rows, ensure_ascii=False).encode()
        )
        return Response(
            data,
            media_type="text/csv" if format == "csv" else "application/json",
            headers={"Content-Disposition": f'attachment; filename="salesops-{kind}.{format}"'},
        )

    return app
