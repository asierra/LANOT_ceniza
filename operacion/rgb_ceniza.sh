#!/bin/bash
# RGB de ceniza y de SO₂ de un escaneo, por región, con hpsv y mapdrawer (LANOT_tools).
#
#   rgb_ceniza.sh C 20263452146 centromexgeo popocatepetlgeo colimageo   # escaneo CONUS
#   rgb_ceniza.sh F 20263452140 surgeo                                   # disco completo
#
# Lee las L1b, no los L2: no depende de CSPP y puede correr en cuanto llegan las bandas.
# Las regiones son las de detect_ash.py (CLIP_REGIONS), con o sin el sufijo geo: la RGB
# cubre el mismo rectángulo que el GeoTIFF de ceniza, en lat/lon, a la resolución nativa
# (~2 km). Se reproyecta con vecino más cercano (hpsv --nearest, desde el 2026-12-11): sin
# él, hpsv interpola las RGB de forma bilineal y las suaviza. Por cada región y producto
# deja, en $BASE/<recorte>/rgb/:
#
#   <producto>_<AAAAjjjHHMM>.tif   GeoTIFF RGB en lat/lon (EPSG:4326)
#   <producto>_<AAAAjjjHHMM>.jpg   vista con costas, fronteras, estados y retícula; si la región
#                                  es angosta (popo, colima), ampliada por un factor
#                                  entero sin interpolar hasta ANCHO_JPG px o más
#
# Lo que ya existe no se repite, así que se puede correr otra vez sobre el mismo escaneo.
# Las recetas son los modos ash y so2 de hpsv (src/rgb.c de hpsatviews):
#   ash: R = C15−C13, G = C14−C11, B = C13
#   so2: R = C09−C10, G = C13−C11, B = C13
# Comparación con las de TeraScan: doc/2026-12-10_acuerdos_pendientes.md, puntos 2 y 3.
#
# Sale con 0 si todo quedó hecho, 1 si algo falló y 2 si los argumentos son inválidos.
# Escribe en la salida estándar; quien lo llama decide a qué log va.
set -uo pipefail

# hpsv y mapdrawer se instalan en /usr/local/bin, que no está en el PATH de cron.
export PATH=/usr/local/bin:$PATH

BASE=${BASE:-/data/ceniza/oper}
INSTALACION=${INSTALACION:-/opt/lanot/ceniza}
L1B_CONUS=${L1B_DIR:-/data1/input/abi/l1b/conus}
L1B_FD=${L1B_FD_DIR:-/data1/input/abi/l1b/fd}
RGB_PRODUCTOS=${RGB_PRODUCTOS-ash so2}
RETENCION_RGB=${RETENCION_RGB:-92}      # días que se conservan las RGB
ANCHO_JPG=${ANCHO_JPG:-800}             # ancho mínimo de la vista JPG (px)
TOPE=120                                # segundos por llamada a hpsv o mapdrawer

log () { echo "$(date -u +%FT%TZ) rgb: $*"; }

sector=${1:-}; inst=${2:-}
shift 2 2>/dev/null
if [[ ! $sector =~ ^[CF]$ || ! $inst =~ ^[0-9]{11}$ || $# -eq 0 ]]; then
    echo "Usanza: $0 C|F AAAAjjjHHMM recorte..." >&2
    exit 2
fi
[ -n "$RGB_PRODUCTOS" ] || exit 0
L1B=$L1B_CONUS; [ $sector = F ] && L1B=$L1B_FD
for programa in hpsv mapdrawer gdalinfo timeout; do
    command -v $programa > /dev/null || { log "falta $programa en el PATH"; exit 1; }
done

# Coordenadas de cada región, "lon_min lat_max lon_max lat_min" como las pide hpsv -c,
# del mismo detect_ash.py instalado que hace la ceniza.
declare -A COORDS
while read -r recorte coords; do
    COORDS[$recorte]=$coords
done < <("$INSTALACION/.venv/bin/python" - "$@" <<'EOF'
import sys
import detect_ash as d
for recorte in sys.argv[1:]:
    nombre = recorte[:-3] if recorte.endswith("geo") else recorte
    if nombre in d.CLIP_REGIONS:
        lon0, lat0, lon1, lat1 = d.limites_region(d.CLIP_REGIONS[nombre])
        print(recorte, lon0, lat1, lon1, lat0)
EOF
)

# Etiqueta y bandas de cada producto (las de STRATEGIES en src/rgb.c de hpsv).
declare -A ETIQUETA=([ash]="Volcanic Ash RGB" [so2]="SO2 RGB")
declare -A BANDAS=([ash]="C11 C13 C14 C15" [so2]="C09 C10 C11 C13")

banda () {
    local f=( "$L1B"/OR_ABI-L1b-Rad${sector}-M?"$1"_G??_s"$inst"*.nc )
    [ -f "${f[0]}" ] && echo "${f[0]}"
}

ancla=$(banda C13)
if [ -z "$ancla" ]; then
    log "$sector $inst: no hay C13 en $L1B"
    exit 1
fi

# Factor entero para que la vista tenga al menos ANCHO_JPG px de ancho (1 si ya los tiene).
escala_jpg () {
    local ancho
    ancho=$(gdalinfo "$1" 2>/dev/null | sed -n 's/^Size is \([0-9]*\),.*/\1/p')
    [ -n "$ancho" ] && [ "$ancho" -gt 0 ] || return 1
    echo $(( (ANCHO_JPG + ancho - 1) / ancho ))
}

fallas=0
for recorte in "$@"; do
    if [ -z "${COORDS[$recorte]:-}" ]; then
        log "$inst: la región $recorte no está en CLIP_REGIONS de detect_ash.py"
        fallas=$((fallas + 1))
        continue
    fi
    dir=$BASE/$recorte/rgb
    for p in $RGB_PRODUCTOS; do
        if [ -z "${BANDAS[$p]:-}" ]; then
            log "producto $p desconocido (ash o so2)"
            fallas=$((fallas + 1))
            continue
        fi
        [ -s "$dir/${p}_$inst.tif" ] && [ -s "$dir/${p}_$inst.jpg" ] && continue
        faltan=""
        for b in ${BANDAS[$p]}; do [ -n "$(banda $b)" ] || faltan+=" $b"; done
        if [ -n "$faltan" ]; then
            log "$inst $recorte $p: faltan$faltan"
            fallas=$((fallas + 1))
            continue
        fi
        mkdir -p "$dir"
        # Con nombre oculto y luego se renombra: nunca queda a la vista uno a medias.
        tmp=$dir/.tmp_${p}_$inst
        if (cd "$dir" && timeout $TOPE hpsv rgb -m $p -N "${ETIQUETA[$p]}" -c "${COORDS[$recorte]}" -G --nearest \
                -o "$tmp.tif" "$ancla") > "$tmp.out" 2>&1 \
            && [ -s "$tmp.tif" ] \
            && escala=$(escala_jpg "$tmp.tif") \
            && timeout $TOPE mapdrawer "$tmp.tif" --scale $escala --resample nearest \
                --logo-pos 0 --logo-size 0.1 \
                --timestamp-pos 2 --font-size 0.015 --font-color white \
                --layer COASTLINE:white:2 --layer COUNTRIES:white:2 --layer MEXSTATES:white:1 \
                --layer grid05:gray:0.0005 \
                --jpeg --output "$tmp.jpg" >> "$tmp.out" 2>&1 \
            && [ -s "$tmp.jpg" ]; then
            mv -f "$tmp.tif" "$dir/${p}_$inst.tif"
            mv -f "$tmp.jpg" "$dir/${p}_$inst.jpg"
            rm -f "$tmp.out"
        else
            log "$inst $recorte $p: falló; últimas líneas:"
            tail -n 5 "$tmp.out" | sed 's/^/    /'
            rm -f "$tmp.tif" "$tmp.jpg" "$tmp.out"
            fallas=$((fallas + 1))
        fi
    done
done

# Retención, por fecha de escritura. También los temporales de una corrida interrumpida.
for recorte in "$@"; do
    dir=$BASE/$recorte/rgb
    [ -d "$dir" ] || continue
    find "$dir" -maxdepth 1 -type f \( -name '*.tif' -o -name '*.jpg' \) -mtime +"$RETENCION_RGB" -delete
    find "$dir" -maxdepth 1 -type f -name '.tmp_*' -mmin +60 -delete
done

[ $fallas -eq 0 ]
