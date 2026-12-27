#!/bin/bash
# 26-11: cola de entrenamientos v5. Cada uno solo con el PC libre >= 10 min y sin juego (correr_v5.ps1 lo revisa y
# lo corta si el usuario vuelve; aquí se reintenta). SIN_ESPERA=1: el usuario autorizó correr con el PC en uso
# (prioridad baja; baja a Idle si claudia.log anota a Miku atrasada; nunca con juego). Uso: bash cola_v5.sh <hora_limite_HHMM> nombre:COPIAS:PESO:COLAS:EXCLUIR ...
W='D:\claude\Claudia\herramientas\wakeword'
LIM=$1; shift
for t in "$@"; do
  IFS=: read -r nom cop peso colas excl <<< "$t"
  while true; do
    [ "$(date +%H%M)" -ge "$LIM" ] && { echo "LIMITE sin terminar $nom"; exit 1; }
    r=$(WW_SUFIJO="_$nom" WW_COPIAS_REAL=$cop WW_PESO_REAL=$peso WW_COLAS=$colas WW_EXCLUIR="$W\\datos\\$excl" WW_REALES=todo \
        powershell -NoProfile -ExecutionPolicy Bypass -File "$W\\correr_v5.ps1" -nombre "$nom" ${SIN_ESPERA:+-sinEspera} | tr -d '\r')
    case "$r" in
      *TERMINADO*) echo "$r $(date +%H:%M)"; break ;;
      *CORTADO*) echo "$r $(date +%H:%M)"; sleep 60 ;;
      *) sleep 60 ;;
    esac
  done
done
echo "COLA_LISTA $(date +%H:%M)"
