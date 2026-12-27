param([string]$Modo = 'E')
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$rapido = Join-Path $env:LOCALAPPDATA 'ClaudeRapido'
$ErrorActionPreference = 'Continue'
$base = "$raiz"; $dst = "$rapido"
$lista = 'venv','rvc\venv','modelos','rvc\modelos','rvc\hf','rvc\modelos_claude','rvc\torch','herramientas\voicevox','herramientas\separador_venv'
New-Item -ItemType Directory -Force -Path $dst | Out-Null
$log = "$raiz\tmp\disco_rapido\copia_$Modo.log"
"inicio $(Get-Date -Format s)" | Out-File $log -Encoding utf8
foreach ($c in $lista) {
  $o = Join-Path $base $c; $d = Join-Path $dst $c
  $t0 = Get-Date
  if ($Modo -eq 'MIR') { $flag = '/MIR' } else { $flag = '/E' }
  cmd /c start /low /b /wait robocopy "$o" "$d" $flag /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NP /NFL /NDL /XJ /LOG+:"$raiz\tmp\disco_rapido\robocopy_$Modo.log" | Out-Null
  "$c`trc=$LASTEXITCODE`t$([int]((Get-Date)-$t0).TotalSeconds) s" | Out-File $log -Append -Encoding utf8
}
"fin $(Get-Date -Format s)" | Out-File $log -Append -Encoding utf8
