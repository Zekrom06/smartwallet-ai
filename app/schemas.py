"""Contratos JSON de entrada y salida (Pydantic)."""
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Money = Annotated[Decimal, Field(gt=0, le=Decimal("10000.00"), max_digits=12, decimal_places=2)]
Balance = Annotated[Decimal, Field(ge=0, le=Decimal("100000.00"), max_digits=12, decimal_places=2)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=120,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Category = Literal["Alimentación", "Transporte", "Educación", "Entretenimiento",
                   "Salud", "Servicios", "Compras", "Otros"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")   # rechaza campos no esperados


class UserCreate(Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    email: Email
    password: Annotated[str, StringConstraints(min_length=8, max_length=64)]


class Login(Strict):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=64)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AccountCreate(Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=50)]
    type: Literal["efectivo", "banco", "billetera", "ahorro"]
    initial_balance: Balance = Decimal("0.00")


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    type: str
    currency: str
    balance: Decimal


class TransactionCreate(Strict):
    type: Literal["income", "expense", "transfer"]
    amount: Money
    currency: Literal["USD"] = "USD"
    source_account_id: int | None = None
    destination_account_id: int | None = None
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    category: Category | None = None
    idempotency_key: Annotated[str, StringConstraints(min_length=8, max_length=64,
                                                      pattern=r"^[A-Za-z0-9_\-]+$")]

    @model_validator(mode="after")
    def check_accounts(self):
        src, dst = self.source_account_id, self.destination_account_id
        if self.type == "income" and (dst is None or src is not None):
            raise ValueError("Un ingreso lleva solo destination_account_id")
        if self.type == "expense" and (src is None or dst is not None):
            raise ValueError("Un gasto lleva solo source_account_id")
        if self.type == "transfer" and (src is None or dst is None or src == dst):
            raise ValueError("Una transferencia necesita dos cuentas distintas")
        if self.type != "expense" and self.category is not None:
            raise ValueError("Solo los gastos llevan categoría")
        return self


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reference: str
    type: str
    status: str
    amount: Decimal
    currency: str
    source_account_id: int | None
    destination_account_id: int | None
    description: str
    category: str | None
    ai_category: str | None
    ai_confidence: float | None
    category_confirmed: bool
    rejection_reason: str | None
    created_at: datetime


class CategoryUpdate(Strict):
    category: Category


class CategorizeRequest(Strict):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class CategorizeResponse(BaseModel):
    category: str
    confidence: float
    needs_review: bool
    alternatives: list[dict]


class Summary(BaseModel):
    month: str
    total_balance: Decimal
    income: Decimal
    expenses: Decimal
    by_category: dict[str, Decimal]
