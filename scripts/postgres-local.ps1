<#
.SYNOPSIS
  Controla la instancia PostgreSQL 19 LOCAL del proyecto (puerto 5434), independiente de los servicios
  existentes en 5432/5433. Los datos viven en %LOCALAPPDATA%\fri-pgdata (fuera de OneDrive).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\postgres-local.ps1 start
  powershell -ExecutionPolicy Bypass -File scripts\postgres-local.ps1 status
  powershell -ExecutionPolicy Bypass -File scripts\postgres-local.ps1 stop

.NOTES
  Ejecutelo con PowerShell (no con cmd ni Git Bash): en esas consolas "$env:LOCALAPPDATA" no se expande y
  pg_ctl recibe una ruta inexistente.
  No es un servicio de Windows: tras reiniciar el equipo (o si se cierra el proceso que lo lanzo) hay que
  volver a ejecutar "start". PostgreSQL recupera automaticamente cualquier cierre abrupto al iniciar.
#>
param([ValidateSet("start", "stop", "status")][string]$Action = "status")

$bin  = "C:\Program Files\PostgreSQL\19\bin"
$data = Join-Path $env:LOCALAPPDATA "fri-pgdata"
$port = 5434

if (-not (Test-Path "$bin\pg_ctl.exe")) { Write-Error "No se encontro PostgreSQL 19 en $bin"; exit 1 }
if (-not (Test-Path "$data\PG_VERSION")) { Write-Error "No existe el directorio de datos $data (ver docs/16_despliegue.md para recrearlo)"; exit 1 }

switch ($Action) {
  "start" {
    & "$bin\pg_isready.exe" -h localhost -p $port -q
    if ($LASTEXITCODE -eq 0) { Write-Output "Ya esta en ejecucion en el puerto $port"; exit 0 }
    # Start-Process desacopla el servidor de esta consola (pg_ctl directo bloquea PowerShell).
    Start-Process -FilePath "$bin\pg_ctl.exe" -WindowStyle Hidden `
      -ArgumentList "-D", "`"$data`"", "-o", "`"-p $port`"", "-l", "`"$data\server.log`"", "start"
    for ($i = 0; $i -lt 40; $i++) {
      Start-Sleep -Seconds 1
      & "$bin\pg_isready.exe" -h localhost -p $port -q
      if ($LASTEXITCODE -eq 0) { Write-Output "PostgreSQL local listo en localhost:$port"; exit 0 }
    }
    Write-Error "No respondio a tiempo; revise $data\server.log"; exit 1
  }
  "stop" {
    & "$bin\pg_ctl.exe" -D $data stop -m fast
  }
  "status" {
    & "$bin\pg_isready.exe" -h localhost -p $port
  }
}
