$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$rapido = Join-Path $env:LOCALAPPDATA 'ClaudeRapido'
# Enlace de archivo para rvc\rmvpe.pt -> una carpeta rapida\rvc\rmvpe.pt (Claudia apagado). Original queda como rmvpe_viejo_20261125.pt
$o = "$raiz\rvc\rmvpe.pt"; $d = "$rapido\rvc\rmvpe.pt"; $v = "$raiz\rvc\rmvpe_viejo_20261125.pt"
Copy-Item $o $d -Force
if ((Get-FileHash $o).Hash -ne (Get-FileHash $d).Hash) { 'HASH DISTINTO, no cambio'; return }
Rename-Item $o 'rmvpe_viejo_20261125.pt'
cmd /c mklink "$o" "$d"
if ((Get-Item $o -Force).Attributes -match 'ReparsePoint' -and ((Get-FileHash $o).Hash -eq (Get-FileHash $d).Hash)) { 'RMVPE ENLACE OK' } else { Remove-Item $o -Force -ErrorAction SilentlyContinue; Rename-Item $v 'rmvpe.pt'; 'RMVPE FALLO, devuelto' }
