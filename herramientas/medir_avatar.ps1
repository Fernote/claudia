# Mide CPU (%), RAM (MB, memoria privada) y GPU (% uso y MB de memoria de video) de una Claude de prueba.
# Uso: medir_avatar.ps1 -Raiz <pid del electron principal> -Segundos 30
param([int]$Raiz, [int]$Segundos = 30)
$todos = Get-CimInstance Win32_Process
function hijos($p) { $r = @($p); foreach ($h in ($todos | ? { $_.ParentProcessId -eq $p })) { $r += hijos $h.ProcessId }; $r }
$pids = hijos $Raiz
$cpu0 = 0; foreach ($p in $pids) { try { $cpu0 += (Get-Process -Id $p).TotalProcessorTime.TotalMilliseconds } catch {} }
$gpu = @()
$fin = (Get-Date).AddSeconds($Segundos)
while ((Get-Date) -lt $fin) {
  try {
    $m = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop).CounterSamples
    $s = 0; foreach ($c in $m) { foreach ($p in $pids) { if ($c.InstanceName -match "pid_$p`_") { $s += $c.CookedValue } } }
    $gpu += $s
  } catch {}
}
$cpu1 = 0; foreach ($p in $pids) { try { $cpu1 += (Get-Process -Id $p).TotalProcessorTime.TotalMilliseconds } catch {} }
$ram = 0; foreach ($p in $pids) { try { $ram += (Get-Process -Id $p).PrivateMemorySize64 } catch {} }
$vram = 0
try { foreach ($c in (Get-Counter '\GPU Process Memory(*)\Dedicated Usage').CounterSamples) { foreach ($p in $pids) { if ($c.InstanceName -match "pid_$p`_") { $vram += $c.CookedValue } } } } catch {}
$nucleos = [Environment]::ProcessorCount
[pscustomobject]@{
  procesos = $pids.Count
  cpu_pct_total_pc = [math]::Round(($cpu1 - $cpu0) / ($Segundos * 1000) / $nucleos * 100, 2)
  cpu_pct_un_nucleo = [math]::Round(($cpu1 - $cpu0) / ($Segundos * 1000) * 100, 1)
  ram_mb = [math]::Round($ram / 1MB, 0)
  gpu_pct = if ($gpu.Count) { [math]::Round(($gpu | Measure-Object -Average).Average, 2) } else { -1 }
  vram_mb = [math]::Round($vram / 1MB, 0)
} | ConvertTo-Json -Compress
