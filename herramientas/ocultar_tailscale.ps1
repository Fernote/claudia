# Oculta Tailscale en el PC (28-10): saca su acceso del menú Inicio y su arranque con Windows (el ícono junto al
# reloj). La conexión NO se corta: el servicio "Tailscale" de Windows sigue funcionando solo (modo desatendido).
# Los accesos se guardan en D:\Herramientas\Tailscale_accesos_ocultos por si se quieren devolver.
# Necesita administrador.   Devolverlos:  ... ocultar_tailscale.ps1 -Devolver
param([switch]$Devolver)

$guardado = 'D:\Herramientas\Tailscale_accesos_ocultos'
$menu = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$accesos = @(@{ archivo = 'Tailscale.lnk'; carpeta = $menu },
             @{ archivo = 'Tailscale.lnk'; carpeta = "$menu\Startup"; nombre = 'Tailscale_inicio.lnk' })

$esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $esAdmin) {
    Write-Host 'Hay que abrir esto como administrador.'
    exit 1
}
New-Item -ItemType Directory -Force $guardado | Out-Null

foreach ($a in $accesos) {
    $original = Join-Path $a.carpeta $a.archivo
    $copia = Join-Path $guardado $(if ($a.nombre) { $a.nombre } else { $a.archivo })
    if ($Devolver) {
        if (Test-Path $copia) { Copy-Item $copia $original -Force; Write-Host "Devuelto: $original" }
    } elseif (Test-Path $original) {
        Copy-Item $original $copia -Force
        Remove-Item $original -Force
        Write-Host "Oculto: $original"
    }
}
if (-not $Devolver) {
    Get-Process tailscale-ipn -ErrorAction SilentlyContinue | Stop-Process -Force
    Write-Host 'Listo: Tailscale queda oculto y sigue conectado.'
}
Start-Sleep 3
