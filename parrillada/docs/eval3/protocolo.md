# Protocolo de pruebas · Evaluación 3

**Versión del protocolo: 1.0** · Redacción: Agustín Pacheco · Revisión: David León 08-12-2026 · Se fija antes de RUN01.
Cualquier cambio posterior se registra en la sección 7 con su motivo y las pruebas que hay que repetir.

Caso N.º 20 "La Tienda del Fuego". Este protocolo define, antes de ejecutar, qué resultado permite aceptar cada
integración y cómo se mide. Los IDs siguen la cadena **R (requisito) → F (flujo) → CA (criterio) → P (prueba) → RUN
(ejecución) → E (evidencia)**. Cada criterio CAxx corresponde a la prueba Pxx del mismo número.

## 1. Condiciones comunes a todas las pruebas

| Elemento | Valor |
| --- | --- |
| Versión | El commit que registra cada ejecución en `ejecucion-*.json` (campo `commit`). Si aparece `+cambios-sin-commit`, la ejecución no vale como resultado final. |
| Entorno | Un equipo Windows 11, servicios en `127.0.0.1` con uvicorn y node, MongoDB 8 local, Vault en modo dev. Detalle en la ficha de entorno del informe. |
| Frontend | `parrillada_frontend/` servido por Apache (XAMPP) en `http://localhost/desarrollo-web-mobile/desarrollo-web-mobile/parrillada/parrillada_frontend/` |
| Navegador | Chromium controlado por Playwright (versión registrada en cada ejecución) |
| Vistas | Escritorio 1440×900. Móvil 390×844, DPR 2, táctil: **emulación** de Chromium, no un dispositivo físico. |
| Estado inicial | `python datos/restaurar.py --confirmar`: sin pedidos, pagos ni sesiones; 7 productos con stock 20 (PARR-03 en 0); operador y dos clientes ficticios. |
| Cuentas | Operador `operador@tiendadelfuego.cl`; cliente A `carlos.silva@correo.test`; cliente B `ana.rojas@correo.test`; las pruebas que necesitan un usuario sin historial lo registran desde la interfaz con un correo único `@correo.test`. Claves por variables de entorno, nunca en archivos. |
| Dependencias | Todas reales salvo el **proveedor de pagos**, que es un doble de prueba (`tests_e2e/proveedor_simulado.py`): firma el webhook con la clave que lee de Vault. Las conclusiones de pago valen para el contrato del webhook, no para un proveedor real. |
| Límites del gateway | Durante la suite E2E el gateway se inicia con `LIMITE_LOGIN_POR_MINUTO=1000` y `LIMITE_POR_MINUTO=100000`, porque la suite hace más ingresos por minuto que una persona. El límite real (10 ingresos por minuto) se prueba en la regresión de la API con sus valores normales. |
| Ejecución | `.\tests_e2e\ejecutar.ps1 -RunId RUNxx -Ejecutor "<nombre>"` ejecuta todo en orden y no sobrescribe una ejecución anterior. |

## 2. Fuentes de evidencia y cómo se vinculan

Cada prueba deja su carpeta `docs/eval3/evidencias/<RUN>/<prueba>-<vista>/`:

| Fuente | Qué prueba | Archivo |
| --- | --- | --- |
| Captura de la interfaz | Lo que vio el usuario | `captura-NN-*.jpg` |
| Solicitudes y respuestas | Contrato real entre frontend y gateway (credenciales enmascaradas) | `red.json` |
| Comprobaciones independientes | Esperado contra observado en MongoDB, en una consulta autorizada posterior o en la pantalla | `verificacion.json` |
| Trazas del backend | El recorrido interno gateway → servicio → servicio | `trazas.txt` (líneas de `backend/logs/*.log`) |

El vínculo es el **X-Correlation-Id**: el frontend genera uno por acción, el gateway lo propaga a cada servicio, la
pantalla lo muestra como "Ref. operación", orders y payments lo guardan en el documento (`correlation_id`) y todos los
servicios lo escriben en su log. Además, el **N.º de pedido** y el **código de pago** unen pantalla, base de datos y logs.

Una prueba se clasifica como **aprobada** si todas sus comprobaciones cumplen; **fallida** si alguna no cumple;
**bloqueada** si no pudo prepararse (por ejemplo, un servicio no levantó); **no ejecutada** si no corrió. Los rechazos
previstos (401, 403, 404, 409) cuentan como aprobados cuando el sistema rechaza como se esperaba.

## 3. Recorridos críticos y por qué

| Recorrido | Cubre | Riesgo que representa |
| --- | --- | --- |
| RC1 Catálogo | Lectura (inventory) | Es la puerta de entrada: si falla o muestra datos distintos a los del servidor, el cliente compra algo que no existe o a otro precio. |
| RC2 Compra y pago | Cambio persistente de estado (clients, orders, inventory, payments) | Afecta dinero y stock: duplicar un pedido, vender sin stock o marcar pagado sin pago son los fallos más caros del caso. |
| RC3 Mis pedidos y acceso protegido | Acceso protegido y agregación GraphQL (orders, inventory, clients, auth) | Expone datos personales (dirección): ver un pedido ajeno o seguir viendo datos con la sesión vencida es una fuga. |

Cada recorrido tiene al menos un escenario exitoso, uno de rechazo o fallo y uno de límite o recuperación:

| Recorrido | Éxito | Rechazo o fallo | Límite o recuperación |
| --- | --- | --- | --- |
| RC1 | P01 | P03 | P02, P04 |
| RC2 | P05, P06 | P07, P08, P20 | P09, P10, P21 |
| RC3 | P11, P17 | P12, P14, P15, P16 | P13, P18, P19 |

## 4. Fichas de prueba

Formato: **Precondiciones** · **Procedimiento** · **Resultado esperado** · **Verificación** · **Restauración**.
Todas se ejecutan en las dos vistas salvo P18 (API).

### P01 · Catálogo desde inventory (R1, F01, CA01)
- **Precondiciones:** estado inicial; visitante sin sesión.
- **Procedimiento:** abrir la tienda; leer las tarjetas; pulsar el filtro "Smoked & Ready".
- **Esperado:** la pantalla pide `GET /api/v1/productos` al gateway (200) y no a un archivo local; ids, precios y "Agotado" iguales a la respuesta de la API; el filtro deja solo SMOK-01 y SMOK-02.
- **Verificación:** `red.json`; comparación pantalla contra API; disponibilidad contra el stock en `inventory_db.productos`.
- **Restauración:** no modifica datos.

### P02 · Producto agotado no se puede pedir (R1, F01, CA02)
- **Precondiciones:** PARR-03 con stock 0.
- **Procedimiento:** ubicar la tarjeta PARR-03 y la opción del selector.
- **Esperado:** botón "Agotado" deshabilitado y opción deshabilitada.
- **Verificación:** pantalla y stock en MongoDB. **Restauración:** no modifica datos.

### P03 · Catálogo con inventory detenido (R1, R9, F01, CA03) y P04 · Recuperación (CA04)
- **Precondiciones:** se detiene el servicio inventory real (`detener.ps1 -Solo inventory`).
- **Procedimiento:** abrir la tienda; observar; levantar inventory (`iniciar.ps1 -Solo inventory`); pulsar "Reintentar".
- **Esperado P03:** mensaje "No pudimos cargar el catálogo", botón Reintentar y referencia; el gateway responde 503 "Servicio no disponible" sin detalles internos.
- **Esperado P04:** sin recargar la página, Reintentar muestra los 7 productos.
- **Verificación:** pantalla, `red.json`, línea 503 en `trazas.txt`. **Restauración:** inventory queda levantado.

### P05 · Registro, compra y persistencia (R2, R4, F02, F03, CA05)
- **Precondiciones:** usuario nuevo (correo único); stock de SMOK-02 conocido.
- **Procedimiento:** crear cuenta desde el modal; comprar 2 × SMOK-02 con fecha a 3 días; recargar la página; abrir otra sesión limpia e ingresar.
- **Esperado:** el formulario toma nombre y correo del perfil (clients); comprobante con total $39.980 calculado por el servidor; tras recargar y en la sesión nueva el pedido sigue "Pendiente de pago" con el mismo total.
- **Verificación:** `orders_db.pedidos` con total 39980, estado pendiente, dueño correcto y el mismo `correlation_id` que muestra la pantalla; stock de SMOK-02 baja en 2.
- **Restauración:** `restaurar.py` antes de la siguiente ejecución.

### P06 · Pago aprobado por el proveedor (R3, F04, CA06)
- **Precondiciones:** cliente A; proveedor simulado con su token de Vault.
- **Procedimiento:** comprar 1 × PARR-01; "Pagar ahora"; el proveedor simulado envía el aviso aprobado firmado; pulsar "Actualizar" en Mis pedidos; reenviar el mismo evento.
- **Esperado:** pago pendiente con monto 14.990 leído de orders; luego el pedido aparece "Pagado"; el evento repetido responde "duplicado" y no agrega cambios.
- **Verificación:** `payments_db.pagos` (pendiente → aprobado), `orders_db.pedidos` (pagado, último cambio por payments, historial de 2 estados).
- **Restauración:** `restaurar.py`.

### P07 · Stock insuficiente se rechaza sin efectos (R2, F03, CA07)
- **Precondiciones:** el operador deja PARR-02 en stock 1 (API); usuario nuevo.
- **Procedimiento:** pedir 2 × PARR-02.
- **Esperado:** mensaje "Stock insuficiente para PARR-02" (409), datos conservados en el formulario, ningún pedido creado y stock en 1.
- **Verificación:** pantalla, `red.json`, MongoDB. **Restauración:** la prueba devuelve PARR-02 a 20.

### P08 · Validaciones antes de enviar (R2, F03, CA08)
- **Precondiciones:** cliente A con sesión.
- **Procedimiento:** cantidad 0, dirección "abc", fecha a 90 días; Confirmar.
- **Esperado:** los tres campos marcados y **ninguna** solicitud de pedido enviada.
- **Verificación:** pantalla y `red.json`. **Restauración:** no modifica datos.

### P09 · Reintento sin pedido duplicado (R2, F03, CA09)
- **Precondiciones:** usuario nuevo. Falla preparada: la primera respuesta de `POST /api/v1/pedidos` se pierde (el servidor la procesa, la conexión se corta antes de llegar al navegador).
- **Procedimiento:** pedir 1 × PACK-01; ver el error; pulsar Confirmar otra vez.
- **Esperado:** el primer intento muestra un fallo de comunicación que avisa que reintentar no duplica; el segundo muestra el comprobante; los dos envíos llevan la misma `Idempotency-Key`; hay **un** pedido y el stock baja una sola vez.
- **Verificación:** `red.json` (claves), MongoDB. **Restauración:** `restaurar.py`.

### P10 · Pago rechazado anula y libera stock (R3, R6, F04, CA10)
- **Procedimiento:** cliente B compra 1 × SMOK-01, inicia el pago y el proveedor simulado lo rechaza; "Actualizar".
- **Esperado:** el pedido aparece "Anulado", sin botón Pagar; el stock vuelve al valor previo.
- **Verificación:** MongoDB y pantalla.

### P11 · Mis pedidos agrega orders e inventory (R4, F05, CA11)
- **Precondiciones:** el cliente A tiene al menos un pedido conocido (se crea por API como dato de preparación).
- **Procedimiento:** ingresar como A y abrir Mis pedidos.
- **Esperado:** los pedidos y totales en pantalla son exactamente los de A en `orders_db`; el ítem de PACK-02 muestra "(8 personas)", dato que solo trae inventory; la respuesta GraphQL no trae errores.
- **Verificación:** pantalla contra MongoDB; `trazas.txt` muestra graphql → orders y graphql → inventory con el mismo correlation id.

### P12 · Pedido ajeno denegado sin revelar datos (R4, R8, F06, CA12)
- **Procedimiento:** A crea un pedido; B ingresa, revisa su lista y abre el enlace `#pedido=<id de A>`; B intenta pagarlo (API).
- **Esperado:** la lista de B no lo incluye; el detalle dice "Pedido no encontrado" (igual que si no existiera); la dirección de A no aparece; GraphQL devuelve `resumenPedido: null`; el pago responde 404; el pedido de A no cambia.
- **Verificación:** pantalla, `red.json`, API y MongoDB (estado e historial antes y después).

### P13 · Sesión vencida (R4, F05, CA13)
- **Precondiciones:** A con sesión. Falla preparada: se vence la sesión en `auth_db.sesiones` (equivale a pasar los 30 minutos).
- **Procedimiento:** pulsar "Actualizar" en Mis pedidos; luego volver a ingresar.
- **Esperado:** 401 del gateway; aviso "Tu sesión venció…", modal de ingreso abierto, sesión local borrada y lista vacía; al ingresar de nuevo la lista vuelve.
- **Verificación:** `red.json`, pantalla, `sessionStorage`.

### P14 · Sin sesión no se compra (R8, F03, CA14)
- **Procedimiento:** visitante llena el pedido y confirma.
- **Esperado:** se abre el modal de ingreso y no se envía el pedido; control directo: `GET /api/v1/pedidos` y GraphQL sin token responden 401; Mis pedidos no se muestra.

### P15 · Rol sin permiso (R5, R7, R8, CA15)
- **Procedimiento:** el operador intenta comprar desde la interfaz; el cliente A pide `analitica` por GraphQL y cambia stock por API.
- **Esperado:** compra rechazada con 403 y mensaje de permiso, sin pedido; analítica nula con FORBIDDEN; cambio de stock 403 y stock intacto.

### P16 · Cerrar sesión revoca el token (R4, R8, F02, CA16)
- **Procedimiento:** B ingresa y pulsa "Salir"; se reutiliza el token anterior contra la API.
- **Esperado:** 401 con el token viejo; sesión `revocada: true` en `auth_db`; la interfaz vuelve al estado sin sesión.

### P17 · Operador ve ventas y despacha (R6, R7, F08, F09, CA17)
- **Precondiciones:** A tiene un pedido pagado (preparado por API + proveedor simulado).
- **Procedimiento:** el operador ingresa, revisa el panel y pulsa "Enviar a despacho".
- **Esperado:** el panel muestra ventas de los últimos 30 días (GraphQL `analitica`); el pedido queda `en_despacho` con cambio hecho por el operador; A lo ve así en una consulta posterior.

### P18 · Límites y permisos de GraphQL (R8, CA18) · solo API
- **Procedimiento:** con la sesión de A: consulta de profundidad 4, de profundidad 5, `limit: 500` y el campo restringido `stock`.
- **Esperado:** profundidad 4 se acepta; profundidad 5 se rechaza con 400 "exceeds maximum operation depth of 4"; `limit` fuera de rango da PARAMETRO_INVALIDO; `stock` no se entrega a un cliente.

### P19 · Mis pedidos con inventory detenido (R4, R9, F05, CA19)
- **Procedimiento:** A tiene un pedido; se detiene inventory; A abre Mis pedidos; se levanta inventory y pulsa "Actualizar".
- **Esperado:** GraphQL entrega los pedidos con error `SERVICIO_NO_DISPONIBLE`; la interfaz muestra "Información incompleta" (no los presenta como completos); al volver inventory el aviso desaparece.

### P20 · Pedido con inventory detenido (R2, R9, F03, CA20)
- **Procedimiento:** usuario nuevo llena el pedido; se detiene inventory; Confirmar; se levanta inventory; Confirmar otra vez.
- **Esperado:** 503 con mensaje comprensible y datos conservados; ningún pedido guardado; con inventory de vuelta se crea **un** pedido pendiente.

### P21 · Cliente anula su pedido (R6, F07, CA21)
- **Procedimiento:** usuario nuevo compra 3 × PARR-01 y pulsa "Anular" en Mis pedidos.
- **Esperado:** el pedido queda "Anulado" (no se borra), el cambio lo hizo el cliente y el stock vuelve al valor previo.

## 5. Regresión de la API (Evaluación 2)

Las 45 pruebas de `backend/tests/` (seguridad, negocio, límite de solicitudes) se ejecutan en cada RUN con los
límites normales del gateway. Sirven de control de regresión del backend y de diagnóstico; **no** validan recorridos
desde el frontend.

## 6. Reglas de consolidación de resultados (definidas antes de ejecutar)

- Repeticiones: dos ejecuciones independientes (RUN01, RUN02) sobre **el mismo commit**, cada una desde
  `restaurar.py`. Entre una y otra no se hace commit; las evidencias se suben juntas al final (la carpeta de
  evidencias no cuenta como cambio del código en el campo `commit`). Las pruebas distintas se
  cuentan una vez; las repeticiones (prueba × vista × ejecución) se informan aparte.
- Una prueba está aprobada en una ejecución si pasó en sus dos vistas. Si pasa en una ejecución y falla en otra se
  informa como **intermitente** y no cuenta como aprobada.
- Rendimiento: esta evaluación **no** mide tiempos ni carga; no se sacan conclusiones de rendimiento. La única
  medición de carga es la de la Evaluación 2 (ADR-001) y no se repite aquí.
- Los resultados de una ejecución no se mezclan con los de otra versión: si se corrige código, la nueva ejecución
  lleva un ID nuevo (RUN03…) y la anterior se conserva.

## 7. Registro de cambios del protocolo

| 1.0 | 2026-12-08 | Revisión de las fichas de inventory, orders, GraphQL y analítica (David León). Sin cambios en criterios ni en lo esperado | La revisión se hizo después de RUN01 y RUN02 por tiempo; como no cambia ninguna ficha, no hay pruebas que repetir | — |