# Arregla la camara Logitech C270 cuando se queda en blanco (ejecutar como administrador).
# 1) Le quita a Windows el permiso de apagarla (y a su puerto USB) para ahorrar energia.
# 2) Reinicia la camara (como desenchufarla y enchufarla).
$ErrorActionPreference = 'SilentlyContinue'
$cam = Get-PnpDevice -InstanceId 'USB\VID_046D&PID_0825*'
$ids = @($cam.InstanceId)
foreach ($c in $cam) {
    $padre = (Get-PnpDeviceProperty -InstanceId $c.InstanceId -KeyName DEVPKEY_Device_Parent).Data
    if ($padre) { $ids += $padre }
}
$ids = $ids | Select-Object -Unique
# Apagar "permitir que el equipo apague este dispositivo"
Get-CimInstance -Namespace root\wmi -ClassName MSPower_DeviceEnable | ForEach-Object {
    foreach ($i in $ids) {
        if ($_.InstanceName -like "$i*") {
            $_.Enable = $false; Set-CimInstance -InputObject $_
            Write-Host "Ahorro de energia apagado: $i"
        }
    }
}
foreach ($i in $ids) {
    if ($i -like 'USB\VID_046D&PID_0825*') {
        $k = "HKLM:\SYSTEM\CurrentControlSet\Enum\$i\Device Parameters"
        if (Test-Path $k) {
            Set-ItemProperty $k -Name EnhancedPowerManagementEnabled -Value 0 -Type DWord
            Set-ItemProperty $k -Name SelectiveSuspendEnabled -Value 0 -Type DWord
        }
    }
}
# Reiniciar la camara
$principal = Get-PnpDevice -InstanceId 'USB\VID_046D&PID_0825\*'
pnputil /restart-device "$($principal.InstanceId)" | Out-Null
Write-Host ""
Write-Host "Listo: la camara se reinicio. Ya deberia verse bien."
Start-Sleep -Seconds 4
