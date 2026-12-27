$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
# Instala la lectura de temperatura del procesador para Claudia (28-11). Necesita administrador (una sola vez).
# 1) driver PawnIO 2.2.0 (winget namazso.PawnIO; LibreHardwareMonitor 0.9.6 lo usa para leer los sensores)
# 2) C:\ProgramData\ClaudeTempCPU: lector + DLL de D:\Herramientas\LibreHardwareMonitor (solo administradores escriben)
# 3) tarea Claude_TempCPU (sin disparador: solo corre cuando Claudia la pide; oculta, prioridad baja, máx. 30 min)
# Deshacer: herramientas\temp_cpu\deshacer_temp_cpu.ps1 (también como administrador).
$ErrorActionPreference = 'Continue'
$origen = "$raiz\herramientas\temp_cpu\lector_temp_cpu.ps1"
$lhm = 'D:\Herramientas\LibreHardwareMonitor'
$dest = 'C:\ProgramData\ClaudeTempCPU'

'--- 1) PawnIO'
$svc = Get-Service PawnIO -ErrorAction SilentlyContinue
if ($svc) { 'PawnIO ya estaba: ' + $svc.Status } else {
  winget install --id namazso.PawnIO --exact --version 2.2.0 --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
  'winget salida: ' + $LASTEXITCODE
  $svc = Get-Service PawnIO -ErrorAction SilentlyContinue
  'PawnIO ahora: ' + ($(if ($svc) { $svc.Status } else { 'NO aparece' }))
}

'--- 2) carpeta protegida'
if (Test-Path $dest) { takeown /F $dest /R /A /D S | Out-Null; icacls $dest /reset /T /Q | Out-Null }
New-Item -ItemType Directory -Force "$dest\lib", "$dest\salida" | Out-Null
Copy-Item "$lhm\*.dll" "$dest\lib\" -Force
Copy-Item $origen "$dest\lector_temp_cpu.ps1" -Force
# solo la carpeta (con /T los archivos quedaban sin acceso, 28-11); luego los hijos heredan de ella
icacls $dest /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' /Q
Get-ChildItem $dest -Recurse | ForEach-Object { icacls $_.FullName /reset /Q | Out-Null }
icacls "$dest\lector_temp_cpu.ps1"
(Get-ChildItem "$dest\lib").Count.ToString() + ' DLL copiadas'

'--- 3) tarea Claude_TempCPU'
$accion = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument ('--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + $dest + '\lector_temp_cpu.ps1"')
$quien = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest
$ajustes = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Priority 7
Register-ScheduledTask -TaskName 'Claude_TempCPU' -Action $accion -Principal $quien -Settings $ajustes -Description 'Claudia: lee la temperatura del procesador (LibreHardwareMonitorLib + PawnIO) solo cuando Claudia la pide. Sin disparador.' -Force | Select-Object TaskName, State | Format-List

'--- 4) prueba directa (20 s)'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$dest\lector_temp_cpu.ps1" -Minutos 0.25 -Cada 5
Get-Content "$dest\salida\temp_cpu.json"
