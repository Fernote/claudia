# Consola de Claude: muestra la tarea y espera que el usuario apriete Enter antes de empezar.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$host.UI.RawUI.WindowTitle = 'Consola de Claude'
Set-Location $PSScriptRoot
$tarea = Get-Content (Join-Path $PSScriptRoot 'tarea.txt') -Raw -Encoding UTF8
Write-Host ''
Write-Host '  === Consola de Claude ===' -ForegroundColor Cyan
Write-Host ''
Write-Host '  Tarea:' -ForegroundColor Cyan
Write-Host "  $tarea"
Write-Host ''
Write-Host '  Cada acción te va a pedir permiso. Páginas de bancos, QA y del trabajo están bloqueadas.' -ForegroundColor DarkGray
Write-Host ''
Write-Host '  Aprieta ENTER para empezar, o cierra esta ventana para cancelar.' -ForegroundColor Yellow
[void][Console]::ReadLine()
& 'C:\Users\usuario\.local\bin\claude.exe' $tarea
