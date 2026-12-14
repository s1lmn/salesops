"""Read-only, explicitly enabled adapters. No CRM account routes exist in the public demo."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import secrets
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from getpass import getpass
from pathlib import Path
from time import sleep, time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet

from .models import Payload
from .simulator import Failure


def retry_seconds(value: str) -> float:
    if value.isdigit():
        return float(value)
    try:
        return max(0.0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return 0.0


class TokenVault:
    """Encrypt at rest. BEGIN IMMEDIATE serializes refresh across local CLI processes."""

    def __init__(self, path: Path, encryption_key: bytes, host: str):
        self.path = path
        self.host = host
        self.fernet = Fernet(encryption_key)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path.touch(mode=0o600, exist_ok=True)
        with self.lock() as db:
            db.execute("CREATE TABLE IF NOT EXISTS vault(host TEXT PRIMARY KEY, value BLOB NOT NULL)")

    @contextmanager
    def lock(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=20)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def read(self, db: sqlite3.Connection) -> Payload:
        row = db.execute("SELECT value FROM vault WHERE host=?", (self.host,)).fetchone()
        return json.loads(self.fernet.decrypt(row[0])) if row else {}

    def write(self, db: sqlite3.Connection, value: Payload) -> None:
        db.execute(
            "INSERT OR REPLACE INTO vault VALUES(?,?)",
            (self.host, self.fernet.encrypt(json.dumps(value).encode())),
        )


class Reader:
    """Separate client credentials and allowlisted host per tenant; never follow next URLs."""

    suffix: str

    def __init__(
        self,
        tenant: str,
        client_id: str,
        secret: str,
        redirect: str,
        key: bytes,
        path: Path,
        transport: httpx.BaseTransport | None = None,
        delay: Callable[[float], None] = sleep,
    ):
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,60}[a-z0-9]", tenant):
            raise ValueError("Supply tenant slug only")
        if urlsplit(redirect).scheme != "https" or not urlsplit(redirect).hostname:
            raise ValueError("HTTPS callback required")
        self.host = tenant + "." + self.suffix
        self.root = "https://" + self.host
        self.credentials = {"client_id": client_id, "client_secret": secret, "redirect_uri": redirect}
        self.vault = TokenVault(path, key, self.host)
        self.client = httpx.Client(
            timeout=8, follow_redirects=False, trust_env=False, transport=transport
        )
        self.delay = delay

    def begin(self) -> str:
        state = secrets.token_urlsafe(32)
        with self.vault.lock() as db:
            d = self.vault.read(db)
            d.update(state=hashlib.sha256(state.encode()).hexdigest(), until=time() + 600)
            self.vault.write(db, d)
        endpoint = (
            self.root + "/oauth/authorize/"
            if self.suffix == "bitrix24.ru"
            else "https://www.amocrm.ru/oauth"
        )
        query = {"client_id": self.credentials["client_id"], "state": state}
        if self.suffix == "bitrix24.ru":
            query.update(response_type="code", redirect_uri=self.credentials["redirect_uri"])
        else:
            query["mode"] = "post_message"
        return endpoint + "?" + urlencode(query)

    def callback(self, url: str) -> None:
        parts = urlsplit(url)
        if parts._replace(query="", fragment="").geturl() != self.credentials["redirect_uri"]:
            raise Failure(403, "callback-mismatch")
        params = parse_qs(parts.query)
        if len(params.get("code", [])) != 1 or len(params.get("state", [])) != 1:
            raise Failure(403, "bad-callback")
        state = hashlib.sha256(params["state"][0].encode()).hexdigest()
        with self.vault.lock() as db:
            data = self.vault.read(db)
            if data.get("until", 0) < time() or not secrets.compare_digest(
                data.get("state", ""), state
            ):
                raise Failure(403, "state-expired")
            self.vault.write(db, {k: v for k, v in data.items() if k not in ("state", "until")})
        with self.vault.lock() as db:
            self.exchange(db, {"grant_type": "authorization_code", "code": params["code"][0]})

    def exchange(self, db: sqlite3.Connection, grant: Payload) -> Payload:
        body = {**self.credentials, **grant}
        try:
            if self.suffix == "bitrix24.ru":
                response = self.client.get("https://oauth.bitrix24.tech/oauth/token/", params=body)
            else:
                response = self.client.post(self.root + "/oauth2/access_token", json=body)
            if response.status_code != 200:
                raise Failure(response.status_code, "token-exchange-denied")
            token = response.json()
            if token.get("domain", self.host) != self.host:
                raise Failure(403, "unexpected-tenant")
            saved = {
                "access": token["access_token"],
                "refresh": token["refresh_token"],
                "expires": time() + int(token["expires_in"]),
            }
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise Failure(401, "reauthorize") from exc
        self.vault.write(db, saved)
        return saved

    def token(self, rejected: str | None = None) -> str:
        with self.vault.lock() as db:
            data = self.vault.read(db)
            if not data.get("refresh"):
                raise Failure(401, "authorization-required")
            if data["expires"] < time() + 60 or data.get("access") == rejected:
                data = self.exchange(
                    db, {"grant_type": "refresh_token", "refresh_token": data["refresh"]}
                )
            return data["access"]

    def request(self, route: str, params: Payload) -> Payload:
        token = self.token()
        refreshed = False
        for attempt in range(4):
            try:
                if self.suffix == "bitrix24.ru":
                    response = self.client.post(
                        self.root + "/rest/" + route + ".json", json={**params, "auth": token}
                    )
                else:
                    response = self.client.get(
                        self.root + "/api/v4/" + route,
                        headers={"Authorization": "Bearer " + token},
                        params=params,
                    )
            except httpx.HTTPError as exc:
                raise Failure(503, "read-timeout") from exc
            code = response.status_code
            if code == 204:
                return {}
            if code == 401 and not refreshed:
                token = self.token(token)
                refreshed = True
                continue
            if code in (429, 502, 503, 504):
                backoff = max(0.25 * 2**attempt, retry_seconds(response.headers.get("Retry-After", "")))
                if attempt == 3 or backoff > 30:
                    raise Failure(code, "defer-read", backoff)
                self.delay(backoff + random.uniform(0, 0.2))
                continue
            if code != 200:
                raise Failure(code, "read-denied")
            try:
                data = response.json()
            except ValueError as exc:
                raise Failure(502, "malformed-response") from exc
            if data.get("error") == "expired_token" and not refreshed:
                token = self.token(token)
                refreshed = True
                continue
            if data.get("error"):
                raise Failure(403, "crm-rejected")
            return data
        raise Failure(401, "reauthorize")

    def pages(self, kind: str) -> Iterator[list[Payload]]:
        raise NotImplementedError

    def test(self) -> bool:
        next(self.pages("contacts"), None)
        return True


class Bitrix24(Reader):
    suffix = "bitrix24.ru"

    def pages(self, kind: str) -> Iterator[list[Payload]]:
        routes = {
            "contacts": ("crm.item.list", {"entityTypeId": 3}),
            "companies": ("crm.item.list", {"entityTypeId": 4}),
            "deals": ("crm.item.list", {"entityTypeId": 2}),
            "tasks": ("tasks.task.list", {}),
            "stages": ("crm.status.list", {}),
            "users": ("user.get", {}),
            "pipelines": ("crm.category.list", {"entityTypeId": 2}),
        }
        route, params = routes[kind]
        cursor = 0
        for _ in range(1000):
            data = self.request(route, {**params, "start": cursor})
            result = data["result"]
            if isinstance(result, dict):
                result = result[{"tasks": "tasks", "pipelines": "categories"}.get(kind, "items")]
            if kind == "stages":
                result = [r for r in result if r["ENTITY_ID"].split(":")[0] == "DEAL_STAGE"]
            yield result
            if "next" not in data:
                return
            if int(data["next"]) <= cursor:
                raise Failure(502, "pagination-cycle")
            cursor = int(data["next"])
        raise Failure(429, "page-limit")


class AmoCRM(Reader):
    suffix = "amocrm.ru"

    def pages(self, kind: str) -> Iterator[list[Payload]]:
        routes = {
            "contacts": "contacts",
            "companies": "companies",
            "deals": "leads",
            "tasks": "tasks",
            "stages": "leads/pipelines",
            "pipelines": "leads/pipelines",
            "users": "users",
        }
        route = routes[kind]
        for page in range(1, 1001):
            params: Payload = {} if route == "leads/pipelines" else {"page": page, "limit": 100}
            if kind == "deals":
                params["with"] = "contacts"
            data = self.request(route, params)
            if not data:
                return
            rows = data["_embedded"][route.split("/")[-1]]
            if kind == "stages":
                rows = [
                    {**stage, "pipeline_id": p["id"]}
                    for p in rows
                    for stage in p["_embedded"]["statuses"]
                ]
            yield rows
            if not data.get("_links", {}).get("next") or route == "leads/pipelines":
                return
        raise Failure(429, "page-limit")


def main():
    parser = argparse.ArgumentParser(
        description="Read-only, outside the demo. No record values are printed."
    )
    parser.add_argument("crm", choices=["amo", "bitrix"])
    parser.add_argument("action", choices=["authorize", "test", "count"])
    args = parser.parse_args()
    if os.getenv("ALLOW_PRIVATE_CRM_READ") != "yes":
        raise SystemExit("External CRM read is disabled")
    klass = AmoCRM if args.crm == "amo" else Bitrix24
    adapter = klass(
        os.environ["CRM_TENANT"],
        os.environ["CRM_CLIENT_ID"],
        os.environ["CRM_SECRET"],
        os.environ["CRM_REDIRECT"],
        os.environ["CRM_VAULT_KEY"].encode(),
        Path(".data/private.sqlite3"),
    )
    try:
        if args.action == "authorize":
            print(adapter.begin())
            adapter.callback(getpass("Complete redirect URL (not echoed): "))
        elif args.action == "test":
            print("contacts:", adapter.test())
        else:
            for kind in ("contacts", "companies", "deals", "stages", "tasks"):
                print(kind, sum(len(page) for page in adapter.pages(kind)))
    except Exception as exc:
        raise SystemExit(
            "Read failed: " + (exc.detail if isinstance(exc, Failure) else type(exc).__name__)
        ) from None
    finally:
        adapter.client.close()


if __name__ == "__main__":
    main()
