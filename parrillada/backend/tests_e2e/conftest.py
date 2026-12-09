"""
Suite de recorridos de extremo a extremo (Evaluación 3).

Cada prueba parte en el FRONTEND real (Chromium con Playwright), pasa por el API Gateway y los servicios reales,
y se verifica de forma independiente de la pantalla: consulta a MongoDB, consulta autorizada a la API y
líneas de log con el mismo X-Correlation-Id.

Evidencias que deja cada prueba en docs/eval3/evidencias/<RUN_ID>/<prueba>-<vista>/:
    captura-*.jpg       capturas de la pantalla en los momentos clave
    red.json            solicitudes y respuestas al gateway (Authorization, contraseñas y tokens enmascarados)
    verificacion.json   lo que se comprobó fuera de la pantalla (MongoDB, API) y el resultado esperado/observado
    trazas.txt          líneas de backend/logs/*.log con los correlation id de esa prueba
Y por ejecución: ejecucion.json (contexto) y resultados.md (tabla de resultados).

Variables:
    RUN_ID (obligatoria), EJECUTOR, FRONTEND_URL, GATEWAY_URL, MONGO_URI,
    OPERADOR_PASSWORD, PRUEBAS_PASSWORD (las mismas de datos/restaurar.py), CHROMIUM_PATH (opcional)
"""
import json
import os
import platform
import re
import subprocess
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import sync_playwright
from pymongo import MongoClient

RAIZ_BACKEND = Path(__file__).resolve().parent.parent
RAIZ_PARRILLADA = RAIZ_BACKEND.parent
CARPETA_LOGS = Path(os.getenv("LOG_DIR", RAIZ_BACKEND / "logs"))

FRONTEND_URL = os.getenv(
    "FRONTEND_URL", "http://localhost/desarrollo-web-mobile/desarrollo-web-mobile/parrillada/parrillada_frontend/")
GATEWAY = os.getenv("GATEWAY_URL", "http://127.0.0.1:8000")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
RUN_ID = os.getenv("RUN_ID", "")
EJECUTOR = os.getenv("EJECUTOR", "sin-declarar")
OPERADOR_CORREO = os.getenv("OPERADOR_CORREO", "operador@tiendadelfuego.cl")
OPERADOR_PASSWORD = os.getenv("OPERADOR_PASSWORD", "")
PRUEBAS_PASSWORD = os.getenv("PRUEBAS_PASSWORD", "")
CLIENTE_A = "carlos.silva@correo.test"
CLIENTE_B = "ana.rojas@correo.test"

# Viewports declarados en el protocolo. El móvil es EMULACIÓN de Chromium (no es un dispositivo físico).
VISTAS = {
    "escritorio": {"viewport": {"width": 1440, "height": 900}},
    "movil": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True,
              "device_scale_factor": 2,
              "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"},
}

RESULTADOS = []


def carpeta_run():
    return RAIZ_PARRILLADA / "docs" / "eval3" / "evidencias" / RUN_ID


def commit_actual():
    try:
        salida = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ_PARRILLADA,
                                capture_output=True, text=True, timeout=5)
        # Las evidencias que se van generando no cuentan como cambios del código evaluado
        cambios = subprocess.run(["git", "status", "--porcelain", "--", ".", ":(exclude)docs/eval3/evidencias"],
                                 cwd=RAIZ_PARRILLADA,
                                 capture_output=True, text=True, timeout=5)
        commit = salida.stdout.strip() or "desconocido"
        return commit + ("+cambios-sin-commit" if cambios.stdout.strip() else "")
    except Exception:
        return "desconocido"


def ahora_local():
    return datetime.now().astimezone().isoformat(timespec="seconds")


# ---------- Enmascarado de credenciales (protección de evidencias) ----------

CAMPOS_SECRETOS = {"password", "access_token", "token"}


def enmascarar(valor):
    if isinstance(valor, dict):
        return {k: ("***" if k in CAMPOS_SECRETOS else enmascarar(v)) for k, v in valor.items()}
    if isinstance(valor, list):
        return [enmascarar(v) for v in valor]
    return valor


def cuerpo_json(texto):
    if not texto:
        return None
    try:
        return enmascarar(json.loads(texto))
    except (ValueError, TypeError):
        return "(no JSON, %d bytes)" % len(texto)


# ---------- Evidencia por prueba ----------

class Evidencia:
    def __init__(self, nombre, vista):
        self.nombre = nombre
        self.vista = vista
        self.carpeta = carpeta_run() / f"{nombre}-{vista}"
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.red = []
        self.verificacion = {"prueba": nombre, "vista": vista, "inicio": ahora_local(), "comprobaciones": []}
        self.cids = set()
        self.n_capturas = 0

    def capturar_red(self, page):
        def al_responder(respuesta):
            solicitud = respuesta.request
            if not solicitud.url.startswith(GATEWAY):
                return
            cabeceras = solicitud.headers
            try:
                cuerpo_resp = cuerpo_json(respuesta.text())
            except Exception:
                cuerpo_resp = None
            cid = respuesta.headers.get("x-correlation-id") or cabeceras.get("x-correlation-id")
            if cid:
                self.cids.add(cid)
            self.red.append({
                "hora": ahora_local(),
                "metodo": solicitud.method,
                "url": solicitud.url.replace(GATEWAY, ""),
                "estado": respuesta.status,
                "correlation_id": cid,
                "idempotency_key": cabeceras.get("idempotency-key"),
                "con_sesion": "authorization" in cabeceras,
                "solicitud": cuerpo_json(solicitud.post_data),
                "respuesta": cuerpo_resp,
            })

        def al_fallar(solicitud):
            if not solicitud.url.startswith(GATEWAY) or solicitud.method == "OPTIONS":
                return
            cid = solicitud.headers.get("x-correlation-id")
            if cid:
                self.cids.add(cid)
            self.red.append({
                "hora": ahora_local(), "metodo": solicitud.method, "url": solicitud.url.replace(GATEWAY, ""),
                "estado": "sin respuesta", "error": solicitud.failure, "correlation_id": cid,
                "idempotency_key": solicitud.headers.get("idempotency-key"),
                "solicitud": cuerpo_json(solicitud.post_data),
            })

        page.on("response", al_responder)
        page.on("requestfailed", al_fallar)

    def captura(self, page, etiqueta):
        # Espera a que termine el desplazamiento suave (scrollIntoView smooth) para no capturar a medio camino.
        page.evaluate("""() => new Promise((listo) => {
            let ultimo = -1, quietos = 0;
            const revisar = () => {
                quietos = (window.scrollY === ultimo) ? quietos + 1 : 0;
                ultimo = window.scrollY;
                if (quietos >= 4) { listo(); } else { setTimeout(revisar, 60); }
            };
            revisar();
        })""")
        self.n_capturas += 1
        page.screenshot(path=str(self.carpeta / f"captura-{self.n_capturas:02d}-{etiqueta}.jpg"), full_page=False,
                        type="jpeg", quality=70)

    def comprobar(self, descripcion, esperado, observado, fuente):
        """Registra la comprobación (esperado vs observado) ANTES de evaluar el assert."""
        ok = esperado == observado
        self.verificacion["comprobaciones"].append({
            "descripcion": descripcion, "fuente": fuente,
            "esperado": esperado, "observado": observado, "cumple": ok})
        return ok

    def nota(self, clave, valor):
        self.verificacion[clave] = valor

    def cerrar(self):
        self.verificacion["fin"] = ahora_local()
        self.verificacion["correlation_ids"] = sorted(self.cids)
        (self.carpeta / "red.json").write_text(json.dumps(self.red, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.carpeta / "verificacion.json").write_text(
            json.dumps(self.verificacion, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        time.sleep(0.5)  # da tiempo a que los servicios escriban la última línea de log
        lineas = []
        if CARPETA_LOGS.exists():
            for archivo in sorted(CARPETA_LOGS.glob("*.log")):
                for linea in archivo.read_text(encoding="utf-8", errors="replace").splitlines():
                    m = re.search(r"cid=(\S+)", linea)
                    if m and m.group(1) in self.cids:
                        lineas.append(f"[{archivo.stem}] {linea}")
        lineas.sort(key=lambda l: l.split("] ", 1)[1][:23])
        (self.carpeta / "trazas.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")


# ---------- Fixtures ----------

def pytest_configure(config):
    config.addinivalue_line("markers", "inventory_caido: requiere inventory DETENIDO (lo hace ejecutar.ps1)")
    config.addinivalue_line("markers", "recuperacion: se ejecuta después de volver a levantar inventory")
    config.addinivalue_line("markers", "api: control a nivel de API (sin navegador)")
    if not RUN_ID:
        raise pytest.UsageError("Defina RUN_ID (ej. RUN01) para identificar la ejecución y sus evidencias")


@pytest.fixture(scope="session")
def bd():
    cliente = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    yield cliente
    cliente.close()


@pytest.fixture(scope="session")
def api():
    with httpx.Client(base_url=GATEWAY, timeout=10.0) as cliente:
        yield cliente


def login_api(api, correo, clave):
    r = api.post("/api/v1/auth/login", json={"correo": correo, "password": clave})
    assert r.status_code == 200, f"login de preparación falló: {r.status_code}"
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="session")
def operador(api):
    if not OPERADOR_PASSWORD:
        pytest.exit("Defina OPERADOR_PASSWORD")
    return login_api(api, OPERADOR_CORREO, OPERADOR_PASSWORD)


@pytest.fixture(scope="session")
def contexto_ejecucion(bd):
    """Contexto de la ejecución: versión, entorno, navegador y estado inicial de los datos."""
    if not PRUEBAS_PASSWORD:
        pytest.exit("Defina PRUEBAS_PASSWORD (la misma usada en datos/restaurar.py)")
    carpeta_run().mkdir(parents=True, exist_ok=True)
    datos = {
        "run_id": RUN_ID,
        "ejecutor": EJECUTOR,
        "commit": commit_actual(),
        "inicio": ahora_local(),
        "zona_horaria": datetime.now().astimezone().strftime("%z"),
        "sistema": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "frontend_url": FRONTEND_URL,
        "gateway_url": GATEWAY,
        "vistas": {k: v["viewport"] for k, v in VISTAS.items()},
        "movil_es_emulacion": True,
        "estado_inicial": {
            "pedidos": bd.orders_db.pedidos.count_documents({}),
            "pagos": bd.payments_db.pagos.count_documents({}),
            "usuarios": bd.auth_db.usuarios.count_documents({}),
            "stock": {p["_id"]: p["stock"] for p in bd.inventory_db.productos.find({}, {"stock": 1}).sort("_id", 1)},
        },
    }
    return datos


@pytest.fixture(scope="session")
def navegador(contexto_ejecucion):
    with sync_playwright() as p:
        opciones = {"headless": os.getenv("HEADLESS", "1") != "0"}
        if os.getenv("CHROMIUM_PATH"):
            opciones["executable_path"] = os.getenv("CHROMIUM_PATH")
        browser = p.chromium.launch(**opciones)
        contexto_ejecucion["navegador"] = f"Chromium {browser.version} (Playwright)"
        yield browser
        browser.close()


@pytest.fixture(params=list(VISTAS.keys()))
def vista(request):
    return request.param


@pytest.fixture
def abrir_contexto(navegador, vista):
    """Crea contextos de navegador NUEVOS (sesión limpia) con la vista de la prueba."""
    contextos = []

    def crear():
        contexto = navegador.new_context(locale="es-CL", timezone_id="America/Santiago", **VISTAS[vista])
        contextos.append(contexto)
        return contexto

    yield crear
    for c in contextos:
        c.close()


@pytest.fixture
def ev(request, vista):
    nombre = request.node.originalname.replace("test_", "")
    evidencia = Evidencia(nombre, vista)
    evidencia.nota("viewport", VISTAS[vista]["viewport"] if vista in VISTAS else "sin navegador (API)")
    yield evidencia
    evidencia.cerrar()


@pytest.fixture
def pagina(abrir_contexto, ev):
    page = abrir_contexto().new_page()
    ev.capturar_red(page)
    yield page


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    resultado = yield
    reporte = resultado.get_result()
    if reporte.when == "call" or (reporte.when == "setup" and reporte.outcome != "passed"):
        estado = {"passed": "aprobada", "failed": "fallida", "skipped": "no ejecutada"}[reporte.outcome]
        if reporte.when == "setup" and reporte.outcome == "failed":
            estado = "bloqueada"
        motivo = ""
        if reporte.outcome != "passed" and reporte.longrepr is not None:
            texto = str(reporte.longrepr)
            motivo = texto.strip().splitlines()[-1][:300] if texto.strip() else ""
        vista_actual = item.callspec.params.get("vista", "-") if hasattr(item, "callspec") else "-"
        RESULTADOS.append({"prueba": item.originalname.replace("test_", ""), "vista": vista_actual,
                           "resultado": estado, "duracion_s": round(reporte.duration, 1), "motivo": motivo,
                           "hora": ahora_local()})


def pytest_sessionfinish(session, exitstatus):
    if not RUN_ID or not RESULTADOS:
        return
    carpeta = carpeta_run()
    carpeta.mkdir(parents=True, exist_ok=True)
    sufijo = os.getenv("TRAMO", "principal")
    (carpeta / f"resultados-{sufijo}.json").write_text(json.dumps(RESULTADOS, ensure_ascii=False, indent=2),
                                                        encoding="utf-8")
    lineas = [f"# Resultados {RUN_ID} · tramo {sufijo}", "",
              "| Prueba | Vista | Resultado | Duración (s) | Hora | Motivo |", "| --- | --- | --- | --- | --- | --- |"]
    for r in RESULTADOS:
        lineas.append(f"| {r['prueba']} | {r['vista']} | {r['resultado']} | {r['duracion_s']} | {r['hora']} | "
                      f"{r['motivo'].replace('|', '/')} |")
    (carpeta / f"resultados-{sufijo}.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")


@pytest.fixture(scope="session", autouse=True)
def guardar_contexto(contexto_ejecucion):
    yield
    contexto_ejecucion["fin"] = ahora_local()
    sufijo = os.getenv("TRAMO", "principal")
    (carpeta_run() / f"ejecucion-{sufijo}.json").write_text(
        json.dumps(contexto_ejecucion, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- Acciones de interfaz reutilizables ----------

def abrir_tienda(page, ruta=""):
    page.goto(FRONTEND_URL + ruta)
    page.wait_for_selector("#gridProductos .tarjeta-producto, #catalogoError", timeout=15000)


def abrir_menu_si_movil(page):
    toggler = page.locator(".navbar-toggler")
    if toggler.is_visible() and not page.locator("#menuPrincipal").is_visible():
        toggler.click()
        page.locator("#menuPrincipal.show").wait_for()


def boton_cuenta(page, texto):
    abrir_menu_si_movil(page)
    return page.locator(".zona-cuenta button:visible", has_text=texto).first


def ingresar(page, correo, clave):
    if not page.locator("#modalCuenta.show").is_visible():
        boton_cuenta(page, "Ingresar").click()
    page.locator("#modalCuenta.show").wait_for()
    page.locator("#tabIngresar").click()
    page.fill("#txtLoginCorreo", correo)
    page.fill("#txtLoginClave", clave)
    page.click("#btnLogin")
    page.locator("#modalCuenta").wait_for(state="hidden", timeout=10000)
    page.locator("#mis-pedidos").wait_for(state="visible")


def registrar(page, nombre, correo, direccion, clave):
    boton_cuenta(page, "Ingresar").click()
    page.locator("#modalCuenta.show").wait_for()
    page.locator("#tabRegistro").click()
    page.fill("#txtRegNombre", nombre)
    page.fill("#txtRegCorreo", correo)
    page.fill("#txtRegDireccion", direccion)
    page.fill("#txtRegClave", clave)
    page.click("#btnRegistro")
    page.locator("#modalCuenta").wait_for(state="hidden", timeout=10000)


def salir(page):
    boton_cuenta(page, "Salir").click()


def esperar_pedidos(page):
    page.wait_for_selector("#listaPedidos .pedido-cliente, #pedidosVacio, #listaPedidos .error", timeout=10000)


def llenar_pedido(page, producto_id, cantidad, dias=3):
    page.locator("#pedidos").scroll_into_view_if_needed()
    page.select_option("#cmbProducto", producto_id)
    page.fill("#txtCantidad", str(cantidad))
    page.fill("#txtFecha", (date.today() + timedelta(days=dias)).isoformat())


def correo_unico(prefijo):
    return f"{prefijo}.{uuid.uuid4().hex[:8]}@correo.test"


def fecha_entrega(dias=3):
    return (date.today() + timedelta(days=dias)).isoformat()
