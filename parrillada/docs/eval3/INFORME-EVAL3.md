# Informe de integración y validación · Evaluación 3

**Caso N.º 20 · La Tienda del Fuego** · Desarrollo Web y Mobile, UNAB · Integrantes: Agustín Pacheco y David León

| Dato | Valor |
| --- | --- |
| Línea base | Commit `077a607` (fin de la Evaluación 2) |
| Versión evaluada | Commit `d1b7148` (el que registran `RUN01` y `RUN02` en `ejecucion-e2e.json`). Versión final `1414bcf`, con la corrección de INC-04 y su regresión `RUN03` |
| Ejecuciones formales | `RUN01` y `RUN02` (versión evaluada) y `RUN03` (regresión de la versión final), carpetas `docs/eval3/evidencias/RUNxx/`; protocolo responsivo en `MANUAL/` y `MANUAL-RUN03/` |
| Anexos | [Protocolo](protocolo.md) · [Matriz de trazabilidad](matriz-trazabilidad.csv) · [Bitácora](bitacora.md) · [Diagrama del recorrido](diagramas/recorrido-solicitudes.mmd) |

> Las secciones 1 a 9 y las afirmaciones de la sección 14 se escribieron antes de ejecutar. Los resultados de las
> secciones 10 a 14 salen de RUN01 y RUN02 (`tests_e2e/resumen.py`), ejecutadas el 2026-12-08 sobre `d1b7148`.

## Contenido

1. [Caso y alcance](#1-caso-y-alcance)
2. [Línea base](#2-línea-base)
3. [Inventario de flujos](#3-inventario-de-flujos)
4. [Recorridos críticos](#4-recorridos-críticos)
5. [Componentes reales, sandbox y dobles de prueba](#5-componentes-reales-sandbox-y-dobles-de-prueba)
6. [Ficha del entorno y reproducción](#6-ficha-del-entorno-y-reproducción)
7. [Recorrido de las solicitudes](#7-recorrido-de-las-solicitudes)
8. [Criterios y protocolos](#8-criterios-y-protocolos)
9. [Estrategia incremental](#9-estrategia-incremental)
10. [Ejecuciones](#10-ejecuciones)
11. [Resultados](#11-resultados)
12. [Incidencias y correcciones](#12-incidencias-y-correcciones)
13. [Indicadores](#13-indicadores)
14. [Matriz de conclusiones](#14-matriz-de-conclusiones)
15. [Amenazas a la validez y limitaciones](#15-amenazas-a-la-validez-y-limitaciones)
16. [Contribuciones](#16-contribuciones)
17. [Protocolo manual de interfaz responsiva](#17-protocolo-manual-de-interfaz-responsiva)
18. [Guion de la defensa](#18-guion-de-la-defensa)

## 1. Caso y alcance

La Tienda del Fuego vende cortes, ahumados y cajas parrilleras con despacho a domicilio. En la Evaluación 1 hicimos
el frontend (Bootstrap 5 + JavaScript) y en la Evaluación 2 el backend seguro (API Gateway, auth, clients, inventory,
orders, payments, GraphQL y Vault). En esta evaluación conectamos el frontend con ese backend real y validamos con
evidencias qué funciona integrado y qué no.

Mantenemos los requisitos de la Unidad 2 (R1 a R8) y agregamos R9, que nace de la integración:

| ID | Requisito | Origen | En alcance de la integración |
| --- | --- | --- | --- |
| R1 | Consultar el catálogo y filtrarlo por línea | Caso | Sí |
| R2 | Solicitar un pedido con producto, cantidad, dirección y fecha de entrega | Caso | Sí |
| R3 | Pagar el pedido con un proveedor de pagos | Caso | Sí (proveedor simulado, ver sección 5) |
| R4 | Cuenta de cliente (registro, ingreso, salida) y seguimiento de pedidos propios | Caso | Sí |
| R5 | Administrar catálogo y stock (operador) | Caso | **Solo API.** No tiene pantalla: queda como no demostrado desde el frontend |
| R6 | Despacho (estados hasta la entrega) y anulación | Caso | Sí |
| R7 | Reporte de ventas para el operador | Caso | Sí |
| R8 | Proteger datos personales y secretos de integración | Pauta Eval 2 | Sí (transversal) |
| R9 | Fallos comprensibles y recuperación en la interfaz | Eval 3 | Sí (transversal) |

R5 sigue en el alcance del caso. No lo sacamos para mejorar los indicadores: cuenta en el denominador y aparece como
no demostrado.

## 2. Línea base

Estado en el commit `077a607`, antes de integrar:

| Flujo | Estado inicial | Problema conocido |
| --- | --- | --- |
| F01 Catálogo | La pantalla leía `data/productos.json`, no inventory | El stock y el precio mostrados no eran los del servidor |
| F02 Cuenta | No existía pantalla de registro ni de ingreso | El backend tenía `auth/registro` y `auth/login`, sin uso desde el navegador |
| F03 Pedido | El formulario inventaba un número de pedido con `setTimeout` | Contrato distinto al de orders (sin cantidad, sin `Idempotency-Key`, nombres de campo distintos) |
| F04 Pago | No existía | — |
| F05 a F09 | No existían pantallas de Mis pedidos ni del operador | GraphQL y los cambios de estado solo se probaban por API |
| F10 Catálogo y stock (operador) | Solo API | Sin pantalla |

Limitaciones iniciales registradas: el gateway no tenía CORS, solo el gateway escribía el correlation id en su log,
`/clientes/me` no entregaba el rol, la duración de la sesión estaba fija en 30 minutos y no había forma de volver a
un estado inicial de datos. Cada una tiene su fila en la [bitácora](bitacora.md).

La regresión de la API de la Evaluación 2 (45 pruebas en `backend/tests/`) es la referencia del backend antes de
integrar. Evidencia: `docs/evidencias/pytest-windows.txt`.

## 3. Inventario de flujos

Criticidad: **Alta** si un fallo afecta dinero, stock o datos personales; **Media** si afecta la operación sin
exponer datos; **Baja** si solo afecta la presentación. La prioridad ordena la integración (1 primero).

| ID | Req. | Objetivo del usuario | Rol | Pantalla | Servicios y protocolos | Datos afectados | Criticidad y justificación | Prioridad | Estado inicial | Responsable | Dependencia externa | CA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F01 | R1, R9 | Ver qué hay, a qué precio y si queda stock | visitante | PAN02 Catálogo | frontend → gateway → inventory (REST/JSON) | lectura de `inventory_db.productos` | Media: datos erróneos llevan a pedidos imposibles, pero no cambian estado | 1 | Archivo local | Agustín (pantalla), David (inventory) | ninguna | CA01 a CA04 |
| F02 | R4, R8 | Crear cuenta, ingresar y salir | visitante, cliente | PAN05 Modal de cuenta | frontend → gateway → auth → clients (REST, Bearer) | `auth_db.usuarios`, `auth_db.sesiones`, `clients_db.clientes` | Alta: credenciales y datos personales | 1 | Sin pantalla | Agustín | ninguna | CA05, CA13, CA16 |
| F03 | R2, R8, R9 | Pedir productos para una fecha y dirección | cliente | PAN03 Pedido, PAN04 Comprobante | frontend → gateway → orders → inventory; clients para el perfil (REST, `Idempotency-Key`) | `orders_db.pedidos`, stock y `inventory_db.reservas` | Alta: dinero y stock; duplicar o vender sin stock es el fallo más caro | 1 | Simulado | Agustín (pantalla), David (orders, inventory) | ninguna | CA05, CA07, CA08, CA09, CA14, CA20 |
| F04 | R3, R6 | Pagar el pedido | cliente; proveedor | PAN04 Comprobante, PAN06 Mis pedidos | frontend → gateway → payments → orders; proveedor → gateway → payments (webhook HMAC) | `payments_db.pagos`, `payments_db.eventos`, estado del pedido | Alta: marcar pagado sin pago o perder un pago | 1 | Sin pantalla | Agustín | proveedor de pagos: **doble de prueba** | CA06, CA10 |
| F05 | R4, R9 | Revisar mis pedidos | cliente | PAN06 Mis pedidos | frontend → gateway → GraphQL → orders + inventory | lectura | Alta: muestra direcciones; ver datos ajenos o con sesión vencida es fuga | 1 | Sin pantalla | David (GraphQL), Agustín (pantalla) | ninguna | CA11, CA13, CA19 |
| F06 | R4, R8 | Abrir el detalle de un pedido por enlace | cliente | PAN06 (detalle `#pedido=<id>`) | frontend → gateway → GraphQL `resumenPedido` → orders + inventory + clients | lectura | Alta: un enlace compartido no debe abrir un pedido ajeno | 1 | Sin pantalla | David, Agustín | ninguna | CA12 |
| F07 | R6 | Anular mi pedido | cliente | PAN06 | frontend → gateway → orders → inventory | estado del pedido, stock | Media: stock bloqueado o liberado de más | 2 | Sin pantalla | Agustín | ninguna | CA21 |
| F08 | R6 | Pasar un pedido pagado a despacho y entregado | operador | PAN08 Panel del operador | frontend → gateway → orders (`PATCH estado`) | estado del pedido | Media: un estado mal aplicado confunde al cliente | 2 | Sin pantalla | Agustín | ninguna | CA17 |
| F09 | R7 | Ver ventas de los últimos 30 días | operador | PAN08 | frontend → gateway → GraphQL `analitica` → orders + inventory | lectura agregada (sin datos personales) | Media: información de negocio | 2 | Sin pantalla | David (analítica), Agustín (pantalla) | ninguna | CA15, CA17 |
| F10 | R5 | Crear productos y ajustar stock | operador | sin pantalla | gateway → inventory (REST) | `inventory_db.productos` | Media | 3 (fuera de la integración) | Solo API | David | ninguna | sin criterio de interfaz |

## 4. Recorridos críticos

Elegimos tres recorridos que juntos cubren lectura, cambio persistente de estado y acceso protegido, y pasan por
inventory, orders, clients y payments. La justificación de cada uno y sus escenarios de éxito, rechazo y
recuperación están en el [protocolo, sección 3](protocolo.md#3-recorridos-críticos-y-por-qué).

| Recorrido | Flujos | Servicios | Pruebas |
| --- | --- | --- | --- |
| RC1 Catálogo | F01 | gateway, inventory | P01 a P04 |
| RC2 Compra y pago | F02, F03, F04, F07 | gateway, auth, clients, orders, inventory, payments | P05 a P10, P20, P21 |
| RC3 Mis pedidos y acceso protegido | F05, F06, F08, F09 | gateway, auth, GraphQL, orders, inventory, clients | P11 a P19 |

Los flujos que no están en un recorrido crítico (F08 y F09 en profundidad, F10) siguen en el alcance: F08 y F09
tienen P17 y P15; F10 queda declarado sin pantalla.

## 5. Componentes reales, sandbox y dobles de prueba

| Componente | Tipo | Detalle |
| --- | --- | --- |
| Frontend `parrillada_frontend/` | Real | Servido por Apache (XAMPP) |
| API Gateway, auth, clients, inventory, orders, payments | Reales | FastAPI + uvicorn, mismo código que se entrega |
| GraphQL | Real | Node + Apollo, privado detrás del gateway |
| MongoDB | Real (local) | Una base por servicio |
| Vault | Real en **modo dev** | Secretos en memoria, una política y un token por servicio |
| Proveedor de pagos | **Doble de prueba** | `backend/tests_e2e/proveedor_simulado.py`. Hace lo que haría el proveedor: firma el webhook con HMAC usando la clave que lee de Vault con su propio token. El navegador nunca ve esa clave |
| Vista móvil | **Emulación** | Chromium 390×844, DPR 2, táctil. No es un teléfono físico |
| Fallas preparadas | Inyección controlada | Inventory se detiene de verdad (`detener.ps1 -Solo inventory`); la sesión se vence en `auth_db`; la pérdida de respuesta (P09) se provoca en el navegador después de que el servidor procesó el pedido |

**Analítica y gRPC.** Mantenemos la decisión de la Unidad 2 ([ADR-001](../ADR-001-analitica-y-grpc.md)): analítica
como agregación dentro de orders, expuesta por GraphQL solo al operador, y sin gRPC. La integración no cambió las
razones: el panel del operador hace una consulta pequeña (ventas de 30 días y top de productos) y todas las llamadas
internas siguen siendo petición y respuesta, sin streaming. No volvimos a medir carga en esta evaluación (ver
sección 15).

## 6. Ficha del entorno y reproducción

| Elemento | Versión o valor |
| --- | --- |
| Sistema | Windows 11 Home (Python lo informa como "Windows 10" en `ejecucion-e2e.json`, campo `sistema`) |
| Python | 3.11.9, entorno `.venv` en la raíz del repositorio (versión exacta en `ejecucion-e2e.json`) |
| Dependencias Python | `backend/requirements.txt`: fastapi 0.141.1, uvicorn 0.53.0, motor 3.7.1, httpx 0.28.1, bcrypt 4.3.0, pytest 8.3.5, playwright 1.49.1 |
| Node | 18 o superior; `apollo-server-express` 3.13.0, `graphql` 15.10.1, `graphql-depth-limit` 1.1.0 |
| MongoDB | 8.3.8, servicio de Windows en `localhost:27017` |
| Vault | 2.2.1 en modo dev en `127.0.0.1:8200` |
| Servidor del frontend | Apache 2.4.58 (Win64) de XAMPP. URL `http://localhost/desarrollo-web-mobile/desarrollo-web-mobile/parrillada/parrillada_frontend/`; en el equipo de las ejecuciones Apache escucha en el 8080, así que la URL usada fue `http://localhost:8080/...` (registrada en `ejecucion-e2e.json`, campo `frontend_url`) |
| Navegador de prueba | Chromium de Playwright (versión exacta en `ejecucion-e2e.json`, campo `navegador`) |
| Configuración | `backend/.env.example` lista todas las variables sin valores reales |
| Datos ficticios | 7 productos del frontend; operador `operador@tiendadelfuego.cl`; clientes `carlos.silva@correo.test` y `ana.rojas@correo.test`; usuarios nuevos `@correo.test` creados por las pruebas |
| Restauración | `python datos/restaurar.py --confirmar` (borra pedidos, pagos, sesiones y usuarios; conserva índices; recarga productos y cuentas) |

**Cómo iniciar y repetir.** El [README](../../README.md) tiene la puesta en marcha paso a paso. Una ejecución formal
completa es un solo comando desde `parrillada/backend`:

```powershell
$env:OPERADOR_PASSWORD = "<clave operador>"; $env:PRUEBAS_PASSWORD = "<clave clientes de prueba>"
.\tests_e2e\ejecutar.ps1 -RunId RUN01 -Ejecutor "<nombre>"
```

El script restaura el estado inicial, levanta el gateway con límites altos para la suite, ejecuta los recorridos en
escritorio y móvil, vuelve a los límites normales, corre la regresión de la API y escribe el resumen y el índice de
evidencias. Se niega a sobrescribir una carpeta de ejecución que ya existe.

**Intervención manual.** Vault en modo dev se pierde al cerrarlo: antes de ejecutar hay que tenerlo levantado con
los secretos cargados (`vault/cargar_secretos.py`) y los servicios iniciados (`iniciar.ps1`). Las claves se pasan
por variables de entorno. El protocolo manual responsivo (sección 17) lo hace una persona.

## 7. Recorrido de las solicitudes

Diagrama editable: [`diagramas/recorrido-solicitudes.mmd`](diagramas/recorrido-solicitudes.mmd). El de componentes
de la Unidad 2 (`docs/diagramas/03-m3-componentes.mmd`) sigue vigente; lo nuevo es que el navegador llega al gateway
de verdad, con CORS y un correlation id por acción.

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente (navegador)
    participant F as Frontend (Apache XAMPP)
    participant G as API Gateway :8000
    participant A as auth :8100
    participant O as orders :9002
    participant I as inventory :9001
    participant P as payments :9003
    participant Q as GraphQL :4000
    participant S as Proveedor simulado
    participant V as Vault :8200

    Note over F,G: Cada acción lleva un X-Correlation-Id nuevo. El gateway lo propaga y lo expone por CORS.
    C->>F: Confirma pedido
    F->>G: POST /api/v1/pedidos + Bearer + Idempotency-Key
    G->>A: introspección del token
    A-->>G: user_id, roles
    G->>O: POST /orders (identidad verificada, secreto de tramo)
    O->>I: reservar stock
    O-->>G: 201 pedido (total calculado en servidor)
    G-->>F: 201 + X-Correlation-Id
    F-->>C: Comprobante con N.º de pedido y Ref. operación
    F->>G: POST /api/v1/pagos
    G->>P: POST /payments
    P->>O: leer total
    S->>V: lee clave_webhook con su propio token
    S->>G: POST /api/v1/pagos/webhook + X-Firma HMAC
    G->>P: webhook
    P->>O: marcar pagado o anular
    O->>I: confirmar o liberar reserva
    F->>G: POST /api/v1/graphql misPedidos
    G->>Q: consulta con identidad verificada
    Q->>O: pedidos del usuario
    Q->>I: nombres de producto
    Q-->>F: data (y errors si un servicio no responde)
```

Cada servicio escribe `cid=<correlation id>` en `backend/logs/<servicio>.log`, y orders y payments lo guardan en el
documento. Así una captura, su solicitud en `red.json`, el documento en MongoDB y las líneas de log de la misma
acción se encuentran con el mismo identificador.

## 8. Criterios y protocolos

Los criterios y las fichas de prueba están en el [protocolo v1.0](protocolo.md), fijado antes de RUN01. Cada
criterio CAxx corresponde a la prueba Pxx. Cada ficha separa precondiciones, procedimiento, resultado esperado,
verificación independiente (MongoDB, consulta autorizada posterior o trazas) y restauración. La regla de
consolidación de repeticiones y de resultados intermitentes está escrita antes de ejecutar (protocolo, sección 6).

No medimos rendimiento en esta evaluación y por eso no sacamos conclusiones de tiempos ni de carga.

## 9. Estrategia incremental

Integramos un flujo a la vez, en el orden de prioridad del inventario: catálogo, cuenta, pedido, pago, Mis pedidos
y operador. Cada incremento registra la diferencia de contrato que encontramos, el cambio y la prueba que lo
comprueba ([bitácora](bitacora.md)). La diferencia más grande fue el contrato del pedido: decidimos que manda el
backend, y el formulario se adaptó (cantidad, perfil desde clients, `Idempotency-Key` por intento). Antes de cada
incremento volvimos a ejecutar los recorridos ya integrados.

Los cambios quedaron en cuatro commits agrupados por área (backend, frontend, pruebas y documentos); la bitácora
indica en cuál está cada incremento:

```text
git log --oneline --grep "Eval3"
```

## 10. Ejecuciones

| Ejecución | Fecha y hora | Commit | Ejecutor | Equipo | Estado inicial | Carpeta |
| --- | --- | --- | --- | --- | --- | --- |
| RUN01 | 2026-12-08 22:00 a 22:07 (-03:00) | `d1b7148` | Agustín Pacheco | PC de Agustín, Windows 11, Chromium 131 (Playwright), 1440×900 y 390×844 emulado | 0 pedidos, 0 pagos, 3 usuarios, stock 20 (PARR-03 en 0) | `evidencias/RUN01/` |
| RUN02 | 2026-12-08 22:20 a 22:26 (-03:00) | `d1b7148` | Agustín Pacheco | Mismo equipo y configuración | Igual a RUN01 (`restaurar.py`) | `evidencias/RUN02/` |
| RUN03 | 2026-12-08 22:32 a 22:39 (-03:00) | `1414bcf` | Agustín Pacheco | Mismo equipo y configuración | Igual a RUN01 (`restaurar.py`) | `evidencias/RUN03/` |

Las dos ejecuciones usan el mismo commit y parten del mismo estado inicial; entre una y otra no hubo commits. La
duración que se indica es la de los recorridos E2E; la regresión de la API se ejecutó a continuación en cada una.
En RUN01 el script se detuvo después de los recorridos E2E y terminamos sus pasos 4 a 6 a mano (INC-02). RUN03 es
la regresión completa después de corregir INC-02 (script) e INC-04 (encabezado); se ejecutó una sola vez sobre
`1414bcf` y sus resultados no se suman a los de RUN01 y RUN02.

La ficha completa de cada ejecución (contexto, navegador, vistas, estado inicial) está en
`evidencias/RUNxx/ejecucion-e2e.json`, y el índice de evidencias con un ID por prueba y vista
(`E-RUN01-P05-escritorio`, …) en `evidencias/RUNxx/indice.md`.

## 11. Resultados

Salida completa de `python tests_e2e/resumen.py RUN01 RUN02` en
[`evidencias/resumen-RUN01-RUN02.md`](evidencias/resumen-RUN01-RUN02.md). Las 21 pruebas distintas quedaron
aprobadas en RUN01 y en RUN02, en las dos vistas.

| Conteo | Valor |
| --- | --- |
| Pruebas distintas planificadas | 21 (P01 a P21) |
| Aprobadas | 21 |
| Fallidas | 0 |
| Intermitentes | 0 |
| Bloqueadas | 0 |
| No ejecutadas | 0 |
| Repeticiones por ejecución (prueba × vista) | 41 en RUN01 y 41 en RUN02 (20 pruebas en escritorio y móvil, P18 solo por API); 39 casos de pytest por ejecución porque P03 y P04 van en un mismo caso |
| Regresión API (RUN01 / RUN02) | 45 de 45 aprobadas en cada una |
| RUN03 (versión final `1414bcf`, aparte) | 21 de 21 pruebas distintas aprobadas (39 casos E2E) y 45 de 45 en la regresión de la API ([`evidencias/RUN03/resumen.md`](evidencias/RUN03/resumen.md)) |

**Esperado contra observado.** No hubo pruebas fallidas ni intermitentes, así que no hay diferencias que analizar
entre lo esperado y lo observado en la aplicación. La única diferencia fue del procedimiento (INC-02, el script de
ejecución), y no cambió ningún resultado. Que todo apruebe no significa que no haya errores: significa que, con estos
datos y en este equipo, los criterios del protocolo se cumplieron dos veces. Lo que no cubrimos está en la sección 15.

## 12. Incidencias y correcciones

Incidencias encontradas durante la integración, antes de RUN01 (detalle en la bitácora):

| ID | Origen | Descripción | Causa | Corrección | Validación |
| --- | --- | --- | --- | --- | --- |
| INC-00 | Revisión de capturas móviles durante el desarrollo de la suite | En 390×844 el menú colapsado quedaba abierto encima del contenido después de ingresar o salir | Confirmada: nada cerraba el `collapse` de Bootstrap al cambiar de estado | `cerrarMenuMovil()` al ingresar, salir, abrir el modal y tocar un enlace del menú (incremento I7) | P05 a P21 en vista móvil, RUN01 |
| INC-01 | Integración F03 | En Chile después de las 21:00 la fecha mínima de entrega saltaba un día | Confirmada: `toISOString()` usa la fecha UTC | Fechas mínima y máxima con la fecha local (I3) | P08 |

Incidencias de RUN01, RUN02 y del protocolo responsivo:

| ID | Evidencia de origen | Descripción | Causa (confirmada o hipótesis) | Corrección y commit | Nueva ejecución |
| --- | --- | --- | --- | --- | --- |
| INC-02 | RUN01, salida de `ejecutar.ps1` | Los recorridos E2E terminaron (`01-e2e.txt`: 39 aprobadas en 6 min 36 s), pero el script quedó esperando y no pasó a la regresión de la API | Confirmada: `Start-Process -Wait` de PowerShell 5 espera a todos los procesos hijos, y P03, P19 y P20 vuelven a abrir inventory en una ventana nueva que sigue viva. No afecta a la aplicación ni a los resultados E2E | En RUN01 detuvimos el script y ejecutamos a mano los pasos 4 a 6 con los mismos comandos (gateway con límites normales, `pytest tests`, `resumen.py`). RUN02 se ejecutó completa con esos mismos pasos sin `Start-Process -Wait`. Después corregimos `ejecutar.ps1` (usa `cmd /c`), commit `c5dd0af` | RUN03 con `ejecutar.ps1` corregido terminó los seis pasos sin intervención: cerrada |
| INC-03 | MANUAL, `M02-360px.png` y `M02-768px.png` | Al abrir el modal de ingreso desde el menú móvil, la captura muestra el menú aún cerrándose | Hipótesis: la captura se toma durante la animación de cierre; M03 muestra el menú cerrado | Abierta, prioridad baja: repetir M02 a mano con más espera | `MANUAL-RUN03/` dio el mismo resultado, lo que apoya que depende del momento de la captura |
| INC-04 | MANUAL, `M06-1024px.png` | En 1024 px con sesión iniciada, el encabezado se desborda y el botón "Hacer pedido" queda cortado | Probable: el saludo y el botón Salir no caben junto al menú completo en ese ancho (sin sesión no ocurre, M01) | Entre 992 y 1199 px escondemos el saludo y juntamos los enlaces del menú, commit `1414bcf`. Antes de commitear medimos el ancho del documento con sesión de operador en 992, 1024, 1100, 1199 y 1200 px: sin desplazamiento horizontal | RUN03 (21/21, 45/45) y protocolo responsivo repetido en `MANUAL-RUN03/`: M06 en 1024 px cumple. Cerrada |

No hubo fallos de la aplicación en RUN01 ni en RUN02 (las pruebas E2E usan 1440 px y 390 px, donde INC-04 no
aparece). Como lo pide la pauta, no inventamos incidencias: la búsqueda
se apoya en los escenarios de rechazo (P07, P08, P12, P14, P15, P16, P18), de fallo controlado con recuperación
(P03, P04, P19, P20), en la prevención de duplicados (P09) y en la regresión completa de la API de la Evaluación 2
(45 pruebas, incluido el límite 429), repetidos en dos ejecuciones.

Si corregimos código después de RUN01, la ejecución siguiente lleva un ID nuevo y RUN01 se conserva tal cual.

## 13. Indicadores

Valores de `resumen.py RUN01 RUN02` (versión `d1b7148`). Fórmulas de la pauta.

| Indicador | Definición | Valor |
| --- | --- | --- |
| Cobertura del diseño | Requisitos con criterios y pruebas / requisitos en alcance (9) | 8 / 9 = 88,9 % |
| Ejecución del plan | Pruebas distintas aprobadas o fallidas / planificadas (21). Bloqueadas y no ejecutadas aparte | 21 / 21 = 100 % (0 bloqueadas, 0 no ejecutadas) |
| Aprobación observada | Pruebas distintas aprobadas / ejecutadas | 21 / 21 = 100 % (una prueba cuenta como aprobada solo si pasó en sus dos vistas y en las dos ejecuciones) |
| Logro demostrado | Requisitos con todas sus pruebas aprobadas en ambas ejecuciones / requisitos en alcance (9) | 8 / 9 = 88,9 % (R5 no demostrado) |

La cobertura del diseño no puede llegar a 100 % porque R5 no tiene pruebas de interfaz; eso es una decisión de
alcance, no un fallo. Estos porcentajes describen el entorno evaluado y no son una probabilidad de éxito en
producción.

## 14. Matriz de conclusiones

Las afirmaciones se escriben antes de ejecutar; el resultado (demostrada, parcialmente demostrada o no demostrada)
se llena con RUN01 y RUN02. La matriz requisito por requisito con pantallas y servicios está en
[`matriz-trazabilidad.csv`](matriz-trazabilidad.csv).

| Requisito o flujo | Afirmación | Criterios | Ejecuciones y evidencias | Resultado | Límite de validez | Riesgo pendiente | Próxima acción |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1 / F01 | El catálogo que ve el visitante es el de inventory, y si inventory cae la pantalla lo dice y se recupera sin recargar | CA01 a CA04 | RUN01, RUN02 · P01 a P04 | Demostrada (RUN01, RUN02) | Siete productos; un solo equipo | Catálogo grande sin paginar | — |
| R2 / F03 | Un pedido se crea con el total del servidor, no se duplica al reintentar y no se crea sin stock ni con inventory caído | CA05, CA07, CA08, CA09, CA20 | P05, P07, P08, P09, P20 | Demostrada (RUN01, RUN02) | La pérdida de respuesta es provocada en el navegador | Concurrencia desde la interfaz no probada (sí por API en Eval 2) | — |
| R3 / F04 | El pago queda aprobado o rechazado solo por un aviso firmado, y un aviso repetido no cambia nada | CA06, CA10 | P06, P10 | Demostrada con proveedor simulado (RUN01, RUN02) | Proveedor simulado: vale para el contrato del webhook, no para un proveedor real | Integración con un proveedor real | Probar en el sandbox de un proveedor |
| R4 / F02, F05, F06 | El cliente solo ve sus pedidos; la sesión vencida o cerrada deja de servir | CA05, CA11, CA12, CA13, CA16, CA19 | P05, P11, P12, P13, P16, P19 | Demostrada (RUN01, RUN02) | La sesión vencida se simula en la base | — | — |
| R5 / F10 | — | sin criterio de interfaz | sin prueba de interfaz | No demostrado desde el frontend | — | El operador no puede administrar el catálogo desde la tienda | Pantalla de administración |
| R6 / F07, F08 | Anular y despachar cambian el estado correcto y el stock vuelve cuando corresponde | CA10, CA17, CA21 | P10, P17, P21 | Demostrada (RUN01, RUN02) | — | Estado "entregado" no se valida desde la interfaz en esta suite | — |
| R7 / F09 | El operador ve las ventas y un cliente no puede pedirlas | CA15, CA17 | P15, P17 | Demostrada (RUN01, RUN02) | Pocos pedidos sintéticos | — | — |
| R8 | Sin sesión o sin rol no se accede, un pedido ajeno no revela datos, GraphQL respeta límites y las evidencias no contienen credenciales | CA12, CA14, CA15, CA16, CA18 | P12, P14, P15, P16, P18 + regresión API | Demostrada en el entorno local (RUN01, RUN02; API 45/45) | HTTP local sin TLS; Vault en modo dev; MongoDB sin usuario por servicio | TLS, usuarios de MongoDB por servicio y Vault persistente | Activar autorización en MongoDB con un usuario por servicio y probar el rechazo entre dominios; TLS en el gateway |
| R9 | Un servicio caído produce un mensaje comprensible, sin datos perdidos ni presentados como completos, y el flujo se recupera | CA03, CA04, CA19, CA20 | P03, P04, P19, P20 | Demostrada para la caída de inventory (RUN01, RUN02) | Solo se probó la caída de inventory | Caída de orders, payments o GraphQL desde la interfaz | — |

**Conclusión global.** En la versión `d1b7148`, ejecutada dos veces (RUN01 y RUN02) en el mismo equipo desde el mismo
estado inicial, los recorridos críticos de catálogo, pedido con pago y Mis pedidos funcionaron de extremo a extremo
desde el navegador hasta MongoDB, en escritorio y en móvil emulado: la pantalla, la respuesta del gateway, el log de
cada servicio y el documento guardado comparten la misma referencia de operación. También se cumplieron los rechazos
(sin sesión, rol sin permiso, pedido ajeno, sesión vencida o cerrada, stock insuficiente, límites de GraphQL) y la
caída controlada de inventory con su recuperación. Con eso consideramos demostrados en el entorno evaluado 8 de 9
requisitos. R5 (administrar catálogo y stock) no se demostró porque no tiene pantalla. El pago vale solo para el
contrato con nuestro proveedor simulado. No probamos concurrencia desde la interfaz, rendimiento, teléfonos físicos
ni la caída de otros servicios distintos de inventory, y siguen pendientes TLS y los usuarios de MongoDB por
servicio que nos pidieron en la Evaluación 2. En el protocolo responsivo encontramos que con sesión iniciada el encabezado
se desbordaba en 1024 px (INC-04); lo corregimos en `1414bcf` y la regresión RUN03 y el protocolo repetido lo
confirman, aunque esa versión final tiene una sola ejecución. No afirmamos que el sistema esté libre de errores ni listo para
producción.

## 15. Amenazas a la validez y limitaciones

- **Datos pequeños y sintéticos:** siete productos y pocos usuarios ficticios. No concluimos sobre volumen.
- **Emulación móvil:** la vista móvil es Chromium emulado (390×844), no un teléfono físico ni Safari. El protocolo
  manual (sección 17) cubre anchos intermedios, también en un navegador de escritorio.
- **Doble de prueba en pagos:** el proveedor simulado lo escribimos nosotros. Comprueba nuestro contrato (firma,
  idempotencia, estados), no el comportamiento de un proveedor real.
- **Entorno local:** un solo equipo, todo en `127.0.0.1`, HTTP sin TLS, Vault en modo dev, MongoDB sin
  autenticación. No representa la latencia ni las fallas de una red real.
- **Observaciones de la Evaluación 2 que siguen abiertas:** el profesor nos pidió activar un usuario de MongoDB por
  servicio (y demostrar que la credencial de un dominio no sirve en otro) y habilitar TLS. No alcanzamos a hacerlo
  en esta entrega: activar la autorización de MongoDB exige cambiar `mongod.cfg` y reiniciar el servicio con
  permisos de administrador, y TLS cambia la URL del gateway y obliga a confiar un certificado en el navegador, lo
  que habría invalidado RUN01 y RUN02. Hoy el aislamiento por dominio es lógico (cada servicio usa solo su base) y no
  lo impone MongoDB. Lo dejamos como la primera acción pendiente (sección 14, R8). La otra observación, el frontend
  desconectado (Mis pedidos), sí quedó resuelta y probada (P11, P12, P19, P21).
- **Observador que implementó el flujo:** quienes escribimos el frontend también escribimos las pruebas. Para
  reducirlo, cada prueba compara la pantalla contra una fuente independiente (MongoDB, una consulta posterior o los
  logs) y el protocolo se fijó antes de ejecutar.
- **Ejecuciones independientes en el mismo equipo:** RUN01 y RUN02 parten de `restaurar.py`, pero comparten
  máquina y configuración.
- **Límites del gateway altos durante la suite E2E:** necesario porque la suite hace más ingresos por minuto que una
  persona. El límite real (429) se prueba en la regresión de la API con sus valores normales.
- **Fallas preparadas:** la sesión vencida se provoca en la base y la pérdida de respuesta en el navegador; son
  aproximaciones de las fallas reales.
- **Sin pruebas de rendimiento:** no medimos tiempos; la única medición de carga es la de la Evaluación 2 (ADR-001).
  Tampoco alcanzamos a medir el reporte analítico mientras hay pedidos en curso, que el profesor nos pidió en la
  Evaluación 2; P17 solo comprueba que el reporte muestra las ventas correctas, no su efecto sobre las transacciones.
- **Pruebas no ejecutadas o bloqueadas:** se mantienen en el plan y se informan aparte.

## 16. Contribuciones

| Integrante | Aporte en la Evaluación 3 | Respaldo |
| --- | --- | --- |
| Agustín Pacheco | Integración del frontend (catálogo, cuenta, pedido, pago, Mis pedidos, operador), cambios de backend para integrar (CORS, trazas, roles, sesión configurable, restauración), suite E2E, protocolo, matriz, bitácora, informe | commits `8030a8c`, `4cf48fc`, `22856a9`, `d1b7148` y los de resultados; RUN01 y RUN02 |
| David León | Revisión del protocolo (fichas de inventory, orders, GraphQL y analítica, sus servicios de la Eval 2). Por tiempo la revisión quedó registrada después de RUN01 y RUN02; no cambió criterios, así que no obliga a repetir pruebas | cabecera y registro de cambios del protocolo; su commit de revisión |

## 17. Protocolo manual de interfaz responsiva

Complementa la emulación automática. Lo ejecuta una persona en Chrome (herramientas de desarrollo, modo
dispositivo) sobre la versión evaluada, después de `restaurar.py`. Cada paso se marca como cumple o no cumple, con
una captura por ancho en `evidencias/MANUAL/`.

| ID | Ancho | Paso | Esperado | 360 px | 768 px | 1024 px |
| --- | --- | --- | --- | --- | --- | --- |
| M01 | todos | Abrir la tienda | Catálogo legible, sin desplazamiento horizontal | cumple | cumple | cumple |
| M02 | 360, 768 | Abrir el menú y tocar "Ingresar" | El menú se cierra y se abre el modal de ingreso | no cumple | no cumple | — |
| M03 | todos | Ingresar como cliente A | El modal se cierra y el menú queda cerrado | cumple | cumple | cumple |
| M04 | todos | Llenar el pedido y confirmar | Campos y botones accesibles; comprobante visible completo | cumple | cumple | cumple |
| M05 | todos | Abrir Mis pedidos | Las tarjetas se leen completas, los botones se pueden tocar | cumple | cumple | cumple |
| M06 | todos | Ingresar como operador y abrir el panel | La tabla de despachos se puede recorrer sin romper la página | cumple | cumple | no cumple |

Ejecutor: Agustín Pacheco · Fecha: 2026-12-08, 22:40 (-03:00) · Commit de la aplicación: `d1b7148` · Chromium 131
con ventanas de 360×780, 768×1024 y 1024×768. Por tiempo, los pasos los recorrió un script de Playwright que toma
una captura por paso y ancho, y el cumple / no cumple lo decidimos mirando cada captura (y, para "sin
desplazamiento horizontal", comparando el ancho del documento con el de la ventana). Capturas y tabla en
[`evidencias/MANUAL/`](evidencias/MANUAL/). Datos restaurados antes y después.

Resultados que no cumplen (registrados como incidencias abiertas en la sección 12):

- **M02 en 360 y 768 px (INC-03):** en la captura tomada justo al abrirse el modal, el menú todavía se ve
  cerrándose detrás (franja roja bajo el encabezado). Hipótesis, no confirmada: la captura cae dentro de la animación
  de cierre de Bootstrap (unos 350 ms) y el menú termina de cerrarse; M03 confirma que después de ingresar el menú sí
  queda cerrado. Falta repetirlo a mano con más espera.
- **M06 en 1024 px (INC-04, corregida):** con la sesión del operador iniciada, el encabezado no cabe en 1024 px: el botón
  "Hacer pedido" queda cortado en el borde derecho y aparece desplazamiento horizontal. En M01 (sin sesión) no pasa,
  así que la causa probable es el texto "Hola, Operador" y el botón Salir, que agregan ancho al encabezado. Después
  de la corrección (`1414bcf`) repetimos el protocolo completo en [`evidencias/MANUAL-RUN03/`](evidencias/MANUAL-RUN03/)
  y M06 en 1024 px cumple; el resto dio igual que la primera vez.

## 18. Guion de la defensa

| Paso de la pauta | Qué mostramos |
| --- | --- |
| Versión y entorno | Commit evaluado, ficha de la sección 6, componentes reales y dobles de la sección 5 |
| Flujo crítico elegido | Cualquiera de RC1 a RC3 en el navegador, con la "Ref. operación" en pantalla y la misma referencia en `backend/logs/*.log` y en MongoDB |
| Rechazo o fallo controlado | Detener inventory (`detener.ps1 -Solo inventory`): catálogo con Reintentar, Mis pedidos con "Información incompleta"; levantarlo y recuperar |
| Reconstruir una conclusión | Desde la matriz de conclusiones a la prueba, a `indice.md` de RUN01 y RUN02 y a la carpeta de evidencia |
| Corrección con validación | INC-00 (menú móvil) y su comprobación en las capturas móviles de RUN01, e INC-04 (encabezado en 1024 px): `MANUAL/M06-1024px.png`, commit `1414bcf`, RUN03 y `MANUAL-RUN03/M06-1024px.png` |
| Aportes de cada integrante | Sección 16 y `git log` |

Si cambiamos algo durante la defensa, lo identificamos como una versión nueva; no altera los resultados entregados.
