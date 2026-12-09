// La Tienda del Fuego: catálogo, cuenta, pedido, pago, mis pedidos y panel del operador.
// Evaluación 3: todos los datos vienen del backend real a través del API Gateway (js/api.js).
// Las tarjetas y mensajes se arman con la API del DOM (textContent), nunca con HTML del servidor.

let productos = [];
let filtroActual = "Todos";
let claveIdempotencia = null;   // se reutiliza si el mismo pedido se reintenta
let ultimoPedido = null;         // pedido mostrado en el comprobante
let modalCuenta = null;

document.addEventListener("DOMContentLoaded", () => {
    modalCuenta = new bootstrap.Modal(document.querySelector("#modalCuenta"));
    configurarFecha();
    registrarEventos();
    pintarCuenta();
    cargarCatalogo();
    if (obtenerSesion()) {
        cargarMisPedidos();
        cargarPanelOperador();
    }
    revisarDetalleEnUrl();
});

// Formatea un número como precio chileno: 14990 -> $14.990
function formatoPrecio(valor) {
    return "$" + Number(valor).toLocaleString("es-CL");
}

const NOMBRES_ESTADO = {
    pendiente: "Pendiente de pago",
    pagado: "Pagado",
    en_despacho: "En despacho",
    entregado: "Entregado",
    anulado: "Anulado"
};

function crearElemento(etiqueta, clase, texto) {
    const elemento = document.createElement(etiqueta);
    if (clase) elemento.className = clase;
    if (texto !== undefined && texto !== null) elemento.textContent = texto;
    return elemento;
}

// Línea con la referencia de operación: permite buscar la misma acción en los logs y en la base de datos.
function crearReferencia(correlationId) {
    const ref = crearElemento("small", "referencia", "Ref. operación: " + correlationId);
    ref.dataset.cid = correlationId;
    return ref;
}

// ---------- Avisos ----------

function mostrarAviso(texto, tipo) {
    const aviso = document.querySelector("#avisoGlobal");
    document.querySelector("#avisoGlobalTexto").textContent = texto;
    aviso.classList.toggle("exito", tipo === "exito");
    aviso.classList.remove("d-none");
}

function ocultarAviso() {
    document.querySelector("#avisoGlobal").classList.add("d-none");
}

// ---------- Catálogo (F01: inventory) ----------

async function cargarCatalogo() {
    const grid = document.querySelector("#gridProductos");
    grid.innerHTML = '<div class="col-12"><div class="estado-catalogo" id="catalogoCargando">Cargando productos…</div></div>';

    try {
        productos = await obtenerProductos();
        mostrarFiltros();
        mostrarProductos();
        llenarSelector();
    } catch (error) {
        mostrarErrorCatalogo(error);
    }
}

function mostrarErrorCatalogo(error) {
    const grid = document.querySelector("#gridProductos");
    grid.innerHTML = "";

    const caja = crearElemento("div", "estado-catalogo error");
    caja.id = "catalogoError";
    caja.appendChild(crearElemento("h3", "", "No pudimos cargar el catálogo"));
    caja.appendChild(crearElemento("p", "", error.message));

    const boton = crearElemento("button", "btn-fuego mt-2", "Reintentar");
    boton.type = "button";
    boton.id = "btnReintentarCatalogo";
    boton.addEventListener("click", cargarCatalogo);
    caja.appendChild(boton);
    if (error.correlationId) caja.appendChild(crearReferencia(error.correlationId));

    const columna = crearElemento("div", "col-12");
    columna.appendChild(caja);
    grid.appendChild(columna);
}

function mostrarFiltros() {
    const contenedor = document.querySelector("#filtros");
    contenedor.innerHTML = "";

    const lineas = ["Todos"];
    productos.forEach((producto) => {
        if (!lineas.includes(producto.linea)) {
            lineas.push(producto.linea);
        }
    });

    lineas.forEach((linea) => {
        const boton = crearElemento("button", "filtro", linea);
        boton.type = "button";
        if (linea === filtroActual) boton.classList.add("activo");
        boton.addEventListener("click", () => {
            filtroActual = linea;
            mostrarFiltros();
            mostrarProductos();
        });
        contenedor.appendChild(boton);
    });
}

function mostrarProductos() {
    const grid = document.querySelector("#gridProductos");
    grid.innerHTML = "";

    let visibles = productos;
    if (filtroActual !== "Todos") {
        visibles = productos.filter((producto) => producto.linea === filtroActual);
    }

    if (visibles.length === 0) {
        grid.innerHTML = '<div class="col-12"><div class="estado-catalogo" id="catalogoVacio">No hay productos en esta línea.</div></div>';
        return;
    }

    visibles.forEach((producto) => grid.appendChild(crearTarjeta(producto)));
}

function crearTarjeta(producto) {
    const columna = crearElemento("div", "col-12 col-sm-6 col-lg-4 col-xl-3");

    const tarjeta = crearElemento("article", "tarjeta-producto");
    tarjeta.dataset.productoId = producto.id;
    if (!producto.disponible) tarjeta.classList.add("agotado");

    const cabecera = crearElemento("div", "producto-cabecera");
    cabecera.setAttribute("data-linea", producto.linea);
    cabecera.appendChild(crearElemento("span", "chip chip-linea", producto.linea));
    cabecera.appendChild(crearElemento("span", "codigo", producto.id));

    const cuerpo = crearElemento("div", "producto-cuerpo");
    cuerpo.appendChild(crearElemento("span", producto.disponible ? "chip chip-stock" : "chip chip-agotado",
        producto.disponible ? "En stock" : "Sin stock"));
    cuerpo.appendChild(crearElemento("h3", "", producto.nombre));
    cuerpo.appendChild(crearElemento("p", "", producto.descripcion));

    const pie = crearElemento("div", "producto-pie");
    const precio = crearElemento("div", "precio", formatoPrecio(producto.precio));
    precio.appendChild(crearElemento("small", "", producto.formato));

    const boton = crearElemento("button", "btn-fuego", producto.disponible ? "Agregar" : "Agotado");
    boton.type = "button";
    boton.disabled = !producto.disponible;
    boton.addEventListener("click", () => seleccionarProducto(producto.id));

    pie.appendChild(precio);
    pie.appendChild(boton);
    tarjeta.appendChild(cabecera);
    tarjeta.appendChild(cuerpo);
    tarjeta.appendChild(pie);
    columna.appendChild(tarjeta);
    return columna;
}

function llenarSelector() {
    const selector = document.querySelector("#cmbProducto");
    const elegido = selector.value;
    selector.innerHTML = '<option value="">Elige un corte o pack…</option>';

    productos.forEach((producto) => {
        const opcion = crearElemento("option", "",
            producto.nombre + " (" + producto.formato + ") · " + formatoPrecio(producto.precio));
        opcion.value = producto.id;
        opcion.disabled = !producto.disponible;
        selector.appendChild(opcion);
    });
    selector.value = elegido;
}

function buscarProducto(id) {
    return productos.find((producto) => producto.id === id);
}

function seleccionarProducto(id) {
    const producto = buscarProducto(id);
    if (!producto || !producto.disponible) return;
    const selector = document.querySelector("#cmbProducto");
    selector.value = id;
    selector.classList.remove("is-invalid");
    nuevoIntentoPedido();
    actualizarResumen();
    document.querySelector("#pedidos").scrollIntoView({ behavior: "smooth" });
}

function actualizarResumen() {
    const resumen = document.querySelector("#resumenProducto");
    const producto = buscarProducto(document.querySelector("#cmbProducto").value);
    if (!producto) {
        resumen.classList.add("d-none");
        return;
    }
    const cantidad = parseInt(document.querySelector("#txtCantidad").value, 10) || 1;
    resumen.innerHTML = "";
    resumen.appendChild(crearElemento("span", "", cantidad + " × " + producto.nombre + " · " + producto.formato));
    // Referencial: el total real lo calcula el servidor con el precio vigente al reservar el stock.
    resumen.appendChild(crearElemento("strong", "", formatoPrecio(producto.precio * cantidad)));
    resumen.classList.remove("d-none");
}

// ---------- Cuenta (F02: auth + clients) ----------

function pintarCuenta() {
    const sesion = obtenerSesion();
    const perfil = sesion && sesion.perfil ? sesion.perfil : null;
    const esOperador = perfil && perfil.roles && perfil.roles.includes("operador");

    document.querySelectorAll(".zona-cuenta").forEach((zona) => {
        zona.innerHTML = "";
        const movil = zona.id === "cuentaMovil";
        if (perfil) {
            const saludo = crearElemento("span", "saludo", "Hola, ");
            saludo.appendChild(crearElemento("strong", "", perfil.nombre.split(" ")[0]));
            const salir = crearElemento("button", "btn-contorno btn-mini" + (movil ? " w-100 mt-2" : ""), "Salir");
            salir.type = "button";
            salir.dataset.accion = "salir";
            salir.addEventListener("click", salirDeLaCuenta);
            zona.appendChild(saludo);
            if (movil) zona.appendChild(document.createElement("br"));
            zona.appendChild(salir);
        } else {
            const ingresar = crearElemento("button", "btn-contorno btn-mini" + (movil ? " w-100" : ""), "Ingresar");
            ingresar.type = "button";
            ingresar.dataset.abrirCuenta = "ingresar";
            ingresar.addEventListener("click", () => abrirCuenta("ingresar"));
            zona.appendChild(ingresar);
        }
    });

    document.querySelectorAll("[data-solo-sesion]").forEach((e) => e.classList.toggle("d-none", !perfil));
    document.querySelectorAll("[data-solo-operador]").forEach((e) => e.classList.toggle("d-none", !esOperador));

    // Formulario de pedido: los datos de contacto vienen del perfil (clients), no se escriben a mano.
    document.querySelector("#avisoSesionPedido").classList.toggle("d-none", Boolean(perfil));
    document.querySelector("#txtNombre").value = perfil ? perfil.nombre : "";
    document.querySelector("#txtCorreo").value = perfil ? perfil.correo : "";
    const direccion = document.querySelector("#txtDireccion");
    if (perfil && !direccion.value) direccion.value = perfil.direccion;
    if (!perfil) direccion.value = "";
}

function abrirCuenta(vista) {
    cerrarMenuMovil();
    cambiarVistaCuenta(vista);
    ocultarMensajeCuenta();
    modalCuenta.show();
}

function cambiarVistaCuenta(vista) {
    const esLogin = vista === "ingresar";
    document.querySelector("#formLogin").classList.toggle("d-none", !esLogin);
    document.querySelector("#formRegistro").classList.toggle("d-none", esLogin);
    document.querySelector("#tabIngresar").classList.toggle("activo", esLogin);
    document.querySelector("#tabRegistro").classList.toggle("activo", !esLogin);
    document.querySelector("#tabIngresar").setAttribute("aria-selected", String(esLogin));
    document.querySelector("#tabRegistro").setAttribute("aria-selected", String(!esLogin));
}

function mostrarMensajeCuenta(texto, tipo, correlationId) {
    const caja = document.querySelector("#mensajeCuenta");
    caja.innerHTML = "";
    caja.appendChild(crearElemento("span", "", texto));
    if (correlationId) caja.appendChild(crearReferencia(correlationId));
    caja.classList.toggle("exito", tipo === "exito");
    caja.classList.remove("d-none");
}

function ocultarMensajeCuenta() {
    document.querySelector("#mensajeCuenta").classList.add("d-none");
}

async function enviarLogin(evento) {
    evento.preventDefault();
    const correo = document.querySelector("#txtLoginCorreo");
    const clave = document.querySelector("#txtLoginClave");
    const valido = [
        validarCampo(correo, /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(correo.value.trim())),
        validarCampo(clave, clave.value.length > 0)
    ];
    if (valido.includes(false)) return;

    const boton = document.querySelector("#btnLogin");
    boton.disabled = true;
    boton.textContent = "Ingresando…";
    try {
        await iniciarSesion(correo.value.trim(), clave.value);
        clave.value = "";
        modalCuenta.hide();
        entrarConSesion();
    } catch (error) {
        // En el login, 401 significa credenciales incorrectas (mismo mensaje para correo o clave, como el backend).
        const texto = error.estado === 401 ? "Correo o contraseña incorrectos." : error.message;
        mostrarMensajeCuenta(texto, "error", error.correlationId);
    }
    boton.disabled = false;
    boton.textContent = "Ingresar";
}

async function enviarRegistro(evento) {
    evento.preventDefault();
    const nombre = document.querySelector("#txtRegNombre");
    const correo = document.querySelector("#txtRegCorreo");
    const direccion = document.querySelector("#txtRegDireccion");
    const clave = document.querySelector("#txtRegClave");
    const valido = [
        validarCampo(nombre, nombre.value.trim().length >= 3),
        validarCampo(correo, /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(correo.value.trim())),
        validarCampo(direccion, direccion.value.trim().length >= 5),
        validarCampo(clave, clave.value.length >= 8 && clave.value.length <= 72)
    ];
    if (valido.includes(false)) return;

    const boton = document.querySelector("#btnRegistro");
    boton.disabled = true;
    boton.textContent = "Creando cuenta…";
    try {
        await registrarCliente({
            nombre: nombre.value.trim(),
            correo: correo.value.trim(),
            direccion: direccion.value.trim(),
            password: clave.value
        });
        await iniciarSesion(correo.value.trim(), clave.value);
        clave.value = "";
        document.querySelector("#formRegistro").reset();
        modalCuenta.hide();
        entrarConSesion();
    } catch (error) {
        mostrarMensajeCuenta(error.message, "error", error.correlationId);
    }
    boton.disabled = false;
    boton.textContent = "Crear cuenta e ingresar";
}

// En móvil el menú colapsado queda abierto encima del contenido: se cierra después de cada acción.
function cerrarMenuMovil() {
    const menu = document.querySelector("#menuPrincipal");
    if (menu.classList.contains("show")) {
        bootstrap.Collapse.getOrCreateInstance(menu, { toggle: false }).hide();
    }
}

function entrarConSesion() {
    cerrarMenuMovil();
    ocultarAviso();
    pintarCuenta();
    cargarCatalogo();   // el operador ve el mismo catálogo; la sesión no cambia los campos públicos
    cargarMisPedidos();
    cargarPanelOperador();
    revisarDetalleEnUrl();
}

async function salirDeLaCuenta() {
    try {
        await cerrarSesion();
        mostrarAviso("Cerraste tu sesión.", "exito");
    } catch (error) {
        // Aunque el backend no responda, la sesión local se borra (api.js) y se informa.
        mostrarAviso("Cerramos tu sesión en este navegador, pero no pudimos confirmarlo con el servidor. " +
            "Ref. operación: " + error.correlationId);
    }
    limpiarVistasPrivadas();
    pintarCuenta();
    cerrarMenuMovil();
}

function limpiarVistasPrivadas() {
    document.querySelector("#listaPedidos").innerHTML = "";
    document.querySelector("#detallePedido").classList.add("d-none");
    document.querySelector("#avisoIncompleto").classList.add("d-none");
    document.querySelector("#resumenVentas").innerHTML = "";
    document.querySelector("#listaDespachos").innerHTML = "";
    document.querySelector("#panelConfirmacion").className = "comprobante d-none";
}

// api.js avisa cuando el backend respondió 401 a una operación con sesión.
function alExpirarSesion() {
    limpiarVistasPrivadas();
    pintarCuenta();
    mostrarAviso("Tu sesión venció o fue cerrada. Vuelve a ingresar para continuar.");
    abrirCuenta("ingresar");
}

// ---------- Pedido (F03: orders + inventory) ----------

// La fecha mínima de entrega es mañana y la máxima 60 días (misma regla que orders).
// Se usa la fecha LOCAL: toISOString() daría el día UTC y en Chile de noche correría un día.
function fechaLocal(dias) {
    const fecha = new Date();
    fecha.setDate(fecha.getDate() + dias);
    const mes = String(fecha.getMonth() + 1).padStart(2, "0");
    const dia = String(fecha.getDate()).padStart(2, "0");
    return fecha.getFullYear() + "-" + mes + "-" + dia;
}

function configurarFecha() {
    const campo = document.querySelector("#txtFecha");
    campo.min = fechaLocal(1);
    campo.max = fechaLocal(60);
}

function validarCampo(campo, esValido) {
    campo.classList.toggle("is-invalid", !esValido);
    return esValido;
}

function validarFormulario() {
    const producto = document.querySelector("#cmbProducto");
    const cantidad = document.querySelector("#txtCantidad");
    const direccion = document.querySelector("#txtDireccion");
    const fecha = document.querySelector("#txtFecha");
    const unidades = Number(cantidad.value);

    const resultados = [
        validarCampo(producto, producto.value !== ""),
        validarCampo(cantidad, Number.isInteger(unidades) && unidades >= 1 && unidades <= 20),
        validarCampo(direccion, direccion.value.trim().length >= 5 && direccion.value.trim().length <= 120),
        validarCampo(fecha, fecha.value !== "" && fecha.value >= fecha.min && fecha.value <= fecha.max)
    ];
    return !resultados.includes(false);
}

// Un "intento" de pedido = una clave de idempotencia. Si la respuesta se pierde y el cliente
// vuelve a presionar Confirmar con los mismos datos, el servidor devuelve el MISMO pedido.
function nuevoIntentoPedido() {
    claveIdempotencia = null;
}

async function enviarPedido(evento) {
    evento.preventDefault();

    if (!obtenerSesion()) {
        abrirCuenta("ingresar");
        return;
    }
    if (!validarFormulario()) {
        document.querySelector(".is-invalid").scrollIntoView({ behavior: "smooth", block: "center" });
        return;
    }

    const boton = document.querySelector("#btnConfirmar");
    boton.disabled = true;
    boton.textContent = "Enviando pedido…";

    if (!claveIdempotencia) claveIdempotencia = nuevoId();

    // Solo se envía producto y cantidad: precio y total los decide el servidor.
    const pedido = {
        items: [{
            producto_id: document.querySelector("#cmbProducto").value,
            cantidad: Number(document.querySelector("#txtCantidad").value)
        }],
        direccion_entrega: document.querySelector("#txtDireccion").value.trim(),
        fecha_entrega: document.querySelector("#txtFecha").value
    };

    try {
        const resultado = await crearPedido(pedido, claveIdempotencia);
        ultimoPedido = resultado.datos;
        mostrarComprobante(resultado.datos, resultado.correlationId);
        document.querySelector("#formularioPedido").reset();
        nuevoIntentoPedido();
        pintarCuenta();
        actualizarResumen();
        cargarCatalogo();     // el stock cambió: se vuelve a leer desde inventory
        cargarMisPedidos();
    } catch (error) {
        // Si no hubo respuesta (estado 0) se conserva la clave: reintentar no duplica el pedido.
        if (error.estado !== 0) nuevoIntentoPedido();
        if (error.estado !== 401) mostrarFalloPedido(error);
    }

    boton.disabled = false;
    boton.textContent = "Confirmar pedido";
}

function mostrarComprobante(pedido, correlationId) {
    const panel = document.querySelector("#panelConfirmacion");
    panel.className = "comprobante";
    panel.innerHTML = "";
    panel.dataset.pedidoId = pedido.id;

    panel.appendChild(crearElemento("h3", "", "Pedido registrado"));
    panel.appendChild(crearElemento("p", "texto-suave mb-0",
        "El total lo calculó la tienda con el precio vigente. Puedes pagarlo ahora o desde Mis pedidos."));

    const detalle = pedido.items.map((i) => i.cantidad + " × " + i.nombre).join(", ");
    const filas = [
        ["N° de pedido", pedido.id, "numero"],
        ["Estado", NOMBRES_ESTADO[pedido.estado] || pedido.estado, "estado"],
        ["Productos", detalle, "productos"],
        ["Total", formatoPrecio(pedido.total), "total"],
        ["Despacho", pedido.direccion_entrega, "direccion"],
        ["Entrega", pedido.fecha_entrega, "fecha"]
    ];
    const lista = document.createElement("dl");
    filas.forEach((fila) => {
        lista.appendChild(crearElemento("dt", "", fila[0]));
        const dd = crearElemento("dd", "", fila[1]);
        dd.dataset.campo = fila[2];
        lista.appendChild(dd);
    });
    panel.appendChild(lista);

    const acciones = crearElemento("div", "acciones");
    const pagar = crearElemento("button", "btn-fuego", "Pagar ahora");
    pagar.type = "button";
    pagar.id = "btnPagar";
    pagar.addEventListener("click", () => pagarPedido(pedido.id, pagar));
    const ver = crearElemento("a", "btn-contorno", "Ver mis pedidos");
    ver.href = "#mis-pedidos";
    acciones.appendChild(pagar);
    acciones.appendChild(ver);
    panel.appendChild(acciones);
    panel.appendChild(crearReferencia(correlationId));
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

function mostrarFalloPedido(error) {
    const panel = document.querySelector("#panelConfirmacion");
    panel.className = "comprobante error";
    panel.innerHTML = "";
    panel.dataset.estadoHttp = error.estado;
    panel.appendChild(crearElemento("h3", "", "No pudimos registrar el pedido"));
    let texto = error.message + " Tus datos siguen en el formulario.";
    if (error.estado === 0) {
        texto += " Si vuelves a confirmar, no se creará un pedido duplicado.";
    }
    panel.appendChild(crearElemento("p", "texto-suave mb-0", texto));
    panel.appendChild(crearReferencia(error.correlationId));
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------- Pago (F05: payments) ----------

async function pagarPedido(pedidoId, boton) {
    if (boton) {
        boton.disabled = true;
        boton.textContent = "Iniciando pago…";
    }
    try {
        const resultado = await iniciarPago(pedidoId);
        mostrarPagoIniciado(resultado.datos, resultado.correlationId);
        cargarMisPedidos();
    } catch (error) {
        if (error.estado !== 401) {
            mostrarAviso("No pudimos iniciar el pago: " + error.message + " Ref. operación: " + error.correlationId);
        }
    }
    if (boton) {
        boton.disabled = false;
        boton.textContent = "Pagar ahora";
    }
}

function mostrarPagoIniciado(pago, correlationId) {
    const panel = document.querySelector("#panelConfirmacion");
    panel.className = "comprobante info";
    panel.innerHTML = "";
    panel.dataset.paymentId = pago.payment_id;
    panel.appendChild(crearElemento("h3", "", "Pago iniciado"));
    panel.appendChild(crearElemento("p", "texto-suave",
        "El pedido queda pendiente hasta que el proveedor de pagos confirme. Revisa el estado en Mis pedidos."));
    const lista = document.createElement("dl");
    [["Pedido", pago.order_id, "pedido"], ["Monto", formatoPrecio(pago.monto), "monto"],
        ["Estado del pago", pago.estado, "estado-pago"], ["Código de pago", pago.payment_id, "payment-id"]]
        .forEach((fila) => {
            lista.appendChild(crearElemento("dt", "", fila[0]));
            const dd = crearElemento("dd", "", fila[1]);
            dd.dataset.campo = fila[2];
            lista.appendChild(dd);
        });
    panel.appendChild(lista);
    panel.appendChild(crearReferencia(correlationId));
    document.querySelector("#pedidos").scrollIntoView({ behavior: "smooth", block: "start" });
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------- Mis pedidos (F06: GraphQL misPedidos = orders + inventory) ----------

async function cargarMisPedidos() {
    if (!obtenerSesion()) return;
    const lista = document.querySelector("#listaPedidos");
    const aviso = document.querySelector("#avisoIncompleto");
    lista.innerHTML = '<div class="estado-catalogo" id="pedidosCargando">Cargando tus pedidos…</div>';

    try {
        const resultado = await consultarGraphQL(CONSULTA_MIS_PEDIDOS, { limit: 20 });
        document.querySelector("#refMisPedidos").textContent = "Ref. operación: " + resultado.correlationId;
        document.querySelector("#refMisPedidos").dataset.cid = resultado.correlationId;

        if (!resultado.datos || !resultado.datos.misPedidos) {
            // Sin datos: la consulta falló completa (por ejemplo, orders no responde).
            aviso.classList.add("d-none");
            mostrarErrorLista(lista, "No pudimos obtener tus pedidos. " + textoErrores(resultado.errores),
                cargarMisPedidos);
            return;
        }

        // Datos con errores parciales: se muestran, pero avisando que están incompletos.
        if (resultado.errores.length > 0) {
            aviso.textContent = "Información incompleta: " + textoErrores(resultado.errores) +
                " Los pedidos se muestran con los datos guardados al comprar; el detalle del catálogo no está disponible.";
            aviso.dataset.incompleto = "true";
            aviso.classList.remove("d-none");
        } else {
            aviso.classList.add("d-none");
            delete aviso.dataset.incompleto;
        }
        pintarPedidos(lista, resultado.datos.misPedidos.items);
    } catch (error) {
        if (error.estado === 401) return;
        aviso.classList.add("d-none");
        mostrarErrorLista(lista, "No pudimos obtener tus pedidos. " + error.message, cargarMisPedidos, error.correlationId);
    }
}

function textoErrores(errores) {
    const caidos = errores.filter((e) => e.extensions && e.extensions.code === "SERVICIO_NO_DISPONIBLE");
    if (caidos.length > 0) return "un servicio interno no respondió (" + caidos[0].message + ").";
    if (errores.length > 0) return errores[0].message + ".";
    return "";
}

function mostrarErrorLista(lista, texto, reintentar, correlationId) {
    lista.innerHTML = "";
    const caja = crearElemento("div", "estado-catalogo error");
    caja.appendChild(crearElemento("p", "", texto));
    const boton = crearElemento("button", "btn-fuego mt-2", "Reintentar");
    boton.type = "button";
    boton.addEventListener("click", reintentar);
    caja.appendChild(boton);
    if (correlationId) caja.appendChild(crearReferencia(correlationId));
    lista.appendChild(caja);
}

function pintarPedidos(lista, pedidos) {
    lista.innerHTML = "";
    if (pedidos.length === 0) {
        lista.appendChild(crearElemento("div", "estado-catalogo", "Aún no tienes pedidos. Elige un producto del catálogo."));
        lista.firstChild.id = "pedidosVacio";
        return;
    }
    pedidos.forEach((pedido) => lista.appendChild(crearTarjetaPedido(pedido)));
}

function crearTarjetaPedido(pedido) {
    const tarjeta = crearElemento("article", "pedido-cliente");
    tarjeta.dataset.pedidoId = pedido.id;
    tarjeta.dataset.estado = pedido.estado;

    const cabecera = document.createElement("header");
    cabecera.appendChild(crearElemento("h3", "", "Pedido " + pedido.id));
    const chip = crearElemento("span", "chip chip-estado", NOMBRES_ESTADO[pedido.estado] || pedido.estado);
    chip.dataset.estado = pedido.estado;
    cabecera.appendChild(chip);
    tarjeta.appendChild(cabecera);

    const items = document.createElement("ul");
    pedido.items.forEach((item) => {
        // "producto" viene de inventory (agregación); si no está, se usa el nombre guardado en el pedido.
        const formato = item.producto ? " (" + item.producto.formato + ")" : "";
        items.appendChild(crearElemento("li", "", item.cantidad + " × " + item.nombre + formato +
            " · " + formatoPrecio(item.subtotal)));
    });
    tarjeta.appendChild(items);

    const datos = crearElemento("p", "mb-0 texto-suave", "Entrega " + pedido.fechaEntrega +
        (pedido.direccionEntrega ? " · " + pedido.direccionEntrega : ""));
    tarjeta.appendChild(datos);
    const total = crearElemento("div", "total", "Total " + formatoPrecio(pedido.total));
    total.dataset.campo = "total";
    tarjeta.appendChild(total);

    const acciones = crearElemento("div", "acciones");
    if (pedido.estado === "pendiente") {
        const pagar = crearElemento("button", "btn-fuego btn-mini", "Pagar");
        pagar.type = "button";
        pagar.dataset.accion = "pagar";
        pagar.addEventListener("click", () => pagarPedido(pedido.id, null));
        const anular = crearElemento("button", "btn-contorno btn-mini", "Anular");
        anular.type = "button";
        anular.dataset.accion = "anular";
        anular.addEventListener("click", () => anularDesdeLista(pedido.id, anular));
        acciones.appendChild(pagar);
        acciones.appendChild(anular);
    }
    const detalle = crearElemento("a", "btn-contorno btn-mini", "Ver detalle");
    detalle.href = "#pedido=" + encodeURIComponent(pedido.id);
    detalle.dataset.accion = "detalle";
    acciones.appendChild(detalle);
    tarjeta.appendChild(acciones);
    return tarjeta;
}

async function anularDesdeLista(pedidoId, boton) {
    boton.disabled = true;
    try {
        const resultado = await anularPedido(pedidoId);
        mostrarAviso("Pedido " + pedidoId + " anulado. El stock reservado se liberó. Ref. operación: " +
            resultado.correlationId, "exito");
        cargarMisPedidos();
        cargarCatalogo();
    } catch (error) {
        if (error.estado !== 401) {
            mostrarAviso("No pudimos anular el pedido: " + error.message + " Ref. operación: " + error.correlationId);
            cargarMisPedidos();
        }
    }
}

// ---------- Detalle por enlace (F07: GraphQL resumenPedido = orders + inventory + clients) ----------
// Un enlace #pedido=<id> puede llegar a otra persona: el backend solo lo muestra a su dueño o al operador.

function revisarDetalleEnUrl() {
    const coincidencia = location.hash.match(/^#pedido=([A-Za-z0-9_-]{1,64})$/);
    if (!coincidencia) return;
    if (!obtenerSesion()) {
        mostrarAviso("Ingresa a tu cuenta para ver el detalle del pedido.");
        abrirCuenta("ingresar");
        return;
    }
    cargarDetallePedido(coincidencia[1]);
}

async function cargarDetallePedido(pedidoId) {
    const panel = document.querySelector("#detallePedido");
    panel.className = "comprobante";
    panel.innerHTML = "";
    panel.appendChild(crearElemento("p", "mb-0", "Cargando pedido…"));
    document.querySelector("#mis-pedidos").scrollIntoView({ behavior: "smooth", block: "start" });

    try {
        const resultado = await consultarGraphQL(CONSULTA_RESUMEN_PEDIDO, { id: pedidoId });
        panel.innerHTML = "";
        const pedido = resultado.datos ? resultado.datos.resumenPedido : null;
        if (!pedido) {
            // Mismo mensaje si no existe o si es de otra persona: no se revela que existe.
            panel.className = "comprobante error";
            panel.dataset.resultado = "no-encontrado";
            panel.appendChild(crearElemento("h3", "", "Pedido no encontrado"));
            panel.appendChild(crearElemento("p", "texto-suave mb-0",
                "No existe o no pertenece a tu cuenta."));
        } else {
            panel.dataset.resultado = "encontrado";
            panel.appendChild(crearElemento("h3", "", "Pedido " + pedido.id));
            const lista = document.createElement("dl");
            const productosTexto = pedido.items.map((i) => i.cantidad + " × " + i.nombre).join(", ");
            [["Cliente", pedido.cliente ? pedido.cliente.nombre : "—"],
                ["Estado", NOMBRES_ESTADO[pedido.estado] || pedido.estado],
                ["Productos", productosTexto], ["Total", formatoPrecio(pedido.total)],
                ["Despacho", pedido.direccionEntrega || "—"], ["Entrega", pedido.fechaEntrega]]
                .forEach((fila) => {
                    lista.appendChild(crearElemento("dt", "", fila[0]));
                    lista.appendChild(crearElemento("dd", "", fila[1]));
                });
            panel.appendChild(lista);
            if (resultado.errores.length > 0) {
                panel.appendChild(crearElemento("p", "aviso-incompleto mb-0",
                    "Información incompleta: " + textoErrores(resultado.errores)));
            }
        }
        panel.appendChild(crearReferencia(resultado.correlationId));
    } catch (error) {
        if (error.estado === 401) return;
        panel.className = "comprobante error";
        panel.innerHTML = "";
        panel.appendChild(crearElemento("p", "mb-0", "No pudimos cargar el pedido. " + error.message));
        panel.appendChild(crearReferencia(error.correlationId));
    }
}

// ---------- Panel del operador (F08: GraphQL analitica + PATCH estado) ----------

async function cargarPanelOperador() {
    const sesion = obtenerSesion();
    const perfil = sesion && sesion.perfil;
    if (!perfil || !perfil.roles || !perfil.roles.includes("operador")) return;

    const ventas = document.querySelector("#resumenVentas");
    const despachos = document.querySelector("#listaDespachos");
    ventas.innerHTML = '<div class="estado-catalogo">Cargando ventas…</div>';
    despachos.innerHTML = "";

    try {
        const resultado = await consultarGraphQL(CONSULTA_ANALITICA, { dias: 30 });
        document.querySelector("#refOperador").textContent = "Ref. operación: " + resultado.correlationId;
        ventas.innerHTML = "";
        if (!resultado.datos || !resultado.datos.analitica) {
            ventas.appendChild(crearElemento("div", "estado-catalogo error",
                "No pudimos obtener las ventas. " + textoErrores(resultado.errores)));
        } else {
            pintarVentas(ventas, resultado.datos.analitica);
            if (resultado.errores.length > 0) {
                ventas.appendChild(crearElemento("p", "aviso-incompleto",
                    "Información incompleta: " + textoErrores(resultado.errores)));
            }
        }
    } catch (error) {
        if (error.estado === 401) return;
        ventas.innerHTML = "";
        ventas.appendChild(crearElemento("div", "estado-catalogo error", "No pudimos obtener las ventas. " + error.message));
    }

    try {
        const pagados = await llamarApi("GET", "/pedidos?estado=pagado", { conSesion: true });
        const enDespacho = await llamarApi("GET", "/pedidos?estado=en_despacho", { conSesion: true });
        pintarDespachos(despachos, pagados.datos.items.concat(enDespacho.datos.items));
    } catch (error) {
        if (error.estado === 401) return;
        despachos.appendChild(crearElemento("div", "estado-catalogo error",
            "No pudimos obtener los pedidos. " + error.message));
    }
}

function crearTabla(encabezados, filas) {
    const contenedor = crearElemento("div", "tabla-contenedor");
    const tabla = crearElemento("table", "tabla-fuego");
    const thead = document.createElement("thead");
    const filaEncabezado = document.createElement("tr");
    encabezados.forEach((e) => {
        const th = crearElemento("th", e.numero ? "numero" : "", e.texto);
        th.scope = "col";
        filaEncabezado.appendChild(th);
    });
    thead.appendChild(filaEncabezado);
    const tbody = document.createElement("tbody");
    filas.forEach((fila) => {
        const tr = document.createElement("tr");
        fila.forEach((celda, i) => {
            if (celda instanceof Node) {
                const td = document.createElement("td");
                td.appendChild(celda);
                tr.appendChild(td);
            } else {
                tr.appendChild(crearElemento("td", encabezados[i].numero ? "numero" : "", celda));
            }
        });
        tbody.appendChild(tr);
    });
    tabla.appendChild(thead);
    tabla.appendChild(tbody);
    contenedor.appendChild(tabla);
    return contenedor;
}

function pintarVentas(contenedor, analitica) {
    const totalMonto = analitica.ventasPorDia.reduce((suma, d) => suma + d.monto, 0);
    const totalPedidos = analitica.ventasPorDia.reduce((suma, d) => suma + d.pedidos, 0);
    const resumen = crearElemento("p", "mb-2",
        "Últimos " + analitica.dias + " días: " + totalPedidos + " pedidos con venta, " + formatoPrecio(totalMonto) + ".");
    resumen.id = "resumenVentasTexto";
    contenedor.appendChild(resumen);
    if (analitica.topProductos.length > 0) {
        contenedor.appendChild(crearTabla(
            [{ texto: "Producto" }, { texto: "Unidades", numero: true }, { texto: "Monto", numero: true }],
            analitica.topProductos.map((t) => [t.producto ? t.producto.nombre : t.productoId,
                String(t.unidades), formatoPrecio(t.monto)])));
    }
}

function pintarDespachos(contenedor, pedidos) {
    contenedor.innerHTML = "";
    if (pedidos.length === 0) {
        contenedor.appendChild(crearElemento("div", "estado-catalogo", "No hay pedidos pagados por despachar."));
        return;
    }
    const filas = pedidos.map((p) => {
        const siguiente = p.estado === "pagado" ? "en_despacho" : "entregado";
        const boton = crearElemento("button", "btn-fuego btn-mini",
            siguiente === "en_despacho" ? "Enviar a despacho" : "Marcar entregado");
        boton.type = "button";
        boton.dataset.pedidoId = p.id;
        boton.dataset.siguiente = siguiente;
        boton.addEventListener("click", () => avanzarEstado(p.id, siguiente, boton));
        return [p.id, NOMBRES_ESTADO[p.estado], formatoPrecio(p.total), boton];
    });
    contenedor.appendChild(crearTabla(
        [{ texto: "Pedido" }, { texto: "Estado" }, { texto: "Total", numero: true }, { texto: "Acción" }], filas));
}

async function avanzarEstado(pedidoId, estado, boton) {
    boton.disabled = true;
    try {
        const resultado = await cambiarEstadoPedido(pedidoId, estado);
        mostrarAviso("Pedido " + pedidoId + ": " + NOMBRES_ESTADO[resultado.datos.estado] +
            ". Ref. operación: " + resultado.correlationId, "exito");
    } catch (error) {
        if (error.estado === 401) return;
        mostrarAviso("No pudimos cambiar el estado: " + error.message + " Ref. operación: " + error.correlationId);
    }
    cargarPanelOperador();
}

// ---------- Eventos ----------

function registrarEventos() {
    document.querySelector("#formularioPedido").addEventListener("submit", enviarPedido);
    document.querySelector("#cmbProducto").addEventListener("change", () => {
        nuevoIntentoPedido();
        actualizarResumen();
    });
    document.querySelector("#txtCantidad").addEventListener("input", () => {
        nuevoIntentoPedido();
        actualizarResumen();
    });
    ["#txtDireccion", "#txtFecha"].forEach((selector) => {
        document.querySelector(selector).addEventListener("input", nuevoIntentoPedido);
    });

    document.querySelector("#btnPromo").addEventListener("click", (evento) => {
        evento.preventDefault();
        seleccionarProducto("PACK-01");
    });

    // Al corregir un campo con error, el mensaje desaparece
    document.querySelectorAll(".form-control, .form-select").forEach((campo) => {
        campo.addEventListener("input", () => campo.classList.remove("is-invalid"));
    });

    document.querySelectorAll("[data-abrir-cuenta]").forEach((boton) => {
        boton.addEventListener("click", () => abrirCuenta(boton.dataset.abrirCuenta));
    });
    document.querySelector("#tabIngresar").addEventListener("click", () => cambiarVistaCuenta("ingresar"));
    document.querySelector("#tabRegistro").addEventListener("click", () => cambiarVistaCuenta("registro"));
    document.querySelector("#formLogin").addEventListener("submit", enviarLogin);
    document.querySelector("#formRegistro").addEventListener("submit", enviarRegistro);

    document.querySelector("#btnActualizarPedidos").addEventListener("click", cargarMisPedidos);
    document.querySelector("#btnActualizarOperador").addEventListener("click", cargarPanelOperador);
    document.querySelector("#btnCerrarAviso").addEventListener("click", ocultarAviso);

    document.querySelectorAll("#menuPrincipal a").forEach((enlace) => {
        enlace.addEventListener("click", cerrarMenuMovil);
    });
    document.addEventListener("sesion-expirada", alExpirarSesion);
    window.addEventListener("hashchange", revisarDetalleEnUrl);
}
