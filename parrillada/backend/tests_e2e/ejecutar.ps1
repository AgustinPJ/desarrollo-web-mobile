# Ejecución completa e identificada del protocolo (Evaluación 3).
# Uso (desde parrillada\backend, con Mongo, Vault, servicios y XAMPP/Apache levantados):
#   $env:OPERADOR_PASSWORD = "<clave operador>"; $env:PRUEBAS_PASSWORD = "<clave clientes de prueba>"
#   .\tests_e2e\ejecutar.ps1 -RunId RUN01 -Ejecutor "Agustin Pacheco"
#
# Pasos (todo queda en docs\eval3\evidencias\<RunId>\):
#   1. Restaura el estado inicial (datos/restaurar.py)              -> 00-restauracion.txt
#   2. Reinicia el gateway con límites altos para la suite           (declarado en el protocolo)
#   3. Recorridos E2E desde el frontend, escritorio y móvil          -> 01-e2e.txt, junit-e2e.xml, carpetas por prueba
#   4. Reinicia el gateway con sus límites normales
#   5. Regresión de la API de la Evaluación 2 (incluye el 429)       -> 02-regresion-api.txt, junit-api.xml
#   6. Resumen de conteos e indicadores                              -> resumen.md

param(
    [Parameter(Mandatory = $true)][string]$RunId,
    [Parameter(Mandatory = $true)][string]$Ejecutor
)

$ErrorActionPreference = "Stop"
$backend = Split-Path $PSScriptRoot -Parent
Set-Location $backend

if (-not $env:OPERADOR_PASSWORD -or -not $env:PRUEBAS_PASSWORD) {
    throw "Defina OPERADOR_PASSWORD y PRUEBAS_PASSWORD antes de ejecutar"
}
$python = Join-Path $backend "..\..\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

$carpeta = Join-Path $backend "..\docs\eval3\evidencias\$RunId"
if (Test-Path $carpeta) { throw "Ya existe la carpeta de $RunId. Use otro identificador: los resultados no se sobrescriben." }
New-Item -ItemType Directory -Path $carpeta -Force | Out-Null
$carpeta = (Resolve-Path $carpeta).Path

$env:RUN_ID = $RunId
$env:EJECUTOR = $Ejecutor
$env:PYTHONIOENCODING = "utf-8"

function Ejecutar($titulo, [string[]]$argumentos, $archivo) {
    Write-Host "`n=== $titulo ===" -ForegroundColor Yellow
    # cmd escribe la salida de Python tal cual (UTF-8); el > de PowerShell 5 la pasaría a UTF-16.
    # No se usa Start-Process -Wait: espera también a las ventanas de inventory que abren P03, P19 y P20 (INC-02).
    cmd /c "$python $($argumentos -join ' ') > `"$carpeta\$archivo`" 2> `"$carpeta\$archivo.err`""
    $codigo = $LASTEXITCODE
    if ((Get-Item "$carpeta\$archivo.err").Length -eq 0) { Remove-Item "$carpeta\$archivo.err" }
    Get-Content "$carpeta\$archivo" -Encoding UTF8 -Tail 15
    return $codigo
}

# 1. Estado inicial controlado
Ejecutar "Restauracion del estado inicial" @("datos\restaurar.py", "--confirmar") "00-restauracion.txt" | Out-Null

# 2. Gateway con límites altos: la suite hace muchos logins por minuto desde 127.0.0.1
& "$backend\detener.ps1" -Solo gateway
$env:LIMITE_LOGIN_POR_MINUTO = "1000"
$env:LIMITE_POR_MINUTO = "100000"
& "$backend\iniciar.ps1" -Solo gateway

# 3. Recorridos E2E
$env:TRAMO = "e2e"
$e2e = Ejecutar "Recorridos E2E (escritorio y movil)" @("-m", "pytest", "tests_e2e", "-v", "-p", "no:cacheprovider",
    "--junitxml", "`"$carpeta\junit-e2e.xml`"") "01-e2e.txt"

# 4. Gateway con límites normales
& "$backend\detener.ps1" -Solo gateway
Remove-Item Env:LIMITE_LOGIN_POR_MINUTO, Env:LIMITE_POR_MINUTO
& "$backend\iniciar.ps1" -Solo gateway

# 5. Regresión de la API (Evaluación 2)
$env:TRAMO = "api"
$api = Ejecutar "Regresion API" @("-m", "pytest", "tests", "-v", "-p", "no:cacheprovider",
    "--junitxml", "`"$carpeta\junit-api.xml`"") "02-regresion-api.txt"

# 6. Resumen
Ejecutar "Resumen" @("tests_e2e\resumen.py", $RunId) "resumen-consola.txt" | Out-Null
Write-Host "`n[fin] $RunId -> $carpeta  (E2E codigo $e2e, API codigo $api)" -ForegroundColor Green
Write-Host "Revise que no haya credenciales: findstr /s /i `"Bearer password access_token`" en la carpeta (deben aparecer solo enmascaradas)."
