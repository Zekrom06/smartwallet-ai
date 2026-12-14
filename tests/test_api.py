"""Pruebas de API e integración contra PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor

from app import services
from app.database import SessionLocal
from app.models import AuditEvent, Transaction
from tests.conftest import new_user


def expense(account, amount="25.50", key="demo-tx-001", **extra):
    return {"type": "expense", "source_account_id": account, "amount": amount,
            "description": "Almuerzo en la cafeteria", "idempotency_key": key, **extra}


def balance(client, auth, account):
    return client.get(f"/accounts/{account}", headers=auth).json()["balance"]


def count_transactions():
    with SessionLocal() as db:
        return db.query(Transaction).count()


# ---------- Casos exitosos ----------
def test_gasto_aprobado_actualiza_saldo_y_audita(client, auth, accounts):
    r = client.post("/transactions", headers=auth, json=expense(accounts[0]))
    assert r.status_code == 201
    assert r.json()["status"] == "APROBADA" and r.json()["category"] == "Alimentación"
    assert balance(client, auth, accounts[0]) == "74.50"
    with SessionLocal() as db:
        assert db.query(AuditEvent).filter_by(action="TRANSACCION_APROBADA").count() == 1


def test_transferencia_entre_cuentas(client, auth, accounts):
    r = client.post("/transactions", headers=auth, json={
        "type": "transfer", "source_account_id": accounts[0], "destination_account_id": accounts[1],
        "amount": "40.00", "idempotency_key": "demo-transfer-1"})
    assert r.status_code == 201
    assert [balance(client, auth, a) for a in accounts] == ["60.00", "40.00"]


def test_revision_humana_de_categoria_y_resumen(client, auth, accounts):
    tx = client.post("/transactions", headers=auth, json=expense(accounts[0])).json()
    assert tx["category_confirmed"] is False
    r = client.patch(f"/transactions/{tx['id']}/category", headers=auth, json={"category": "Otros"})
    assert r.json()["category"] == "Otros" and r.json()["category_confirmed"] is True
    assert client.get("/summary", headers=auth).json()["by_category"] == {"Otros": "25.50"}


# ---------- Errores controlados ----------
def test_monto_invalido_devuelve_422_sin_cambios(client, auth, accounts):
    r = client.post("/transactions", headers=auth, json=expense(accounts[0], amount="-1"))
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "amount"
    assert balance(client, auth, accounts[0]) == "100.00" and count_transactions() == 0


def test_saldo_insuficiente_queda_rechazada(client, auth, accounts):
    r = client.post("/transactions", headers=auth, json=expense(accounts[0], amount="500.00"))
    assert r.status_code == 422 and r.json()["status"] == "RECHAZADA"
    assert balance(client, auth, accounts[0]) == "100.00"


def test_sin_token_401(client):
    assert client.get("/accounts").status_code == 401


def test_no_puedo_usar_cuentas_ajenas(client, auth, accounts):
    intruder = new_user(client, "otro@smartwallet.test")
    assert client.get(f"/accounts/{accounts[0]}", headers=intruder).status_code == 404
    assert client.post("/transactions", headers=intruder, json=expense(accounts[0])).status_code == 404


def test_bloqueo_tras_cinco_intentos(client):
    bad = {"email": "nadie@smartwallet.test", "password": "incorrecta"}
    codes = [client.post("/auth/login", json=bad).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_error_de_validacion_no_repite_la_contrasena(client):
    r = client.post("/users", json={"name": "Ana", "email": "a@b.com", "password": "corta"})
    assert r.status_code == 422 and "corta" not in r.text


# ---------- Idempotencia ----------
def test_solicitud_repetida_no_debita_dos_veces(client, auth, accounts):
    first = client.post("/transactions", headers=auth, json=expense(accounts[0]))
    again = client.post("/transactions", headers=auth, json=expense(accounts[0]))
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.headers["Idempotent-Replayed"] == "true"
    assert first.json()["reference"] == again.json()["reference"]
    assert balance(client, auth, accounts[0]) == "74.50" and count_transactions() == 1


def test_misma_clave_con_otros_datos_409(client, auth, accounts):
    client.post("/transactions", headers=auth, json=expense(accounts[0]))
    r = client.post("/transactions", headers=auth, json=expense(accounts[0], amount="30.00"))
    assert r.status_code == 409 and balance(client, auth, accounts[0]) == "74.50"


def test_duplicados_simultaneos_crean_una_sola_operacion(client, auth, accounts):
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client.post("/transactions", headers=auth,
                                                    json=expense(accounts[0])).status_code, range(8)))
    assert sorted(codes) == [200] * 7 + [201]
    assert balance(client, auth, accounts[0]) == "74.50" and count_transactions() == 1


# ---------- Comportamiento transaccional ----------
def test_gastos_simultaneos_no_dejan_saldo_negativo(client, auth, accounts):
    with ThreadPoolExecutor(5) as pool:
        codes = list(pool.map(lambda i: client.post(
            "/transactions", headers=auth,
            json=expense(accounts[0], "60.00", f"concurrente-{i}")).status_code, range(5)))
    assert sorted(codes) == [201] + [422] * 4
    assert balance(client, auth, accounts[0]) == "40.00"


def test_fallo_a_mitad_hace_rollback(client, auth, accounts, monkeypatch):
    def fail(source, destination, amount):
        source.balance -= amount           # debita...
        raise ConnectionError("fallo simulado")   # ...y falla antes del commit
    monkeypatch.setattr(services, "apply_movement", fail)
    r = client.post("/transactions", headers=auth, json=expense(accounts[0]))
    assert r.status_code == 500 and "fallo simulado" not in r.text
    assert balance(client, auth, accounts[0]) == "100.00" and count_transactions() == 0
