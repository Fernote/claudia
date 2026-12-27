# Prepara las imágenes chibi livianas y compila la app Claudia (06-11-2026).
# Uso (desde cualquier carpeta):
#   powershell -NoProfile -ExecutionPolicy Bypass -File $PSScriptRoot\preparar_y_compilar.ps1 -Simular
#   powershell -NoProfile -ExecutionPolicy Bypass -File $PSScriptRoot\preparar_y_compilar.ps1
# Opciones: -Ancho 360 -Calidad 80 -SinConvertir (solo compila) -Todo (todas las carpetas, como el script viejo)
# Solo CPU. Lee las hojas chibi de la carpeta del proyecto. No instala en el celular (eso es instalar.bat).
param(
    [switch]$Simular,
    [int]$Ancho = 360,
    [int]$Calidad = 80,
    [switch]$SinConvertir,
    [switch]$Todo
)
$ErrorActionPreference = 'Stop'
$App = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Py = 'python'
$Fecha = Get-Date -Format 'yyyyMMdd_HHmm'
$Log = Join-Path $App "obra_log_$Fecha.txt"
$env:TMP = 'D:\Android\tmp'; $env:TEMP = 'D:\Android\tmp'     # nada de temporales en C:
New-Item -ItemType Directory -Force 'D:\Android\tmp' | Out-Null

function Paso($t) { Write-Host ''; Write-Host "== $t  ($(Get-Date -Format HH:mm:ss))" }

# 0) herramientas
Paso 'Revisando herramientas'
$falta = @($Py, 'D:\Android\jdk-17\bin\javac.exe', 'D:\Android\sdk\build-tools\35.0.0\aapt2.exe',
    'D:\Android\sdk\build-tools\35.0.0\apksigner.bat', 'D:\Android\sdk\platforms\android-35\android.jar',
    (Join-Path $App 'compilar.bat')) | Where-Object { -not (Test-Path $_) }
if ($falta) { Write-Host "FALTA: $($falta -join ', ')"; exit 2 }
Write-Host 'OK'

$arg = @('-B', (Join-Path $App 'herramientas\convertir_chibi_liviano.py'), '--ancho', $Ancho, '--calidad', $Calidad)
if ($Todo) { $arg += '--todo' }

if ($Simular) {
    Paso 'SIMULACIÓN: conversión (solo cuenta y estima)'
    & $Py @($arg + '--simular')
    $apk = Join-Path $App 'salida\Claudia.apk'
    if (Test-Path $apk) { Write-Host ("APK actual: {0:N1} MB" -f ((Get-Item $apk).Length / 1MB)) }
    $resto = 0; Get-ChildItem (Join-Path $App 'assets') -Recurse -File | Where-Object { $_.FullName -notmatch '\\assets\\chibi\\' } | ForEach-Object { $resto += $_.Length }
    Write-Host ("Resto del APK sin chibi (código, web, recursos): ~{0:N1} MB + assets web {1:N2} MB" -f 1.4, ($resto / 1MB))
    Write-Host 'SIMULACIÓN: no se convirtió ni compiló nada.'
    exit 0
}

# 1) respaldo del APK actual
Paso 'Respaldo del APK actual'
$resp = Join-Path $App "respaldos\antes_chibi_liviano_$Fecha"
New-Item -ItemType Directory -Force $resp | Out-Null
if (Test-Path (Join-Path $App 'salida\Claudia.apk')) { Copy-Item (Join-Path $App 'salida\Claudia.apk') $resp }
Write-Host $resp

# 2) conversión (deja assets\chibi viejo en respaldos\antes_chibi_liviano_<fecha>\chibi)
if (-not $SinConvertir) {
    Paso "Convirtiendo imágenes (WebP $Ancho px, calidad $Calidad)"
    & $Py @arg
    if ($LASTEXITCODE -ne 0) { Write-Host 'FALLÓ la conversión: no compilo.'; exit 3 }
}

# 3) compilar: compilar.bat por cmd con Start-Process y stdin vacío (si no, cmd se queda esperando y no termina)
Paso 'Compilando (compilar.bat)'
$vacio = Join-Path 'D:\Android\tmp' 'stdin_vacio.txt'
Set-Content -Path $vacio -Value '' -Encoding ascii
$err = "$Log.err"
$p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', "`"$App\compilar.bat`"" -WorkingDirectory $App `
    -RedirectStandardInput $vacio -RedirectStandardOutput $Log -RedirectStandardError $err -NoNewWindow -Wait -PassThru
Get-Content $Log -Tail 6
if ($p.ExitCode -ne 0 -or -not (Select-String -Path $Log -Pattern 'LISTO' -Quiet)) {
    Write-Host "FALLÓ la compilación (código $($p.ExitCode)). Ver $Log y $err"; exit 4
}

# 4) resultado
$apk = Get-Item (Join-Path $App 'salida\Claudia.apk')
Paso ("LISTO: {0} ({1:N1} MB)" -f $apk.FullName, ($apk.Length / 1MB))
Write-Host 'Para instalar en el celular (USB): doble clic en instalar.bat'
exit 0
