<#
.SYNOPSIS
  Controla la instancia PostgreSQL 19 LOCAL del proyecto (puerto 5434), independiente de los servicios
  existentes en 5432/5433.

.DESCRIPTION
  Datos en %USERPROFILE%\fri-local\pgdata (fuera de OneDrive y fuera de AppData). Se puede usar otra ruta con
  -DataDir o la variable de entorno FRI_PGDATA.

  Por que NO se usa %LOCALAPPDATA%: Claude Desktop es una aplicacion empaquetada (MSIX). Los procesos que lanza
  ven %LOCALAPPDATA% redirigido a su carpeta privada
  (AppData\Local\Packages\Claude_<id>\LocalCache\Local), invisible para una consola normal y que Windows borra
  si la aplicacion se restablece o desinstala. Ademas, los procesos iniciados dentro de ese paquete terminan
  cuando Claude se cierra.

.EXAMPLE
  .\scripts\postgres-local.ps1 start
  .\scripts\postgres-local.ps1 status
  .\scripts\postgres-local.ps1 stop
#>
param(
  [ValidateSet("start", "stop", "status")][string]$Action = "status",
  [string]$DataDir = $(if ($env:FRI_PGDATA) { $env:FRI_PGDATA } else { Join-Path $env:USERPROFILE "fri-local\pgdata" }),
  [int]$Port = 5434
)

$bin = "C:\Program Files\PostgreSQL\19\bin"
if (-not (Test-Path "$bin\pg_ctl.exe")) { Write-Error "No se encontro PostgreSQL 19 en $bin"; exit 1 }

if (-not (Test-Path (Join-Path $DataDir "PG_VERSION"))) {
  Write-Error "No existe el directorio de datos: $DataDir"
  $legacy = Get-ChildItem (Join-Path $env:USERPROFILE "AppData\Local\Packages") -Directory -Filter "Claude_*" -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName "LocalCache\Local\fri-pgdata" } | Where-Object { Test-Path $_ }
  if ($legacy) { Write-Output "Copia antigua encontrada (carpeta virtualizada de Claude): $legacy" }
  exit 1
}

# Aviso si este script corre dentro del paquete de Claude Desktop (el servidor se detendria al cerrar Claude).
$inClaudePackage = $false
$p = Get-CimInstance Win32_Process -Filter "ProcessId=$PID" -ErrorAction SilentlyContinue
for ($i = 0; $i -lt 10 -and $p; $i++) {
  if ($p.ExecutablePath -like "*\WindowsApps\Claude_*") { $inClaudePackage = $true; break }
  $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)" -ErrorAction SilentlyContinue
}

switch ($Action) {
  "start" {
    & "$bin\pg_isready.exe" -h localhost -p $Port -q
    if ($LASTEXITCODE -eq 0) { Write-Output "Ya esta en ejecucion en el puerto $Port"; exit 0 }
    if ($inClaudePackage) {
      Write-Warning "Se esta ejecutando desde Claude Desktop: el servidor se detendra cuando Claude se cierre. Para uso normal, ejecute este script desde su propia ventana de PowerShell o mediante la tarea programada."
    }
    # Start-Process desacopla el servidor de esta consola (pg_ctl directo bloquea PowerShell).
    Start-Process -FilePath "$bin\pg_ctl.exe" -WindowStyle Hidden `
      -ArgumentList "-D", "`"$DataDir`"", "-o", "`"-p $Port`"", "-l", "`"$DataDir\server.log`"", "start"
    for ($i = 0; $i -lt 60; $i++) {
      Start-Sleep -Seconds 1
      & "$bin\pg_isready.exe" -h localhost -p $Port -q
      if ($LASTEXITCODE -eq 0) { Write-Output "PostgreSQL local listo en localhost:$Port (datos: $DataDir)"; exit 0 }
    }
    Write-Error "No respondio a tiempo; revise $DataDir\server.log"; exit 1
  }
  "stop" {
    & "$bin\pg_ctl.exe" -D $DataDir stop -m fast
  }
  "status" {
    Write-Output "Datos: $DataDir"
    & "$bin\pg_isready.exe" -h localhost -p $Port
  }
}
