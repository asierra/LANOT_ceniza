#!/bin/bash
# Ceniza y RGB de las regiones fuera de CONUS (la región sur), del disco completo, en tahan.
#
# No corre CSPP: cirrus ya genera los L2 de disco completo (CMIP y ACTP) cada 10 min, en
# /data1/output/abi/l2/fd, ~12 min después de terminar el escaneo. Cada corrida revisa los
# últimos ESCANEOS escaneos de disco completo y hace lo que falte:
#
#   - las RGB de ceniza y de SO₂ (rgb_ceniza.sh), en cuanto están las L1b (se toman los
#     escaneos que ya tienen C16, la última banda que llega);
#   - la ceniza (lanot-detect-ash) de cada región de RECORTES_FD, en cuanto están los L2.
#
#   procesa_ceniza_fd.sh                  los últimos escaneos
#   procesa_ceniza_fd.sh 20263452140      un escaneo concreto (AAAAjjjHHMM)
#
# Cada región va en $BASE/<recorte>/, como las de procesa_ceniza.sh. Por cada GeoTIFF de
# ceniza nuevo agrega una línea a $BASE/latencia_ceniza_fd.csv. Instalación y cron:
# operacion/README.md.

L1B_FD_DIR=${L1B_FD_DIR:-/data1/input/abi/l1b/fd}     # L1b de disco completo de cirrus
L2_FD_DIR=${L2_FD_DIR:-/data1/output/abi/l2/fd}       # L2 de disco completo de cirrus
BASE=${BASE:-/data/ceniza/oper}
RECORTES_FD=${RECORTES_FD-surgeo}
RGB=${RGB-1}                                          # RGB=  (vacío) no genera las RGB
ESCANEOS=${ESCANEOS:-4}                               # cuántos de los últimos escaneos se revisan
INSTALACION=${INSTALACION:-/opt/lanot/ceniza}
CENIZA=$INSTALACION/.venv/bin/lanot-detect-ash
CSV=$BASE/latencia_ceniza_fd.csv

falta () { echo "Error: $*" >&2; exit 1; }
[[ "$BASE" == /?*/* ]]   || falta "BASE debe ser una ruta absoluta de al menos dos niveles ($BASE)."
[ -x "$CENIZA" ]         || falta "no encuentro $CENIZA; instala con operacion/instala.sh desde el clon del repositorio."
[ -d "$L1B_FD_DIR" ]     || falta "no existe el directorio de L1b $L1B_FD_DIR."
[ -d "$L2_FD_DIR" ]      || falta "no existe el directorio de L2 $L2_FD_DIR."
[ -n "$RECORTES_FD" ]    || exit 0

LOGDIR=${LOGDIR:-/var/log/lanot/ceniza}
if [ ! -t 1 ] && mkdir -p "$LOGDIR" 2>/dev/null; then
    exec >> "$LOGDIR/procesa_fd_$(date -u +%Y%m).log" 2>&1
    find "$LOGDIR" -name 'procesa_fd_*.log' -mtime +190 -delete
fi
log () { echo "$(date -u +%FT%TZ) $*"; }

mkdir -p $BASE/tmp
for r in $RECORTES_FD; do mkdir -p "$BASE/$r"; done
exec 9>"$BASE/tmp/.ceniza-fd.lock"
flock -n 9 || exit 0

if [ -n "${1:-}" ]; then
    [[ $1 =~ ^[0-9]{11}$ ]] || { echo "Usanza: $0 [AAAAjjjHHMM]" >&2; exit 2; }
    instantes=( "$1" )
else
    instantes=( $(ls "$L1B_FD_DIR" | grep -o 'RadF-M.C16_G.._s[0-9]\{11\}' | grep -o '[0-9]\{11\}$' \
                  | sort -u | tail -n "$ESCANEOS") )
fi
[ ${#instantes[@]} -gt 0 ] || { log "Error: no hay L1b C16 de disco completo en $L1B_FD_DIR"; exit 1; }
[ -s "$CSV" ] || echo "escaneo,region,latencia_s" > "$CSV"

fallas=0
for inst in "${instantes[@]}"; do
    if [ -n "$RGB" ]; then
        "$(dirname "$0")/rgb_ceniza.sh" F $inst $RECORTES_FD || fallas=$((fallas + 1))
    fi
    # Inicio del escaneo (UTC), para la latencia.
    t0=$(date -u -d "${inst:0:4}-01-01 +$((10#${inst:4:3} - 1)) days ${inst:7:2}:${inst:9:2}" +%s)
    for r in $RECORTES_FD; do
        ls "$BASE/$r"/ceniza_${inst}*.tif >/dev/null 2>&1 && continue
        salida=$("$CENIZA" -p "$L2_FD_DIR" -m $inst --clip $r -o "$BASE/$r/" 2>&1)
        codigo=$?
        if [ $codigo -eq 0 ] && ls "$BASE/$r"/ceniza_${inst}*.tif >/dev/null 2>&1; then
            echo "$inst,$r,$(( $(date +%s) - t0 ))" >> "$CSV"
            log "$inst $r: $(( $(date +%s) - t0 )) s desde el inicio del escaneo"
        elif [ $codigo -eq 3 ] && [ $(( $(date +%s) - t0 )) -lt 2400 ]; then
            : # Los L2 de cirrus todavía no llegan; la siguiente corrida lo intenta otra vez.
        else
            log "Error: detect_ash.py falló para $inst en $r (código $codigo):"
            echo "$salida" | tail -n 5 | sed 's/^/    /'
            fallas=$((fallas + 1))
        fi
    done
done
[ $fallas -eq 0 ]
