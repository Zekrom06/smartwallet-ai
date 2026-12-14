"""Crea el archivo .env y la base de datos en PostgreSQL."""
import secrets
import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import quote

import psycopg

ENV = Path(__file__).resolve().parent / ".env"

print("Contraseña del usuario 'postgres' (la que pusiste al instalar PostgreSQL).")
print("Al escribir no se ve nada: es normal.")
password = getpass("Contraseña: ")
try:
    with psycopg.connect(host="localhost", port=5432, user="postgres", password=password,
                         dbname="postgres", autocommit=True) as conn:
        for name in ("smartwallet", "smartwallet_test"):
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
                conn.execute(f'CREATE DATABASE "{name}"')
                print("Base de datos creada:", name)
except psycopg.OperationalError as error:
    print("\nNo pude conectar con PostgreSQL. Revisa la contraseña y que el servicio esté iniciado.")
    print(error)
    sys.exit(1)

ENV.write_text(
    f"DATABASE_URL=postgresql+psycopg://postgres:{quote(password, safe='')}@localhost:5432/smartwallet\n"
    f"SECRET_KEY={secrets.token_urlsafe(48)}\n", encoding="utf-8")
print("Archivo .env creado.")
