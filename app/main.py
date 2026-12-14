import logging
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import schemas as s
from . import security
from .ai import classifier
from .database import Base, engine, get_db
from .models import Account, AuditEvent, Transaction, User
from .services import create_transaction

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
                    handlers=[logging.StreamHandler(),
                              logging.FileHandler("smartwallet.log", encoding="utf-8")])


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="SmartWallet AI", version="1.0.0", lifespan=lifespan,
              description="Billetera inteligente (MVP académico). Solo usuarios y dinero de prueba.")


@app.exception_handler(RequestValidationError)
async def validation_error(_, exc: RequestValidationError):
    # Mensaje controlado: indica el campo, sin devolver los datos enviados (p. ej. contraseñas)
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": "Datos inválidos", "errors": errors}, status_code=422)


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.get("/health", tags=["Sistema"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@app.post("/users", response_model=s.UserOut, status_code=201, tags=["Usuarios"])
def create_user(data: s.UserCreate, db: Session = Depends(get_db)):
    user = User(name=data.name, email=data.email, password_hash=security.hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "No se pudo registrar con ese correo")
    return user


@app.post("/auth/login", response_model=s.Token, tags=["Usuarios"])
def login(data: s.Login, db: Session = Depends(get_db)):
    security.check_rate_limit(data.email)
    user = db.scalar(select(User).where(User.email == data.email))
    if not user or not security.verify_password(data.password, user.password_hash):
        security.failed_logins.setdefault(data.email, []).append(time.time())
        raise HTTPException(401, "Correo o contraseña incorrectos")
    security.failed_logins.pop(data.email, None)
    return s.Token(access_token=security.create_token(user.id), expires_in=security.TOKEN_MINUTES * 60)


@app.get("/users/me", response_model=s.UserOut, tags=["Usuarios"])
def me(user: User = Depends(security.current_user)):
    return user


@app.post("/accounts", response_model=s.AccountOut, status_code=201, tags=["Cuentas"])
def create_account(data: s.AccountCreate, user: User = Depends(security.current_user),
                   db: Session = Depends(get_db)):
    account = Account(user_id=user.id, name=data.name, type=data.type,
                      balance=data.initial_balance.quantize(Decimal("0.01")))
    db.add(account)
    db.add(AuditEvent(user_id=user.id, action="CUENTA_CREADA", detail=data.name))
    db.commit()
    return account


@app.get("/accounts", response_model=list[s.AccountOut], tags=["Cuentas"])
def list_accounts(user: User = Depends(security.current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Account).where(Account.user_id == user.id).order_by(Account.id)).all()


@app.get("/accounts/{account_id}", response_model=s.AccountOut, tags=["Cuentas"])
def get_account(account_id: int, user: User = Depends(security.current_user), db: Session = Depends(get_db)):
    account = db.get(Account, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "Cuenta no encontrada")
    return account


@app.post("/transactions", response_model=s.TransactionOut, status_code=201, tags=["Movimientos"],
          responses={200: {"description": "Solicitud repetida: devuelve la original sin volver a debitar"},
                     409: {"description": "idempotency_key reutilizada con otros datos"},
                     422: {"description": "Datos inválidos o saldo insuficiente (RECHAZADA)"}})
def post_transaction(data: s.TransactionCreate, response: Response,
                     user: User = Depends(security.current_user), db: Session = Depends(get_db)):
    tx, replayed = create_transaction(db, user, data)
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
        response.status_code = 200
    if tx.status == "RECHAZADA":
        response.status_code = 422
    return tx


@app.get("/transactions", response_model=list[s.TransactionOut], tags=["Movimientos"])
def list_transactions(account_id: int | None = None, limit: int = Query(50, ge=1, le=100),
                      user: User = Depends(security.current_user), db: Session = Depends(get_db)):
    query = select(Transaction).where(Transaction.user_id == user.id)
    if account_id is not None:
        query = query.where(or_(Transaction.source_account_id == account_id,
                                Transaction.destination_account_id == account_id))
    return db.scalars(query.order_by(Transaction.id.desc()).limit(limit)).all()


def own_transaction(db: Session, user: User, tx_id: int) -> Transaction:
    tx = db.get(Transaction, tx_id)
    if not tx or tx.user_id != user.id:
        raise HTTPException(404, "Movimiento no encontrado")
    return tx


@app.get("/transactions/{tx_id}", response_model=s.TransactionOut, tags=["Movimientos"])
def get_transaction(tx_id: int, user: User = Depends(security.current_user), db: Session = Depends(get_db)):
    return own_transaction(db, user, tx_id)


@app.patch("/transactions/{tx_id}/category", response_model=s.TransactionOut, tags=["IA"])
def confirm_category(tx_id: int, data: s.CategoryUpdate,
                     user: User = Depends(security.current_user), db: Session = Depends(get_db)):
    """Revisión humana: el usuario confirma o corrige la categoría sugerida."""
    tx = own_transaction(db, user, tx_id)
    if tx.type != "expense":
        raise HTTPException(422, "Solo los gastos tienen categoría")
    tx.category, tx.category_confirmed = data.category, True
    db.add(AuditEvent(user_id=user.id, transaction_id=tx.id, action="CATEGORIA_CONFIRMADA",
                      detail=f"sugerida={tx.ai_category} final={data.category}"))
    db.commit()
    return tx


@app.post("/ai/categorize", response_model=s.CategorizeResponse, tags=["IA"])
def categorize(data: s.CategorizeRequest, _: User = Depends(security.current_user)):
    return classifier.predict(data.description)


@app.get("/summary", response_model=s.Summary, tags=["Resumen"])
def summary(month: str | None = None, user: User = Depends(security.current_user),
            db: Session = Depends(get_db)):
    month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(422, "Usa el formato AAAA-MM")
    year, number = int(month[:4]), int(month[5:])
    start = datetime(year, number, 1, tzinfo=timezone.utc)
    end = datetime(year + number // 12, number % 12 + 1, 1, tzinfo=timezone.utc)
    txs = db.scalars(select(Transaction).where(
        Transaction.user_id == user.id, Transaction.status == "APROBADA",
        Transaction.created_at >= start, Transaction.created_at < end)).all()
    zero = Decimal("0.00")
    by_category: dict[str, Decimal] = {}
    for t in txs:
        if t.type == "expense":
            by_category[t.category] = by_category.get(t.category, zero) + t.amount
    balances = db.scalars(select(Account.balance).where(Account.user_id == user.id)).all()
    return s.Summary(month=month, total_balance=sum(balances, zero),
                     income=sum((t.amount for t in txs if t.type == "income"), zero),
                     expenses=sum(by_category.values(), zero), by_category=by_category)
