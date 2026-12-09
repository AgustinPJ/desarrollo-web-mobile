# Bitácora de integración · Evaluación 3

Registro de cada incremento: qué se integró, qué diferencia de contrato encontramos, qué cambiamos y con qué prueba
lo comprobamos. La línea base es el commit `077a607` (fin de la Evaluación 2).

Los incrementos los desarrollamos en la misma jornada (29/11) y los registramos en cuatro commits agrupados por área.
La columna Commit indica en cuál quedó cada cambio; el hash se obtiene con `git log --oneline --grep "Eval3"`:

| Commit | Contenido |
| --- | --- |
| `8030a8c` | Backend para el navegador: CORS, trazas con correlation id, roles en `/clientes/me`, `MINUTOS_SESION`, `-Solo` en iniciar/detener |
| `Eval3 I3-I7 frontend` | `parrillada_frontend/`: catálogo, cuenta, pedido, pago, Mis pedidos, operador, menú móvil |
| `Eval3 I7 pruebas` | `datos/restaurar.py` y `backend/tests_e2e/` (suite, proveedor simulado, ejecutar.ps1, resumen.py) |
| `Eval3 docs` | Protocolo v1.0, matriz, bitácora, informe y README |

## Incrementos

| Inc. | Fecha | Commit | Flujo | Diferencia de contrato o problema encontrado | Cambio realizado | Prueba asociada | Estado | Siguiente acción |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| I0 | 2026-11-29 | 077a607 | todos | Línea base: el frontend no llama al backend (catálogo desde `data/productos.json`, número de pedido inventado con `setTimeout`) | Ninguno: se registra el estado inicial | Regresión API de la Eval 2 (45 pruebas) | Registrado | Integrar F01 |
| I1 | 2026-11-29 | `8030a8c` + `4cf48fc` | F01 | El navegador no puede llamar al gateway: no hay CORS. El gateway no expone `X-Correlation-Id`, así que la pantalla no puede mostrar la referencia | `CORSMiddleware` en el gateway (orígenes de XAMPP y `:5500`, cabecera expuesta); `js/api.js` llama a `GET /api/v1/productos` | P01, P02 | Integrado | Cuenta de usuario |
| I1 | 2026-11-29 | `8030a8c` | todos | Solo el gateway registraba el correlation id: la traza se cortaba en los servicios internos y en GraphQL | Middleware de traza en auth, clients, inventory, orders, payments y graphql, con archivo `backend/logs/<servicio>.log`; orders y payments guardan `correlation_id` en el documento | `trazas.txt` de cada prueba | Integrado | — |
| I2 | 2026-11-29 | `8030a8c` + `4cf48fc` | F02 | El frontend necesita el rol para mostrar el panel del operador y `GET /clientes/me` no lo entregaba | `clients` agrega `roles` (los verificados por el gateway) a `/clientes/me`; cada ruta sigue exigiendo el rol en el backend | P15, P17 | Integrado | Pedido |
| I2 | 2026-11-29 | `8030a8c` + `22856a9` | F02 | No había forma de probar una sesión vencida sin esperar 30 minutos | `MINUTOS_SESION` configurable por variable de entorno (por defecto 30); la suite vence la sesión en `auth_db` | P13 | Integrado | — |
| I3 | 2026-11-29 | `4cf48fc` | F03 | Contrato del pedido distinto: el frontend enviaba `productoId, nombre, correo, direccion, fechaEntrega`; orders espera `items[{producto_id, cantidad}]`, `direccion_entrega`, `fecha_entrega` y la cabecera `Idempotency-Key`. No había campo cantidad | Decisión de contrato: manda el backend. El formulario agrega cantidad (1 a 20), toma nombre y correo del perfil (solo lectura) y envía una `Idempotency-Key` por intento, que se conserva si la respuesta no llega | P05, P07, P09 | Integrado | Pago |
| I3 | 2026-11-29 | `4cf48fc` | F03 | Regla de fecha distinta: el frontend no tenía máximo (orders acepta hasta 60 días) y calculaba "mañana" con `toISOString()`, que usa la fecha UTC: en Chile después de las 21:00 el mínimo saltaba un día | Fecha mínima y máxima con la fecha local, iguales a la regla de orders | P08 | Integrado | — |
| I4 | 2026-11-29 | `4cf48fc` + `22856a9` | F04 | El pago se confirma por webhook firmado: el navegador no puede firmar (no debe conocer la clave) | Botón Pagar (`POST /api/v1/pagos`) y proveedor simulado declarado como doble de prueba (`tests_e2e/proveedor_simulado.py`) que lee la clave desde Vault con su propio token | P06, P10 | Integrado (proveedor simulado) | Mis pedidos |
| I5 | 2026-11-29 | `4cf48fc` | F05, F06, F07 | GraphQL no tenía pantalla. Una respuesta con `data` y `errors` a la vez (inventory caído) se habría mostrado como completa | Pantalla Mis pedidos con `misPedidos`, detalle por enlace con `resumenPedido`, aviso "Información incompleta" cuando llegan errores parciales, botón Anular | P11, P12, P19, P21 | Integrado | Operador |
| I6 | 2026-11-29 | `4cf48fc` | F08, F09 | — | Panel del operador: analítica por GraphQL y avance a despacho / entregado | P17 | Integrado | Suite E2E |
| I7 | 2026-11-29 | `4cf48fc` | todos (móvil) | Al revisar las capturas en 390×844, el menú colapsado quedaba abierto encima del contenido después de ingresar o salir | `cerrarMenuMovil()` al ingresar, salir, abrir el modal y al tocar un enlace del menú | P05 a P21 en vista móvil | Corregido antes de RUN01 | Ejecutar RUN01 |
| I7 | 2026-11-29 | `22856a9` | todos | No había forma de volver al estado inicial (los datos de prueba se acumulaban) | `datos/restaurar.py --confirmar` borra documentos (conserva índices) y recarga productos, operador y dos clientes ficticios | Precondición de cada RUN | Integrado | — |
| I8 | 2026-12-08 | `8030a8c` | todos | Al preparar RUN01 en el equipo de Agustín, Apache de XAMPP escucha en el puerto 8080 y el gateway solo aceptaba por CORS `http://localhost` (puerto 80): el navegador habría bloqueado todas las llamadas | Se agregan `localhost:8080` y `127.0.0.1:8080` a `CORS_ORIGENES` (código y `.env.example`); la suite recibe la URL con `FRONTEND_URL`. README actualizado | P01 a P21 en RUN01 y RUN02 | Integrado | Ejecutar RUN01 |
| I9 | 2026-12-08 | `1414bcf` | todos (1024 px) | Protocolo responsivo: con sesión iniciada el encabezado no cabía en 1024 px (INC-04) | Entre 992 y 1199 px se esconde el saludo y se juntan los enlaces del menú | M06, RUN03 | Corregido | Entrega |

## Regresión entre incrementos

Antes de cada incremento volvimos a ejecutar los recorridos ya integrados. Las ejecuciones formales, con evidencias
conservadas, son las del registro de ejecuciones del informe (RUN01 en adelante).

## Incidencias de las ejecuciones formales

Las incidencias que aparezcan en RUN01 y siguientes se registran en el informe, sección 12, con su evidencia de origen,
causa (confirmada o hipótesis), corrección, commit y nueva ejecución.
