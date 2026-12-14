# SmartWallet AI

Billetera inteligente para estudiantes y jóvenes. MVP académico de la Electiva I Fintech (EID1023), ITSE.
**Solo usuarios, cuentas y dinero de prueba.**

Equipo: Juliette Herrero · Maycol De Gracia · José Valdés · Oscar Vásquez

## Tecnologías
Python · FastAPI · Pydantic · SQLAlchemy · PostgreSQL · JWT · bcrypt · pytest

## Instalación en Windows
1. Instalar Python 3.12+ (marcar *Add python.exe to PATH*) y PostgreSQL 16+ (puerto 5432).
2. Doble clic en `1_instalar.bat` y escribir la contraseña de `postgres`.
3. Doble clic en `2_iniciar.bat`. Swagger: http://127.0.0.1:8000/docs

`3_pruebas.bat` ejecuta pytest y la evaluación de la IA. `4_reiniciar_datos.bat` restaura la demo.

Manual (Linux/macOS): `pip install -r requirements.txt`, copiar `.env.example` a `.env`, crear las bases
`smartwallet` y `smartwallet_test`, `python scripts/datos_demo.py`, `uvicorn app.main:app`.

Usuario de demostración: `demo@smartwallet.test` / `Demo1234!`

## Endpoints
| Método | Ruta | Propósito |
|---|---|---|
| POST | /users | Registrar usuario simulado |
| POST | /auth/login | Obtener token (1 hora) |
| GET | /users/me | Perfil |
| POST, GET | /accounts | Crear y listar cuentas |
| GET | /accounts/{id} | Saldo de una cuenta |
| POST | /transactions | Ingreso, gasto o transferencia (idempotente) |
| GET | /transactions, /transactions/{id} | Historial y detalle |
| PATCH | /transactions/{id}/category | Confirmar o corregir la categoría de la IA |
| POST | /ai/categorize | Sugerir categoría |
| GET | /summary?month=AAAA-MM | Resumen mensual |
| GET | /health | Estado del servicio |

## Alcance
Implementado: todo lo anterior. Simulado: el dinero y las cuentas. Diseñado en Figma: la app móvil.
Futuro: bancos reales, anulación de movimientos, presupuestos, HTTPS en despliegue, reentrenar la IA con correcciones.

Limitaciones del MVP: el límite de intentos de acceso vive en memoria; una sola moneda (USD); las transferencias
son solo entre cuentas propias; el token no se puede revocar antes de vencer; las tablas se crean sin migraciones.
