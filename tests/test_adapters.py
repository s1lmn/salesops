"""Provider contract tests, not a claim of live account access."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.fernet import Fernet

from salesops.adapters import AmoCRM, Bitrix24, retry_seconds
from salesops.simulator import Failure

CALLBACK = "https://demo.example.invalid/authorized"


def reader(tmp_path, klass, fn, **kw):
    return klass(
        "lab-example",
        "demo-id",
        "synthetic",
        CALLBACK,
        Fernet.generate_key(),
        tmp_path / "vault.sqlite3",
        httpx.MockTransport(fn),
        **kw,
    )


def authorize(api):
    url = api.begin()
    state = parse_qs(urlsplit(url).query)["state"][0]
    callback = f"{CALLBACK}?state={state}&code=demo"
    api.callback(callback)
    return callback


def pair():
    return httpx.Response(
        200, json={"access_token": "test-access", "refresh_token": "test-refresh", "expires_in": 3600}
    )


def test_oauth_one_time_state_encryption_and_401(tmp_path):
    count = Counter()

    def api(r):
        count[r.url.path] += 1
        if r.url.path == "/oauth2/access_token":
            return pair()
        if count[r.url.path] == 1:
            return httpx.Response(401)
        return httpx.Response(200, json={"_embedded": {"contacts": [{"id": 1}]}})

    crm = reader(tmp_path, AmoCRM, api)
    with pytest.raises(Failure):
        crm.callback(CALLBACK + "?code=x&state=bad")
    callback = authorize(crm)
    with pytest.raises(Failure):
        crm.callback(callback)
    assert (
        b"test-access" not in crm.vault.path.read_bytes()
        and b"test-refresh" not in crm.vault.path.read_bytes()
    )
    assert crm.test()
    assert count["/oauth2/access_token"] == 2


def test_refresh_serializes(tmp_path):
    calls = []

    def api(req):
        calls.append(req.method)
        return pair()

    crm = reader(tmp_path, AmoCRM, api)
    authorize(crm)
    with crm.vault.lock() as db:
        crm.vault.write(db, {**crm.vault.read(db), "expires": 0})
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: crm.token(), range(10)))
    assert len(set(results)) == 1 and calls == ["POST", "POST"]


def test_amo_contract_pagination_and_retry_after(tmp_path):
    delays = []
    seen = []

    def api(req):
        if req.url.path == "/oauth2/access_token":
            return pair()
        assert req.url.host == "lab-example.amocrm.ru"
        assert req.headers["Authorization"] == "Bearer test-access"
        seen.append(req.url.path)
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        if req.url.path.endswith("/pipelines"):
            return httpx.Response(
                200,
                json={
                    "_embedded": {"pipelines": [{"id": 5, "_embedded": {"statuses": [{"id": 100}]}}]}
                },
            )
        key = req.url.path.split("/")[-1]
        page = int(req.url.params["page"])
        return httpx.Response(
            200,
            json={
                "_embedded": {key: [{"id": page}]},
                "_links": {"next": {"href": "https://ignore.invalid"}} if page == 1 else {},
            },
        )

    crm = reader(tmp_path, AmoCRM, api, delay=delays.append)
    authorize(crm)
    for kind in ["contacts", "companies", "tasks", "deals"]:
        assert list(crm.pages(kind)) == [[{"id": 1}], [{"id": 2}]]
    assert list(crm.pages("stages")) == [[{"id": 100, "pipeline_id": 5}]]
    assert len(delays) == 1 and 2 <= delays[0] <= 2.2
    assert retry_seconds("bad") == 0


def test_bitrix_list_protocol(tmp_path):
    import json

    def api(req):
        if req.url.host == "oauth.bitrix24.tech":
            return pair()
        assert req.url.host == "lab-example.bitrix24.ru" and req.method == "POST"
        data = json.loads(req.content)
        assert data["auth"] == "test-access"
        if req.url.path == "/rest/crm.item.list.json":
            assert data["entityTypeId"] in [2, 3, 4]
            cursor = data["start"]
            return httpx.Response(
                200,
                json={"result": {"items": [{"id": cursor}]}, **({"next": 50} if cursor == 0 else {})},
            )
        if req.url.path.endswith("/tasks.task.list.json"):
            return httpx.Response(200, json={"result": {"tasks": [{"id": 100}]}})
        return httpx.Response(
            200, json={"result": [{"ENTITY_ID": "DEAL_STAGE:5"}, {"ENTITY_ID": "SOURCE"}]}
        )

    crm = reader(tmp_path, Bitrix24, api)
    authorize(crm)
    for kind in ["contacts", "companies", "deals"]:
        assert list(crm.pages(kind)) == [[{"id": 0}], [{"id": 50}]]
    assert list(crm.pages("stages")) == [[{"ENTITY_ID": "DEAL_STAGE:5"}]]
    assert list(crm.pages("tasks")) == [[{"id": 100}]]


def test_remote_host_and_long_throttling(tmp_path):
    with pytest.raises(ValueError):
        AmoCRM("localhost:80", "demo", "fake", CALLBACK, Fernet.generate_key(), tmp_path / "vault")

    def api(req):
        return (
            pair()
            if req.url.path == "/oauth2/access_token"
            else httpx.Response(429, headers={"Retry-After": "90"})
        )

    crm = reader(tmp_path, AmoCRM, api)
    authorize(crm)
    with pytest.raises(Failure) as failure:
        crm.test()
    assert failure.value.code == 429 and failure.value.retry_after == 90
