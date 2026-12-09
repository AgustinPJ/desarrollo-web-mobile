"""
Fallo controlado de una dependencia privada (inventory) y recuperación, iniciados desde el frontend.

La prueba DETIENE el servicio inventory real (detener.ps1 -Solo inventory), observa la interfaz y vuelve a
levantarlo (iniciar.ps1 -Solo inventory). En Windows se usan esos scripts; en otro entorno se pueden indicar
los comandos con COMANDO_DETENER_INVENTORY y COMANDO_INICIAR_INVENTORY.

P03  Catálogo con inventory detenido: mensaje comprensible, 503 controlado, botón Reintentar.
P04  Recuperación: con inventory de vuelta, Reintentar carga el catálogo sin recargar la página.
P19  Mis pedidos (GraphQL) con inventory detenido: datos de orders marcados como INCOMPLETOS, no como completos.
P20  Crear pedido con inventory detenido: 503, ningún pedido guardado; al volver inventory, el mismo pedido se crea.
"""
import os
import platform
import subprocess
import time

import httpx
import pytest
from bson import ObjectId

from conftest import (CLIENTE_A, PRUEBAS_PASSWORD, RAIZ_BACKEND, abrir_tienda, correo_unico, esperar_pedidos,
                      fecha_entrega, ingresar, llenar_pedido, login_api, registrar)

INVENTORY_HEALTH = "http://127.0.0.1:9001/health"


def comando(nombre, defecto):
    personalizado = os.getenv(nombre)
    if personalizado:
        return personalizado
    if platform.system() == "Windows":
        return defecto
    pytest.skip(f"Fuera de Windows defina {nombre}")


def inventory_responde():
    try:
        return httpx.get(INVENTORY_HEALTH, timeout=1.0).status_code == 200
    except httpx.HTTPError:
        return False


def esperar(condicion, segundos=25):
    limite = time.time() + segundos
    while time.time() < limite:
        if condicion():
            return True
        time.sleep(0.5)
    return False


def detener_inventory():
    cmd = comando("COMANDO_DETENER_INVENTORY",
                  f'powershell -ExecutionPolicy Bypass -File "{RAIZ_BACKEND / "detener.ps1"}" -Solo inventory')
    subprocess.run(cmd, shell=True, cwd=RAIZ_BACKEND, timeout=30)
    assert esperar(lambda: not inventory_responde()), "inventory no se detuvo"


def iniciar_inventory():
    cmd = comando("COMANDO_INICIAR_INVENTORY",
                  f'powershell -ExecutionPolicy Bypass -File "{RAIZ_BACKEND / "iniciar.ps1"}" -Solo inventory')
    subprocess.run(cmd, shell=True, cwd=RAIZ_BACKEND, timeout=60)
    assert esperar(inventory_responde), "inventory no volvió a responder"


@pytest.fixture
def inventory_detenido(ev):
    detener_inventory()
    ev.nota("inventory_detenido", time.strftime("%H:%M:%S"))
    yield
    if not inventory_responde():
        iniciar_inventory()
    ev.nota("inventory_iniciado", time.strftime("%H:%M:%S"))


def test_P03_P04_catalogo_inventory_caido_y_recuperacion(pagina, ev, inventory_detenido):
    abrir_tienda(pagina)
    pagina.locator("#catalogo").scroll_into_view_if_needed()
    ev.captura(pagina, "catalogo-sin-inventory")
    texto = pagina.text_content("#catalogoError")
    llamada = [r for r in ev.red if r["url"].startswith("/api/v1/productos")][-1]
    c1 = ev.comprobar("P03: la interfaz muestra un error comprensible con Reintentar y referencia", [True, True, True],
                      ["No pudimos cargar el catálogo" in texto, pagina.locator("#btnReintentarCatalogo").is_visible(),
                       pagina.locator("#catalogoError .referencia").count() == 1], "pantalla")
    c2 = ev.comprobar("P03: el gateway responde 503 controlado sin detalles internos",
                      [503, "Servicio no disponible"], [llamada["estado"], llamada["respuesta"]["detail"]], "red.json")

    iniciar_inventory()
    pagina.click("#btnReintentarCatalogo")
    pagina.wait_for_selector("#gridProductos .tarjeta-producto")
    ev.captura(pagina, "catalogo-recuperado")
    c3 = ev.comprobar("P04: tras levantar inventory, Reintentar carga los 7 productos sin recargar", 7,
                      pagina.locator("#gridProductos .tarjeta-producto").count(), "pantalla")
    assert c1 and c2 and c3


def test_P19_mis_pedidos_incompleto_con_inventory_caido(pagina, ev, api):
    # Precondición: el cliente A tiene al menos un pedido (se crea con inventory arriba).
    cab = login_api(api, CLIENTE_A, PRUEBAS_PASSWORD)
    r = api.post("/api/v1/pedidos", headers=cab, json={
        "items": [{"producto_id": "PARR-01", "cantidad": 1}],
        "direccion_entrega": "Av. Las Parcelas 1234, Talagante", "fecha_entrega": fecha_entrega()})
    assert r.status_code == 201, r.text
    detener_inventory()
    ev.nota("inventory_detenido", time.strftime("%H:%M:%S"))
    try:
        abrir_tienda(pagina)  # catálogo en error (esperado); se prueba la vista privada
        ingresar(pagina, CLIENTE_A, PRUEBAS_PASSWORD)
        esperar_pedidos(pagina)
        pagina.locator("#mis-pedidos").scroll_into_view_if_needed()
        ev.captura(pagina, "mis-pedidos-incompleto")
        graphql = [r for r in ev.red if r["url"] == "/api/v1/graphql"][-1]
        codigos = sorted({e["extensions"]["code"] for e in graphql["respuesta"].get("errors", [])})
        c1 = ev.comprobar("GraphQL entrega los pedidos (orders) junto con errores de inventory",
                          [True, ["SERVICIO_NO_DISPONIBLE"]],
                          [len(graphql["respuesta"]["data"]["misPedidos"]["items"]) > 0, codigos], "red.json")
        c2 = ev.comprobar("La interfaz marca la información como incompleta (no la presenta como completa)",
                          [True, True], [pagina.locator("#avisoIncompleto").is_visible(),
                                         "Información incompleta" in pagina.text_content("#avisoIncompleto")],
                          "pantalla")
        c3 = ev.comprobar("Los pedidos se ven con el nombre guardado al comprar", True,
                          pagina.locator(".pedido-cliente li").count() > 0, "pantalla")
    finally:
        iniciar_inventory()
        ev.nota("inventory_iniciado", time.strftime("%H:%M:%S"))
    pagina.click("#btnActualizarPedidos")
    esperar_pedidos(pagina)
    pagina.wait_for_timeout(500)
    ev.captura(pagina, "mis-pedidos-recuperado")
    c4 = ev.comprobar("Con inventory de vuelta, Actualizar quita el aviso de información incompleta", False,
                      pagina.locator("#avisoIncompleto").is_visible(), "pantalla")
    assert c1 and c2 and c3 and c4


def test_P20_pedido_con_inventory_caido_no_se_guarda(pagina, ev, bd):
    correo = correo_unico("p20")
    # La página se abre con inventory arriba (para tener el catálogo) y se detiene antes de confirmar.
    abrir_tienda(pagina)
    registrar(pagina, "Fabián Fallo", correo, "Calle Larga 900, Buin", PRUEBAS_PASSWORD)
    llenar_pedido(pagina, "SMOK-02", 1)
    detener_inventory()
    ev.nota("inventory_detenido", time.strftime("%H:%M:%S"))
    try:
        pagina.click("#btnConfirmar")
        pagina.wait_for_selector("#panelConfirmacion.error")
        ev.captura(pagina, "pedido-503")
        uid = str(bd.auth_db.usuarios.find_one({"email": correo})["_id"])
        c1 = ev.comprobar("La interfaz informa servicio no disponible (503) y conserva los datos", ["503", "1"],
                          [pagina.get_attribute("#panelConfirmacion", "data-estado-http"),
                           pagina.input_value("#txtCantidad")], "pantalla")
        c2 = ev.comprobar("No se guardó ningún pedido", 0, bd.orders_db.pedidos.count_documents({"user_id": uid}),
                          "MongoDB")
    finally:
        iniciar_inventory()
        ev.nota("inventory_iniciado", time.strftime("%H:%M:%S"))
    pagina.click("#btnConfirmar")
    pagina.wait_for_selector("#panelConfirmacion[data-pedido-id]")
    ev.captura(pagina, "pedido-recuperado")
    pedido_id = pagina.get_attribute("#panelConfirmacion", "data-pedido-id")
    c3 = ev.comprobar("Con inventory de vuelta, el mismo formulario crea UN pedido", [1, "pendiente"],
                      [bd.orders_db.pedidos.count_documents({"user_id": uid}),
                       bd.orders_db.pedidos.find_one({"_id": ObjectId(pedido_id)})["estado"]], "MongoDB")
    assert c1 and c2 and c3
