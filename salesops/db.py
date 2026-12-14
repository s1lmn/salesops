from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from argon2 import PasswordHasher
from sqlalchemy import create_engine, event, inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .models import Audit, Base, LabClock, Revision

WORKSPACE = "aurora-demo"
AUTH = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DB_URL = os.getenv("DATABASE_URL", "sqlite:///./.data/salesops-demo.sqlite3")


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def short_id() -> str:
    return secrets.token_hex(6)


def audit(db: Session, who: str, event: str, reference: str = "") -> None:
    """Never log contact values, OAuth material or arbitrary request payloads."""
    db.add(Audit(moment=utcnow(), actor=who, event=event, reference=reference))


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})

        @event.listens_for(engine, "connect")
        def setup(conn, rec):
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=15000")
    else:
        engine = create_engine(url, pool_pre_ping=True, pool_size=4, max_overflow=4)
    return engine


class Store:
    def __init__(self, url: str = DB_URL):
        if url == DB_URL and url.startswith("sqlite:///./.data/"):
            Path(".data").mkdir(exist_ok=True, mode=0o700)
        self.engine = make_engine(url)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def write(self) -> Iterator[Session]:
        """Serialize application commands, not remote reads or worker HTTP calls."""
        with self.sessions.begin() as db:
            if self.engine.dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            else:
                db.execute(text("SELECT pg_advisory_xact_lock(23002)"))
            yield db

    def bootstrap(self) -> None:
        from .fixtures import DEMO_NOW, seed

        with self.write() as db:
            tables = inspect(db.connection()).get_table_names()
            if "salesops_schema" not in tables and tables:
                raise RuntimeError("Refusing to initialise a non-empty, unmarked database")
            if "salesops_schema" in tables:
                revision = db.scalar(select(Revision))
                if not revision or revision.workspace != WORKSPACE or revision.version not in (1, 2, 3):
                    raise RuntimeError("Unsupported workspace or schema; refusing to modify")
            # Revision 1: canonical schema. Revision 2: persistent demo clock.
            # Revision 3: durable, destination-side write receipts. No backfill by guess.
            Base.metadata.create_all(db.connection())
            revision = db.scalar(select(Revision))
            if revision is None:
                seed(db)
                db.add(Revision(version=3, workspace=WORKSPACE))
                db.add(LabClock(id=1, now=DEMO_NOW.isoformat()))
            else:
                if revision.version == 1:
                    db.add(LabClock(id=1, now=DEMO_NOW.isoformat()))
                revision.version = 3

    def reset_demo(self, phrase: str) -> None:
        if phrase != "RESET aurora-demo":
            raise ValueError("Pass the exact demo confirmation")
        from .fixtures import DEMO_NOW, seed

        with self.write() as db:
            revision = db.scalar(select(Revision))
            if not revision or (revision.workspace, revision.version) != (WORKSPACE, 3):
                raise ValueError("Not a SalesOps demo workspace")
            for table in reversed(Base.metadata.sorted_tables):
                if table.name != "salesops_schema":
                    db.execute(table.delete())
            seed(db)
            db.add(LabClock(id=1, now=DEMO_NOW.isoformat()))
            audit(db, "admin", "demo.reset")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-demo")
    args = parser.parse_args()
    store = Store()
    if args.reset_demo:
        store.reset_demo(args.reset_demo)
    else:
        store.bootstrap()
