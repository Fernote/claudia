# 13-11 (v4): lanza la validación cruzada A y B en paralelo (prioridad baja) usando la caché rasgos_miku_v4.npz.
# Uso: correr_v4_ab.ps1 [-sufijo _v4] [-pasos 12000] [-copias 300] [-peso 8]
param([string]$sufijo = '_v4', [string]$pasos = '12000', [string]$copias = '300', [string]$peso = '8')
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$d = "$raiz\herramientas\wakeword"
$env:TMP = "$raiz\tmp"; $env:TEMP = "$raiz\tmp"; $env:OMP_NUM_THREADS = '2'
$env:WW_PASOS = $pasos; $env:WW_SUFIJO = $sufijo; $env:WW_CACHE = '_v4'; $env:WW_MAS_DATOS = '1'; $env:WW_COPIAS_REAL = $copias; $env:WW_PESO_REAL = $peso
$ps = @()
foreach ($r in 'A', 'B') {
    $env:WW_REALES = $r
    $p = Start-Process -FilePath "$d\venv\Scripts\python.exe" -ArgumentList '-u', 'entrenar.py', 'miku' -WorkingDirectory $d `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput "$d\datos\ww${sufijo}_$r.txt" -RedirectStandardError "$d\datos\ww${sufijo}_${r}_err.txt"
    Start-Sleep 1
    try { $p.PriorityClass = 'BelowNormal' } catch {}
    $ps += $p
}
$ps | ForEach-Object { $_.WaitForExit() }
'terminado A y B'

