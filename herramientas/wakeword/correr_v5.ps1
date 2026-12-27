# 26-11: corre UN entrenamiento del detector (entrenar.py, solo CPU) con prioridad baja.
# Modo normal: solo con el PC libre >= minLibre s y lo corta si el usuario vuelve.
# -sinEspera (el usuario lo autorizó con el PC en uso): no espera ni corta por uso; si claudia.log anota
# 'atrasado' o 'tarjeta de video ocupada' baja el proceso a prioridad Idle. Con juego abierto nunca corre.
# Las variables WW_* se ponen antes en la misma consola. Uso: correr_v5.ps1 -nombre v5_dev_a [-minLibre 600] [-sinEspera]
param([string]$nombre = 'v5', [int]$minLibre = 600, [switch]$sinEspera)
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Add-Type @"
using System; using System.Runtime.InteropServices;
public class IdleW { [StructLayout(LayoutKind.Sequential)] public struct L { public uint cb; public uint t; }
[DllImport("user32.dll")] static extern bool GetLastInputInfo(ref L l);
public static double Seg(){ L l=new L(); l.cb=(uint)Marshal.SizeOf(l); GetLastInputInfo(ref l); return ((uint)Environment.TickCount - l.t)/1000.0; } }
"@
function Juego {
    $pat = 'League of Legends|AION|VALORANT|Overwatch|cs2|dota2|Genshin|eldenring|Palworld|RocketLeague|FortniteClient|r5apex|Minecraft'
    @(Get-Process | Where-Object { $_.ProcessName -notmatch 'wallpaper|steamwebhelper' } |
      Where-Object { $_.ProcessName -match $pat -or ($_.Path -and $_.Path -match 'steamapps\\common') }).Count -gt 0
}
$dat = "$raiz\herramientas\wakeword\datos"
$log = "$raiz\claudia.log"
if (Juego) { "NO_LIBRE $nombre (juego)"; exit 2 }
if (-not $sinEspera -and [IdleW]::Seg() -lt $minLibre) { "NO_LIBRE $nombre"; exit 2 }
$lineas0 = @(Get-Content $log -ErrorAction SilentlyContinue).Count
$env:TMP = "$raiz\tmp"; $env:TEMP = "$raiz\tmp"; $env:OMP_NUM_THREADS = '2'
$py = "$raiz\herramientas\wakeword\venv\Scripts\python.exe"
$p = Start-Process -FilePath $py -ArgumentList '-u', "$raiz\herramientas\wakeword\entrenar.py", 'miku' `
    -WorkingDirectory "$raiz\herramientas\wakeword" -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$dat\ww_${nombre}.txt" -RedirectStandardError "$dat\ww_${nombre}_err.txt"
$prio = 'BelowNormal'
function Bajar { Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'entrenar\.py' -and $_.Name -match 'python' } |
    ForEach-Object { try { (Get-Process -Id $_.ProcessId).PriorityClass = $prio } catch {} } }
function Cortar { Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'entrenar\.py' -and $_.Name -match 'python' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } }
Start-Sleep 2; Bajar
while (-not $p.HasExited) {
    Start-Sleep 10
    if (Juego) { Cortar; "CORTADO $nombre (juego abierto)"; exit 3 }
    if (-not $sinEspera -and [IdleW]::Seg() -lt 20) { Cortar; "CORTADO $nombre (el usuario volvio)"; exit 3 }
    $nuevas = @(Get-Content $log -ErrorAction SilentlyContinue | Select-Object -Skip $lineas0)
    if ($prio -ne 'Idle' -and ($nuevas | Where-Object { $_ -match 'atrasado|tarjeta de video ocupada' })) {
        $prio = 'Idle'; "BAJADO $nombre a prioridad Idle (claudia.log: Miku atrasada)"
    }
    Bajar
}
"TERMINADO $nombre"
