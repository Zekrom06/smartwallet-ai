"""Pruebas unitarias: IA, validaciones, contraseñas y huella de solicitud."""
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.ai import classifier
from app.schemas import TransactionCreate
from app.security import hash_password, verify_password
from app.services import request_hash
from scripts.evaluar_ia import evaluate


def tx(**changes):
    base = dict(type="expense", amount="25.50", source_account_id=1, idempotency_key="demo-tx-001")
    return TransactionCreate(**{**base, **changes})


def test_clasifica_un_gasto_conocido():
    assert classifier.predict("recarga de la tarjeta del metro")["category"] == "Transporte"


def test_texto_desconocido_pide_revision():
    result = classifier.predict("zzzz qwerty")
    assert result["needs_review"] and result["confidence"] == 0.0


def test_exactitud_minima_de_la_ia():
    assert evaluate()["accuracy"] >= 0.75


@pytest.mark.parametrize("amount", ["0", "-5", "1.001", "10000.01", "abc"])
def test_montos_invalidos(amount):
    with pytest.raises(ValidationError):
        tx(amount=amount)


def test_dinero_con_decimal():
    assert Decimal("0.10") + Decimal("0.20") == Decimal("0.30")
    assert isinstance(tx().amount, Decimal)


def test_contrasena_no_se_guarda_en_texto():
    stored = hash_password("Clave1234!")
    assert stored != "Clave1234!" and verify_password("Clave1234!", stored)
    assert not verify_password("otra-clave", stored)


def test_huella_ignora_ceros_finales():
    assert request_hash(tx(amount="25.5")) == request_hash(tx(amount="25.50"))
