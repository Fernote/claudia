# Deshace instalar_temp_cpu.ps1 (como administrador): borra la tarea Claude_TempCPU y C:\ProgramData\ClaudeTempCPU.
# El driver PawnIO se quita aparte desde "Aplicaciones instaladas" de Windows (o: winget uninstall namazso.PawnIO).
Unregister-ScheduledTask -TaskName 'Claude_TempCPU' -Confirm:$false -ErrorAction SilentlyContinue
Remove-Item 'C:\ProgramData\ClaudeTempCPU' -Recurse -Force -ErrorAction SilentlyContinue
'Listo: tarea y carpeta quitadas.'
