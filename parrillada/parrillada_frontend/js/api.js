// Comunicación con el backend real a través del API Gateway (Evaluación 3).
// Todas las solicitudes pasan por llamarApi(): agrega el token de sesión, un X-Correlation-Id
// por acción del usuario y un tiempo máximo de espera, y traduce los errores a mensajes claros.

const URL_GATEWAY = "http://127.0.0.1:8000/api/v1";
const TIEMPO_MAXIMO_MS = 8000;
const CLAVE_SESION = "tiendaFuegoSesion";

// Error de la API con el estado HTTP y la referencia de operación (correlation id).
class ErrorApi extends Error {
    constructor(mensaje, estado, correlationId) {
        super(mensaje);
        this.estado = estado;
        this.correlationId = correlationId;
    }
}

// Identificador único por acción. crypto.randomUUID existe en localhost; si no, se arma uno simple.
function nuevoId() {
    if (window.crypto && crypto.randomUUID) {
        return crypto.randomUUID();
    }
    return "id-" + Date.now() + "-" + Math.floor(Math.random() * 1e9);
}

// ---------- Sesión (sessionStorage: dura mientras la pestaña esté abierta) ----------

function obtenerSesion() {
    const texto = sessionStorage.getItem(CLAVE_SESION);
    return texto ? JSON.parse(texto) : null;
}

function guardarSesion(sesion) {
    sessionStorage.setItem(CLAVE_SESION, JSON.stringify(sesion));
}

function borrarSesion() {
    sessionStorage.removeItem(CLAVE_SESION);
}

// Mensajes que ve el usuario según el estado HTTP. El detalle del backend se usa solo en 409 y 422,
// donde explica una regla de negocio (sin stock, fecha fuera de rango, transición no permitida).
function mensajeSegunEstado(estado, detalle) {
    if (estado === 400 || estado === 409 || estado === 422) {
        if (typeof detalle === "string") {
            return detalle;
        }
        return "Revisa los datos ingresados.";
    }
    if (estado === 401) return "Tu sesión no es válida o venció. Vuelve a ingresar.";
    if (estado === 403) return "Tu cuenta no tiene permiso para esta operación.";
    if (estado === 404) return "No encontramos lo que buscas.";
    if (estado === 429) return "Hiciste demasiadas solicitudes. Espera un minuto e intenta de nuevo.";
    if (estado === 503) return "El servicio no está disponible en este momento. Intenta de nuevo en unos minutos.";
    if (estado === 504) return "El servicio tardó demasiado en responder. Intenta de nuevo.";
    return "Ocurrió un error inesperado (" + estado + ").";
}

// Llamada genérica al gateway.
// opciones: { cuerpo, conSesion, idempotencia }
async function llamarApi(metodo, ruta, opciones = {}) {
    const correlationId = nuevoId();
    const cabeceras = { "X-Correlation-Id": correlationId };

    if (opciones.cuerpo !== undefined) {
        cabeceras["Content-Type"] = "application/json";
    }
    if (opciones.idempotencia) {
        cabeceras["Idempotency-Key"] = opciones.idempotencia;
    }
    const sesion = obtenerSesion();
    if (opciones.conSesion && sesion) {
        cabeceras["Authorization"] = "Bearer " + sesion.token;
    }

    const control = new AbortController();
    const temporizador = setTimeout(() => control.abort(), TIEMPO_MAXIMO_MS);

    let respuesta;
    try {
        respuesta = await fetch(URL_GATEWAY + ruta, {
            method: metodo,
            headers: cabeceras,
            body: opciones.cuerpo !== undefined ? JSON.stringify(opciones.cuerpo) : undefined,
            signal: control.signal
        });
    } catch (error) {
        // No hubo respuesta: servidor apagado, red caída, CORS o tiempo agotado.
        const mensaje = error.name === "AbortError"
            ? "El servidor no respondió a tiempo. Revisa tu conexión e intenta de nuevo."
            : "No pudimos conectar con la tienda. Revisa tu conexión e intenta de nuevo.";
        throw new ErrorApi(mensaje, 0, correlationId);
    } finally {
        clearTimeout(temporizador);
    }

    const referencia = respuesta.headers.get("X-Correlation-Id") || correlationId;
    let datos = null;
    try {
        datos = await respuesta.json();
    } catch (error) {
        datos = null;
    }

    if (!respuesta.ok) {
        // Sesión vencida o revocada: se borra la sesión local y se avisa a la interfaz.
        if (respuesta.status === 401 && opciones.conSesion) {
            borrarSesion();
            document.dispatchEvent(new CustomEvent("sesion-expirada"));
        }
        const detalle = datos ? datos.detail : null;
        throw new ErrorApi(mensajeSegunEstado(respuesta.status, detalle), respuesta.status, referencia);
    }
    return { datos: datos, correlationId: referencia };
}

// ---------- Operaciones del caso ----------

// F01 Catálogo (inventory, anónimo)
async function obtenerProductos() {
    const resultado = await llamarApi("GET", "/productos");
    return resultado.datos;
}

// F02 Registro (auth + clients)
async function registrarCliente(datos) {
    return llamarApi("POST", "/auth/registro", { cuerpo: datos });
}

// F02 Login: guarda el token y el perfil (clients) en la sesión
async function iniciarSesion(correo, password) {
    const login = await llamarApi("POST", "/auth/login", { cuerpo: { correo: correo, password: password } });
    guardarSesion({ token: login.datos.access_token, correo: correo });
    try {
        const perfil = await llamarApi("GET", "/clientes/me", { conSesion: true });
        guardarSesion({ token: login.datos.access_token, correo: correo, perfil: perfil.datos });
        return perfil;
    } catch (error) {
        // Sin perfil no se puede comprar: no se deja una sesión a medias en el navegador.
        borrarSesion();
        throw error;
    }
}

// F02 Logout: el token se revoca en auth, no solo se borra en el navegador
async function cerrarSesion() {
    try {
        await llamarApi("POST", "/auth/logout", { conSesion: true });
    } finally {
        borrarSesion();
    }
}

// F03 Crear pedido (orders + inventory). El total lo calcula el servidor.
async function crearPedido(pedido, claveIdempotencia) {
    return llamarApi("POST", "/pedidos", { cuerpo: pedido, conSesion: true, idempotencia: claveIdempotencia });
}

// F04 Anular pedido propio
async function anularPedido(pedidoId) {
    return llamarApi("POST", "/pedidos/" + encodeURIComponent(pedidoId) + "/anular", { conSesion: true });
}

// F05 Iniciar pago (payments lee el monto desde orders)
async function iniciarPago(pedidoId) {
    return llamarApi("POST", "/pagos", { cuerpo: { order_id: pedidoId }, conSesion: true });
}

// F08 Cambiar estado (solo operador)
async function cambiarEstadoPedido(pedidoId, estado) {
    return llamarApi("PATCH", "/pedidos/" + encodeURIComponent(pedidoId) + "/estado",
        { cuerpo: { estado: estado }, conSesion: true });
}

// F06, F07, F08 Consultas GraphQL (agregación privada detrás del gateway).
// Devuelve { datos, errores, correlationId }: GraphQL puede responder datos parciales con errores.
async function consultarGraphQL(consulta, variables) {
    const resultado = await llamarApi("POST", "/graphql",
        { cuerpo: { query: consulta, variables: variables || {} }, conSesion: true });
    const cuerpo = resultado.datos || {};
    return { datos: cuerpo.data || null, errores: cuerpo.errors || [], correlationId: resultado.correlationId };
}

const CONSULTA_MIS_PEDIDOS = `
query MisPedidos($limit: Int) {
  misPedidos(limit: $limit) {
    total
    items {
      id estado total fechaEntrega direccionEntrega creado
      items { productoId nombre cantidad subtotal producto { nombre formato } }
    }
  }
}`;

const CONSULTA_RESUMEN_PEDIDO = `
query ResumenPedido($id: ID!) {
  resumenPedido(id: $id) {
    id estado total fechaEntrega direccionEntrega creado
    cliente { nombre }
    items { productoId nombre cantidad subtotal producto { nombre formato } }
  }
}`;

const CONSULTA_ANALITICA = `
query Analitica($dias: Int) {
  analitica(dias: $dias) {
    dias
    ventasPorDia { fecha pedidos monto }
    topProductos { productoId unidades monto producto { nombre } }
  }
}`;
