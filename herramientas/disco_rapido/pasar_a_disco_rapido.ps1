$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$rapido = Join-Path $env:LOCALAPPDATA 'ClaudeRapido'
# Fase 2: apaga Claudia+RVC, sincroniza, renombra a _viejo_20261125 y crea junctions. NO relanza.
$ErrorActionPreference = 'Continue'
$base = "$raiz"; $dst = "$rapido"; $suf = '_viejo_20261125'
$lista = 'venv','rvc\venv','modelos','rvc\modelos','rvc\hf','rvc\modelos_claude','rvc\torch','herramientas\voicevox','herramientas\separador_venv'
$log = "$base\tmp\disco_rapido\fase2.log"
function L($m) { $l = "$(Get-Date -Format HH:mm:ss) $m"; $l; $l | Out-File $log -Append -Encoding utf8 }
L 'apagando Claudia y RVC'
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and ($_.CommandLine.Contains('Claudia\claudia.py') -or $_.CommandLine.Contains('servidor_claude.py')) } | ForEach-Object { L "mato $($_.ProcessId) $($_.Name)"; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep 6
# cualquier proceso que siga usando un ejecutable dentro de las carpetas (VOICEVOX, separador...)
foreach ($c in $lista) { $p = Join-Path $base $c
  Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($p + '\', 'OrdinalIgnoreCase') } | ForEach-Object { L "sigue vivo en ${c}: $($_.ProcessId) $($_.Name) -> lo cierro"; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}
Start-Sleep 3
L 'sincronizando (MIR)'
foreach ($c in $lista) {
  $o = Join-Path $base $c; $d = Join-Path $dst $c
  robocopy "$o" "$d" /MIR /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NP /NFL /NDL /XJ /LOG+:"$base\tmp\disco_rapido\robocopy_MIR.log" | Out-Null
  $rc = $LASTEXITCODE
  $a = [IO.Directory]::EnumerateFiles($o, '*', 'AllDirectories') | ForEach-Object { (New-Object IO.FileInfo $_).Length } | Measure-Object -Sum
  $b = [IO.Directory]::EnumerateFiles($d, '*', 'AllDirectories') | ForEach-Object { (New-Object IO.FileInfo $_).Length } | Measure-Object -Sum
  $ok = ($rc -lt 8) -and ($a.Count -eq $b.Count) -and ($a.Sum -eq $b.Sum)
  L ("{0}`trc={1}`tD: {2} arch {3:N0} B`tC: {4} arch {5:N0} B`tok={6}" -f $c, $rc, $a.Count, $a.Sum, $b.Count, $b.Sum, $ok)
  if (-not $ok) { L "NO CAMBIO $c (copia distinta)"; continue }
  try { Rename-Item -LiteralPath $o -NewName ((Split-Path $o -Leaf) + $suf) -ErrorAction Stop } catch { L "NO CAMBIO $c (no se pudo renombrar: $($_.Exception.Message))"; continue }
  $r = cmd /c mklink /J "$o" "$d" 2>&1
  if (Test-Path -LiteralPath (Join-Path $o '.')) { L "JUNCTION OK $c -> $d" } else { L "JUNCTION FALLO $c ($r) -> devuelvo nombre"; Rename-Item -LiteralPath ($o + $suf) -NewName (Split-Path $o -Leaf) }
}
L 'fase2 terminada'
