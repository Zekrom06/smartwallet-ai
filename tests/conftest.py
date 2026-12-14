import os
from pathlib import Path

from dotenv import dotenv_values

# Las pruebas usan SIEMPRE una base aparte (smartwallet_test) para no borrar la demo
_env = dotenv_values(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8")
_url = os.getenv("TEST_DATABASE_URL") or (_env.get("DATABASE_URL") or os.getenv("DATABASE_URL", "")) + "_test"
os.environ["DATABASE_URL"] = _url
os.environ.setdefault("SECRET_KEY", _env.get("SECRET_KEY") or "clave-solo-para-pruebas-1234567890abcdef")

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app
from app.security import failed_logins


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    failed_logins.clear()
    with TestClient(app) as test_client:
        yield test_client


def new_user(client, email="ana@smartwallet.test"):
    client.post("/users", json={"name": "Ana Prueba", "email": email, "password": "Clave1234!"})
    token = client.post("/auth/login", json={"email": email, "password": "Clave1234!"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth(client):
    return new_user(client)


@pytest.fixture
def accounts(client, auth):
    ids = []
    for name, balance in (("Banco", "100.00"), ("Ahorro", "0.00")):
        r = client.post("/accounts", headers=auth,
                        json={"name": name, "type": "banco", "initial_balance": balance})
        ids.append(r.json()["id"])
    return ids
