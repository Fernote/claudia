# Prueba del menÃº de Claude en una instancia APARTE (no la Claude de Claudia). Sin teclado ni mouse:
# abre el menÃº con la orden de prueba "prueba_menu" y captura solo las ventanas de Claude y del menÃº.
# Uso: probar_menu.ps1 -Chibi 1 -Tamano chico -Pantalla 2 -Nombre antes_chibi [-Sub "Pantalla"]
param([string]$Chibi = '1', [string]$Tamano = 'chico', [string]$Pantalla = '2', [string]$Nombre = 'prueba', [string]$Sub = '', [string]$Globo = '')
$raiz = Split-Path -Parent $PSScriptRoot
$base = "$raiz"
$dir = "$base\tmp\prueba_panel_$Nombre"
New-Item -ItemType Directory -Force $dir | Out-Null
Remove-Item "$dir\orden.json" -ErrorAction SilentlyContinue
'{"tamano":"' + $Tamano + '","pantalla":"' + $Pantalla + '","quieta":true,"modo":"parada"}' | Set-Content -Encoding ascii "$dir\ajustes.json"
'{"fase":"reposo","nivel":0,"t":0}' | Set-Content -Encoding ascii "$dir\estado_vivo.json"
$env:AVATAR3D_PRUEBA = $dir; $env:AVATAR3D_CHIBI = $Chibi; $env:AVATAR3D_ESTADO = "$dir\estado_vivo.json"
$env:TMP = "$base\tmp"; $env:TEMP = "$base\tmp"
$p = Start-Process "$base\avatar3d\node_modules\electron\dist\electron.exe" -ArgumentList "`"$base\avatar3d`"" -PassThru
Start-Sleep -Seconds 15
$orden = "$dir\orden.json"
if ($Globo) { $t = [DateTimeOffset]::Now.ToUnixTimeSeconds(); (@{fase='hablando';nivel=0.5;t=$t;globo=$Globo} | ConvertTo-Json -Compress) | Out-File -Encoding ascii "$dir\estado_vivo.json"; Start-Sleep 2 }
elseif ($Sub) { '{"accion":"prueba_menu","sub":"' + $Sub + '"}' | Set-Content -Encoding ascii $orden } else { '{"accion":"prueba_menu"}' | Set-Content -Encoding ascii $orden }
Start-Sleep -Seconds 3
'{"accion":"captura","nombre":"' + $Nombre + '","n":1}' | Set-Content -Encoding ascii $orden
Start-Sleep -Seconds 2
# captura de la pantalla de Claude (solo esa pantalla, para ver el menÃº junto a ella)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$scr = [System.Windows.Forms.Screen]::AllScreens | Where-Object { $_.Primary -eq ($Pantalla -eq '1') } | Select-Object -First 1
$b = $scr.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.X, $b.Y, 0, 0, $bmp.Size)
$bmp.Save("$base\tmp\capturas_panel\${Nombre}_pantalla$Pantalla.png"); $g.Dispose(); $bmp.Dispose()
foreach ($f in Get-ChildItem "$base\avatar3d\capturas" -Filter "$Nombre*.png") { Move-Item -Force $f.FullName "$base\tmp\capturas_panel\" }
'{"accion":"salir"}' | Set-Content -Encoding ascii $orden
Start-Sleep -Seconds 2
if (!$p.HasExited) { Stop-Process -Id $p.Id -Force }
Get-Content "$dir\avatar3d.log" -Tail 6


