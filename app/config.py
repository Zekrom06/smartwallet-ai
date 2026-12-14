"""Configuración: los secretos se leen de variables de entorno (.env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8")

DATABASE_URL = os.getenv("DATABASE_URL", "")
SECRET_KEY = os.getenv("SECRET_KEY", "")
TOKEN_MINUTES = 60

if not DATABASE_URL or len(SECRET_KEY) < 32:
    raise RuntimeError("Falta configurar .env (ejecuta 1_instalar.bat). SECRET_KEY necesita 32+ caracteres.")
