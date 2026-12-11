#!/bin/bash
# Producto de ceniza de baja latencia a partir del escaneo CONUS, en tahan.
#
# Corre CSPP Geo AIT solo con lo que necesita el algoritmo (cmi, acm, actp), repartido en 24
# segmentos, y luego detect_ash.py una vez por cada región de RECORTES, cada una en su carpeta.
# Mientras corre CSPP, genera con rgb_ceniza.sh las RGB de ceniza y de SO₂ de las mismas
# regiones, a partir de las L1b. No toca la cadena de cirrus: lee las L1b y el caché dinámico
# de CSPP del /data de cirrus, montado en tahan como /data1, y escribe todo en /data/ceniza/oper.
#
#   procesa_ceniza.sh                 el escaneo CONUS más reciente con las 16 bandas
#   procesa_ceniza.sh s20262911721    un escaneo concreto (sAAAAJJJHHMM)
#
# Por cada escaneo agrega una línea a $BASE/latencia_ceniza.csv con las horas de cada paso.
# Instalación y cron: operacion/README.md. Alejandro Aguilar Sierra, asierra@unam.mx

# Configuración. Todo se puede cambiar con variables de entorno (por ejemplo, en el crontab).
L1B_DIR=${L1B_DIR:-/data1/input/abi/l1b/conus}         # L1b CONUS de cirrus (su /data en /data1)
BASE=${BASE:-/data/ceniza/oper}                        # trabajo, caché temporal, salida y CSV
# Regiones de detect_ash.py (--clip), separadas por espacios; cada una en $BASE/<recorte>/.
# Se corre detect_ash.py una vez por región: da lo mismo que clasificar CONUS y recortar, y
# cada región tarda ~1 s (medido el 2026-12-11; doc/2026-12-10_acuerdos_pendientes.md).
# RECORTES= (vacío) genera el GeoTIFF CONUS completo, en proyección GOES, en $BASE/conus/.
RECORTES=${RECORTES-centromexgeo popocatepetlgeo colimageo}
RGB=${RGB-1}                                           # RGB=  (vacío) no genera las RGB
TCACHE=$BASE/aitf_temporal_cache                       # caché temporal propio de CSPP
CSV=$BASE/latencia_ceniza.csv
INSTALACION=${INSTALACION:-/opt/lanot/ceniza}          # donde instala operacion/instala.sh
CENIZA=$INSTALACION/.venv/bin/lanot-detect-ash
AITF_DIR=${AITF_DIR:-$HOME/csppgeo/cspp-geo-aitf-2.3}  # CSPP Geo AIT 2.3.1

export PATH=$AITF_DIR:$PATH
export CSPP_GEO_AITF_CACHE=${CSPP_GEO_AITF_CACHE:-/data1/aitf_2_3_cache}   # lo mantiene al día el cron de cirrus
export CSPP_GEO_AITF_ANCIL_TIMEOUT=7200

# Pasada mínima para la ceniza. Con 4 segmentos, ACM y ACTP salen idénticos a los de la
# corrida completa de cirrus (comparado píxel a píxel el 2026-10-18).
PRODUCTOS=${PRODUCTOS:-cmi,acm,actp}
# Reparto del trabajo de CSPP: 6 × 4 segmentos de 250 filas × 625 columnas (a 2 km), hasta
# TRABAJOS a la vez, y CMIP en PROCESOS_CMIP procesos. Baja CSPP de ~65 a ~43 s con el mismo
# ACM, ACTP y CMI en la región de la operación (2026-11-05; doc/2026-11-05_comparacion_terascan.md).
# 24 y no más porque en tahan corre también la cadena polar. Antes: FILAS_SEGMENTO=375,
# COLUMNAS_SEGMENTO=2500, TRABAJOS=10, PROCESOS_CMIP=1.
FILAS_SEGMENTO=${FILAS_SEGMENTO:-250}
COLUMNAS_SEGMENTO=${COLUMNAS_SEGMENTO:-625}
TRABAJOS=${TRABAJOS:-24}
PROCESOS_CMIP=${PROCESOS_CMIP:-16}

# Requisitos: mejor fallar aquí, con un mensaje claro, que a medio camino.
falta () { echo "Error: $*" >&2; exit 1; }
[[ "$BASE" == /?*/* ]]            || falta "BASE debe ser una ruta absoluta de al menos dos niveles ($BASE)."
[ -x "$AITF_DIR/aitf" ]           || falta "no encuentro CSPP Geo AIT en $AITF_DIR (ajusta AITF_DIR)."
[ -x "$CENIZA" ]                  || falta "no encuentro $CENIZA; instala con operacion/instala.sh desde el clon del repositorio."
[ -d "$L1B_DIR" ]                 || falta "no existe el directorio de L1b $L1B_DIR."
[ -d "$CSPP_GEO_AITF_CACHE" ]     || falta "no existe el caché dinámico de CSPP $CSPP_GEO_AITF_CACHE."

REGIONES=( $RECORTES )
[ ${#REGIONES[@]} -gt 0 ] || REGIONES=( "" )
for r in "${REGIONES[@]}"; do mkdir -p "$BASE/${r:-conus}"; done
mkdir -p $BASE/tmp $TCACHE

# Log mensual. En una terminal la salida se queda en pantalla; desde cron va al log.
# Se conservan ~6 meses.
LOGDIR=${LOGDIR:-/var/log/lanot/ceniza}
if [ ! -t 1 ] && mkdir -p "$LOGDIR" 2>/dev/null; then
    exec >> "$LOGDIR/procesa_$(date -u +%Y%m).log" 2>&1
    find "$LOGDIR" -name 'procesa_*.log' -mtime +190 -delete
fi
log () { echo "$(date -u +%FT%TZ) $*"; }

if [ -n "$1" ]; then
    id=$1
else
    id=$(ls $L1B_DIR | grep C16 | tail -1 | cut -d_ -f4 | cut -c1-12)
fi
if [[ ! "$id" =~ ^s[0-9]{11}$ ]]; then
    echo "Usanza: $0 [sAAAAJJJHHMM]" >&2
    exit 2
fi

work=$BASE/tmp/conus-$id

# ¿Ya está la ceniza de la región? (vacío: CONUS completo)
hecha () { ls "$BASE/${1:-conus}"/ceniza_${id#s}*.tif >/dev/null 2>&1; }

# RGB de las regiones (no del CONUS completo), en segundo plano; su log va al de la corrida.
rgb () {
    [ -n "$RGB" ] && [ -n "$RECORTES" ] || return 0
    mkdir -p "$work"
    "$(dirname "$0")/rgb_ceniza.sh" C ${id#s} $RECORTES > "$work/rgb.out" 2>&1 \
        || { log "Error: rgb_ceniza.sh falló para $id; ver $work/rgb.out"; cat "$work/rgb.out"; } &
}

# Una sola corrida por escaneo. La corrida de respaldo (x5:10) normalmente encuentra el
# escaneo en curso o ya procesado: sale sin escribir nada. Si la ceniza ya está, se
# completan las RGB que falten (rgb_ceniza.sh no repite las que ya existen).
exec 9>"$BASE/tmp/.ceniza-$id.lock"
flock -n 9 || exit 0
faltan=()
for r in "${REGIONES[@]}"; do hecha "$r" || faltan+=( "$r" ); done
if [ ${#faltan[@]} -eq 0 ]; then
    rgb; wait
    exit 0
fi

# Registro en el CSV: una línea por intento, con su estado (ok, incompleto, error_cspp,
# error_ceniza). Los tiempos que no se alcanzaron quedan vacíos. La primera vez agrega la
# columna estado a un CSV viejo (todas sus líneas fueron corridas exitosas).
CABECERA="escaneo,llegada_cirrus_s,cspp_s,ceniza_s,total_s,estado"
if [ ! -s $CSV ]; then
    echo "$CABECERA" > $CSV
elif ! head -1 $CSV | grep -q ',estado$'; then
    awk -v cab="$CABECERA" 'NR == 1 { print cab; next } { print $0 ",ok" }' $CSV > $CSV.tmp && mv $CSV.tmp $CSV
fi
t0=""; t_l1b=""; t_ini=""; t_cspp=""; t_fin=""
registra () {
    awk -v id=$id -v t0="$t0" -v l="$t_l1b" -v i="$t_ini" -v c="$t_cspp" -v f="$t_fin" -v e=$1 '
        function d(a, b) { return (a == "" || b == "") ? "" : sprintf("%.1f", a - b) }
        BEGIN { printf "%s,%s,%s,%s,%s,%s\n", id, d(l, t0), d(c, i), d(f, c), d(f, t0), e }' >> $CSV
    [ "$1" = ok ] || { mkdir -p "$work" && touch "$work/FALLO"; }
}

l1b=( $L1B_DIR/*_${id}*.nc )
c01=$(ls $L1B_DIR/*C01*_${id}*.nc 2>/dev/null)
if [ -n "$c01" ]; then
    # Inicio de escaneo (UTC) a partir del nombre: _sAAAAJJJHHMMSSs
    s=$(basename "$c01" | grep -o '_s[0-9]\{14\}' | cut -c3-)
    t0=$(date -u -d "${s:0:4}-01-01 +$((10#${s:4:3} - 1)) days ${s:7:2}:${s:9:2}:${s:11:2}" +%s).${s:13:1}
fi
if [ ${#l1b[@]} -ne 16 ] || [ ! -e "${l1b[0]}" ] || [ -z "$c01" ]; then
    log "Error: $id incompleto ($( [ -e "${l1b[0]}" ] && echo ${#l1b[@]} || echo 0) de 16 bandas)."
    registra incompleto
    exit 1
fi

t_l1b=$(stat -c %Z "${l1b[@]}" | sort -n | tail -1)   # llegada a cirrus de la última banda
t_ini=$(date +%s.%N)

mkdir -p "$work"
rgb
if ! aitf -o "$work" --cache-only --temporal-cache-dir $TCACHE \
          --products $PRODUCTOS --max-segment-rows $FILAS_SEGMENTO --max-segment-cols $COLUMNAS_SEGMENTO \
          -j $TRABAJOS --cmip-args "--cmi --environment CG -P $PROCESOS_CMIP" \
          -q "$c01" > "$work/aitf.out" 2>&1; then
    t_cspp=$(date +%s.%N)
    log "Error: aitf falló para $id; ver $work/aitf.out"
    registra error_cspp
    wait
    exit 1
fi
t_cspp=$(date +%s.%N)

# Una corrida por región, solo de las que falten. El tiempo de ceniza en el CSV es el de
# todas; la latencia total, la de la última región.
estado=ok
: > "$work/ceniza.out"
for r in "${faltan[@]}"; do
    echo "== ${r:-conus}" >> "$work/ceniza.out"
    $CENIZA -p "$work" -m ${id#s} ${r:+--clip $r} -o "$BASE/${r:-conus}/" >> "$work/ceniza.out" 2>&1
    codigo=$?
    if [ $codigo -ne 0 ] || ! hecha "$r"; then
        # Código 3: faltan productos L2, es decir, CSPP terminó sin generar todo lo necesario.
        [ $codigo -eq 3 ] && estado=error_cspp || { [ $estado = ok ] && estado=error_ceniza; }
        log "Error: detect_ash.py falló para $id en ${r:-conus} (código $codigo); ver $work/ceniza.out"
    fi
done
t_fin=$(date +%s.%N)
if [ $estado != ok ]; then
    registra $estado
    wait
    exit 1
fi

registra ok
log "$(tail -1 $CSV)"
wait   # las RGB

# Limpieza: directorios de trabajo de más de una hora (BASE ya se validó arriba). Los de
# corridas fallidas se conservan un día para poder revisarlos.
find "$BASE/tmp" -mindepth 1 -maxdepth 1 -name 'conus-s*' -mmin +60 ! -exec test -e '{}/FALLO' \; -exec rm -rf {} +
find "$BASE/tmp" -mindepth 1 -maxdepth 1 -name 'conus-s*' -mmin +1440 -exec rm -rf {} +
find "$BASE/tmp" -maxdepth 1 -name '.ceniza-s*.lock' -mmin +60 -delete
