"""
Conteos e indicadores de una o varias ejecuciones (Evaluación 3, etapa 6).

Uso (desde parrillada/backend):
    python tests_e2e/resumen.py RUN01            -> escribe docs/eval3/evidencias/RUN01/resumen.md e indice.md
    python tests_e2e/resumen.py RUN01 RUN02      -> consolidado de las dos ejecuciones (imprime en consola)

Reglas de consolidación (definidas ANTES de ejecutar, ver docs/eval3/protocolo.md, sección 6):
    - Una prueba distinta (P01, P02, ...) se ejecuta en dos vistas. En una ejecución queda:
        aprobada     si todas sus vistas se aprobaron
        fallida      si alguna vista falló
        bloqueada    si alguna vista no pudo iniciar (falla en la preparación) y ninguna falló
        no ejecutada si no corrió en ninguna vista
    - Entre ejecuciones (RUN01, RUN02): aprobada solo si se aprobó en TODAS; si se aprobó en unas y falló en otras
      se informa como "intermitente" y cuenta como fallida para la aprobación observada.
    - Requisito demostrado: todas sus pruebas aprobadas en todas las ejecuciones; parcial: alguna aprobada;
      no demostrado: ninguna aprobada o sin pruebas.
"""
import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
EVIDENCIAS = RAIZ / "docs" / "eval3" / "evidencias"
MATRIZ = RAIZ / "docs" / "eval3" / "matriz-trazabilidad.csv"
PRUEBAS_PLANIFICADAS = [f"P{n:02d}" for n in range(1, 22)]


def leer_resultados(run_id):
    """Devuelve {P-id: [resultado por vista]} de una ejecución."""
    por_prueba = {}
    carpeta = EVIDENCIAS / run_id
    for archivo in sorted(carpeta.glob("resultados-*.json")):
        for fila in json.loads(archivo.read_text(encoding="utf-8")):
            for pid in re.findall(r"P\d{2}", fila["prueba"]):
                por_prueba.setdefault(pid, []).append(fila["resultado"])
    return por_prueba


def estado_en_run(resultados):
    if not resultados:
        return "no ejecutada"
    if "fallida" in resultados:
        return "fallida"
    if "bloqueada" in resultados:
        return "bloqueada"
    if all(r == "aprobada" for r in resultados):
        return "aprobada"
    return "no ejecutada"


def regresion_api(run_id):
    archivo = EVIDENCIAS / run_id / "junit-api.xml"
    if not archivo.exists():
        return None
    raiz = ET.parse(archivo).getroot()
    suite = raiz if raiz.tag == "testsuite" else raiz.find("testsuite")
    total = int(suite.get("tests", 0))
    fallas = int(suite.get("failures", 0)) + int(suite.get("errors", 0))
    omitidas = int(suite.get("skipped", 0))
    return {"total": total, "aprobadas": total - fallas - omitidas, "fallidas": fallas, "omitidas": omitidas}


def indice_evidencias(run_id):
    """Índice E-ID -> carpeta de una ejecución, con el resultado y lo que vincula las fuentes."""
    carpeta = EVIDENCIAS / run_id
    lineas = [f"# Índice de evidencias {run_id}", "",
              "Cada carpeta contiene capturas (`captura-NN-*.jpg`), solicitudes y respuestas (`red.json`, credenciales "
              "enmascaradas), comprobaciones esperado/observado (`verificacion.json`) y trazas por correlation id "
              "(`trazas.txt`). Las pruebas de vista `api` no tienen capturas.", "",
              "| Evidencia | Prueba | Vista | Resultado | Comprobaciones cumplidas | Capturas | Pedido | Correlation ids | Carpeta |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    filas = []
    for archivo in sorted(carpeta.glob("resultados-*.json")):
        filas += json.loads(archivo.read_text(encoding="utf-8"))
    for fila in filas:
        nombre = f"{fila['prueba']}-{fila['vista']}"
        sub = carpeta / nombre
        pid = "+".join(re.findall(r"P\d{2}", fila["prueba"]))
        ver = {}
        if (sub / "verificacion.json").exists():
            ver = json.loads((sub / "verificacion.json").read_text(encoding="utf-8"))
        comp = ver.get("comprobaciones", [])
        cumplidas = f"{sum(1 for c in comp if c.get('cumple'))}/{len(comp)}" if comp else "—"
        capturas = len(list(sub.glob("captura-*.jpg"))) if sub.exists() else 0
        pedido = ver.get("pedido_id") or "—"
        cids = len(ver.get("correlation_ids", []))
        enlace = f"[{nombre}/]({nombre}/)" if sub.exists() else "sin carpeta"
        lineas.append(f"| E-{run_id}-{pid}-{fila['vista']} | {fila['prueba']} | {fila['vista']} | {fila['resultado']} "
                      f"| {cumplidas} | {capturas} | {pedido} | {cids} | {enlace} |")
    for extra, desc in (("00-restauracion.txt", "Restauración del estado inicial"),
                        ("01-e2e.txt", "Salida completa de pytest, recorridos E2E"),
                        ("junit-e2e.xml", "Reporte JUnit de los recorridos E2E"),
                        ("02-regresion-api.txt", "Salida completa de pytest, regresión API Eval 2"),
                        ("junit-api.xml", "Reporte JUnit de la regresión API"),
                        ("ejecucion-e2e.json", "Ficha de la ejecución: commit, entorno, navegador, vistas, estado inicial")):
        if (carpeta / extra).exists():
            lineas.append(f"\n- `{extra}`: {desc}")
    (carpeta / "indice.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")


def porcentaje(a, b):
    return "no calculable (denominador 0)" if b == 0 else f"{100 * a / b:.1f} % ({a}/{b})"


def main():
    runs = sys.argv[1:]
    if not runs:
        sys.exit("Uso: python tests_e2e/resumen.py RUN01 [RUN02 ...]")

    estados = {run: {pid: estado_en_run(r) for pid, r in leer_resultados(run).items()} for run in runs}
    lineas = [f"# Resumen {' + '.join(runs)}", "", "## Pruebas distintas", "",
              "| Prueba | " + " | ".join(runs) + " | Consolidado |", "| --- |" + " --- |" * (len(runs) + 1)]
    consolidado = {}
    for pid in PRUEBAS_PLANIFICADAS:
        por_run = [estados[r].get(pid, "no ejecutada") for r in runs]
        if all(e == "aprobada" for e in por_run):
            final = "aprobada"
        elif "aprobada" in por_run and "fallida" in por_run:
            final = "intermitente"
        elif "fallida" in por_run:
            final = "fallida"
        elif "bloqueada" in por_run:
            final = "bloqueada"
        else:
            final = "no ejecutada"
        consolidado[pid] = final
        lineas.append(f"| {pid} | " + " | ".join(por_run) + f" | {final} |")

    conteo = {k: sum(1 for v in consolidado.values() if v == k)
              for k in ("aprobada", "fallida", "intermitente", "bloqueada", "no ejecutada")}
    ejecutadas = conteo["aprobada"] + conteo["fallida"] + conteo["intermitente"]
    lineas += ["", "## Conteos (pruebas distintas)", "",
               "| Aprobadas | Fallidas | Intermitentes | Bloqueadas | No ejecutadas | Planificadas |",
               "| --- | --- | --- | --- | --- | --- |",
               f"| {conteo['aprobada']} | {conteo['fallida']} | {conteo['intermitente']} | {conteo['bloqueada']} | "
               f"{conteo['no ejecutada']} | {len(PRUEBAS_PLANIFICADAS)} |"]

    repeticiones = {r: sum(len(v) for v in leer_resultados(r).values()) for r in runs}
    lineas += ["", "Repeticiones (prueba x vista) por ejecución: " +
               ", ".join(f"{r}: {n}" for r, n in repeticiones.items())]

    # Requisitos desde la matriz
    requisitos = {}
    with MATRIZ.open(encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            pruebas = re.findall(r"P\d{2}", fila["pruebas"])
            requisitos.setdefault(fila["requisito"], set()).update(pruebas)
    logro = {}
    for req, pruebas in requisitos.items():
        if not pruebas:
            logro[req] = "no demostrado"
        elif all(consolidado.get(p) == "aprobada" for p in pruebas):
            logro[req] = "demostrado"
        elif any(consolidado.get(p) == "aprobada" for p in pruebas):
            logro[req] = "parcial"
        else:
            logro[req] = "no demostrado"
    con_diseno = sum(1 for p in requisitos.values() if p)
    demostrados = sum(1 for v in logro.values() if v == "demostrado")

    lineas += ["", "## Requisitos", "", "| Requisito | Pruebas | Resultado |", "| --- | --- | --- |"]
    for req in sorted(requisitos):
        lineas.append(f"| {req} | {', '.join(sorted(requisitos[req])) or '—'} | {logro[req]} |")

    lineas += ["", "## Indicadores", "", "| Indicador | Valor |", "| --- | --- |",
               f"| Cobertura del diseño | {porcentaje(con_diseno, len(requisitos))} |",
               f"| Ejecución del plan | {porcentaje(ejecutadas, len(PRUEBAS_PLANIFICADAS))} "
               f"(bloqueadas {conteo['bloqueada']}, no ejecutadas {conteo['no ejecutada']}) |",
               f"| Aprobación observada | {porcentaje(conteo['aprobada'], ejecutadas)} |",
               f"| Logro demostrado | {porcentaje(demostrados, len(requisitos))} |"]

    for r in runs:
        api = regresion_api(r)
        if api:
            lineas.append(f"\nRegresión API {r}: {api['aprobadas']} aprobadas, {api['fallidas']} fallidas, "
                          f"{api['omitidas']} omitidas de {api['total']}.")

    texto = "\n".join(lineas) + "\n"
    print(texto)
    if len(runs) == 1:
        (EVIDENCIAS / runs[0] / "resumen.md").write_text(texto, encoding="utf-8")
    for r in runs:
        indice_evidencias(r)


if __name__ == "__main__":
    main()
