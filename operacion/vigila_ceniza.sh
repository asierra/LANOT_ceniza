#!/bin/bash
# Vigila la cadena de ceniza de baja latencia en tahan. Cada 15 min por cron.
#
# Revisa la última hora y deja el resultado en $BASE/state/estado.json. Solo cuando el
# estado cambia (ok -> falla o falla -> ok) agrega una línea a $BASE/state/eventos.log,
# que es lo que hay que revisar. No manda avisos: si después se quiere correo o
# mensajería, basta con leer eventos.log.
#
# Fallas:
#   sin_producto      el GeoTIFF más reciente de alguna región tiene más de MAX_EDAD_MIN minutos
#                     (MAX_EDAD_FD_MIN en las de disco completo, que llegan cada 10 min y ~22 min
#                     después del inicio del escaneo)
#   escaneos_perdidos escaneos de la última hora con las 16 bandas y sin intento exitoso en el CSV
#   errores           escaneos de la última hora cuyo último intento en el CSV no fue ok
#   latencia_alta     p95 de la latencia de la última hora mayor que MAX_P95_S
#
# Misma configuración que procesa_ceniza.sh y procesa_ceniza_fd.sh (variables de entorno).
# Escaneos perdidos, errores y latencia se revisan solo en la cadena CONUS (su CSV).
set -uo pipefail

L1B_DIR=${L1B_DIR:-/data1/input/abi/l1b/conus}
BASE=${BASE:-/data/ceniza/oper}
RECORTES=${RECORTES-centromexgeo popocatepetlgeo colimageo}
RECORTES_FD=${RECORTES_FD-surgeo}
CSV=$BASE/latencia_ceniza.csv
ESTADO_DIR=$BASE/state
MAX_EDAD_MIN=${MAX_EDAD_MIN:-15}
MAX_EDAD_FD_MIN=${MAX_EDAD_FD_MIN:-40}
MAX_P95_S=${MAX_P95_S:-360}

mkdir -p "$ESTADO_DIR"
ahora=$(date -u +%s)
fallas=()

# Producto más reciente de cada región. ultimo y edad_min, los de la primera región, se
# conservan en estado.json como antes.
regiones=( $RECORTES ); [ ${#regiones[@]} -gt 0 ] || regiones=( conus )
sin_producto=(); json_regiones=""; ultimo=""; edad_min=""
revisa_region () {   # carpeta, edad máxima en minutos
    local u e
    u=$(ls -t "$BASE/$1"/ceniza_*.tif 2>/dev/null | head -1)
    if [ -n "$u" ]; then e=$(( (ahora - $(stat -c %Y "$u")) / 60 )); else e=-1; fi
    { [ $e -lt 0 ] || [ $e -gt $2 ]; } && sin_producto+=("$1")
    json_regiones+="${json_regiones:+,}
    \"$1\": {\"ultimo_producto\": \"$(basename "${u:-}")\", \"edad_min\": $e}"
    [ -n "$edad_min" ] || { ultimo=$u; edad_min=$e; }
}
for r in "${regiones[@]}"; do revisa_region "$r" $MAX_EDAD_MIN; done
for r in $RECORTES_FD; do revisa_region "$r" $MAX_EDAD_FD_MIN; done
[ ${#sin_producto[@]} -gt 0 ] && fallas+=("sin_producto")

# Escaneos de la última hora (inicio entre hace 65 y hace 10 min) con C16 y sin línea "ok"
# en el CSV. Se usa el CSV y no la carpeta de salida para que un cambio de RECORTES no
# haga parecer perdidos los escaneos anteriores.
perdidos=()
exitosos=$(awk -F, 'NR > 1 && ($NF == "ok" || NF == 5) { print $1 }' "$CSV" 2>/dev/null | sort -u)
if [ -d "$L1B_DIR" ]; then
    desde=$(date -u -d @$((ahora - 65 * 60)) +%Y%j%H%M)
    hasta=$(date -u -d @$((ahora - 10 * 60)) +%Y%j%H%M)
    for id in $(ls "$L1B_DIR" | grep C16 | grep -o '_s[0-9]\{11\}' | cut -c3- | sort -u); do
        [[ "$id" > "$desde" || "$id" == "$desde" ]] && [[ "$id" < "$hasta" || "$id" == "$hasta" ]] || continue
        grep -qx "s$id" <<< "$exitosos" || perdidos+=("s$id")
    done
fi
[ ${#perdidos[@]} -gt 0 ] && fallas+=("escaneos_perdidos")

# Errores y latencia de la última hora, del CSV (escaneo, ..., total_s, estado). Cuenta
# solo el último intento de cada escaneo: un "incompleto" que la corrida de respaldo
# resolvió no es error.
read -r errores p95 n_ok < <(awk -F, -v desde="s$(date -u -d @$((ahora - 3600)) +%Y%j%H%M)" '
    NR == 1 { for (i = 1; i <= NF; i++) col[$i] = i; next }
    $1 >= desde { est[$1] = ("estado" in col) ? $col["estado"] : "ok"; tot[$1] = $col["total_s"] }
    END {
        for (id in est) {
            if (est[id] != "ok") err++
            else if (tot[id] != "") t[++n] = tot[id] + 0
        }
        # p95 por rango más cercano
        for (i = 2; i <= n; i++) { v = t[i]; for (j = i - 1; j >= 1 && t[j] > v; j--) t[j + 1] = t[j]; t[j + 1] = v }
        k = int(0.95 * n + 0.999); if (k < 1) k = 1
        printf "%d %s %d\n", err, (n ? t[k] : "-"), n
    }' "$CSV" 2>/dev/null || echo "0 - 0")
[ "${errores:-0}" -gt 0 ] && fallas+=("errores")
[ "${p95:--}" != - ] && awk -v p="$p95" -v m="$MAX_P95_S" 'BEGIN { exit !(p > m) }' && fallas+=("latencia_alta")

estado=ok
[ ${#fallas[@]} -gt 0 ] && estado=falla
lista () { local out=""; for x in "$@"; do out+="${out:+,}\"$x\""; done; echo "[$out]"; }

cat > "$ESTADO_DIR/estado.json.tmp" <<EOF
{
  "estado": "$estado",
  "fallas": $(lista "${fallas[@]}"),
  "revisado_utc": "$(date -u -d @$ahora +%Y-%m-%dT%H:%M:%SZ)",
  "ultimo_producto": "$(basename "${ultimo:-}")",
  "edad_ultimo_producto_min": $edad_min,
  "regiones_sin_producto": $(lista "${sin_producto[@]}"),
  "regiones": {$json_regiones
  },
  "ultima_hora": {
    "escaneos_ok": ${n_ok:-0},
    "errores": ${errores:-0},
    "escaneos_perdidos": $(lista "${perdidos[@]}"),
    "latencia_p95_s": $([ "${p95:--}" = - ] && echo null || echo "$p95")
  }
}
EOF
mv "$ESTADO_DIR/estado.json.tmp" "$ESTADO_DIR/estado.json"

# Evento solo si cambió el estado o la lista de fallas
resumen="$estado ${fallas[*]:-}"
anterior=$(cat "$ESTADO_DIR/.ultimo_resumen" 2>/dev/null || echo "")
if [ "$resumen" != "$anterior" ]; then
    echo "$(date -u -d @$ahora +%Y-%m-%dT%H:%M:%SZ) ${resumen% } | ultimo=$(basename "${ultimo:-ninguno}") edad=${edad_min}min sin_producto=${sin_producto[*]:-} errores=${errores:-0} perdidos=${#perdidos[@]} p95=${p95:-?}s" \
        >> "$ESTADO_DIR/eventos.log"
    echo "$resumen" > "$ESTADO_DIR/.ultimo_resumen"
fi
