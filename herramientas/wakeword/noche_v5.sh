#!/bin/bash
# 26-11 noche: cola v5 (solo con PC libre >= 10 min, sin juego) y al final las mediciones (prioridad baja).
cd "$(dirname "$0")"
export TMP='D:\claude\Claudia\tmp' TEMP='D:\claude\Claudia\tmp' OMP_NUM_THREADS=2
bash cola_v5.sh 2400 v5dev_a:40:4:1:v5_excluir_dev.json v5dev_b:80:8:1:v5_excluir_dev.json \
    v5a:40:4:1:v5_excluir.json v5b:80:8:1:v5_excluir.json >> datos/ww_v5_cola.txt 2>&1
grep -q COLA_LISTA datos/ww_v5_cola.txt || exit 1
medir() { venv/Scripts/python.exe -u medir_v5.py "$@" & p=$!; sleep 3
  powershell -NoProfile -Command 'Get-CimInstance Win32_Process | ? { $_.CommandLine -match "medir_v5" -and $_.Name -match "python" } | % { (Get-Process -Id $_.ProcessId).PriorityClass="Idle" }' >/dev/null
  wait $p; }
medir datos/v5_dev.json datos/v5_medida_dev.json modelos/miku_v5dev_a.onnx modelos/miku_v5dev_b.onnx > datos/ww_v5_medir_dev.txt 2>&1
medir datos/v5_reserva.json datos/v5_medida.json modelos/miku_v3b.onnx modelos/miku_v5a.onnx modelos/miku_v5b.onnx > datos/ww_v5_medir.txt 2>&1
echo "MEDIDO $(date +%H:%M)" >> datos/ww_v5_cola.txt
