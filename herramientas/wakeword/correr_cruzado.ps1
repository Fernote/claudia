# Entrena en prioridad baja: validación cruzada con la voz real (A, B) y luego el modelo final (todo).
param([string]$palabra = 'claude')
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$env:TMP = "$raiz\tmp"; $env:TEMP = "$raiz\tmp"; $env:OMP_NUM_THREADS = '2'
$py = "$raiz\herramientas\wakeword\venv\Scripts\python.exe"
foreach ($r in 'A', 'B', 'todo') {
    $env:WW_REALES = $r
    $p = Start-Process -FilePath $py -ArgumentList '-u', "$raiz\herramientas\wakeword\entrenar.py", $palabra `
        -WorkingDirectory "$raiz\herramientas\wakeword" -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$raiz\tmp\ww_${palabra}_$r.txt" -RedirectStandardError "$raiz\tmp\ww_${palabra}_${r}_err.txt"
    Start-Sleep 1
    try { $p.PriorityClass = 'BelowNormal' } catch {}
    $p.WaitForExit()
}
"terminado $palabra"
