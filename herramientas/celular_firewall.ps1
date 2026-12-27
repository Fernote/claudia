# App de Claudia/Claude para el celular (28-10): abre el puerto de Claudia (5060, TCP) en el firewall de Windows SOLO para
# la red de la casa (192.168.x.x, 10.x.x.x, 172.16-31.x.x) y Tailscale (100.64.0.0/10). Internet sigue cerrado.
# Necesita administrador: clic derecho > "Ejecutar con PowerShell" como administrador, o desde una consola de
# administrador:   powershell -ExecutionPolicy Bypass -File herramientas\celular_firewall.ps1
# Quitar la regla:  ... celular_firewall.ps1 -Quitar
param([int]$Puerto = 5060, [switch]$Quitar)
$raiz = Split-Path -Parent $PSScriptRoot

$nombre = 'Claudia - app del celular (puerto ' + $Puerto + ')'
$esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $esAdmin) {
    Write-Host 'Hay que abrir esto como administrador (clic derecho > Ejecutar como administrador).'
    exit 1
}

netsh advfirewall firewall delete rule name="$nombre" | Out-Null
if ($Quitar) {
    Write-Host 'Listo: quité la regla del celular.'
    exit 0
}

$redes = '192.168.0.0/16,10.0.0.0/8,172.16.0.0/12,100.64.0.0/10'
netsh advfirewall firewall add rule name="$nombre" dir=in action=allow protocol=TCP localport=$Puerto `
    remoteip=$redes profile=private,domain,public enable=yes | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'No pude crear la regla.'
    exit 1
}
Write-Host ('Listo: el puerto ' + $Puerto + ' queda abierto solo para la casa y Tailscale (' + $redes + ').')
netsh advfirewall firewall show rule name="$nombre"
