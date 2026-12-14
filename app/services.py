"""Lógica transaccional: estados, bloqueo de filas, commit/rollback e idempotencia."""
import hashlib
import json
import logging
import uuid
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .ai import classifier
from .models import Account, AuditEvent, Transaction, User
from .schemas import TransactionCreate

log = logging.getLogger("smartwallet")


def request_hash(data: TransactionCreate) -> str:
    body = data.model_dump(mode="json", exclude={"idempotency_key"})
    body["amount"] = f"{data.amount:.2f}"   # "25.5" y "25.50" son la misma solicitud
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def find_duplicate(db: Session, user_id: int, data: TransactionCreate, digest: str):
    previous = db.scalar(select(Transaction).where(
        Transaction.user_id == user_id, Transaction.idempotency_key == data.idempotency_key))
    if previous and previous.request_hash != digest:
        raise HTTPException(409, "Esa idempotency_key ya se usó con datos distintos")
    return previous


def lock_accounts(db: Session, user_id: int, ids: list[int]) -> dict[int, Account]:
    """SELECT ... FOR UPDATE en orden de id: evita doble gasto y bloqueos cruzados."""
    rows = db.scalars(select(Account).where(Account.id.in_(ids), Account.user_id == user_id)
                      .order_by(Account.id).with_for_update()).all()
    if len(rows) != len(ids):
        raise HTTPException(404, "Cuenta no encontrada")
    return {a.id: a for a in rows}


def apply_movement(source: Account | None, destination: Account | None, amount) -> None:
    if source:
        source.balance -= amount
    if destination:
        destination.balance += amount


def create_transaction(db: Session, user: User, data: TransactionCreate) -> tuple[Transaction, bool]:
    """Devuelve (transacción, es_repetida)."""
    user_id = user.id
    digest = request_hash(data)
    if previous := find_duplicate(db, user_id, data, digest):
        return previous, True

    ids = [i for i in (data.source_account_id, data.destination_account_id) if i is not None]
    accounts = lock_accounts(db, user_id, ids)

    # Otra petición igual pudo confirmar mientras esperábamos el bloqueo
    if previous := find_duplicate(db, user_id, data, digest):
        db.rollback()
        return previous, True

    tx = Transaction(
        reference=f"TX-{uuid.uuid4().hex[:12].upper()}", user_id=user_id, status="PENDIENTE",
        type=data.type, amount=data.amount.quantize(Decimal("0.01")), currency=data.currency,
        source_account_id=data.source_account_id, destination_account_id=data.destination_account_id,
        description=data.description, idempotency_key=data.idempotency_key, request_hash=digest)

    if data.type == "expense":
        suggestion = classifier.predict(data.description)
        tx.ai_category, tx.ai_confidence = suggestion["category"], suggestion["confidence"]
        tx.category = data.category or suggestion["category"]
        tx.category_confirmed = data.category is not None

    try:
        db.add(tx)
        db.flush()   # aquí actúa la restricción UNIQUE
        tx.status = "PROCESANDO"
        source = accounts.get(data.source_account_id)
        if source and source.balance < data.amount:
            tx.status, tx.rejection_reason = "RECHAZADA", "Saldo insuficiente"
        else:
            apply_movement(source, accounts.get(data.destination_account_id), data.amount)
            tx.status = "APROBADA"
        db.add(AuditEvent(user_id=user_id, transaction_id=tx.id, action=f"TRANSACCION_{tx.status}",
                          detail=f"{tx.reference} {tx.type} {tx.amount} {tx.currency}"))
        db.commit()   # saldo + movimiento + auditoría: todo o nada
    except IntegrityError:
        db.rollback()
        if previous := find_duplicate(db, user_id, data, digest):
            return previous, True
        raise
    except Exception:
        db.rollback()
        log.exception("Fallo al procesar la operación; se hizo rollback")
        raise HTTPException(500, "No se pudo completar la operación. No se movió ningún saldo.")

    log.info("%s %s usuario=%s", tx.reference, tx.status, user_id)
    return tx, False
