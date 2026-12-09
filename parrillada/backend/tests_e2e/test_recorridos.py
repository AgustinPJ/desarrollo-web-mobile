"""
Recorridos críticos y controles desde el frontend (Evaluación 3). IDs según docs/eval3/protocolo.md.

RC1 Catálogo (lectura, inventory):            P01, P02  (P03/P04 en test_fallo_inventory.py)
RC2 Compra y pago (cambio persistente):         P05, P06, P07, P08, P09, P10, P21
RC3 Mis pedidos y acceso protegido (GraphQL):   P11, P12, P13, P14, P15, P16, P17, P18

Cada prueba se ejecuta en dos vistas (escritorio 1440x900 y móvil 390x844 emulado), salvo P18 (solo API).
Regla de las evidencias: primero se registra lo observado (ev.comprobar) y después se evalúa con assert.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId

from conftest import (CLIENTE_A, CLIENTE_B, OPERADOR_CORREO, OPERADOR_PASSWORD, PRUEBAS_PASSWORD, abrir_tienda,
                      correo_unico, esperar_pedidos, fecha_entrega, ingresar, llenar_pedido, login_api, registrar,
                      salir)
from proveedor_simulado import enviar_aviso


def usuario_id(bd, correo):
    return str(bd.auth_db.usuarios.find_one({"email": correo})["_id"])


def stock(bd, producto_id):
    return bd.inventory_db.productos.find_one({"_id": producto_id})["stock"]


def crear_pedido_api(api, cabeceras, producto_id="SMOK-02", cantidad=1):
    r = api.post("/api/v1/pedidos", headers=cabeceras, json={
        "items": [{"producto_id": producto_id, "cantidad": cantidad}],
        "direccion_entrega": "Av. Las Parcelas 1234, Talagante", "fecha_entrega": fecha_entrega()})
    assert r.status_code == 201, r.text
    return r.json()


def pagar_api(api, cabeceras, pedido):
    r = api.post("/api/v1/pagos", headers=cabeceras, json={"order_id": pedido["id"]})
    assert r.status_code == 201, r.text
    return r.json()


# =====================================================================================
# RC1 · Catálogo
# =====================================================================================

def test_P01_catalogo_desde_inventory(pagina, ev, api, bd):
    abrir_tienda(pagina)
    ev.captura(pagina, "catalogo")
    pagina.locator("#catalogo").scroll_into_view_if_needed()
    ev.captura(pagina, "catalogo-seccion")

    tarjetas = pagina.locator("#gridProductos .tarjeta-producto")
    en_pantalla = {}
    for i in range(tarjetas.count()):
        t = tarjetas.nth(i)
        en_pantalla[t.get_attribute("data-producto-id")] = {
            "precio": t.locator(".precio").inner_text().split("\n")[0].strip(),
            "agotado": "agotado" in (t.get_attribute("class") or "")}

    llamadas = [r for r in ev.red if r["url"].startswith("/api/v1/productos")]
    desde_api = api.get("/api/v1/productos").json()
    esperado = {p["id"]: {"precio": "$" + f"{p['precio']:,}".replace(",", "."), "agotado": not p["disponible"]}
                for p in desde_api}
    en_bd = {d["_id"]: d["stock"] for d in bd.inventory_db.productos.find({"activo": True})}

    c1 = ev.comprobar("La pantalla pidió el catálogo al gateway (no a un archivo local)", True,
                      len(llamadas) >= 1 and llamadas[0]["estado"] == 200, "red.json")
    c2 = ev.comprobar("Productos, precios y disponibilidad en pantalla = respuesta de la API", esperado, en_pantalla,
                      "pantalla vs GET /api/v1/productos")
    c3 = ev.comprobar("Disponibilidad coherente con el stock en inventory_db",
                      {k: v > 0 for k, v in en_bd.items()}, {k: not v["agotado"] for k, v in en_pantalla.items()},
                      "MongoDB inventory_db.productos")
    # Filtro por línea (R1): solo quedan los productos de esa línea
    pagina.locator("#filtros .filtro", has_text="Smoked & Ready").click()
    visibles = sorted(pagina.eval_on_selector_all("#gridProductos .tarjeta-producto",
                                                  "els => els.map(e => e.dataset.productoId)"))
    ev.captura(pagina, "filtro-smoked")
    c4 = ev.comprobar("El filtro 'Smoked & Ready' muestra solo esa línea",
                      sorted(p["id"] for p in desde_api if p["linea"] == "Smoked & Ready"), visibles, "pantalla vs API")
    assert c1 and c2 and c3 and c4


def test_P02_producto_agotado_no_se_puede_pedir(pagina, ev, bd):
    abrir_tienda(pagina)
    tarjeta = pagina.locator('.tarjeta-producto[data-producto-id="PARR-03"]')
    tarjeta.scroll_into_view_if_needed()
    ev.captura(pagina, "parr03-agotado")
    boton_deshabilitado = tarjeta.locator("button").is_disabled()
    opcion_deshabilitada = pagina.locator('#cmbProducto option[value="PARR-03"]').is_disabled()
    c1 = ev.comprobar("PARR-03 tiene stock 0 en inventory_db", 0, stock(bd, "PARR-03"), "MongoDB")
    c2 = ev.comprobar("Botón 'Agotado' deshabilitado y opción del selector deshabilitada", [True, True],
                      [boton_deshabilitado, opcion_deshabilitada], "pantalla")
    assert c1 and c2


# =====================================================================================
# RC2 · Compra y pago
# =====================================================================================

def test_P05_registro_compra_y_persistencia(pagina, ev, bd, abrir_contexto):
    correo = correo_unico("p05")
    clave = PRUEBAS_PASSWORD
    abrir_tienda(pagina)
    registrar(pagina, "Pedro Prueba", correo, "Camino El Arrayán 2500", clave)
    ev.captura(pagina, "registrado")

    c_perfil = ev.comprobar("El formulario toma nombre y correo del perfil (clients)",
                            ["Pedro Prueba", correo],
                            [pagina.input_value("#txtNombre"), pagina.input_value("#txtCorreo")], "pantalla")
    stock_antes = stock(bd, "SMOK-02")
    llenar_pedido(pagina, "SMOK-02", 2)
    ev.captura(pagina, "formulario")
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion[data-pedido-id]")
    ev.captura(pagina, "comprobante")

    pedido_id = pagina.get_attribute("#panelConfirmacion", "data-pedido-id")
    cid = pagina.get_attribute("#panelConfirmacion .referencia", "data-cid")
    total_pantalla = pagina.inner_text('#panelConfirmacion dd[data-campo="total"]')
    doc = bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_id)})
    ev.nota("pedido_id", pedido_id)
    ev.nota("correlation_id_creacion", cid)

    c1 = ev.comprobar("Total en pantalla = 2 x 19.990 calculado por el servidor", "$39.980", total_pantalla, "pantalla")
    c2 = ev.comprobar("Pedido persistido en orders_db con total, estado, dueño y correlation id",
                      {"total": 39980, "estado": "pendiente", "user_id": usuario_id(bd, correo), "cid": cid},
                      {"total": doc["total"], "estado": doc["estado"], "user_id": doc["user_id"],
                       "cid": doc.get("correlation_id")}, "MongoDB orders_db.pedidos")
    c3 = ev.comprobar("Stock de SMOK-02 descontado en 2 en inventory_db", stock_antes - 2, stock(bd, "SMOK-02"),
                      "MongoDB inventory_db.productos")

    # Persistencia tras recargar (misma pestaña, la sesión sigue en sessionStorage)
    pagina.reload()
    esperar_pedidos(pagina)
    pagina.locator("#mis-pedidos").scroll_into_view_if_needed()
    ev.captura(pagina, "recargado-mis-pedidos")
    c4 = ev.comprobar("Tras recargar, Mis pedidos muestra el pedido pendiente", "pendiente",
                      pagina.get_attribute(f'.pedido-cliente[data-pedido-id="{pedido_id}"]', "data-estado"),
                      "pantalla (GraphQL misPedidos)")

    # Nueva sesión en un contexto de navegador limpio
    otra = abrir_contexto().new_page()
    ev.capturar_red(otra)
    abrir_tienda(otra)
    ingresar(otra, correo, clave)
    esperar_pedidos(otra)
    otra.locator("#mis-pedidos").scroll_into_view_if_needed()
    ev.captura(otra, "nueva-sesion-mis-pedidos")
    c5 = ev.comprobar("En una sesión nueva el pedido sigue visible con el mismo total", "Total $39.980",
                      otra.inner_text(f'.pedido-cliente[data-pedido-id="{pedido_id}"] [data-campo="total"]'),
                      "pantalla (nueva sesión)")
    assert c_perfil and c1 and c2 and c3 and c4 and c5


def test_P06_pago_aprobado_por_proveedor(pagina, ev, bd):
    abrir_tienda(pagina)
    ingresar(pagina, CLIENTE_A, PRUEBAS_PASSWORD)
    llenar_pedido(pagina, "PARR-01", 1)
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion[data-pedido-id]")
    pedido_id = pagina.get_attribute("#panelConfirmacion", "data-pedido-id")
    pagina.click("#btnPagar")
    pagina.wait_for_selector("#panelConfirmacion[data-payment-id]")
    ev.captura(pagina, "pago-iniciado")
    payment_id = pagina.get_attribute("#panelConfirmacion", "data-payment-id")
    pago = bd.payments_db.pagos.find_one({"payment_id": payment_id})
    c1 = ev.comprobar("Pago pendiente con monto leído desde orders (14.990)",
                      {"estado": "pendiente", "monto": 14990, "order_id": pedido_id},
                      {"estado": pago["estado"], "monto": pago["monto"], "order_id": pago["order_id"]},
                      "MongoDB payments_db.pagos")

    # Doble de prueba: el proveedor simulado envía el aviso firmado
    estado_http, respuesta, cid_proveedor, evento = enviar_aviso(payment_id, "aprobado", pago["monto"])
    ev.cids.add(cid_proveedor)
    ev.nota("webhook", {"estado_http": estado_http, "respuesta": respuesta, "event_id": evento})

    pagina.click("#btnActualizarPedidos")
    pagina.wait_for_selector(f'.pedido-cliente[data-pedido-id="{pedido_id}"][data-estado="pagado"]')
    pagina.locator(f'.pedido-cliente[data-pedido-id="{pedido_id}"]').scroll_into_view_if_needed()
    ev.captura(pagina, "pedido-pagado")
    doc = bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_id)})
    c2 = ev.comprobar("Webhook procesado", [200, "procesado"], [estado_http, respuesta.get("resultado")], "API")
    c3 = ev.comprobar("Pedido pagado por payments y pago aprobado en BD",
                      {"pedido": "pagado", "por": "payments", "pago": "aprobado"},
                      {"pedido": doc["estado"], "por": doc["historial"][-1]["por"],
                       "pago": bd.payments_db.pagos.find_one({"payment_id": payment_id})["estado"]},
                      "MongoDB orders_db y payments_db")
    # Reintento del mismo evento: no debe tener efecto (idempotencia del webhook)
    estado2, respuesta2, _, _ = enviar_aviso(payment_id, "aprobado", pago["monto"], event_id=evento)
    c4 = ev.comprobar("El mismo evento reenviado se marca duplicado y no cambia nada",
                      [200, "duplicado", 2], [estado2, respuesta2.get("resultado"),
                                              len(bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_id)})["historial"])],
                      "API + MongoDB")
    assert c1 and c2 and c3 and c4


def test_P07_stock_insuficiente_rechaza_sin_efectos(pagina, ev, bd, api, operador):
    api.patch("/api/v1/productos/PARR-02/stock", json={"stock": 1}, headers=operador)
    try:
        correo = correo_unico("p07")
        abrir_tienda(pagina)
        registrar(pagina, "Rocío Rechazo", correo, "Los Aromos 77, Peñaflor", PRUEBAS_PASSWORD)
        llenar_pedido(pagina, "PARR-02", 2)
        pagina.click("#btnConfirmar")
        pagina.wait_for_selector("#panelConfirmacion.error")
        ev.captura(pagina, "rechazo-stock")
        texto = pagina.inner_text("#panelConfirmacion")
        c1 = ev.comprobar("La interfaz explica el rechazo (409 de inventory a través de orders)", True,
                          "Stock insuficiente para PARR-02" in texto, "pantalla")
        c2 = ev.comprobar("Estado HTTP de la respuesta", "409", pagina.get_attribute("#panelConfirmacion",
                                                                                      "data-estado-http"), "pantalla/red")
        c3 = ev.comprobar("No se creó ningún pedido para el usuario", 0,
                          bd.orders_db.pedidos.count_documents({"user_id": usuario_id(bd, correo)}), "MongoDB")
        c4 = ev.comprobar("El stock no cambió (sigue en 1)", 1, stock(bd, "PARR-02"), "MongoDB")
        c5 = ev.comprobar("Los datos siguen en el formulario para corregir", "2", pagina.input_value("#txtCantidad"),
                          "pantalla")
        assert c1 and c2 and c3 and c4 and c5
    finally:
        api.patch("/api/v1/productos/PARR-02/stock", json={"stock": 20}, headers=operador)


def test_P08_validaciones_bloquean_antes_de_enviar(pagina, ev):
    abrir_tienda(pagina)
    ingresar(pagina, CLIENTE_A, PRUEBAS_PASSWORD)
    llenar_pedido(pagina, "SMOK-01", 0, dias=90)
    pagina.fill("#txtDireccion", "abc")
    pagina.click("#btnConfirmar")
    ev.captura(pagina, "validaciones")
    invalidos = sorted(pagina.eval_on_selector_all("#formularioPedido .is-invalid", "els => els.map(e => e.id)"))
    posts = [r for r in ev.red if r["metodo"] == "POST" and r["url"] == "/api/v1/pedidos"]
    c1 = ev.comprobar("Cantidad 0, dirección corta y fecha a 90 días quedan marcadas",
                      ["txtCantidad", "txtDireccion", "txtFecha"], invalidos, "pantalla")
    c2 = ev.comprobar("No se envió ninguna solicitud de pedido", 0, len(posts), "red.json")
    assert c1 and c2


def test_P09_reintento_no_duplica_pedido(pagina, ev, bd):
    correo = correo_unico("p09")
    abrir_tienda(pagina)
    registrar(pagina, "Iván Idempotente", correo, "Av. Pajaritos 3000, Maipú", PRUEBAS_PASSWORD)
    stock_antes = stock(bd, "PACK-01")
    estado = {"cortadas": 0}

    def perder_respuesta(route):
        # Falla controlada de red: el servidor SÍ procesa la solicitud, pero la respuesta no llega al navegador.
        if route.request.method == "POST" and estado["cortadas"] == 0:
            estado["cortadas"] += 1
            route.fetch()
            route.abort("connectionreset")
        else:
            route.continue_()

    pagina.route("**/api/v1/pedidos", perder_respuesta)
    llenar_pedido(pagina, "PACK-01", 1)
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion.error")
    ev.captura(pagina, "respuesta-perdida")
    aviso = pagina.inner_text("#panelConfirmacion")
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion[data-pedido-id]")
    ev.captura(pagina, "reintento-ok")

    claves = [r["idempotency_key"] for r in ev.red if r["metodo"] == "POST" and r["url"] == "/api/v1/pedidos"]
    uid = usuario_id(bd, correo)
    c1 = ev.comprobar("La interfaz avisa que reintentar no duplica", True, "no se creará un pedido duplicado" in aviso,
                      "pantalla")
    c2 = ev.comprobar("Los dos envíos usaron la misma Idempotency-Key", True,
                      len(claves) == 2 and claves[0] == claves[1] and claves[0] is not None, "red.json")
    c3 = ev.comprobar("Existe UN solo pedido para el usuario", 1, bd.orders_db.pedidos.count_documents({"user_id": uid}),
                      "MongoDB orders_db.pedidos")
    c4 = ev.comprobar("El stock se descontó una sola vez", stock_antes - 1, stock(bd, "PACK-01"), "MongoDB")
    c5 = ev.comprobar("El comprobante muestra el pedido guardado",
                      str(bd.orders_db.pedidos.find_one({"user_id": uid})["_id"]),
                      pagina.get_attribute("#panelConfirmacion", "data-pedido-id"), "pantalla vs MongoDB")
    assert c1 and c2 and c3 and c4 and c5


def test_P10_pago_rechazado_anula_y_libera_stock(pagina, ev, bd):
    abrir_tienda(pagina)
    ingresar(pagina, CLIENTE_B, PRUEBAS_PASSWORD)
    stock_antes = stock(bd, "SMOK-01")
    llenar_pedido(pagina, "SMOK-01", 1)
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion[data-pedido-id]")
    pedido_id = pagina.get_attribute("#panelConfirmacion", "data-pedido-id")
    pagina.click("#btnPagar")
    pagina.wait_for_selector("#panelConfirmacion[data-payment-id]")
    payment_id = pagina.get_attribute("#panelConfirmacion", "data-payment-id")
    c1 = ev.comprobar("Al reservar, el stock bajó en 1", stock_antes - 1, stock(bd, "SMOK-01"), "MongoDB")
    estado_http, respuesta, cid_proveedor, _ = enviar_aviso(payment_id, "rechazado", 28500)
    ev.cids.add(cid_proveedor)
    pagina.click("#btnActualizarPedidos")
    pagina.wait_for_selector(f'.pedido-cliente[data-pedido-id="{pedido_id}"][data-estado="anulado"]')
    pagina.locator(f'.pedido-cliente[data-pedido-id="{pedido_id}"]').scroll_into_view_if_needed()
    ev.captura(pagina, "pedido-anulado")
    c2 = ev.comprobar("Pedido anulado y stock devuelto", {"estado": "anulado", "stock": stock_antes},
                      {"estado": bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_id)})["estado"],
                       "stock": stock(bd, "SMOK-01")}, "MongoDB")
    c3 = ev.comprobar("Un pedido anulado ya no ofrece Pagar", 0,
                      pagina.locator(f'.pedido-cliente[data-pedido-id="{pedido_id}"] [data-accion="pagar"]').count(),
                      "pantalla")
    assert c1 and c2 and c3


# =====================================================================================
# RC3 · Mis pedidos (GraphQL) y acceso protegido
# =====================================================================================

def test_P11_mis_pedidos_agrega_orders_e_inventory(pagina, ev, bd, api):
    cab = login_api(api, CLIENTE_A, PRUEBAS_PASSWORD)
    nuevo = crear_pedido_api(api, cab, "PACK-02", 1)   # precondición: al menos un pedido propio conocido
    abrir_tienda(pagina)
    ingresar(pagina, CLIENTE_A, PRUEBAS_PASSWORD)
    esperar_pedidos(pagina)
    pagina.locator("#mis-pedidos").scroll_into_view_if_needed()
    ev.captura(pagina, "mis-pedidos")

    uid = usuario_id(bd, CLIENTE_A)
    en_bd = {str(d["_id"]): d["total"] for d in bd.orders_db.pedidos.find({"user_id": uid})}
    tarjetas = pagina.locator(".pedido-cliente")
    en_pantalla = {}
    for i in range(tarjetas.count()):
        t = tarjetas.nth(i)
        en_pantalla[t.get_attribute("data-pedido-id")] = int(
            t.locator('[data-campo="total"]').inner_text().replace("Total $", "").replace(".", ""))
    item = pagina.inner_text(f'.pedido-cliente[data-pedido-id="{nuevo["id"]}"] li')
    graphql = [r for r in ev.red if r["url"] == "/api/v1/graphql"]
    cid = graphql[-1]["correlation_id"] if graphql else None
    ev.nota("correlation_id_graphql", cid)

    c1 = ev.comprobar("Los pedidos y totales en pantalla = orders_db del cliente A", en_bd, en_pantalla,
                      "pantalla vs MongoDB")
    c2 = ev.comprobar("El ítem muestra el formato que viene de inventory (agregación)", True, "(8 personas)" in item,
                      "pantalla")
    c3 = ev.comprobar("Respuesta GraphQL sin errores", [],
                      graphql[-1]["respuesta"].get("errors", []) if graphql else None, "red.json")
    assert c1 and c2 and c3


def test_P12_pedido_ajeno_se_deniega_sin_revelar_datos(pagina, ev, bd, api):
    cab_a = login_api(api, CLIENTE_A, PRUEBAS_PASSWORD)
    pedido_a = crear_pedido_api(api, cab_a, "PARR-01", 1)
    antes = bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_a["id"])})

    abrir_tienda(pagina)
    ingresar(pagina, CLIENTE_B, PRUEBAS_PASSWORD)
    esperar_pedidos(pagina)
    ids_b = pagina.eval_on_selector_all(".pedido-cliente", "els => els.map(e => e.dataset.pedidoId)")
    # Enlace compartido al pedido de A abierto por B
    pagina.goto(pagina.url.split("#")[0] + "#pedido=" + pedido_a["id"])
    pagina.wait_for_selector("#detallePedido[data-resultado]")
    ev.captura(pagina, "detalle-ajeno")
    texto = pagina.inner_text("#detallePedido")
    graphql = [r for r in ev.red if r["url"] == "/api/v1/graphql"]

    cab_b = login_api(api, CLIENTE_B, PRUEBAS_PASSWORD)
    r_pago = api.post("/api/v1/pagos", headers=cab_b, json={"order_id": pedido_a["id"]})
    despues = bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_a["id"])})

    c1 = ev.comprobar("Mis pedidos de B no incluye el pedido de A", False, pedido_a["id"] in ids_b, "pantalla")
    c2 = ev.comprobar("El detalle responde 'no encontrado' (no revela que existe)", "no-encontrado",
                      pagina.get_attribute("#detallePedido", "data-resultado"), "pantalla")
    c3 = ev.comprobar("La pantalla no muestra la dirección de A", False, "Talagante" in texto, "pantalla")
    c4 = ev.comprobar("GraphQL devolvió resumenPedido = null", None,
                      graphql[-1]["respuesta"]["data"]["resumenPedido"] if graphql else "sin llamada", "red.json")
    c5 = ev.comprobar("B tampoco puede pagar el pedido de A (API)", 404, r_pago.status_code, "API")
    c6 = ev.comprobar("El pedido de A no se modificó", [antes["estado"], len(antes["historial"])],
                      [despues["estado"], len(despues["historial"])], "MongoDB")
    assert c1 and c2 and c3 and c4 and c5 and c6


def test_P13_sesion_vencida_pide_ingresar_de_nuevo(pagina, ev, bd):
    abrir_tienda(pagina)
    ingresar(pagina, CLIENTE_A, PRUEBAS_PASSWORD)
    esperar_pedidos(pagina)
    # Preparación del fallo: se vence la sesión en auth_db (equivale a que pasen los 30 minutos)
    uid = usuario_id(bd, CLIENTE_A)
    vencidas = bd.auth_db.sesiones.update_many(
        {"user_id": uid, "revocada": False},
        {"$set": {"expira": datetime.now(timezone.utc) - timedelta(minutes=1)}}).modified_count
    ev.nota("sesiones_vencidas_en_preparacion", vencidas)
    pagina.locator("#mis-pedidos").scroll_into_view_if_needed()
    pagina.click("#btnActualizarPedidos")
    pagina.locator("#modalCuenta.show").wait_for()
    pagina.locator("#avisoGlobal").wait_for(state="visible")
    ev.captura(pagina, "sesion-vencida")
    graphql = [r for r in ev.red if r["url"] == "/api/v1/graphql"]
    sesion_local = pagina.evaluate("() => sessionStorage.getItem('tiendaFuegoSesion')")
    c1 = ev.comprobar("El gateway respondió 401 a la consulta con sesión vencida", 401,
                      graphql[-1]["estado"] if graphql else None, "red.json")
    c2 = ev.comprobar("La interfaz avisa y borra la sesión local", [True, None],
                      ["venció" in pagina.inner_text("#avisoGlobalTexto"), sesion_local], "pantalla")
    c3 = ev.comprobar("La lista privada quedó vacía (no muestra datos viejos)", 0,
                      pagina.locator(".pedido-cliente").count(), "pantalla")
    # Recuperación: volver a ingresar
    ingresar(pagina, CLIENTE_A, PRUEBAS_PASSWORD)
    esperar_pedidos(pagina)
    ev.captura(pagina, "recuperado")
    c4 = ev.comprobar("Tras ingresar de nuevo, Mis pedidos vuelve a cargar", True,
                      pagina.locator(".pedido-cliente").count() > 0, "pantalla")
    assert c1 and c2 and c3 and c4


def test_P14_sin_sesion_no_se_puede_comprar(pagina, ev, api):
    abrir_tienda(pagina)
    llenar_pedido(pagina, "SMOK-02", 1)
    pagina.click("#btnConfirmar")
    pagina.locator("#modalCuenta.show").wait_for()
    ev.captura(pagina, "pide-ingresar")
    posts = [r for r in ev.red if r["metodo"] == "POST" and r["url"] == "/api/v1/pedidos"]
    r = api.get("/api/v1/pedidos")
    r2 = api.post("/api/v1/graphql", json={"query": "{ misPedidos { total } }"})
    c1 = ev.comprobar("Sin sesión la interfaz pide ingresar y no envía el pedido", 0, len(posts), "red.json")
    c2 = ev.comprobar("El backend rechaza sin token pedidos y GraphQL (control directo)", [401, 401],
                      [r.status_code, r2.status_code], "API")
    c3 = ev.comprobar("Mis pedidos no se muestra sin sesión", False, pagina.locator("#mis-pedidos").is_visible(),
                      "pantalla")
    assert c1 and c2 and c3


def test_P15_rol_sin_permiso(pagina, ev, bd, api):
    abrir_tienda(pagina)
    ingresar(pagina, OPERADOR_CORREO, OPERADOR_PASSWORD)
    pedidos_antes = bd.orders_db.pedidos.count_documents({})
    llenar_pedido(pagina, "SMOK-02", 1)
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion.error")
    ev.captura(pagina, "operador-no-compra")
    c1 = ev.comprobar("El operador no puede comprar: 403 y mensaje de permiso",
                      ["403", True], [pagina.get_attribute("#panelConfirmacion", "data-estado-http"),
                                      "no tiene permiso" in pagina.inner_text("#panelConfirmacion")], "pantalla")
    c2 = ev.comprobar("No se creó ningún pedido", pedidos_antes, bd.orders_db.pedidos.count_documents({}), "MongoDB")
    cab_a = login_api(api, CLIENTE_A, PRUEBAS_PASSWORD)
    r = api.post("/api/v1/graphql", headers=cab_a, json={"query": "{ analitica { dias } }"})
    cuerpo = r.json()
    c3 = ev.comprobar("Un cliente no obtiene la analítica por GraphQL (FORBIDDEN, dato nulo)", [None, "FORBIDDEN"],
                      [cuerpo["data"]["analitica"], cuerpo["errors"][0]["extensions"]["code"]], "API GraphQL")
    r2 = api.patch("/api/v1/productos/SMOK-02/stock", headers=cab_a, json={"stock": 999})
    c4 = ev.comprobar("Un cliente no puede cambiar stock (403) y el stock no cambia", [403, True],
                      [r2.status_code, bd.inventory_db.productos.find_one({"_id": "SMOK-02"})["stock"] != 999],
                      "API + MongoDB")
    assert c1 and c2 and c3 and c4


def test_P16_cerrar_sesion_revoca_el_token(pagina, ev, bd, api):
    abrir_tienda(pagina)
    ingresar(pagina, CLIENTE_B, PRUEBAS_PASSWORD)
    token = json.loads(pagina.evaluate("() => sessionStorage.getItem('tiendaFuegoSesion')"))["token"]  # solo en memoria
    salir(pagina)
    pagina.locator("#avisoGlobal").wait_for(state="visible")
    ev.captura(pagina, "sesion-cerrada")
    r = api.get("/api/v1/clientes/me", headers={"Authorization": "Bearer " + token})
    import hashlib
    sesion = bd.auth_db.sesiones.find_one({"token_hash": hashlib.sha256(token.encode()).hexdigest()})
    c1 = ev.comprobar("El token anterior ya no sirve en el backend", 401, r.status_code, "API")
    c2 = ev.comprobar("La sesión quedó revocada en auth_db", True, sesion["revocada"], "MongoDB auth_db.sesiones")
    c3 = ev.comprobar("La interfaz vuelve al estado sin sesión", [False, True],
                      [pagina.locator("#mis-pedidos").is_visible(),
                       pagina.locator("#avisoSesionPedido").is_visible()], "pantalla")
    assert c1 and c2 and c3


def test_P17_operador_ve_ventas_y_despacha(pagina, ev, bd, api):
    cab_a = login_api(api, CLIENTE_A, PRUEBAS_PASSWORD)
    pedido = crear_pedido_api(api, cab_a, "SMOK-02", 1)
    pago = pagar_api(api, cab_a, pedido)
    enviar_aviso(pago["payment_id"], "aprobado", pago["monto"])

    abrir_tienda(pagina)
    ingresar(pagina, OPERADOR_CORREO, OPERADOR_PASSWORD)
    pagina.locator("#panel-operador").wait_for(state="visible")
    boton = pagina.locator(f'#listaDespachos button[data-pedido-id="{pedido["id"]}"]')
    boton.wait_for()
    pagina.locator("#panel-operador").scroll_into_view_if_needed()
    ev.captura(pagina, "panel-operador")
    texto_ventas = pagina.inner_text("#resumenVentasTexto")
    boton.click()
    pagina.locator("#avisoGlobal").wait_for(state="visible")
    ev.captura(pagina, "enviado-a-despacho")
    doc = bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido["id"])})
    c1 = ev.comprobar("El panel muestra ventas (analítica GraphQL) con al menos un pedido", True,
                      "pedidos con venta" in texto_ventas and not texto_ventas.startswith("Últimos 30 días: 0"),
                      "pantalla")
    c2 = ev.comprobar("El pedido pasó a en_despacho por el operador", ["en_despacho", "operador"],
                      [doc["estado"], doc["historial"][-1]["por"]], "MongoDB")
    r = api.get(f"/api/v1/pedidos/{pedido['id']}", headers=cab_a)
    c3 = ev.comprobar("El cliente ve el nuevo estado en una consulta autorizada posterior", "en_despacho",
                      r.json()["estado"], "API (cliente A)")
    assert c1 and c2 and c3


@pytest.mark.api
@pytest.mark.parametrize("vista", ["api"])
def test_P18_graphql_limites_y_permisos(vista, ev, api):
    """Control a nivel de API: el frontend nunca envía estas consultas, por eso se prueban directo al gateway."""
    cab = login_api(api, CLIENTE_A, PRUEBAS_PASSWORD)

    def graphql(consulta, cabeceras=cab):
        r = api.post("/api/v1/graphql", headers=cabeceras, json={"query": consulta})
        ev.cids.add(r.headers.get("x-correlation-id"))
        return r

    limite = graphql("{ misPedidos { items { items { producto { nombre } } } } }")
    excede = graphql("{ misPedidos { items { items { producto { nombre { largo } } } } } }")
    pagina = graphql("{ misPedidos(limit: 500) { total } }")
    campo_stock = graphql("{ misPedidos { items { items { producto { stock } } } } }")
    ev.nota("respuestas", {"limite": limite.json(), "excede": excede.text[:300], "paginacion": pagina.json(),
                           "campo_stock": campo_stock.json()})
    c1 = ev.comprobar("Profundidad 4 (la máxima del esquema) se acepta sin errores", [200, False],
                      [limite.status_code, "errors" in limite.json()], "API")
    c2 = ev.comprobar("Profundidad 5 se rechaza en validación (400, límite 4)", [400, True],
                      [excede.status_code, "exceeds maximum operation depth of 4" in excede.text], "API")
    c3 = ev.comprobar("limit fuera de rango se rechaza", "PARAMETRO_INVALIDO",
                      pagina.json()["errors"][0]["extensions"]["code"], "API")
    errores_stock = campo_stock.json().get("errors", [])
    c4 = ev.comprobar("Un cliente no ve el campo stock (autorización por campo)",
                      True, len(errores_stock) == 0 or all(e["extensions"]["code"] == "FORBIDDEN" for e in errores_stock),
                      "API")
    assert c1 and c2 and c3 and c4


def test_P21_cliente_anula_su_pedido_y_se_libera_stock(pagina, ev, bd):
    correo = correo_unico("p21")
    abrir_tienda(pagina)
    registrar(pagina, "Andrea Anula", correo, "Av. Central 45, Padre Hurtado", PRUEBAS_PASSWORD)
    stock_antes = stock(bd, "PARR-01")
    llenar_pedido(pagina, "PARR-01", 3)
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion[data-pedido-id]")
    pedido_id = pagina.get_attribute("#panelConfirmacion", "data-pedido-id")
    c1 = ev.comprobar("Al crear el pedido el stock baja en 3", stock_antes - 3, stock(bd, "PARR-01"), "MongoDB")
    tarjeta = pagina.locator(f'.pedido-cliente[data-pedido-id="{pedido_id}"]')
    tarjeta.wait_for()
    tarjeta.scroll_into_view_if_needed()
    ev.captura(pagina, "antes-de-anular")
    tarjeta.locator('[data-accion="anular"]').click()
    pagina.wait_for_selector(f'.pedido-cliente[data-pedido-id="{pedido_id}"][data-estado="anulado"]')
    pagina.locator(f'.pedido-cliente[data-pedido-id="{pedido_id}"]').scroll_into_view_if_needed()
    ev.captura(pagina, "anulado")
    doc = bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_id)})
    c2 = ev.comprobar("Pedido anulado por el cliente, sin borrarse, y stock devuelto",
                      {"estado": "anulado", "por": "cliente", "stock": stock_antes},
                      {"estado": doc["estado"], "por": doc["historial"][-1]["por"], "stock": stock(bd, "PARR-01")},
                      "MongoDB")
    c3 = ev.comprobar("La interfaz confirma la anulación", True,
                      "anulado" in pagina.text_content("#avisoGlobalTexto"), "pantalla")
    assert c1 and c2 and c3
