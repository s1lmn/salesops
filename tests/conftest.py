import pytest
from fastapi.testclient import TestClient

from salesops.app import create_app
from salesops.db import Store


def login(client, role="admin"):
    response = client.post("/auth/login", json={"role": role, "password": role + "-demo"})
    assert response.status_code == 200
    client.headers["x-csrf-token"] = response.json()["csrf"]
    return response


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("SIMULATOR_NETWORK", raising=False)
    return Store("sqlite:///" + str(tmp_path / "case.sqlite3"))


@pytest.fixture()
def anonymous(store):
    with TestClient(create_app(store, run_worker=False), headers={"x-salesops": "local"}) as client:
        yield client


@pytest.fixture()
def client(anonymous):
    login(anonymous)
    return anonymous


@pytest.fixture()
def worker(client):
    worker = client.app.state.worker
    worker.delay = lambda _: None
    return worker
