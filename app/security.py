"""Contraseñas con bcrypt, sesiones con JWT y límite de intentos de acceso."""
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import SECRET_KEY, TOKEN_MINUTES
from .database import get_db
from .models import User

bearer = HTTPBearer(auto_error=False)
MAX_ATTEMPTS, LOCK_SECONDS = 5, 300
failed_logins: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode()[:72], password_hash.encode())


def check_rate_limit(email: str) -> None:
    recent = [t for t in failed_logins.get(email, []) if time.time() - t < LOCK_SECONDS]
    failed_logins[email] = recent
    if len(recent) >= MAX_ATTEMPTS:
        raise HTTPException(429, "Demasiados intentos. Espera 5 minutos.")


def create_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires}, SECRET_KEY, algorithm="HS256")


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)) -> User:
    error = HTTPException(401, "No autenticado o sesión vencida", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise error
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise error
    if user is None:
        raise error
    return user
