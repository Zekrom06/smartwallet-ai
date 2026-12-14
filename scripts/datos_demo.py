"""Borra y recrea los datos de demostración (todo ficticio)."""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Account, User  # noqa: E402
from app.schemas import TransactionCreate  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services import create_transaction  # noqa: E402

Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)
with SessionLocal() as db:
    user = User(name="Estudiante Demo", email="demo@smartwallet.test",
                password_hash=hash_password("Demo1234!"))
    db.add(user)
    db.commit()
    accounts = [Account(user_id=user.id, name=n, type=t, balance=Decimal(b))
                for n, t, b in [("Efectivo", "efectivo", "40.00"), ("Banco", "banco", "150.00"),
                                ("Ahorro", "ahorro", "60.00")]]
    db.add_all(accounts)
    db.commit()
    cash, bank, savings = (a.id for a in accounts)
    moves = [("income", "200.00", None, bank, "Mesada de diciembre"),
             ("expense", "4.50", cash, None, "Almuerzo en la cafeteria"),
             ("expense", "10.00", bank, None, "Recarga de tarjeta del metro"),
             ("expense", "12.99", bank, None, "Suscripcion netflix"),
             ("expense", "25.00", bank, None, "Libro de programacion"),
             ("transfer", "30.00", bank, savings, "Ahorro del mes")]
    for i, (kind, amount, src, dst, text) in enumerate(moves, 1):
        create_transaction(db, user, TransactionCreate(
            type=kind, amount=amount, source_account_id=src, destination_account_id=dst,
            description=text, idempotency_key=f"seed-mov-{i:03}"))
print("Datos listos.")
print("Usuario: demo@smartwallet.test   Clave: Demo1234!")
print(f"IDs de cuentas -> Efectivo: {cash}  Banco: {bank}  Ahorro: {savings}")
