"""
Proveedor de pagos SIMULADO (doble de prueba declarado).

No existe integración con un proveedor real: este script hace lo que haría el proveedor después de que el
cliente paga en su sitio, es decir, enviar al API Gateway el aviso (webhook) firmado con HMAC-SHA256.
La clave de firma la lee desde Vault con el token "proveedor" (política de solo lectura de su ruta).
Las conclusiones que se apoyan en él valen para el CONTRATO del webhook, no para un proveedor real.

Uso manual (desde parrillada/backend):
    python tests_e2e/proveedor_simulado.py <payment_id> aprobado
    python tests_e2e/proveedor_simulado.py <payment_id> rechazado
El monto se toma del pago (GET autenticado no disponible para el proveedor): se pasa con --monto o se lee
de MongoDB (solo en el entorno de prueba).
"""
import hashlib
import hmac
import json
import os
import sys
import uuid
from pathlib import Path

import httpx

GATEWAY = os.getenv("GATEWAY_URL", "http://127.0.0.1:8000")
VAULT_ADDR = os.getenv("VAULT_ADDR", "http://127.0.0.1:8200")
ARCHIVO_TOKENS = Path(__file__).resolve().parent.parent / ".tokens"


def token_proveedor():
    for linea in ARCHIVO_TOKENS.read_text(encoding="utf-8").splitlines():
        if linea.startswith("proveedor="):
            return linea.split("=", 1)[1].strip()
    raise RuntimeError("No hay token del proveedor en .tokens; ejecute vault/cargar_secretos.py")


def clave_webhook():
    r = httpx.get(f"{VAULT_ADDR}/v1/secret/data/parrillada/proveedor",
                  headers={"X-Vault-Token": token_proveedor()}, timeout=5.0)
    r.raise_for_status()
    return r.json()["data"]["data"]["clave_webhook"]


def enviar_aviso(payment_id, estado, monto, event_id=None, correlation_id=None):
    """Envía el webhook firmado. Devuelve (estado_http, cuerpo, correlation_id, event_id)."""
    event_id = event_id or "evt-" + uuid.uuid4().hex[:12]
    correlation_id = correlation_id or "proveedor-" + uuid.uuid4().hex[:12]
    cuerpo = json.dumps({"event_id": event_id, "payment_id": payment_id, "estado": estado, "monto": monto}).encode()
    firma = hmac.new(clave_webhook().encode(), cuerpo, hashlib.sha256).hexdigest()
    r = httpx.post(f"{GATEWAY}/api/v1/pagos/webhook", content=cuerpo, timeout=10.0,
                   headers={"content-type": "application/json", "X-Firma": firma, "X-Correlation-Id": correlation_id})
    try:
        datos = r.json()
    except ValueError:
        datos = r.text
    return r.status_code, datos, correlation_id, event_id


def monto_desde_bd(payment_id):
    from pymongo import MongoClient
    mongo = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=3000)
    pago = mongo.payments_db.pagos.find_one({"payment_id": payment_id})
    if pago is None:
        sys.exit("No existe ese pago")
    return pago["monto"]


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[2] not in ("aprobado", "rechazado"):
        sys.exit("Uso: python tests_e2e/proveedor_simulado.py <payment_id> aprobado|rechazado [--monto N]")
    pago_id, nuevo_estado = sys.argv[1], sys.argv[2]
    monto = int(sys.argv[sys.argv.index("--monto") + 1]) if "--monto" in sys.argv else monto_desde_bd(pago_id)
    estado_http, respuesta, cid, evento = enviar_aviso(pago_id, nuevo_estado, monto)
    print(f"[proveedor simulado] evento={evento} cid={cid} -> HTTP {estado_http} {respuesta}")
