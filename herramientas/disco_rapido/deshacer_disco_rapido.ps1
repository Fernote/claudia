$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
# Deshace: quita cada junction y devuelve la carpeta _viejo_20261125 a su nombre. Claudia debe estar apagado.
$base = "$raiz"; $suf = '_viejo_20261125'
$lista = 'venv','rvc\venv','modelos','rvc\modelos','rvc\hf','rvc\modelos_claude','rvc\torch','herramientas\voicevox','herramientas\separador_venv'
foreach ($c in $lista) { $o = Join-Path $base $c
  if ((Test-Path -LiteralPath ($o + $suf)) -and ((Get-Item -LiteralPath $o -Force -ErrorAction SilentlyContinue).Attributes -match 'ReparsePoint')) {
    cmd /c rmdir "$o"; Rename-Item -LiteralPath ($o + $suf) -NewName (Split-Path $o -Leaf); "devuelto $c" }
}
$f = "$base\rvc\rmvpe.pt"
if ((Test-Path "$base\rvc\rmvpe$suf.pt") -and ((Get-Item $f -Force -ErrorAction SilentlyContinue).Attributes -match 'ReparsePoint')) { Remove-Item $f -Force; Rename-Item "$base\rvc\rmvpe$suf.pt" 'rmvpe.pt'; 'devuelto rmvpe.pt' }
