"""
Restaura el estado inicial controlado de las pruebas (Evaluación 3).

Borra los DOCUMENTOS (no las colecciones, para conservar los índices únicos que crean los servicios)
de pedidos, reservas, pagos, eventos del proveedor, sesiones, usuarios y perfiles, y vuelve a cargar:
    - los 7 productos del frontend (stock 20; PARR-03 en 0 a propósito),
    - el operador (OPERADOR_PASSWORD),
    - dos clientes ficticios con pedidos de nadie (PRUEBAS_PASSWORD):
        carlos.silva@correo.test  (cliente A)
        ana.rojas@correo.test     (cliente B)

Se puede ejecutar con los servicios levantados. Las claves se leen de variables de entorno y no se muestran.
Uso (desde parrillada/backend):
    $env:OPERADOR_PASSWORD="..."; $env:PRUEBAS_PASSWORD="..."
    python datos/restaurar.py --confirmar
"""
import os
import sys
from datetime import datetime, timezone

from pymongo import MongoClient

from cargar_datos import MONGO_URI, OPERADOR_CORREO, OPERADOR_PASSWORD, cargar_productos, cargar_usuario

PRUEBAS_PASSWORD = os.getenv("PRUEBAS_PASSWORD")

CLIENTES_FICTICIOS = [
    ("carlos.silva@correo.test", "Carlos Silva", "Av. Las Parcelas 1234, Talagante"),
    ("ana.rojas@correo.test", "Ana Rojas", "Pasaje Los Robles 456, Maipú"),
]

COLECCIONES = [
    ("orders_db", "pedidos"),
    ("inventory_db", "reservas"),
    ("payments_db", "pagos"),
    ("payments_db", "eventos"),
    ("auth_db", "sesiones"),
    ("auth_db", "usuarios"),
    ("clients_db", "clientes"),
]


def main():
    if "--confirmar" not in sys.argv:
        sys.exit("Esto borra pedidos, pagos, usuarios y sesiones de prueba. Ejecute con --confirmar")
    for nombre, valor in (("OPERADOR_PASSWORD", OPERADOR_PASSWORD), ("PRUEBAS_PASSWORD", PRUEBAS_PASSWORD)):
        if not valor or len(valor) < 8:
            sys.exit(f"Defina {nombre} (mínimo 8 caracteres)")

    mongo = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    ahora = datetime.now(timezone.utc)

    for base, coleccion in COLECCIONES:
        borrados = mongo[base][coleccion].delete_many({}).deleted_count
        print(f"[ok] {base}.{coleccion}: {borrados} documentos borrados")

    cargar_productos(mongo, ahora)
    cargar_usuario(mongo, ahora, OPERADOR_CORREO, OPERADOR_PASSWORD, ["operador"],
                   "Operador Tienda", "Bodega central 100")
    print(f"[ok] operador {OPERADOR_CORREO}")
    for correo, nombre, direccion in CLIENTES_FICTICIOS:
        cargar_usuario(mongo, ahora, correo, PRUEBAS_PASSWORD, ["cliente"], nombre, direccion)
        print(f"[ok] cliente {correo}")

    # Resumen del estado inicial (queda en la evidencia de cada ejecución).
    stock = {p["_id"]: p["stock"] for p in mongo.inventory_db.productos.find({}, {"stock": 1}).sort("_id", 1)}
    print("[estado] pedidos=%d pagos=%d usuarios=%d stock=%s" % (
        mongo.orders_db.pedidos.count_documents({}), mongo.payments_db.pagos.count_documents({}),
        mongo.auth_db.usuarios.count_documents({}), stock))


if __name__ == "__main__":
    main()
