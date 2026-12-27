# Lector de temperatura del procesador para Claudia (28-11). Lo corre la tarea programada Claude_TempCPU
# (como administrador, solo cuando Claudia la pide: sin arranque con Windows, sin ventana, sin internet).
# La copia que se ejecuta vive en C:\ProgramData\ClaudeTempCPU (solo administradores pueden cambiarla).
# Usa LibreHardwareMonitorLib.dll (solo el procesador) + el driver PawnIO. Escribe temp_cpu.json cada 10 s
# durante 15 minutos y se cierra; Claudia la vuelve a pedir si el archivo queda viejo.
param([double]$Minutos = 15, [int]$Cada = 10)
$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $MyInvocation.MyCommand.Path
$lib = Join-Path $base 'lib'
$salida = Join-Path $base 'salida'
$json = Join-Path $salida 'temp_cpu.json'
New-Item -ItemType Directory -Force $salida | Out-Null

function Escribir($obj) {
  $tmp = $json + '.tmp'
  ($obj | ConvertTo-Json -Compress) | Out-File $tmp -Encoding ascii
  Move-Item $tmp $json -Force
}

try {
  Get-ChildItem $lib -Filter *.dll | ForEach-Object { try { [void][Reflection.Assembly]::LoadFrom($_.FullName) } catch {} }
  $pc = New-Object LibreHardwareMonitor.Hardware.Computer
  $pc.IsCpuEnabled = $true
  $pc.Open()
} catch {
  Escribir @{ t = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds(); temp_c = $null; error = "$_" }
  exit 1
}

$fin = (Get-Date).AddMinutes($Minutos)
try {
  while ((Get-Date) -lt $fin) {
    $mejor = $null; $nombre = $null; $max = $null
    foreach ($hw in $pc.Hardware) {
      if ($hw.HardwareType -ne [LibreHardwareMonitor.Hardware.HardwareType]::Cpu) { continue }
      $hw.Update()
      foreach ($s in $hw.Sensors) {
        if ($s.SensorType -ne [LibreHardwareMonitor.Hardware.SensorType]::Temperature -or $s.Value -eq $null) { continue }
        $v = [double]$s.Value
        if ($v -le 0 -or $v -gt 125) { continue }
        if ($s.Name -match 'Package') { $mejor = $v; $nombre = $s.Name }
        if ($max -eq $null -or $v -gt $max) { $max = $v }
      }
    }
    if ($mejor -eq $null -and $max -ne $null) { $mejor = $max; $nombre = 'Core Max' }
    Escribir @{ t = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds(); temp_c = $mejor; sensor = $nombre; max_c = $max }
    Start-Sleep -Seconds $Cada
  }
} finally {
  try { $pc.Close() } catch {}
}
