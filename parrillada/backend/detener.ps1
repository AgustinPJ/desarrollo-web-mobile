# Detiene los servicios del backend (cierra los procesos que escuchan en sus puertos).
# Uso:  .\detener.ps1                  (todos; Vault y Mongo no se detienen aquí)
#       .\detener.ps1 -Solo inventory  (solo ese servicio; prueba de dependencia indisponible)

param([string]$Solo = "")

$puertos = [ordered]@{ gateway = 8000; auth = 8100; inventory = 9001; orders = 9002; payments = 9003; clients = 9004; graphql = 4000 }
foreach ($nombre in $puertos.Keys) {
    if ($Solo -and $nombre -ne $Solo) { continue }
    $puerto = $puertos[$nombre]
    $conexiones = Get-NetTCPConnection -LocalPort $puerto -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conexiones) {
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        Write-Host "[ok] detenido $nombre (puerto $puerto)"
    }
}
