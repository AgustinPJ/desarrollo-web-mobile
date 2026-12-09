# La Tienda del Fuego · Tienda integrada (Evaluación 3)

Tienda parrillera "La Tienda del Fuego" (Desarrollo Web y Mobile, UNAB, Caso N.º 20).
Integrantes: Agustín Pacheco y David León.

En la Evaluación 1 hicimos el frontend, en la Evaluación 2 el backend seguro y en la Evaluación 3 los integramos:
el frontend ya no usa datos locales, todo pasa por el API Gateway real (catálogo, cuenta, pedido, pago, Mis pedidos
y panel del operador), y la integración se valida con recorridos automáticos en escritorio y móvil.

## Estructura

```text
parrillada/
├── README.md
├── parrillada_frontend/   Frontend (Bootstrap 5 + JavaScript); js/api.js habla con el gateway
├── backend/
│   ├── services/          gateway, auth, clients, inventory, orders, payments y graphql
│   ├── vault/             carga y rotación de secretos (cargar_secretos.py)
│   ├── datos/             cargar_datos.py y restaurar.py (estado inicial de las pruebas)
│   ├── tests/             regresión de la API (Evaluación 2)
│   ├── tests_e2e/         recorridos E2E con Playwright, proveedor de pagos simulado y ejecutar.ps1
│   └── iniciar.ps1, detener.ps1, requirements.txt, .env.example
├── docs/
│   ├── eval3/             informe, protocolo, matriz de trazabilidad, bitácora y evidencias por ejecución
│   └── INFORME.md, diagramas/, evidencias/   (Evaluación 2)
└── mensajeria/            PR semanal de mensajería (STOMP)
```

## Documentos

- Evaluación 3: [`docs/eval3/INFORME-EVAL3.md`](docs/eval3/INFORME-EVAL3.md), con
  [protocolo](docs/eval3/protocolo.md), [matriz de trazabilidad](docs/eval3/matriz-trazabilidad.csv),
  [bitácora](docs/eval3/bitacora.md) y evidencias en `docs/eval3/evidencias/RUNxx/` (cada una con `indice.md`).
- Evaluación 2: [`docs/INFORME.md`](docs/INFORME.md) (también en PDF), diagramas en `docs/diagramas/`.

## Arquitectura

| Servicio | Puerto | Tecnología | Responsabilidad | Base de datos |
| --- | --- | --- | --- | --- |
| gateway | 8000 | FastAPI + httpx | Única entrada: rutas explícitas, sesión, roles, rate limit, correlation id | — |
| auth | 8100 | FastAPI + Motor | Registro, login (bcrypt), introspección y logout | `auth_db` |
| clients | 9004 | FastAPI + Motor | Perfil del cliente (nombre, correo, dirección) | `clients_db` |
| inventory | 9001 | FastAPI + Motor | Catálogo, stock y reservas atómicas | `inventory_db` |
| orders | 9002 | FastAPI + Motor | Pedidos, total calculado en servidor, estados, analítica | `orders_db` |
| payments | 9003 | FastAPI + Motor | Inicio de pago y webhook firmado (HMAC) e idempotente | `payments_db` |
| graphql | 4000 | Node + Apollo | Agregaciones privadas (`misPedidos`, `resumenPedido`, `analitica`) | ninguna |
| Vault | 8200 | HashiCorp Vault (dev) | Secretos de integración, una política por servicio | — |
| frontend | 80 | Apache (XAMPP) | Pantallas; llama solo al gateway (CORS) | — |

- Todos los servicios internos escuchan solo en `127.0.0.1` y rechazan con **403** cualquier llamada sin el
  secreto de su tramo (`X-Service-Name` + `X-Service-Secret`). Cada tramo (ej. `gateway -> orders`,
  `payments -> orders`) tiene un secreto distinto, guardado en Vault.
- El gateway descarta las cabeceras de identidad del cliente y envía solo la identidad verificada con auth
  (`X-User-Id`, `X-User-Roles`).
- Cada servicio lee de Vault solo su propia ruta (`secret/parrillada/<servicio>`) con un token de política
  de solo lectura.
- Se ejecuta en local, sin Docker.

## Requisitos

- Python 3.11 con el entorno `.venv` en la raíz del repositorio
- Node.js 18 o superior
- MongoDB local en `localhost:27017`
- Vault (`vault.exe`) en el PATH
- XAMPP (Apache) con el repositorio dentro de `htdocs`, para servir el frontend

## Puesta en marcha

Todo se ejecuta desde la carpeta `parrillada/backend/` en PowerShell (desde `parrillada/`: `cd backend`).

1. Dependencias (una vez):

   ```powershell
   cd backend
   ..\..\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   cd services\graphql; npm install; cd ..\..
   python -m playwright install chromium
   ```

2. Vault en modo dev, en una ventana aparte que queda abierta (el valor del token lo inventa usted):

   ```powershell
   vault server -dev -dev-root-token-id="<token-root-de-desarrollo>"
   ```

3. Cargar los secretos (genera un secreto por tramo, políticas y un token por servicio en `backend/.tokens`,
   archivo que no se sube al repositorio). Volver a ejecutarlo rota todos los secretos:

   ```powershell
   $env:VAULT_ADDR = "http://127.0.0.1:8200"
   $env:VAULT_TOKEN = "<token-root-de-desarrollo>"
   python vault/cargar_secretos.py
   ```

4. Datos de prueba. `restaurar.py` deja el estado inicial de las pruebas: borra pedidos, pagos, sesiones y usuarios
   (conserva los índices) y carga los 7 productos, el operador y dos clientes ficticios
   (`carlos.silva@correo.test`, `ana.rojas@correo.test`):

   ```powershell
   $env:OPERADOR_PASSWORD = "<clave-de-prueba>"
   $env:PRUEBAS_PASSWORD = "<clave-clientes-de-prueba>"
   python datos/restaurar.py --confirmar
   ```

   (`python datos/cargar_datos.py` carga productos y operador sin borrar nada.)

5. Iniciar y detener los servicios:

   ```powershell
   .\iniciar.ps1
   .\detener.ps1
   .\detener.ps1 -Solo inventory   # un solo servicio (lo usan las pruebas de falla)
   .\iniciar.ps1 -Solo inventory
   ```

   Cada servicio escribe su log en `backend/logs/<servicio>.log` con el correlation id de cada solicitud
   (carpeta fuera del repositorio).

6. Abrir la tienda con Apache de XAMPP encendido:
   `http://localhost/desarrollo-web-mobile/desarrollo-web-mobile/parrillada/parrillada_frontend/`.
   El gateway acepta ese origen por CORS (`CORS_ORIGENES` en `.env.example`).

   Vault en modo dev guarda en memoria: si se cierra, repetir los pasos 2, 3 y 5.

## Pruebas

### Ejecución formal de la Evaluación 3

Con todo levantado (Mongo, Vault con secretos, servicios y Apache), desde `parrillada/backend/`:

```powershell
$env:OPERADOR_PASSWORD = "<clave-de-prueba>"; $env:PRUEBAS_PASSWORD = "<clave-clientes-de-prueba>"
.\tests_e2e\ejecutar.ps1 -RunId RUN01 -Ejecutor "<nombre>"
```

Restaura el estado inicial, ejecuta los recorridos P01 a P21 en escritorio (1440×900) y móvil emulado (390×844),
corre la regresión de la API y escribe `docs/eval3/evidencias/RUN01/` con capturas, solicitudes (credenciales
enmascaradas), comprobaciones contra MongoDB, trazas por correlation id, `resumen.md` e `indice.md`. No sobrescribe
una ejecución existente. Consolidado de dos ejecuciones: `python tests_e2e/resumen.py RUN01 RUN02`.

El pago lo confirma `tests_e2e/proveedor_simulado.py`, un doble de prueba del proveedor que firma el webhook con la
clave que lee de Vault.

### Regresión de la API (Evaluación 2)

Con todo levantado, desde `parrillada/backend/`:

```powershell
$env:OPERADOR_PASSWORD = "<clave-de-prueba>"
python -m pytest tests -v
```

- `backend/tests/test_seguridad.py`: anónimo 200, sin sesión 401, rol sin permiso 403, acceso directo 403,
  cabeceras falsas, bcrypt, logout, pago con monto alterado, webhook con firma inválida, duplicado y rechazado,
  mínimo privilegio en Vault.
- `backend/tests/test_negocio.py`: total calculado en servidor, stock insuficiente 409, compras simultáneas,
  idempotencia, pedido ajeno 404, transición inválida 409, anulación que libera stock, agregaciones GraphQL,
  campos restringidos, límite de profundidad y paginación.
- `backend/tests/test_zz_limite_solicitudes.py`: rate limit del login (429). Deja el login bloqueado 1 minuto:
  esperar antes de volver a correr las pruebas.
- `backend/tests/prueba_inventory_caido.py`: con inventory detenido, el gateway responde 503 controlado y GraphQL
  devuelve error parcial.
- `backend/tests/demo_flujos.py`: recorrido completo (compra, pago, despacho, controles de acceso y logout) mostrando cada respuesta.
- `backend/tests/prueba_carga.py`: p50, p95, throughput y errores (iniciar el gateway con `$env:LIMITE_POR_MINUTO="100000"`).

## Rutas del gateway

| Verbo | Ruta | Acceso | Destino |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/registro` | anónimo | auth |
| POST | `/api/v1/auth/login` | anónimo | auth |
| POST | `/api/v1/auth/logout` | autenticado | auth |
| GET, PUT | `/api/v1/clientes/me` | autenticado | clients |
| GET | `/api/v1/clientes`, `/api/v1/clientes/{id}` | operador | clients |
| GET | `/api/v1/productos`, `/api/v1/productos/{id}` | anónimo | inventory |
| POST, PUT | `/api/v1/productos`, `/api/v1/productos/{id}` | operador | inventory |
| PATCH | `/api/v1/productos/{id}/stock` | operador | inventory |
| POST | `/api/v1/pedidos` | cliente | orders |
| GET | `/api/v1/pedidos`, `/api/v1/pedidos/{id}` | autenticado (solo los propios) | orders |
| POST | `/api/v1/pedidos/{id}/anular` | autenticado (solo los propios) | orders |
| PATCH | `/api/v1/pedidos/{id}/estado` | operador | orders |
| POST | `/api/v1/pagos` | cliente | payments |
| GET | `/api/v1/pagos/{id}` | autenticado (solo los propios) | payments |
| POST | `/api/v1/pagos/webhook` | proveedor (firma HMAC) | payments |
| POST | `/api/v1/pagos/{id}/reintentar-aviso` | operador | payments |
| POST | `/api/v1/graphql` | autenticado | graphql |

Cualquier otra ruta o verbo responde 404. La documentación interactiva de cada servicio está en
`http://127.0.0.1:<puerto>/docs` (solo accesible desde el propio equipo).

## Limitaciones declaradas

- Comunicación en HTTP local, sin TLS: es un entorno de desarrollo en un solo equipo. En un despliegue real,
  el gateway iría detrás de HTTPS y los tramos internos con TLS.
- Vault en modo dev (en memoria). Los secretos se recargan con `backend/vault/cargar_secretos.py`.
- MongoDB local sin autenticación: la separación es una base por servicio. En producción cada servicio tendría
  su propio usuario de base de datos con permiso solo sobre su base.
- El proveedor de pagos es un doble de prueba: respeta contrato, firma HMAC y estados; las pruebas lo simulan.
- La vista móvil de las pruebas es emulación de Chromium, no un teléfono físico.
- Administrar catálogo y stock (R5) no tiene pantalla: solo API.
