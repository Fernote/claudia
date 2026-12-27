# Vigilante del disco D (HDD): cada 3 s mira el uso; si pasa de 80 %, anota en informes\disco_d_picos.log
# qué programas lo están usando (lectura + escritura en MB/s). Solo lee contadores; no toca nada. Dura 8 horas.
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File herramientas\vigilar_disco_d.ps1
param([int]$Horas = 8, [int]$Umbral = 80)
$log = Join-Path (Split-Path $PSScriptRoot -Parent) 'informes\disco_d_picos.log'
$fin = (Get-Date).AddHours($Horas)
Add-Content -LiteralPath $log -Value ("{0} | vigilante iniciado (umbral {1} %, {2} h)" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Umbral, $Horas)
while ((Get-Date) -lt $fin) {
    try {
        $d = Get-CimInstance Win32_PerfFormattedData_PerfDisk_LogicalDisk -ErrorAction Stop | Where-Object { $_.Name -eq 'D:' }
        if ($d -and $d.PercentDiskTime -ge $Umbral) {
            $top = Get-CimInstance Win32_PerfFormattedData_PerfProc_Process -ErrorAction Stop |
                Where-Object { $_.Name -notmatch '_Total|Idle' -and ($_.IOReadBytesPersec + $_.IOWriteBytesPersec) -gt 100KB } |
                Sort-Object { $_.IOReadBytesPersec + $_.IOWriteBytesPersec } -Descending | Select-Object -First 6 |
                ForEach-Object { '{0}({1}) {2:N1} MB/s' -f $_.Name, $_.IDProcess, (($_.IOReadBytesPersec + $_.IOWriteBytesPersec) / 1MB) }
            Add-Content -LiteralPath $log -Value ("{0} | D: {1} % cola {2} | {3}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),
                $d.PercentDiskTime, $d.CurrentDiskQueueLength, ($top -join ' ; '))
        }
    } catch { }
    Start-Sleep -Seconds 3
}
Add-Content -LiteralPath $log -Value ("{0} | vigilante terminado" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
