$raiz = Split-Path -Parent $PSScriptRoot
# Actualiza Windows Terminal y activa "preguntar siempre antes de cerrar" (04-11-2026).
# Corre suelto (fuera de la terminal), porque actualizar cierra todas sus ventanas.
$log = "$raiz\tmp\actualizar_terminal.log"
function L($m) { Add-Content -Path $log -Value ("{0} {1}" -f (Get-Date -Format 'HH:mm:ss'), $m) -Encoding utf8 }
L 'Inicio'
Start-Sleep -Seconds 40
$antes = (Get-AppxPackage Microsoft.WindowsTerminal).Version
L "Version antes: $antes"
winget upgrade --id Microsoft.WindowsTerminal --source winget --silent --accept-package-agreements --accept-source-agreements --disable-interactivity *>> $log
$despues = (Get-AppxPackage Microsoft.WindowsTerminal).Version
L "Version despues: $despues"

$s = Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json'
$t = Get-Content $s -Raw -Encoding utf8
if ($t -notmatch '"warning\.confirmOnClose"') {
    $t = $t -replace '^\s*\{', "{`r`n    `"warning.confirmOnClose`": `"always`","
    [IO.File]::WriteAllText($s, $t, (New-Object Text.UTF8Encoding($false)))
    L 'Ajuste warning.confirmOnClose = always agregado'
}

# Vuelve a abrir Claude Code en la carpeta de Claudia, continuando la conversación
Start-Process wt.exe -ArgumentList @('-w', 'new', 'new-tab', '-d', "$raiz", 'cmd.exe', '/k', 'claude.exe --continue')
Start-Sleep -Seconds 15
$t2 = Get-Content $s -Raw -Encoding utf8
if ($t2 -match '"warning\.confirmOnClose"\s*:\s*"always"') { L 'OK: la terminal acepto el ajuste' } else { L 'OJO: la terminal borro el ajuste (esta version no lo trae)' }
L 'Fin'
